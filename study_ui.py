"""Local operator and independent review screens for the Birtamode pilot."""

import io
import json
from datetime import datetime
from zoneinfo import ZoneInfo

import pandas as pd
import streamlit as st

from backend import study
from backend.overpass_client import OSMServiceUnavailable


def collect(fetch):
    with st.expander("Collect a neighbourhood from a field CSV"):
        st.write("Group up to 25 real sites within 1.5 km of their group centre. One map request covers "
                 "the group. Each site uses its own 500 m radius. Use YYYY-MM-DD dates and decimal GPS.")
        st.download_button("Blank field CSV", "id,lat,lon,observed,notes,field_cafes\n",
                           "SpotWise_field_template.csv", "text/csv")
        batch = st.file_uploader("Completed field CSV", type=["csv"])
        confirm = st.checkbox("I verified these distinct Birtamode sites and their observations.")
        if st.button("Collect neighbourhood", disabled=not (batch and confirm)):
            try:
                frame = pd.read_csv(io.BytesIO(batch.getvalue()), dtype=str, keep_default_na=False, nrows=26)
                with st.spinner("Collecting one snapshot for the neighbourhood…"):
                    result = study.collect_batch(frame.to_dict("records"), fetch)
                st.dataframe(pd.DataFrame(result), hide_index=True)
            except (ValueError, OSMServiceUnavailable) as exc:
                st.error(str(exc))
    st.subheader("Register a candidate site")
    st.write("Use a real entrance or premises. The app retrieves nearby mapped places automatically. "
             "Keep this record factual so reviewers can judge it independently.")
    today = datetime.now(ZoneInfo("Asia/Kathmandu")).date()
    with st.form("field"):
        a, b, c = st.columns([1, 2, 1])
        site = a.text_input("Unique site ID", placeholder="BTM-001")
        gps = b.text_input("GPS latitude, longitude", placeholder="Decimal degrees from your phone")
        date = c.date_input("Field observation", value=today, max_value=today)
        notes = st.text_area("Observed access, frontage, parking and footfall with time and duration",
                             placeholder="Include the source and any unknowns. Omit private details and scores.")
        field_cafes = st.number_input("Cafés verified on foot within 500 m (optional)", min_value=0,
                                       value=None, step=1, placeholder="Leave blank if not counted")
        verified = st.checkbox("I verified the site is in Birtamode and these notes are from a real observation.")
        submitted = st.form_submit_button("Collect map evidence and save", type="primary")
    if submitted:
        try:
            if not verified or not site.strip() or not notes.strip():
                raise ValueError("Enter a unique ID, verified notes and the site confirmation.")
            lat, lon = study.coordinates(gps)
            with st.spinner("Collecting the local OpenStreetMap snapshot…"):
                response = fetch(lat, lon, study.RADIUS, "cafe")
                study.add_site(site, gps, date, notes, response, field_cafes=field_cafes)
            st.success(f"Saved {site.upper()} for independent review.")
        except (ValueError, OSMServiceUnavailable) as exc:
            st.error(str(exc))


def review(records):
    pending = {s["id"]: s for s in records if s["target"] is None}
    if not pending:
        st.info("No sites awaiting review. Add a verified site under Collect.")
        return
    key = st.selectbox("Site awaiting review", list(pending))
    site = pending[key]
    st.subheader(f"Site {key} · {site['observed']}")
    st.text(site["notes"])
    if site["field_cafes"] is not None:
        st.write(f"Cafés verified in the field within 500 m: {site['field_cafes']}")
    st.caption(f"GPS {site['lat']}, {site['lon']} · {site['source']} · {site['captured']}")
    st.dataframe(pd.DataFrame([{k: site[k] for k in study.FEATURES}]), hide_index=True)
    with st.expander("Inspect the supporting map evidence"):
        st.caption("Includes the surrounding context. Only features inside 500 m enter the counts.")
        st.json(study.evidence(key), expanded=False)
    st.write("Rate the location for a small sit-down café serving a mixed local audience. "
             "Consider access, nearby activity and competition. Skip if evidence is insufficient.")
    with st.form(f"review-{key}", clear_on_submit=True):
        reviewer = st.text_input("Anonymous reviewer ID", help="Use your assigned ID consistently.")
        score = st.radio("Location suitability", range(1, 6), index=None, horizontal=True,
                         format_func=lambda i: ["1 Poor", "2 Weak", "3 Mixed", "4 Good", "5 Strong"][i-1])
        reason = st.text_input("Main strength or limitation behind your rating")
        consent = st.checkbox("I have relevant experience, consent to this study and rated this site independently.")
        submit = st.form_submit_button("Record rating", type="primary")
    if submit:
        if not consent:
            st.error("Confirm consent and independence before saving.")
            return
        try:
            study.rate(key, reviewer, score, reason)
            st.session_state["rating_saved"] = key
            st.rerun()
        except ValueError as exc:
            st.error(str(exc))


def safe_cell(value):
    if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + value
    return value


def export(records):
    df = pd.DataFrame(records).map(safe_cell)
    ratings = pd.DataFrame(study.reviews()).map(safe_cell)
    out = io.BytesIO()
    with pd.ExcelWriter(out, engine="openpyxl") as writer:
        df.to_excel(writer, index=False, sheet_name="Sites", freeze_panes=(1, 1))
        ratings.to_excel(writer, index=False, sheet_name="Ratings", freeze_panes=(1, 1))
    a, b, c = st.columns(3)
    a.download_button("Sites CSV", df.to_csv(index=False).encode("utf-8-sig"), "SpotWise_sites.csv")
    b.download_button("Sites and ratings Excel", out.getvalue(), "SpotWise_study.xlsx")
    ids = [r["id"] for r in records]
    site_id = c.selectbox("Evidence for site", ids, key="evidence-site")
    c.download_button("Map snapshot JSON", json.dumps(study.evidence(site_id), ensure_ascii=False),
                      "SpotWise_evidence.json", "application/json")


def dashboard(records):
    rated = [s for s in records if s["target"] is not None]
    blocks = len({s["block"] for s in rated})
    a, b, c = st.columns(3)
    a.metric("Verified sites", len(records))
    b.metric("Fully rated", f"{len(rated)} / {study.MIN_SITES}")
    c.metric("Rated grid blocks", f"{blocks} / {study.MIN_BLOCKS}")
    st.caption("These are pilot minimums. Two independent reviewers rate each site. A gap of two "
               "or more requires a third review. The final label is the median.")
    if not records:
        st.info("Start with Collect. This dataset contains no generated records.")
        return
    st.subheader("Compare candidate sites")
    selected = st.multiselect("Choose sites to compare or leave empty to see all", [s["id"] for s in records])
    frame = pd.DataFrame([s for s in records if not selected or s["id"] in selected])
    st.dataframe(frame[["id", "block", "field_cafes", *study.FEATURES, "reviews", "target", "observed", "notes"]],
                 hide_index=True, width="stretch")
    st.caption("cafes counts mapped competitors. field_cafes records your independent field count.")
    st.caption("Keep exports private. They include site coordinates and research notes.")
    export(records)
    st.divider()
    st.subheader("Train locally")
    st.write("Ridge regression estimates the independent 1–5 rating using five mapped counts. "
             "Four validation rounds hold out whole grid blocks. Lower error is better.")
    if st.button("Train and evaluate", type="primary"):
        try:
            study.train()
            st.success("Training finished. Results saved in local SQLite.")
        except ValueError as exc:
            st.error(str(exc))
    model = study.latest()
    if model:
        st.caption(f"Trained {model['trained']} · {model['n']} sites · {model['blocks']} blocks")
        a, b, c = st.columns(3)
        a.metric("Mean absolute error", f"{model['mae']:.3f}")
        b.metric("Median baseline error", f"{model['baseline_mae']:.3f}")
        c.metric("Root mean square error", f"{model['rmse']:.3f}")
        if model["mae"] < model["baseline_mae"]:
            st.success("Pilot model available in Analyzer for verified Birtamode GPS sites.")
        else:
            st.warning("Model withheld because its error did not beat the median baseline.")
        with st.expander("Held-out predictions and fitted coefficients"):
            st.dataframe(pd.DataFrame(model["validation"]), hide_index=True)
            st.json(dict(zip(model["inputs"], model["weights"])))
            st.download_button("Download evaluation and model JSON", json.dumps(model, indent=2),
                               "SpotWise_model.json", "application/json")


def render_study(fetch):
    st.title("Birtamode café study")
    st.caption("Jhapa, Nepal  ·  500 m radius  ·  Mixed customers  ·  OpenStreetMap contributors")
    view = st.radio("Study step", ["Collect", "Independent review", "Dataset and training"],
                    horizontal=True, label_visibility="collapsed")
    if view == "Collect":
        collect(fetch)
    elif view == "Independent review":
        if saved := st.session_state.pop("rating_saved", None):
            st.success(f"Review saved for {saved}.")
        review(study.sites())
    else:
        dashboard(study.sites())
