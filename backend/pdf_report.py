"""FPDF2 report generation for SpotWise analysis results."""

from typing import Any, Dict, List

from fpdf import FPDF


def _pdf_text(value: Any) -> str:
    """Keep built-in Helvetica output safe when OSM names contain unsupported glyphs."""
    return str(value).encode("latin-1", "replace").decode("latin-1")


def _section(pdf: FPDF, title: str) -> None:
    pdf.ln(3)
    pdf.set_font("Helvetica", "B", 12)
    pdf.set_text_color(15, 70, 80)
    _multi(pdf, title, 7)
    pdf.set_draw_color(205, 215, 220)
    pdf.line(pdf.l_margin, pdf.get_y(), pdf.w - pdf.r_margin, pdf.get_y())
    pdf.ln(2)
    pdf.set_text_color(35, 45, 55)


def _multi(pdf: FPDF, text: Any, height: float = 5) -> None:
    pdf.set_x(pdf.l_margin)
    pdf.multi_cell(0, height, _pdf_text(text))


def _rows(pdf: FPDF, headers: List[str], rows: List[List[Any]]) -> None:
    widths = [pdf.epw / len(headers)] * len(headers)
    pdf.set_font("Helvetica", "B", 8)
    pdf.set_fill_color(232, 240, 242)
    for header, width in zip(headers, widths):
        pdf.cell(width, 7, _pdf_text(header), border=1, fill=True)
    pdf.ln()

    pdf.set_font("Helvetica", size=8)
    for row in rows:
        if pdf.get_y() > pdf.h - 25:
            pdf.add_page()
            pdf.set_font("Helvetica", "B", 8)
            for header, width in zip(headers, widths):
                pdf.cell(width, 7, _pdf_text(header), border=1, fill=True)
            pdf.ln()
            pdf.set_font("Helvetica", size=8)
        for value, width in zip(row, widths):
            pdf.cell(width, 7, _pdf_text(value)[:48], border=1)
        pdf.ln()


def generate_analysis_pdf(analysis: Dict[str, Any]) -> bytes:
    """Build a downloadable report with FPDF2 and an OpenStreetMap location reference."""
    pdf = FPDF(format="A4")
    pdf.pdf_version = "1.4"
    pdf.set_title("SpotWise Location Analysis Report")
    pdf.set_author("SpotWise")
    pdf.set_margins(15, 15, 15)
    pdf.set_auto_page_break(auto=True, margin=16)
    pdf.add_page()

    pdf.set_fill_color(15, 118, 110)
    pdf.rect(0, 0, pdf.w, 32, style="F")
    pdf.set_xy(15, 10)
    pdf.set_font("Helvetica", "B", 16)
    pdf.set_text_color(255, 255, 255)
    pdf.cell(0, 9, "SPOTWISE LOCATION ANALYSIS REPORT")
    pdf.set_xy(15, 21)
    pdf.set_font("Helvetica", size=9)
    pdf.cell(0, 6, _pdf_text(f"{analysis.get('businessLabel', '')} | {analysis.get('targetArea', '')}"))
    pdf.set_y(39)
    pdf.set_text_color(35, 45, 55)

    coordinates = analysis.get("coordinates", {})
    lat = float(coordinates.get("lat", 0))
    lon = float(coordinates.get("lon", 0))
    openstreetmap_url = f"https://www.openstreetmap.org/?mlat={lat:.6f}&mlon={lon:.6f}#map=16/{lat:.6f}/{lon:.6f}"

    pdf.set_font("Helvetica", size=9)
    for line in (
        f"Resolved area: {analysis.get('resolvedArea', '')}",
        f"Coordinates: {lat:.6f}, {lon:.6f} | Radius: {analysis.get('radiusM', 0)} m",
        f"Budget: {analysis.get('currency', 'NPR')} {analysis.get('budget', 0):,.0f} | "
        f"Target customers: {analysis.get('targetCustomerLabel', '')}",
        f"Data source: {analysis.get('dataSource', '')} | Created: {analysis.get('createdAt', '')}",
    ):
        _multi(pdf, line)
    source_lower = str(analysis.get("dataSource", "")).casefold()
    if "offline fallback" in source_lower or "regional snapshot" in source_lower:
        pdf.set_text_color(170, 35, 35)
        _multi(
            pdf,
            "WARNING: This is a legacy report made from generated offline sample data, not live OSM evidence.",
        )
        pdf.set_text_color(35, 45, 55)
    pdf.set_text_color(0, 90, 150)
    pdf.cell(0, 5, "OpenStreetMap location reference", link=openstreetmap_url)
    pdf.set_text_color(35, 45, 55)

    scores = analysis.get("scores", {})
    _section(pdf, "Summary scores")
    score_rows = [
        ["Location Suitability Score", f"{scores.get('suitabilityScore', 0):.1f}/100", analysis.get("verdict", "")],
        ["Demand", f"{scores.get('demandScore', 0):.1f}/100", "Mapped demand indicators"],
        ["Competition headroom", f"{scores.get('competitionScore', 0):.1f}/100", "Higher means more headroom"],
        ["Budget fit", f"{scores.get('budgetScore', 0):.1f}/100", analysis.get("metrics", {}).get("budgetTier", "")],
    ]
    _rows(pdf, ["Measure", "Score", "Interpretation"], score_rows)
    pdf.set_font("Helvetica", "I", 8)
    _multi(
        pdf,
        f"Method: {analysis.get('scoreMethod', 'Weighted baseline')}. Suitability is an index out of 100. "
        "It does not predict financial success.",
    )

    if analysis.get("modelInfo"):
        info = analysis["modelInfo"]
        _multi(pdf, f"Local Ridge model trained {info['trained']} on {info['n']} sites. "
                    f"Spatial validation MAE {info['mae']:.2f} on the 1-5 rating scale. "
                    "Budget fit is separate from the trained score.")
    else:
        _section(pdf, "Weighted scoring breakdown")
    formula_rows = [
        [
            row.get("factor", ""),
            f"{row.get('weight', 0) * 100:.0f}%",
            f"{row.get('rawScore', 0):.1f}",
            f"{row.get('weightedPoints', 0):.1f}",
        ]
        for row in analysis.get("formulaBreakdown", [])
    ]
    if formula_rows:
        _rows(pdf, ["Factor", "Weight", "Score", "Points"], formula_rows)

    metrics = analysis.get("metrics", {})
    _section(pdf, "Population and market evidence")
    population = metrics.get("populationEstimate")
    population_text = f"OSM-tagged locality population: {population:,}" if population is not None else "OSM-tagged population: unavailable in this area"
    pdf.set_font("Helvetica", size=9)
    _multi(pdf, population_text)
    _multi(
        pdf,
        _pdf_text(
            f"Population features: {metrics.get('populationFeatureCount', 0)} | "
            f"Mapped residential structures (proxy only): {metrics.get('residentialStructureCount', 0)}"
        ),
    )
    _multi(
        pdf,
        _pdf_text(
            f"Direct competitors: {metrics.get('competitorCount', 0)} | "
            f"Competitor clusters: {metrics.get('competitorClusterCount', 0)} | "
            f"Other demand indicators: {metrics.get('totalAmenities', 0)}"
        ),
    )

    _section(pdf, "Decision insights")
    pdf.set_font("Helvetica", size=9)
    for insight in analysis.get("insights", []):
        _multi(pdf, f"- {insight}")

    if analysis.get("alternatives"):
        _section(pdf, "Alternative nearby sectors")
    alternatives = [
        [
            item.get("name", ""),
            f"{item.get('suitabilityScore', 0):.1f}/100",
            str(item.get("competitorCount", 0)),
            f"{item.get('lat', 0):.5f}, {item.get('lon', 0):.5f}",
            f"{item.get('deltaFromTarget', 0):+.1f}",
        ]
        for item in analysis.get("alternatives", [])
    ]
    if alternatives:
        _rows(pdf, ["Sector", "Score", "Rivals", "Coordinates", "Delta"], alternatives)

    _section(pdf, "Nearby mapped competitors (first 30)")
    competitor_rows = [
        [item.get("name", "Unnamed"), item.get("category", ""), f"{item.get('distanceM', 0)} m"]
        for item in analysis.get("competitors", [])[:30]
    ]
    _rows(pdf, ["Name", "Category", "Distance"], competitor_rows or [["No mapped competitors", "", ""]])

    pdf.set_y(-14)
    pdf.set_x(pdf.l_margin)
    pdf.set_font("Helvetica", size=7)
    pdf.set_text_color(90, 100, 110)
    pdf.cell(0, 5, "OpenStreetMap contributors | Data completeness varies by location.", align="C")
    return bytes(pdf.output())
