"""Pure-Python PDF 1.4 report generator for SpotWise (FPDF2-compatible binary output)."""

import zlib
from typing import Any, Dict, List


def _pdf_escape(text: str) -> str:
    # Ensure ASCII-safe PDF literal text
    ascii_text = text.encode("latin-1", "replace").decode("latin-1")
    return ascii_text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def _wrap_text(text: str, max_chars: int = 86) -> List[str]:
    words = text.split()
    lines: List[str] = []
    current = ""
    for w in words:
        candidate = f"{current} {w}".strip()
        if len(candidate) <= max_chars:
            current = candidate
        else:
            if current:
                lines.append(current)
            current = w
    if current:
        lines.append(current)
    return lines or [""]


class _SimplePdfBuilder:
    """Minimal multi-page PDF 1.4 writer with standard Helvetica fonts."""

    def __init__(self) -> None:
        self.pages: List[List[str]] = []
        self.current: List[str] = []
        self.y = 780.0
        self.new_page()

    def new_page(self) -> None:
        if self.current:
            self.pages.append(self.current)
        self.current = []
        self.y = 785.0

    def ensure_space(self, needed_pt: float) -> None:
        if self.y - needed_pt < 54.0:
            self.new_page()

    def rect(self, x: float, y: float, w: float, h: float, fill_rgb: str, stroke_rgb: str = "") -> None:
        self.current.append("q")
        self.current.append(f"{fill_rgb} rg")
        if stroke_rgb:
            self.current.append(f"{stroke_rgb} RG 0.6 w")
            self.current.append(f"{x:.2f} {y:.2f} {w:.2f} {h:.2f} re B")
        else:
            self.current.append(f"{x:.2f} {y:.2f} {w:.2f} {h:.2f} re f")
        self.current.append("Q")

    def line(self, x1: float, y1: float, x2: float, y2: float, rgb: str = "0.82 0.85 0.89") -> None:
        self.current.append(f"q {rgb} RG 0.6 w {x1:.2f} {y1:.2f} m {x2:.2f} {y2:.2f} l S Q")

    def text(
        self,
        x: float,
        y: float,
        content: str,
        size: float = 10.0,
        bold: bool = False,
        rgb: str = "0.06 0.09 0.16",
    ) -> None:
        font = "/F2" if bold else "/F1"
        safe = _pdf_escape(content)
        self.current.append(
            f"BT {font} {size:.1f} Tf {rgb} rg 1 0 0 1 {x:.2f} {y:.2f} Tm ({safe}) Tj ET"
        )

    def build_bytes(self) -> bytes:
        pages_to_write = list(self.pages)
        if self.current:
            pages_to_write.append(self.current)

        # Object IDs:
        # 1: Catalog, 2: Pages, 3: F1 Helvetica, 4: F2 Helvetica-Bold
        # Then for each page i: PageObj (5 + 2*i), ContentStream (6 + 2*i)
        objects: List[bytes] = []
        num_pages = len(pages_to_write)
        page_ids = [5 + 2 * i for i in range(num_pages)]

        objects.append(b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n")
        kids_str = " ".join(f"{pid} 0 R" for pid in page_ids)
        objects.append(f"2 0 obj\n<< /Type /Pages /Kids [{kids_str}] /Count {num_pages} >>\nendobj\n".encode("ascii"))
        objects.append(b"3 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>\nendobj\n")
        objects.append(b"4 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>\nendobj\n")

        for idx, cmds in enumerate(pages_to_write):
            p_id = 5 + 2 * idx
            c_id = 6 + 2 * idx
            stream_data = "\n".join(cmds).encode("latin-1", "replace")
            compressed = zlib.compress(stream_data)

            page_obj = (
                f"{p_id} 0 obj\n"
                f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] "
                f"/Resources << /Font << /F1 3 0 R /F2 4 0 R >> >> "
                f"/Contents {c_id} 0 R >>\nendobj\n"
            ).encode("ascii")
            stream_obj = (
                f"{c_id} 0 obj\n<< /Length {len(compressed)} /Filter /FlateDecode >>\nstream\n".encode("ascii")
                + compressed
                + b"\nendstream\nendobj\n"
            )
            objects.append(page_obj)
            objects.append(stream_obj)

        out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
        offsets: List[int] = [0]
        for obj in objects:
            offsets.append(len(out))
            out.extend(obj)

        xref_pos = len(out)
        out.extend(f"xref\n0 {len(offsets)}\n".encode("ascii"))
        out.extend(b"0000000000 65535 f \n")
        for off in offsets[1:]:
            out.extend(f"{off:010d} 00000 n \n".encode("ascii"))

        out.extend(
            (
                f"trailer\n<< /Size {len(offsets)} /Root 1 0 R >>\n"
                f"startxref\n{xref_pos}\n%%EOF\n"
            ).encode("ascii")
        )
        return bytes(out)


def generate_analysis_pdf(analysis: Dict[str, Any]) -> bytes:
    """Create a complete SpotWise Location Analysis PDF report."""
    pdf = _SimplePdfBuilder()

    # Header band
    pdf.rect(36, 756, 523, 56, fill_rgb="0.06 0.46 0.43")
    pdf.text(50, 788, "SPOTWISE LOCATION ANALYSIS REPORT", size=15, bold=True, rgb="1 1 1")
    pdf.text(
        50,
        770,
        f"Business Type: {analysis.get('businessLabel', '')}  |  Target: {analysis.get('targetArea', '')}",
        size=9.5,
        bold=False,
        rgb="0.85 0.96 0.95",
    )

    pdf.y = 738.0
    coords = analysis.get("coordinates", {})
    pdf.text(
        40,
        pdf.y,
        f"Resolved Area: {str(analysis.get('resolvedArea', ''))[:78]}",
        size=9,
        rgb="0.28 0.34 0.42",
    )
    pdf.y -= 14
    pdf.text(
        40,
        pdf.y,
        (
            f"Coordinates: {coords.get('lat', 0):.5f}, {coords.get('lon', 0):.5f}   |   "
            f"Radius: {analysis.get('radiusM', 1000)} m   |   "
            f"Budget: {analysis.get('currency', 'NPR')} {analysis.get('budget', 0):,.0f}   |   "
            f"Audience: {analysis.get('targetCustomerLabel', '')}"
        ),
        size=8.5,
        rgb="0.28 0.34 0.42",
    )
    pdf.y -= 13
    pdf.text(
        40,
        pdf.y,
        f"Data Source: {analysis.get('dataSource', '')}   |   Generated: {str(analysis.get('createdAt', ''))[:19]} UTC",
        size=8.2,
        rgb="0.40 0.45 0.54",
    )
    pdf.y -= 16

    # KPI boxes
    scores = analysis.get("scores", {})
    kpis = [
        ("SUCCESS PROBABILITY", f"{scores.get('successProbability', 0):.1f}%", analysis.get("verdict", "")),
        ("DEMAND SCORE", f"{scores.get('demandScore', 0):.1f} / 100", f"{analysis.get('metrics', {}).get('totalAmenities', 0)} mapped drivers"),
        ("COMPETITION HEADROOM", f"{scores.get('competitionScore', 0):.1f} / 100", f"{analysis.get('metrics', {}).get('competitorCount', 0)} direct rivals"),
        ("BUDGET SUITABILITY", f"{scores.get('budgetScore', 0):.1f} / 100", analysis.get("metrics", {}).get("budgetTier", "")),
    ]
    box_w = 124
    gap = 9
    box_y = pdf.y - 54
    for idx, (label, val, sub) in enumerate(kpis):
        bx = 36 + idx * (box_w + gap)
        pdf.rect(bx, box_y, box_w, 54, fill_rgb="0.96 0.97 0.99", stroke_rgb="0.82 0.85 0.90")
        pdf.text(bx + 8, box_y + 40, label, size=7, bold=True, rgb="0.39 0.45 0.55")
        pdf.text(bx + 8, box_y + 22, val, size=13, bold=True, rgb="0.06 0.09 0.16")
        pdf.text(bx + 8, box_y + 9, str(sub)[:24], size=7.5, rgb="0.28 0.34 0.42")

    pdf.y = box_y - 22

    # Section 1: Weighted Scoring Formula Breakdown
    pdf.text(36, pdf.y, "1. Explainable Weighted Scoring Breakdown", size=12, bold=True)
    pdf.y -= 16
    pdf.rect(36, pdf.y - 4, 523, 18, fill_rgb="0.93 0.95 0.97")
    pdf.text(42, pdf.y + 1, "Factor", size=8.5, bold=True)
    pdf.text(195, pdf.y + 1, "Weight", size=8.5, bold=True)
    pdf.text(245, pdf.y + 1, "Score", size=8.5, bold=True)
    pdf.text(295, pdf.y + 1, "Contribution", size=8.5, bold=True)
    pdf.text(365, pdf.y + 1, "Key Evidence", size=8.5, bold=True)
    pdf.y -= 20

    for row in analysis.get("formulaBreakdown", []):
        pdf.text(42, pdf.y, str(row.get("factor", ""))[:28], size=8.5, bold=True)
        pdf.text(195, pdf.y, f"{int(row.get('weight', 0) * 100)}%", size=8.5)
        pdf.text(245, pdf.y, f"{row.get('rawScore', 0):.1f}", size=8.5)
        pdf.text(295, pdf.y, f"+{row.get('weightedPoints', 0):.1f}", size=8.5, bold=True)
        pdf.text(365, pdf.y, str(row.get("detail", ""))[:42], size=8, rgb="0.28 0.34 0.42")
        pdf.line(36, pdf.y - 5, 559, pdf.y - 5)
        pdf.y -= 18

    pdf.y -= 8

    # Section 2: Strategic Insights
    pdf.ensure_space(90)
    pdf.text(36, pdf.y, "2. Decision Insights & Risk Notes", size=12, bold=True)
    pdf.y -= 15
    for bullet in analysis.get("insights", []):
        wrapped = _wrap_text(f"- {bullet}", max_chars=92)
        pdf.ensure_space(len(wrapped) * 13 + 6)
        for line in wrapped:
            pdf.text(42, pdf.y, line, size=9, rgb="0.18 0.23 0.31")
            pdf.y -= 12.5
        pdf.y -= 2

    pdf.y -= 8

    # Section 3: Recommended Alternative Locations
    pdf.ensure_space(110)
    pdf.text(36, pdf.y, "3. Recommended Alternative Nearby Zones", size=12, bold=True)
    pdf.y -= 16
    pdf.rect(36, pdf.y - 4, 523, 18, fill_rgb="0.93 0.95 0.97")
    pdf.text(42, pdf.y + 1, "Zone", size=8.5, bold=True)
    pdf.text(155, pdf.y + 1, "Success Prob.", size=8.5, bold=True)
    pdf.text(230, pdf.y + 1, "Demand", size=8.5, bold=True)
    pdf.text(285, pdf.y + 1, "Rivals", size=8.5, bold=True)
    pdf.text(335, pdf.y + 1, "Coordinates", size=8.5, bold=True)
    pdf.text(440, pdf.y + 1, "Delta vs Target", size=8.5, bold=True)
    pdf.y -= 20

    for alt in analysis.get("alternatives", []):
        pdf.ensure_space(22)
        delta = float(alt.get("deltaFromTarget", 0))
        delta_str = f"+{delta:.1f}%" if delta >= 0 else f"{delta:.1f}%"
        pdf.text(42, pdf.y, str(alt.get("name", ""))[:22], size=8.5, bold=True)
        pdf.text(155, pdf.y, f"{alt.get('successProbability', 0):.1f}%", size=8.5)
        pdf.text(230, pdf.y, f"{alt.get('demandScore', 0):.1f}", size=8.5)
        pdf.text(285, pdf.y, f"{alt.get('competitorCount', 0)}", size=8.5)
        pdf.text(335, pdf.y, f"{alt.get('lat', 0):.4f}, {alt.get('lon', 0):.4f}", size=8)
        pdf.text(440, pdf.y, delta_str, size=8.5, bold=True)
        pdf.line(36, pdf.y - 5, 559, pdf.y - 5)
        pdf.y -= 18

    pdf.y -= 10

    # Section 4: Top Nearby Competitors
    competitors = analysis.get("competitors", [])[:12]
    pdf.ensure_space(90)
    pdf.text(36, pdf.y, f"4. Nearest Direct Competitors ({len(analysis.get('competitors', []))} mapped)", size=12, bold=True)
    pdf.y -= 16
    if not competitors:
        pdf.text(42, pdf.y, "No direct competitors mapped within the target radius.", size=9, rgb="0.28 0.34 0.42")
        pdf.y -= 16
    else:
        for comp in competitors:
            pdf.ensure_space(16)
            pdf.text(
                42,
                pdf.y,
                f"- {str(comp.get('name', 'Unnamed'))[:46]} ({comp.get('distanceM', 0)} m away | {comp.get('lat', 0):.4f}, {comp.get('lon', 0):.4f})",
                size=8.5,
                rgb="0.18 0.23 0.31",
            )
            pdf.y -= 13

    # Footer
    pdf.text(
        36,
        28,
        "SpotWise AI-Assisted Business Location & Market Opportunity Analysis System  |  OpenStreetMap Data",
        size=7.5,
        rgb="0.45 0.50 0.58",
    )
    return pdf.build_bytes()
