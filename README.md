# SpotWise

SpotWise is a Python and Streamlit decision-support app for comparing a proposed
business location with nearby OpenStreetMap features. It uses SQLite for saved
analyses and PDF reports, Pandas for place-data processing, scikit-learn DBSCAN
for competitor clustering, Folium for the interactive map, and FPDF2 for reports.

## Run locally on Windows

Use Python 3.12. Run the following in PowerShell from the project folder.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python -m streamlit run app.py
```

You can also run the install and launch commands without activating the environment.

```powershell
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m streamlit run app.py
```

The application stores its SQLite database at `backend/spotwise.db`. Set the
`SPOTWISE_DB_PATH` environment variable to use a different database location.

## Birtamode café pilot

Use the app locally on a trusted machine. Close the old app and back up the SQLite
database before upgrading. Existing history stays available. The new study tables
are independent of the Analyzer history. No training records or trained weights
are supplied. The other business categories remain available for baseline analysis.

1. Start in **Café study → Collect**. Visit real candidate premises across several
   neighbourhoods. Include quiet streets and busy areas. Record the entrance GPS,
   field date, road access, parking and observed pedestrian count with duration
   and time of day. Use one stable ID per site. Enter an optional count of confirmed
   cafés inside 500 m. Leave it blank when unknown. Avoid personal information.
2. Save one site, or download the blank field CSV from **Collect a neighbourhood**.
   Use UTF-8 and the headers `id,lat,lon,observed,notes,field_cafes`. Use YYYY-MM-DD.
   Upload 1–25 real observations from one neighbourhood. The collector requests
   one enclosing map snapshot and applies the radius independently for each row.
   All points must be within 1.5 km of their group centre. Check each row's result.
   Repeated IDs and pins within 10 m of saved sites are rejected. The rough GPS
   check catches obvious mistakes. Verify municipal boundaries yourself.
3. In **Independent review**, give two experienced reviewers the same evidence
   separately. Use anonymous, consistent reviewer IDs and avoid conflicts of
   interest. Keep the profile fixed to a small sit-down café serving mixed local
   customers. Record 1 for poor fit, 2 weak, 3 mixed, 4 good and 5 strong. Skip
   a site if there is insufficient evidence. A gap of two or more needs a third
   independent review. The label is the median. The screen hides previous ratings
   and scores. This is a supervised local workflow with no account permissions.
   Keep access to the operator dashboard and exports private.
4. In **Dataset and training**, compare sites, inspect coverage gaps and export
   CSV, Excel or complete per-site map evidence. Retain a private database backup.
   Ordinary Analyzer searches and weighted scores never become training labels.
5. Choose **Train and evaluate** when at least 20 sites have final ratings across
   at least four approximately 1 km grid blocks. These are exploratory minimums,
   not statistical guarantees. Retrain after adding ratings. Record the exported
   validation results and collect more sites before drawing general conclusions.
6. In **Analyzer**, turn on **Verified Birtamode café GPS** for an actual field pin.
   The trained option appears if the latest model beats the median benchmark.
   Use a new site for a demonstration. Training-site predictions do not measure
   generalization. Town names resolve to a single map point, not a specific shop.

## Scoring and evidence

- Every new target and directional alternative requires three mapped features
  including a demand indicator within its own radius. This pilot threshold is
  configurable in `backend/scoring.py`. Population tags alone do not qualify.
  The full parsed Overpass lists include wider context for alternatives or
  neighbouring sites. The saved analysis also retains all in-radius matches.
  Previously truncated records cannot be reconstructed without a fresh query.
- The weighted baseline combines 40% demand, 30% competition headroom, 15%
  budget fit and 15% sector/customer fit. Zero mapped competitors gives neutral
  headroom (50). Check for missing cafés on foot. DBSCAN groups nearby competitors.
  Use the layer control on the map for competitor density. Directional sectors
  are exploratory search areas. They are not verified rental premises.
- Local Ridge regression uses counts of cafés, institutions, transit stops,
  commercial features and residential structures. Field notes and observed café
  counts inform expert review and coverage checks. They are excluded from
  predictions so new locations use the same mapped features. Budget is separate.
- Standardization and Ridge fitting run inside four spatial GroupKFold splits.
  Each fold holds out whole blocks. Adjacent blocks can still share map features.
  Compare mean absolute error on clipped 1–5 predictions against a training-fold
  median. Inspect RMSE, raw predictions and raw MAE in the model export. The
  final estimator is refit on all eligible sites. Parameters stay in SQLite as JSON.
  The displayed index is 25 × (clipped rating − 1). It estimates expert judgement.
  Neither score estimates profit, survival or the probability of success.
- Geocoding sends the area query to Nominatim. Overpass receives GPS centres,
  search radii and map filters. Results are cached for up to 15 minutes. Field
  notes and reviews stay local. Observe service limits and keep exports private.
  Map data © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright).

## Offline regression tests

Run `python -m unittest discover -s backend/tests -v` in the installed environment.
Tests use isolated temporary databases and controlled fixtures.
