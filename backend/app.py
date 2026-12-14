"""SpotWise Python HTTP API Server (SQLite + Overpass + Weighted Scoring + PDF Reports)."""

import argparse
import json
import sys
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Dict, Tuple
from urllib.parse import parse_qs, urlparse

from backend.db import delete_analysis, get_analysis, init_db, list_analyses, save_analysis
from backend.overpass_client import (
    BUSINESS_CATALOG,
    CURATED_PRESETS,
    CUSTOMER_GROUPS,
    CURRENCY_TO_NPR,
    fetch_osm_pois,
    geocode_area,
)
from backend.pdf_report import generate_analysis_pdf
from backend.scoring import run_location_analysis


def validate_analyze_payload(payload: Any) -> Tuple[bool, Dict[str, str]]:
    errors: Dict[str, str] = {}
    if not isinstance(payload, dict):
        return False, {"general": "Request body must be a JSON object."}

    business_type = str(payload.get("businessType", "")).strip()
    if business_type not in BUSINESS_CATALOG:
        errors["businessType"] = "Select a valid business category."

    target_area = str(payload.get("targetArea", "")).strip()
    if len(target_area) < 2:
        errors["targetArea"] = "Enter a target city or neighborhood (at least 2 characters)."

    try:
        radius_m = int(payload.get("radiusM", 1000))
        if radius_m < 250 or radius_m > 5000:
            errors["radiusM"] = "Search radius must be between 250 m and 5,000 m."
    except (TypeError, ValueError):
        errors["radiusM"] = "Search radius must be a valid integer."

    try:
        budget = float(payload.get("budget", 0))
        if budget <= 0 or budget > 1_000_000_000:
            errors["budget"] = "Enter a positive startup budget."
    except (TypeError, ValueError):
        errors["budget"] = "Budget must be a valid positive number."

    currency = str(payload.get("currency", "NPR")).strip().upper()
    if currency not in CURRENCY_TO_NPR:
        errors["currency"] = "Currency must be NPR, USD, or MYR."

    target_customer = str(payload.get("targetCustomer", "mixed")).strip()
    valid_customers = {c["id"] for c in CUSTOMER_GROUPS}
    if target_customer not in valid_customers:
        errors["targetCustomer"] = "Select a valid target customer group."

    return len(errors) == 0, errors


class SpotWiseHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, format: str, *args: Any) -> None:
        sys.stderr.write(f"[SpotWise-Py] {self.address_string()} - {format % args}\n")

    def _send_json(self, status: int, body: Any) -> None:
        encoded = json.dumps(body).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(encoded)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(encoded)

    def _send_pdf(self, pdf_bytes: bytes, filename: str) -> None:
        self.send_response(200)
        self.send_header("Content-Type", "application/pdf")
        self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
        self.send_header("Content-Length", str(len(pdf_bytes)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(pdf_bytes)

    def _read_json_body(self) -> Any:
        length_raw = self.headers.get("Content-Length", "0")
        try:
            length = int(length_raw)
        except ValueError:
            length = 0
        if length <= 0 or length > 2_000_000:
            return None
        raw = self.rfile.read(length)
        return json.loads(raw.decode("utf-8"))

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path
        qs = parse_qs(parsed.query)

        if path == "/api/health":
            self._send_json(200, {"status": "ok", "engine": "python-3.11", "db": "sqlite3"})
            return

        if path == "/api/metadata":
            business_types = [
                {"id": k, "label": v["label"], "minBudgetNpr": v["minBudgetNpr"], "optimalBudgetNpr": v["optimalBudgetNpr"]}
                for k, v in BUSINESS_CATALOG.items()
            ]
            self._send_json(
                200,
                {
                    "businessTypes": business_types,
                    "customerGroups": CUSTOMER_GROUPS,
                    "currencies": list(CURRENCY_TO_NPR.keys()),
                    "presets": CURATED_PRESETS,
                },
            )
            return

        if path == "/api/analyses":
            search = qs.get("q", [""])[0]
            biz = qs.get("businessType", [""])[0]
            items = list_analyses(search=search, business_type=biz)
            self._send_json(200, {"items": items})
            return

        if path.startswith("/api/analyses/"):
            analysis_id = path[len("/api/analyses/"):].strip("/")
            if not analysis_id:
                self._send_json(400, {"error": "Analysis ID is required."})
                return
            item = get_analysis(analysis_id)
            if not item:
                self._send_json(404, {"error": "Analysis not found."})
                return
            self._send_json(200, item)
            return

        if path.startswith("/api/reports/") and path.endswith("/pdf"):
            parts = path.strip("/").split("/")
            # /api/reports/<id>/pdf -> ['api', 'reports', '<id>', 'pdf']
            if len(parts) != 4:
                self._send_json(400, {"error": "Invalid report path."})
                return
            analysis_id = parts[2]
            item = get_analysis(analysis_id)
            if not item:
                self._send_json(404, {"error": "Analysis report not found."})
                return
            pdf_bytes = generate_analysis_pdf(item)
            safe_area = "".join(ch if ch.isalnum() else "_" for ch in item.get("targetArea", "site"))[:24]
            self._send_pdf(pdf_bytes, f"SpotWise_{safe_area}_{analysis_id[:8]}.pdf")
            return

        self._send_json(404, {"error": "Not found"})

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path != "/api/analyze":
            self._send_json(404, {"error": "Not found"})
            return

        try:
            payload = self._read_json_body()
        except Exception:
            self._send_json(400, {"error": "Invalid JSON request body."})
            return

        ok, errors = validate_analyze_payload(payload)
        if not ok:
            self._send_json(400, {"error": "Validation failed.", "fieldErrors": errors})
            return

        business_type = str(payload["businessType"]).strip()
        target_area = str(payload["targetArea"]).strip()
        radius_m = int(payload["radiusM"])
        budget = float(payload["budget"])
        currency = str(payload.get("currency", "NPR")).strip().upper()
        target_customer = str(payload.get("targetCustomer", "mixed")).strip()
        cust_label = next((c["label"] for c in CUSTOMER_GROUPS if c["id"] == target_customer), "Mixed / General Public")

        try:
            lat, lon, resolved_area, _is_live_geo = geocode_area(target_area)
            competitors, amenities, data_source = fetch_osm_pois(
                lat, lon, radius_m, business_type, target_area
            )
            analysis_id = str(uuid.uuid4())
            result = run_location_analysis(
                analysis_id=analysis_id,
                business_type=business_type,
                target_area=target_area,
                resolved_area=resolved_area,
                lat=lat,
                lon=lon,
                radius_m=radius_m,
                budget=budget,
                currency=currency,
                target_customer=target_customer,
                target_customer_label=cust_label,
                all_competitors=competitors,
                all_amenities=amenities,
                data_source=data_source,
            )
            saved = save_analysis(result)
            self._send_json(200, saved)
        except Exception as exc:
            self._send_json(500, {"error": f"Location analysis failed: {exc}"})

    def do_DELETE(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path
        if path.startswith("/api/analyses/"):
            analysis_id = path[len("/api/analyses/"):].strip("/")
            if not analysis_id:
                self._send_json(400, {"error": "Analysis ID is required."})
                return
            deleted = delete_analysis(analysis_id)
            if not deleted:
                self._send_json(404, {"error": "Analysis not found."})
                return
            self._send_json(200, {"deleted": True, "id": analysis_id})
            return

        self._send_json(404, {"error": "Not found"})


def main() -> None:
    parser = argparse.ArgumentParser(description="SpotWise Python Backend Server")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()

    init_db()
    server = ThreadingHTTPServer((args.host, args.port), SpotWiseHandler)
    sys.stderr.write(f"[SpotWise-Py] Listening on http://{args.host}:{args.port}\n")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
