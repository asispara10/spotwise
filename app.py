"""SpotWise Streamlit application entry point."""

from __future__ import annotations

import re
import uuid
from datetime import datetime, timezone
from typing import Any, Dict

import pandas as pd
import streamlit as st
from streamlit_folium import st_folium

from backend.db import (
    delete_analysis,
    get_analysis,
    get_report_pdf,
    init_db,
    list_analyses,
    save_analysis,
    save_report_pdf,
)
from backend.maps import build_analysis_map, build_preview_map
from backend.overpass_client import (
    BUSINESS_CATALOG,
    CURRENCY_TO_NPR,
    CURATED_PRESETS,
    CUSTOMER_GROUPS,
    OSMServiceUnavailable,
    fetch_osm_pois,
    geocode_area,
)
from backend.pdf_report import generate_analysis_pdf
from backend.scoring import WEIGHTS, run_location_analysis


st.set_page_config(
    page_title="SpotWise | Business Location Analysis",
    page_icon="📍",
    layout="wide",
)
init_db()


def run_analysis(input_values: Dict[str, Any]) -> Dict[str, Any]:
    lat, lon, resolved_area, is_live_geocode = geocode_area(input_values["targetArea"])
    if not is_live_geocode:
        raise OSMServiceUnavailable("The location was not confirmed by live OpenStreetMap geocoding.")

    competitors, amenities, data_source = get_live_osm_data(
        lat=lat,
        lon=lon,
        radius_m=input_values["radiusM"],
        business_type=input_values["businessType"],
    )
    if not competitors and not amenities:
        raise OSMServiceUnavailable(
            "OpenStreetMap returned no mapped places for this area and radius. "
            "No score was generated because there is not enough mapped evidence."
        )

    customer_label = next(
        group["label"]
        for group in CUSTOMER_GROUPS
        if group["id"] == input_values["targetCustomer"]
    )
    result = run_location_analysis(
        analysis_id=str(uuid.uuid4()),
        business_type=input_values["businessType"],
        target_area=input_values["targetArea"],
        resolved_area=resolved_area,
        lat=lat,
        lon=lon,
        radius_m=input_values["radiusM"],
        budget=input_values["budget"],
        currency=input_values["currency"],
        target_customer=input_values["targetCustomer"],
        target_customer_label=customer_label,
        all_competitors=competitors,
        all_amenities=amenities,
        data_source=data_source,
    )
    result["createdAt"] = datetime.now(timezone.utc).isoformat()
    pdf_bytes = generate_analysis_pdf(result)
    save_analysis(result, report_pdf=pdf_bytes)
    return result


@st.cache_data(ttl=900, show_spinner=False)
def get_live_osm_data(
    lat: float,
    lon: float,
    radius_m: int,
    business_type: str,
):
    """Cache successful Overpass responses briefly to reduce repeat public API traffic."""
    return fetch_osm_pois(lat, lon, radius_m, business_type)


def get_or_create_report(analysis: Dict[str, Any]) -> bytes:
    report = get_report_pdf(analysis["id"])
    if report:
        return report
    report = generate_analysis_pdf(analysis)
    save_report_pdf(analysis["id"], report)
    return report


def render_analysis(analysis: Dict[str, Any]) -> None:
    scores = analysis["scores"]
    metrics = analysis["metrics"]
    st.title(f"{analysis['businessLabel']} - {analysis['targetArea']}")
    st.caption(
        f"{analysis['resolvedArea']} | {analysis['radiusM']} m radius | "
        f"{analysis['currency']} {analysis['budget']:,.0f} | "
        f"{analysis['targetCustomerLabel']} | {analysis['dataSource']}"
    )
    if "offline fallback" in str(analysis.get("dataSource", "")).casefold() or "regional snapshot" in str(
        analysis.get("dataSource", "")
    ).casefold():
        st.error(
            "This saved analysis came from the older version's generated offline sample data. "
            "It is not live OpenStreetMap evidence and should not be used for a real location decision."
        )
    else:
        st.warning(
            "Scores are transparent decision-support indicators based on mapped OpenStreetMap data. "
            "They are not a validated prediction of business success."
        )

    columns = st.columns(4)
    columns[0].metric("Success probability score", f"{scores['successProbability']:.1f}%", analysis["verdict"])
    columns[1].metric("Demand", f"{scores['demandScore']:.1f} / 100")
    columns[2].metric(
        "Competition headroom",
        f"{scores['competitionScore']:.1f} / 100",
        f"Intensity {scores['competitionIntensity']:.1f}",
    )
    columns[3].metric(
        "Budget fit",
        f"{scores['budgetScore']:.1f} / 100",
        metrics.get("budgetTier", "Not available"),
    )

    population = metrics.get("populationEstimate")
    if population is None:
        population_label = "No nearby OSM population tag"
    else:
        population_label = f"{population:,} (highest nearby tagged locality)"
    evidence_columns = st.columns(3)
    evidence_columns[0].metric("Population evidence", population_label)
    evidence_columns[1].metric(
        "Residential structures",
        f"{metrics.get('residentialStructureCount', metrics.get('categoryCounts', {}).get('residential', 0)):,}",
        "OSM building count proxy, not residents",
    )
    cluster_count = metrics.get("competitorClusterCount")
    evidence_columns[2].metric(
        "Competitor clusters",
        str(cluster_count) if cluster_count is not None else "Not available",
        "DBSCAN clusters within 300 m" if cluster_count is not None else "Not calculated in this saved analysis",
    )

    st.subheader("Explainable weighted score")
    formula = pd.DataFrame(analysis["formulaBreakdown"])
    formula["weight"] = formula["weight"].map(lambda value: f"{value * 100:.0f}%")
    st.dataframe(
        formula[["factor", "weight", "rawScore", "weightedPoints", "detail"]],
        hide_index=True,
        width="stretch",
    )

    with st.expander("How to interpret this result"):
        st.write(
            f"Demand {WEIGHTS['demand']:.0%} + competition headroom {WEIGHTS['competition']:.0%} + "
            f"budget fit {WEIGHTS['budget']:.0%} + sector/customer fit {WEIGHTS['trend']:.0%}. "
            "The sector/customer factor is a rule-based heuristic, not a measured time trend."
        )
        st.write(
            f"The target contains {metrics.get('competitorCount', len(analysis.get('competitors', [])))} mapped competitors, "
            f"{metrics.get('totalAmenities', len(analysis.get('amenities', [])))} mapped demand indicators, "
            f"{metrics.get('institutionsCount', 0)} institutions, and {metrics.get('transitCount', 0)} transit points."
        )

    st.subheader("Insights")
    for insight in analysis["insights"]:
        st.markdown(f"- {insight}")

    left, right = st.columns(2)
    with left:
        st.subheader("Alternative nearby sectors")
        alternatives = pd.DataFrame(analysis["alternatives"])
        if not alternatives.empty:
            st.dataframe(
                alternatives[
                    ["name", "distanceFromTargetM", "demandScore", "competitorCount", "successProbability", "deltaFromTarget"]
                ],
                hide_index=True,
                width="stretch",
            )
    with right:
        st.subheader("Mapped competitors")
        competitors = pd.DataFrame(analysis["competitors"])
        if competitors.empty:
            st.info("No direct competitors were mapped in this radius.")
        else:
            columns_to_show = [column for column in ["name", "category", "distanceM", "clusterId"] if column in competitors]
            st.dataframe(competitors[columns_to_show], hide_index=True, width="stretch")

    st.subheader("Mapped demand indicators")
    amenities = pd.DataFrame(analysis["amenities"])
    if amenities.empty:
        st.info("No demand-indicator places were mapped in this radius.")
    else:
        columns_to_show = [column for column in ["name", "category", "distanceM", "population"] if column in amenities]
        st.dataframe(amenities[columns_to_show], hide_index=True, width="stretch")

    report = get_or_create_report(analysis)
    safe_area = re.sub(r"[^A-Za-z0-9_-]+", "_", analysis["targetArea"]).strip("_")[:36] or "site"
    st.download_button(
        "Download PDF report",
        data=report,
        file_name=f"SpotWise_{safe_area}_{analysis['id'][:8]}.pdf",
        mime="application/pdf",
    )


def render_spatial_map(analysis: Dict[str, Any] | None) -> None:
    metrics = analysis.get("metrics", {}) if analysis else {}
    competitor_count = int(metrics.get("competitorCount", 0) or 0)
    demand_count = int(metrics.get("totalAmenities", 0) or 0)
    alternative_count = len(analysis.get("alternatives", [])) if analysis else 0
    folium_map = build_analysis_map(analysis) if analysis else build_preview_map()

    with st.container(border=True):
        st.markdown("### Interactive Spatial Map")
        st.caption("Inspect mapped competitors, demand drivers, and nearby alternatives.")
        st.markdown(
            "<div class='sw-counts'>"
            f"<span class='sw-chip sw-chip-competitors'>Competitors <b>{competitor_count}</b></span>"
            f"<span class='sw-chip sw-chip-demand'>Demand Drivers <b>{demand_count}</b></span>"
            f"<span class='sw-chip sw-chip-alternatives'>Alternatives <b>{alternative_count}</b></span>"
            "</div>",
            unsafe_allow_html=True,
        )
        st_folium(folium_map, height=390, use_container_width=True, returned_objects=[])
        st.markdown(
            "<div class='sw-legend'>"
            "<span><i class='sw-dot sw-dot-target'></i>Target Site</span>"
            "<span><i class='sw-dot sw-dot-competitor'></i>Direct Competitor</span>"
            "<span><i class='sw-dot sw-dot-demand'></i>Demand Driver</span>"
            "<span><i class='sw-dot sw-dot-alternative'></i>Recommended Alternative</span>"
            "</div>",
            unsafe_allow_html=True,
        )
        if not analysis:
            st.caption("Preview map only. Live evidence appears after you run an analysis.")


def render_history() -> None:
    st.title("Saved location analyses")
    items = list_analyses(limit=200)
    if not items:
        st.info("No analyses have been saved yet.")
        return

    frame = pd.DataFrame(items)
    query = st.text_input("Search saved locations")
    business_options = ["All"] + sorted(frame["businessType"].dropna().unique().tolist())
    business_filter = st.selectbox("Business type", business_options)
    if query.strip():
        needle = query.strip().casefold()
        mask = frame.apply(
            lambda row: needle in str(row["targetArea"]).casefold()
            or needle in str(row["resolvedArea"]).casefold()
            or needle in str(row["businessLabel"]).casefold(),
            axis=1,
        )
        frame = frame.loc[mask]
    if business_filter != "All":
        frame = frame.loc[frame["businessType"] == business_filter]

    for item in frame.to_dict(orient="records"):
        scores = item["scores"]
        with st.container(border=True):
            title_col, score_col, actions_col = st.columns([5, 2, 3])
            title_col.markdown(f"**{item['targetArea']} - {item['businessLabel']}**")
            title_col.caption(
                f"{item['resolvedArea']} | {item['radiusM']} m | "
                f"{item['currency']} {item['budget']:,.0f} | {item['createdAt']}"
            )
            score_col.metric("Success score", f"{scores['successProbability']:.1f}%")
            actions_col.button(
                "Open",
                key=f"open-{item['id']}",
                on_click=open_saved_analysis,
                args=(item["id"],),
            )
            report = get_report_pdf(item["id"])
            if report:
                actions_col.download_button(
                    "PDF",
                    data=report,
                    file_name=f"SpotWise_{item['id'][:8]}.pdf",
                    mime="application/pdf",
                    key=f"pdf-{item['id']}",
                )
            else:
                actions_col.button(
                    "Create PDF",
                    key=f"create-pdf-{item['id']}",
                    on_click=create_saved_report,
                    args=(item["id"],),
                )
            if actions_col.button("Delete", key=f"delete-{item['id']}"):
                delete_analysis(item["id"])
                st.rerun()


def open_saved_analysis(analysis_id: str) -> None:
    loaded = get_analysis(analysis_id)
    if loaded:
        st.session_state["current_analysis"] = loaded
        st.session_state["active_page"] = "Analyzer"


def create_saved_report(analysis_id: str) -> None:
    analysis = get_analysis(analysis_id)
    if analysis:
        save_report_pdf(analysis_id, generate_analysis_pdf(analysis))


def render_methodology() -> None:
    st.title("SpotWise scoring methodology")
    st.write(
        "SpotWise geocodes the user-selected area, retrieves nearby OpenStreetMap features, "
        "then computes an explainable weighted location score. Results depend on OSM coverage."
    )
    st.latex(
        r"Success\ score = 0.40D + 0.30C + 0.15B + 0.15T"
    )
    st.markdown(
        "- **Demand (D):** distance-weighted institutions, transit, commerce, residential buildings, "
        "and any direct nearby OSM population tags. Population tags are sparse; building counts are only a proxy.\n"
        "- **Competition headroom (C):** competitor count and proximity, with DBSCAN clusters shown as a separate density view.\n"
        "- **Budget fit (B):** user budget compared with documented sector benchmark assumptions.\n"
        "- **Sector/customer fit (T):** a transparent rule-based heuristic; it is not a measured trend forecast."
    )
    st.caption(
        "The final percentage is a weighted decision-support score, not a calibrated probability of business success."
    )


def _apply_ui_styles() -> None:
    st.markdown(
        """
        <style>
        :root {
            --sw-ink: #172B28;
            --sw-muted: #536763;
            --sw-brand: #0F766E;
            --sw-brand-hover: #115E59;
            --sw-brand-soft: #E6F4F1;
            --sw-border: #D7E2DF;
            --sw-canvas: #F4F7F6;
            --sw-surface: #FFFFFF;
            --sw-danger: #B4233E;
            --sw-danger-soft: #FBECEF;
            --sw-blue: #236B8E;
            --sw-blue-soft: #EAF4FA;
            --sw-amber: #9A5B08;
            --sw-amber-soft: #FFF4DF;
            --sw-green: #176B4D;
            --sw-green-soft: #EAF5EF;
        }
        html, body, .stApp {
            font-family: var(--st-font, "Source Sans Pro"), "Segoe UI", sans-serif;
            color: var(--sw-ink);
            background: var(--sw-canvas);
        }
        [data-testid="stAppViewContainer"] { background: var(--sw-canvas); }
        [data-testid="stMainBlockContainer"] {
            max-width: 1580px;
            padding-top: 1.2rem;
            padding-bottom: 3rem;
        }
        [data-testid="stHeader"] { background: transparent; }
        [data-testid="stSidebar"] { display: none; }
        h1, h2, h3, h4, h5, h6 { color: var(--sw-ink); letter-spacing: -0.02em; }
        h1 { font-size: 2rem; font-weight: 700; line-height: 1.16; }
        h2 { font-size: 1.55rem; font-weight: 700; line-height: 1.25; }
        h3 { font-size: 1.18rem; font-weight: 650; line-height: 1.32; }
        p { line-height: 1.55; }
        [data-testid="stWidgetLabel"] p { color: var(--sw-ink); font-size: 0.92rem; font-weight: 600; }
        [data-testid="stCaptionContainer"] p { color: var(--sw-muted); font-size: 0.86rem; line-height: 1.45; }
        [data-testid="stVerticalBlockBorderWrapper"] {
            border-color: var(--sw-border);
            border-radius: 16px;
            background: var(--sw-surface);
            box-shadow: 0 8px 26px rgba(23, 43, 40, 0.055);
        }
        [data-testid="stButton"] button,
        [data-testid="stFormSubmitButton"] button {
            border-radius: 10px;
            font-size: 0.94rem;
            font-weight: 650;
            transition: background-color 120ms ease, border-color 120ms ease, transform 120ms ease;
        }
        [data-testid="stFormSubmitButton"] button[kind="primary"],
        [data-testid="stButton"] button[kind="primary"] {
            background: var(--sw-brand);
            border-color: var(--sw-brand);
            color: #FFFFFF;
        }
        [data-testid="stFormSubmitButton"] button[kind="primary"]:hover,
        [data-testid="stButton"] button[kind="primary"]:hover {
            background: var(--sw-brand-hover);
            border-color: var(--sw-brand-hover);
            color: #FFFFFF;
            transform: translateY(-1px);
        }
        [data-testid="stRadio"] [role="radiogroup"] { gap: 0.35rem; }
        [data-testid="stRadio"] [role="radio"] {
            padding: 0.42rem 0.8rem;
            border-radius: 10px;
            color: var(--sw-muted);
            font-weight: 600;
            transition: color 120ms ease, background-color 120ms ease;
        }
        [data-testid="stRadio"] [role="radio"][aria-checked="true"] {
            color: var(--sw-brand-hover);
            background: var(--sw-brand-soft);
        }
        [data-testid="stMetric"] {
            padding: 0.9rem 1rem;
            border: 1px solid var(--sw-border);
            border-radius: 14px;
            background: var(--sw-surface);
        }
        [data-testid="stMetricLabel"] { color: var(--sw-muted); font-weight: 600; }
        [data-testid="stMetricValue"] { color: var(--sw-ink); font-weight: 700; }
        [data-testid="stAlert"] { border-radius: 12px; }
        [data-testid="stDataFrame"] { border-radius: 12px; overflow: hidden; }
        a { color: var(--sw-brand-hover); text-underline-offset: 0.16em; }
        button:focus-visible, input:focus-visible, [role="radio"]:focus-visible {
            outline: 3px solid var(--sw-brand);
            outline-offset: 2px;
        }
        .sw-brand {
            display: flex;
            align-items: center;
            gap: 0.55rem;
            color: var(--sw-ink);
            font-size: 1.22rem;
            font-weight: 700;
            white-space: nowrap;
            padding: 0.35rem 0;
        }
        .sw-brand-mark {
            display: inline-grid;
            place-items: center;
            width: 2rem;
            height: 2rem;
            border-radius: 0.7rem;
            color: white;
            background: var(--sw-brand);
            font-size: 1.05rem;
        }
        .sw-counts { display: flex; flex-wrap: wrap; gap: 0.55rem; margin: 0.3rem 0 0.8rem; }
        .sw-chip {
            display: inline-flex;
            align-items: center;
            gap: 0.45rem;
            padding: 0.35rem 0.65rem;
            border: 1px solid var(--sw-border);
            border-radius: 999px;
            background: var(--sw-surface);
            color: #334B46;
            font-size: 0.82rem;
        }
        .sw-chip b { color: var(--sw-ink); }
        .sw-chip-competitors { border-color: #E6B9C1; background: var(--sw-danger-soft); color: #8B1E32; }
        .sw-chip-demand { border-color: #BBD8E5; background: var(--sw-blue-soft); color: #1F5F80; }
        .sw-chip-alternatives { border-color: #BFDCCB; background: var(--sw-green-soft); color: #15583F; }
        .sw-legend { display: flex; flex-wrap: wrap; gap: 0.45rem 1.1rem; padding: 0.55rem 0.15rem 0; color: var(--sw-muted); font-size: 0.8rem; }
        .sw-legend span { display: inline-flex; align-items: center; gap: 0.35rem; }
        .sw-dot { display: inline-block; width: 0.58rem; height: 0.58rem; border-radius: 50%; }
        .sw-dot-target { background: var(--sw-brand); }
        .sw-dot-competitor { background: var(--sw-danger); }
        .sw-dot-demand { background: var(--sw-blue); }
        .sw-dot-alternative { background: var(--sw-green); }
        @media (max-width: 850px) {
            [data-testid="stMainBlockContainer"] { padding: 0.75rem 0.8rem 2rem; }
            .sw-brand { font-size: 1.05rem; }
            .sw-legend { gap: 0.4rem 0.8rem; }
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


def _load_sample_site() -> None:
    st.session_state["active_page"] = "Analyzer"
    st.session_state["preset_choice"] = CURATED_PRESETS[0]["label"]


def main() -> None:
    defaults = {
        "form_business_type": "cafe",
        "form_target_area": "Thamel, Kathmandu",
        "form_radius": 1000,
        "form_budget": 1800000.0,
        "form_currency": "NPR",
        "form_customer": "tourists",
        "preset_choice": "Custom input",
    }
    for key, value in defaults.items():
        st.session_state.setdefault(key, value)

    _apply_ui_styles()
    brand_col, nav_col, sample_col = st.columns([2.2, 5.5, 1.8], vertical_alignment="center")
    with brand_col:
        st.markdown(
            "<div class='sw-brand'><span class='sw-brand-mark'>⌖</span>SpotWise</div>",
            unsafe_allow_html=True,
        )
    with nav_col:
        page = st.radio(
            "Workspace",
            ["Analyzer", "Saved History", "Methodology"],
            key="active_page",
            horizontal=True,
            label_visibility="collapsed",
        )
    with sample_col:
        st.button(
            "Load Sample Site",
            key="load-sample-site",
            type="primary",
            on_click=_load_sample_site,
            width="stretch",
        )
    st.divider()

    if page == "Analyzer":
        form_col, map_col = st.columns([0.31, 0.69], gap="large", vertical_alignment="top")
        with form_col:
            with st.container(border=True):
                st.markdown("### Site Analysis Parameters")
                st.caption("Configure your business sector, target area, capital, and audience.")

                with st.expander("Quick presets", expanded=False):
                    preset_labels = ["Custom input"] + [preset["label"] for preset in CURATED_PRESETS]
                    selected_preset_label = st.selectbox(
                        "Choose a sample location",
                        preset_labels,
                        key="preset_choice",
                    )
                    if st.session_state.get("applied_preset") != selected_preset_label:
                        previous_preset = st.session_state.get("applied_preset")
                        st.session_state["applied_preset"] = selected_preset_label
                        selected_preset = next(
                            (preset for preset in CURATED_PRESETS if preset["label"] == selected_preset_label),
                            None,
                        )
                        if selected_preset:
                            st.session_state["form_business_type"] = selected_preset["businessType"]
                            st.session_state["form_target_area"] = selected_preset["targetArea"]
                            st.session_state["form_radius"] = selected_preset["radiusM"]
                            st.session_state["form_budget"] = float(selected_preset["budget"])
                            st.session_state["form_currency"] = selected_preset["currency"]
                            st.session_state["form_customer"] = selected_preset["targetCustomer"]
                        elif previous_preset is not None and previous_preset != "Custom input":
                            for key, value in defaults.items():
                                if key != "preset_choice":
                                    st.session_state[key] = value

                with st.form("analysis-input"):
                    business_type = st.selectbox(
                        "Business Type",
                        list(BUSINESS_CATALOG),
                        format_func=lambda key: BUSINESS_CATALOG[key]["label"],
                        key="form_business_type",
                    )
                    target_area = st.text_input(
                        "Target City or Area",
                        key="form_target_area",
                    )
                    radius_m = st.slider(
                        "Search Radius",
                        min_value=250,
                        max_value=5000,
                        step=250,
                        key="form_radius",
                        format="%d m",
                    )
                    currency_col, budget_col = st.columns([0.36, 0.64], gap="small")
                    with currency_col:
                        currency = st.selectbox(
                            "Currency",
                            list(CURRENCY_TO_NPR),
                            key="form_currency",
                        )
                    with budget_col:
                        budget = st.number_input(
                            "Estimated Startup Budget",
                            min_value=1.0,
                            max_value=1_000_000_000.0,
                            step=50000.0,
                            key="form_budget",
                        )
                    customer_group = st.selectbox(
                        "Target Customer Group",
                        [group["id"] for group in CUSTOMER_GROUPS],
                        format_func=lambda key: next(
                            group["label"] for group in CUSTOMER_GROUPS if group["id"] == key
                        ),
                        key="form_customer",
                    )
                    submitted = st.form_submit_button(
                        "Analyze Location",
                        type="primary",
                        width="stretch",
                    )

                if submitted:
                    values = {
                        "businessType": business_type,
                        "targetArea": target_area.strip(),
                        "radiusM": int(radius_m),
                        "budget": float(budget),
                        "currency": currency,
                        "targetCustomer": customer_group,
                    }
                    if len(values["targetArea"]) < 2:
                        st.error("Enter a city or neighborhood with at least two characters.")
                    elif values["budget"] <= 0:
                        st.error("Enter a positive startup budget.")
                    else:
                        try:
                            with st.spinner("Retrieving live OpenStreetMap data and calculating scores..."):
                                st.session_state["current_analysis"] = run_analysis(values)
                            st.success("Analysis saved to SQLite.")
                        except (ValueError, OSMServiceUnavailable) as exc:
                            st.error(str(exc))
                        except Exception as exc:
                            st.error(f"Analysis could not be completed: {exc}")

        analysis = st.session_state.get("current_analysis")
        with map_col:
            render_spatial_map(analysis)

        if analysis:
            st.divider()
            render_analysis(analysis)
        else:
            st.markdown("## Evaluate a Business Location Before Investing")
            st.write(
                "Enter your business type, target area, startup budget, and customer group. "
                "SpotWise uses live OpenStreetMap evidence and an explainable weighted model "
                "to compare locations before you invest."
            )
    elif page == "Saved History":
        render_history()
    else:
        render_methodology()


if __name__ == "__main__":
    main()
