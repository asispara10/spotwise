"""Live OpenStreetMap Nominatim and Overpass API client."""

import json
import math
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from functools import lru_cache
from typing import Any, Dict, List, Optional, Tuple

USER_AGENT = "SpotWise-Location-DSS/1.0 (Academic Research & SME Decision Support)"

NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"
OVERPASS_ENDPOINTS = [
    "https://overpass.private.coffee/api/interpreter",
    "https://ovp.dresel.systems/api-as/interpreter",
]

_NOMINATIM_LOCK = threading.Lock()
_LAST_NOMINATIM_REQUEST = 0.0


class OSMServiceUnavailable(RuntimeError):
    """Raised when a live OpenStreetMap service cannot provide requested data."""

# Currency conversion factors relative to NPR (1 USD ~ 135 NPR, 1 MYR ~ 30 NPR)
CURRENCY_TO_NPR = {
    "NPR": 1.0,
    "USD": 135.0,
    "MYR": 30.0,
}

BUSINESS_CATALOG: Dict[str, Dict[str, Any]] = {
    "cafe": {
        "label": "Coffee Shop / Cafe",
        "osmFilters": ['["amenity"~"^(cafe|coffee_shop)$"]'],
        "minBudgetNpr": 800000,
        "optimalBudgetNpr": 2200000,
        "baseTrend": 78.0,
        "idealCustomers": ["students", "professionals", "tourists"],
        "demandDrivers": ["school", "university", "office", "transit", "hotel"],
    },
    "restaurant": {
        "label": "Restaurant / Bistro",
        "osmFilters": ['["amenity"~"restaurant|fast_food"]'],
        "minBudgetNpr": 1200000,
        "optimalBudgetNpr": 3500000,
        "baseTrend": 76.0,
        "idealCustomers": ["families", "professionals", "tourists", "mixed"],
        "demandDrivers": ["office", "hotel", "transit", "residential", "bank"],
    },
    "pharmacy": {
        "label": "Pharmacy / Medical Store",
        "osmFilters": ['["amenity"="pharmacy"]', '["healthcare"="pharmacy"]'],
        "minBudgetNpr": 1000000,
        "optimalBudgetNpr": 2500000,
        "baseTrend": 82.0,
        "idealCustomers": ["families", "mixed"],
        "demandDrivers": ["hospital", "clinic", "residential", "transit"],
    },
    "grocery": {
        "label": "Grocery / Minimart",
        "osmFilters": ['["shop"~"supermarket|convenience|greengrocer"]'],
        "minBudgetNpr": 900000,
        "optimalBudgetNpr": 2400000,
        "baseTrend": 80.0,
        "idealCustomers": ["families", "students", "mixed"],
        "demandDrivers": ["residential", "school", "transit", "hospital"],
    },
    "bakery": {
        "label": "Bakery / Patisserie",
        "osmFilters": ['["shop"="bakery"]', '["amenity"="cafe"]["cuisine"~"cake|pastry"]'],
        "minBudgetNpr": 700000,
        "optimalBudgetNpr": 1800000,
        "baseTrend": 74.0,
        "idealCustomers": ["families", "students", "tourists"],
        "demandDrivers": ["school", "residential", "transit", "office"],
    },
    "bookstore": {
        "label": "Bookstore & Stationery",
        "osmFilters": ['["shop"~"books|stationery"]'],
        "minBudgetNpr": 600000,
        "optimalBudgetNpr": 1600000,
        "baseTrend": 68.0,
        "idealCustomers": ["students", "families"],
        "demandDrivers": ["school", "university", "office", "transit"],
    },
    "gym": {
        "label": "Fitness Studio / Gym",
        "osmFilters": ['["leisure"~"fitness_centre|sports_centre"]'],
        "minBudgetNpr": 1500000,
        "optimalBudgetNpr": 4000000,
        "baseTrend": 79.0,
        "idealCustomers": ["professionals", "students"],
        "demandDrivers": ["office", "residential", "university", "bank"],
    },
    "clothing": {
        "label": "Apparel & Clothing Boutique",
        "osmFilters": ['["shop"~"clothes|fashion|boutique|shoes"]'],
        "minBudgetNpr": 1100000,
        "optimalBudgetNpr": 3000000,
        "baseTrend": 72.0,
        "idealCustomers": ["tourists", "students", "families", "mixed"],
        "demandDrivers": ["transit", "hotel", "bank", "office"],
    },
    "electronics": {
        "label": "Tech & Electronics Store",
        "osmFilters": ['["shop"~"electronics|mobile_phone|computer"]'],
        "minBudgetNpr": 1400000,
        "optimalBudgetNpr": 3800000,
        "baseTrend": 75.0,
        "idealCustomers": ["students", "professionals", "mixed"],
        "demandDrivers": ["university", "office", "bank", "transit"],
    },
    "salon": {
        "label": "Salon & Wellness Studio",
        "osmFilters": ['["shop"~"hairdresser|beauty"]'],
        "minBudgetNpr": 650000,
        "optimalBudgetNpr": 1750000,
        "baseTrend": 73.0,
        "idealCustomers": ["professionals", "families", "mixed"],
        "demandDrivers": ["residential", "office", "hotel", "bank"],
    },
    "coworking": {
        "label": "Co-working & Study Lounge",
        "osmFilters": ['["amenity"="coworking_space"]', '["office"="coworking"]'],
        "minBudgetNpr": 1600000,
        "optimalBudgetNpr": 4200000,
        "baseTrend": 81.0,
        "idealCustomers": ["professionals", "students", "tourists"],
        "demandDrivers": ["university", "office", "bank", "transit", "hotel"],
    },
}

CUSTOMER_GROUPS = [
    {"id": "mixed", "label": "Mixed / General Public"},
    {"id": "students", "label": "Students & Youth"},
    {"id": "professionals", "label": "Office Commuters & Professionals"},
    {"id": "families", "label": "Local Families & Residents"},
    {"id": "tourists", "label": "Tourists & Visitors"},
]

CURATED_PRESETS = [
    {
        "label": "Birtamode, Jhapa — Café",
        "businessType": "cafe",
        "targetArea": "Birtamode, Jhapa, Nepal",
        "radiusM": 500,
        "budget": 1800000,
        "currency": "NPR",
        "targetCustomer": "mixed",
    },
    {
        "label": "Thamel, Kathmandu — Coffee Shop",
        "businessType": "cafe",
        "targetArea": "Thamel, Kathmandu",
        "radiusM": 1000,
        "budget": 1800000,
        "currency": "NPR",
        "targetCustomer": "tourists",
    },
    {
        "label": "Jawalakhel, Lalitpur — Pharmacy",
        "businessType": "pharmacy",
        "targetArea": "Jawalakhel, Lalitpur",
        "radiusM": 1000,
        "budget": 2000000,
        "currency": "NPR",
        "targetCustomer": "families",
    },
    {
        "label": "Lakeside, Pokhara — Bakery",
        "businessType": "bakery",
        "targetArea": "Lakeside, Pokhara",
        "radiusM": 1000,
        "budget": 1400000,
        "currency": "NPR",
        "targetCustomer": "tourists",
    },
    {
        "label": "Bukit Bintang, Kuala Lumpur — Co-working",
        "businessType": "coworking",
        "targetArea": "Bukit Bintang, Kuala Lumpur",
        "radiusM": 1200,
        "budget": 120000,
        "currency": "MYR",
        "targetCustomer": "professionals",
    },
]

@lru_cache(maxsize=512)
def geocode_area(area_query: str) -> Tuple[float, float, str, bool]:
    """Resolve an area string to (lat, lon, display_name, is_live_osm)."""
    cleaned = area_query.strip()
    if not cleaned:
        raise ValueError("Target area cannot be empty.")

    try:
        global _LAST_NOMINATIM_REQUEST
        with _NOMINATIM_LOCK:
            elapsed = time.monotonic() - _LAST_NOMINATIM_REQUEST
            if elapsed < 1.0:
                time.sleep(1.0 - elapsed)
            _LAST_NOMINATIM_REQUEST = time.monotonic()
        params = urllib.parse.urlencode({"q": cleaned, "format": "json", "limit": 1})
        req = urllib.request.Request(
            f"{NOMINATIM_URL}?{params}",
            headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=6.0) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        if isinstance(data, list) and len(data) > 0:
            hit = data[0]
            return (
                float(hit["lat"]),
                float(hit["lon"]),
                str(hit.get("display_name") or cleaned),
                True,
            )
    except Exception as exc:
        raise OSMServiceUnavailable(
            "OpenStreetMap geocoding is temporarily unavailable. Please retry when online."
        ) from exc

    raise ValueError(
        f"OpenStreetMap could not find '{cleaned}'. Check the spelling or add a city/country."
    )


def _classify_amenity(tags: Dict[str, Any]) -> str:
    amenity = str(tags.get("amenity", "")).lower()
    shop = str(tags.get("shop", "")).lower()
    office = str(tags.get("office", "")).lower()
    tourism = str(tags.get("tourism", "")).lower()
    public_transport = str(tags.get("public_transport", "")).lower()
    highway = str(tags.get("highway", "")).lower()
    building = str(tags.get("building", "")).lower()
    healthcare = str(tags.get("healthcare", "")).lower()
    place = str(tags.get("place", "")).lower()

    if place in ("neighbourhood", "suburb", "quarter", "locality") and tags.get("population"):
        return "population"

    if amenity in ("school", "kindergarten", "college"):
        return "school"
    if amenity == "university":
        return "university"
    if amenity in ("hospital", "clinic", "doctors") or healthcare in ("hospital", "clinic"):
        return "hospital"
    if amenity in ("bus_station", "ferry_terminal") or public_transport or highway == "bus_stop":
        return "transit"
    if amenity in ("bank", "atm"):
        return "bank"
    if tourism in ("hotel", "guest_house", "hostel"):
        return "hotel"
    if office or amenity in ("townhall", "courthouse"):
        return "office"
    if building in ("apartments", "residential", "house", "detached", "terrace"):
        return "residential"
    if shop:
        return "commercial"
    return "commercial"


def _element_coords(el: Dict[str, Any]) -> Optional[Tuple[float, float]]:
    if "lat" in el and "lon" in el:
        return float(el["lat"]), float(el["lon"])
    center = el.get("center")
    if isinstance(center, dict) and "lat" in center and "lon" in center:
        return float(center["lat"]), float(center["lon"])
    return None


def _population_value(value: Any) -> Optional[int]:
    try:
        parsed = int(str(value).replace(",", "").strip())
    except (TypeError, ValueError):
        return None
    return parsed if parsed >= 0 else None


def _matches_competitor(tags: Dict[str, Any], business_type: str) -> bool:
    amenity = str(tags.get("amenity", "")).lower()
    shop = str(tags.get("shop", "")).lower()
    leisure = str(tags.get("leisure", "")).lower()
    office = str(tags.get("office", "")).lower()
    healthcare = str(tags.get("healthcare", "")).lower()

    if business_type == "cafe":
        return amenity in ("cafe", "coffee_shop")
    if business_type == "restaurant":
        return amenity in ("restaurant", "fast_food")
    if business_type == "pharmacy":
        return amenity == "pharmacy" or healthcare == "pharmacy"
    if business_type == "grocery":
        return shop in ("supermarket", "convenience", "greengrocer")
    if business_type == "bakery":
        return shop == "bakery"
    if business_type == "bookstore":
        return shop in ("books", "stationery")
    if business_type == "gym":
        return leisure in ("fitness_centre", "sports_centre")
    if business_type == "clothing":
        return shop in ("clothes", "fashion", "boutique", "shoes")
    if business_type == "electronics":
        return shop in ("electronics", "mobile_phone", "computer")
    if business_type == "salon":
        return shop in ("hairdresser", "beauty")
    if business_type == "coworking":
        return amenity == "coworking_space" or office == "coworking"
    return False


def _build_overpass_query(lat: float, lon: float, query_radius: int, business_type: str) -> str:
    biz = BUSINESS_CATALOG.get(business_type, BUSINESS_CATALOG["cafe"])
    comp_clauses = []
    for f in biz["osmFilters"]:
        comp_clauses.append(f"  node{f}(around:{query_radius},{lat:.6f},{lon:.6f});")
        comp_clauses.append(f"  way{f}(around:{query_radius},{lat:.6f},{lon:.6f});")

    comp_block = "\n".join(comp_clauses)
    return f"""
[out:json][timeout:20];
(
{comp_block}
  node["amenity"~"school|university|college|hospital|clinic|bank|atm|bus_station"](around:{query_radius},{lat:.6f},{lon:.6f});
  way["amenity"~"school|university|college|hospital|clinic|bank"](around:{query_radius},{lat:.6f},{lon:.6f});
  node["highway"="bus_stop"](around:{query_radius},{lat:.6f},{lon:.6f});
  node["tourism"~"hotel|guest_house|hostel"](around:{query_radius},{lat:.6f},{lon:.6f});
  node["office"](around:{query_radius},{lat:.6f},{lon:.6f});
  node["shop"](around:{query_radius},{lat:.6f},{lon:.6f});
  way["building"~"apartments|residential|house|detached|terrace"](around:{query_radius},{lat:.6f},{lon:.6f});
  node["place"~"neighbourhood|suburb|quarter|locality"]["population"](around:{query_radius},{lat:.6f},{lon:.6f});
  way["place"~"neighbourhood|suburb|quarter|locality"]["population"](around:{query_radius},{lat:.6f},{lon:.6f});
  relation["place"~"neighbourhood|suburb|quarter|locality"]["population"](around:{query_radius},{lat:.6f},{lon:.6f});
);
out center;
""".strip()


def fetch_osm_pois(
    lat: float,
    lon: float,
    radius_m: int,
    business_type: str,
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]], str]:
    """Fetch live competitors and demand indicators; never replace missing data with samples."""
    alternative_offset = max(350, min(radius_m * 0.72, 1200))
    alternative_radius = max(400, radius_m * 0.85)
    extended_radius = int(math.ceil(max(radius_m, alternative_offset + alternative_radius) + 100))
    ql = _build_overpass_query(lat, lon, extended_radius, business_type)
    body = urllib.parse.urlencode({"data": ql}).encode("utf-8")
    failures: List[str] = []

    for endpoint in OVERPASS_ENDPOINTS:
        host = urllib.parse.urlparse(endpoint).netloc
        try:
            req = urllib.request.Request(
                endpoint,
                data=body,
                headers={
                    "User-Agent": USER_AGENT,
                    "Content-Type": "application/x-www-form-urlencoded",
                },
            )
            # Allow a little more than the server-side query limit for response transfer.
            with urllib.request.urlopen(req, timeout=35.0) as resp:
                raw = json.loads(resp.read().decode("utf-8"))
            if not isinstance(raw, dict):
                failures.append(f"{host}: response was not a JSON object")
                continue
            if raw.get("remark"):
                failures.append(f"{host}: incomplete Overpass response")
                continue
            elements = raw.get("elements")
            if not isinstance(elements, list):
                failures.append(f"{host}: response did not contain an elements list")
                continue

            competitors: List[Dict[str, Any]] = []
            amenities: List[Dict[str, Any]] = []
            seen_ids = set()

            for el in elements:
                el_id = f"{el.get('type', 'n')}-{el.get('id', '')}"
                if el_id in seen_ids:
                    continue
                seen_ids.add(el_id)

                coords = _element_coords(el)
                if not coords:
                    continue
                tags = el.get("tags") or {}
                name = str(
                    tags.get("name")
                    or tags.get("brand")
                    or tags.get("amenity")
                    or tags.get("shop")
                    or "Unnamed Site"
                )
                if _matches_competitor(tags, business_type):
                    competitors.append(
                        {
                            "id": el_id,
                            "name": name,
                            "category": business_type,
                            "lat": round(coords[0], 6),
                            "lon": round(coords[1], 6),
                            "tags": {k: str(v) for k, v in tags.items()},
                        }
                    )
                else:
                    cat = _classify_amenity(tags)
                    amenity = {
                        "id": el_id,
                        "name": name,
                        "category": cat,
                        "tags": tags,
                        "lat": round(coords[0], 6),
                        "lon": round(coords[1], 6),
                    }
                    if cat == "population":
                        population = _population_value(tags.get("population"))
                        if population is None:
                            continue
                        amenity["population"] = population
                    amenities.append(
                        amenity
                    )

            source = f"OpenStreetMap Overpass API (Live) · {host}"
            if not competitors and not amenities:
                source += " - No mapped features returned"
            return competitors, amenities, source
        except urllib.error.HTTPError as exc:
            try:
                response_text = " ".join(exc.read(800).decode("utf-8", "replace").split())
            except OSError:
                response_text = ""
            detail = f" {response_text[:240]}" if response_text else ""
            failures.append(f"{host}: HTTP {exc.code} {exc.reason}.{detail}")
        except urllib.error.URLError as exc:
            reason = getattr(exc, "reason", exc)
            if isinstance(reason, TimeoutError):
                summary = "connection timed out"
            else:
                summary = " ".join(str(reason).split())[:180]
            failures.append(f"{host}: connection error ({summary})")
        except TimeoutError:
            failures.append(f"{host}: request timed out")
        except Exception as exc:
            summary = " ".join(str(exc).split())[:180]
            failures.append(f"{host}: {type(exc).__name__}: {summary}")
            continue

    details = "; ".join(failures) or "No endpoint responded."
    raise OSMServiceUnavailable(
        "OpenStreetMap Overpass could not return live data. No substitute sample data was used. "
        f"Endpoint details: {details} Retry in a few minutes if the response shows a timeout, "
        "HTTP 429, 502, 503, or 504."
    )
