# SpotWise

SpotWise is a Python and Streamlit decision-support app for comparing a proposed
business location with nearby OpenStreetMap features. It uses SQLite for saved
analyses and PDF reports, Pandas for place-data processing, scikit-learn DBSCAN
for competitor clustering, Folium for the interactive map, and FPDF2 for reports.

## Run locally on Windows

Install Python 3.12 or newer first, then run these commands in PowerShell from
the project folder:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python -m streamlit run app.py
```

If PowerShell blocks virtual-environment activation, allow it for the current
terminal with `Set-ExecutionPolicy -Scope Process Bypass`, or run the install
and launch commands without activating it:

```powershell
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m streamlit run app.py
```

The application stores its SQLite database at `backend/spotwise.db`. Set the
`SPOTWISE_DB_PATH` environment variable to use a different database location.

## Analysis workflow

1. Streamlit collects the business type, target area, radius, budget, currency,
   and customer group.
2. Nominatim resolves the entered place. If it cannot resolve the place or is
   unavailable, SpotWise stops and reports the issue instead of guessing a
   coordinate.
3. Overpass retrieves live competitors, amenities, residential structures, and
   nearby OSM population tags. If live data cannot be retrieved, SpotWise does
   not generate sample locations or scores.
4. Pandas filters and organizes the mapped features. The scoring module applies
   the documented weighted model and uses DBSCAN to identify nearby competitor
   clusters.
5. Streamlit displays scores, evidence tables, alternatives, and a Folium map.
   Each completed analysis and its generated PDF report are stored in SQLite.

## Scoring interpretation

The weighted formula is 40% demand, 30% competition headroom, 15% budget fit,
and 15% sector/customer fit. The percentage is a decision-support score, not a
statistically validated probability of business success. The sector/customer
factor is a transparent rule-based heuristic, not a live market-trend forecast.

Direct population tags are sparse in OpenStreetMap. Where a nearby locality has
a population tag, the score uses a limited population contribution. Otherwise,
the app reports that population evidence is unavailable. Mapped residential
building counts are shown only as a proxy, never as a resident count.

## OpenStreetMap data

The app uses live Nominatim and Overpass services and displays OpenStreetMap
attribution. Results depend on the coverage and freshness of OpenStreetMap data
and on the availability and fair-use limits of the public services. The app
caches successful geocoding results in memory and does not submit user personal
data to OSM services.
