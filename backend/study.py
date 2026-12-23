"""Local, versioned café research. No model is bundled with the application."""

import json
import math
from datetime import datetime, timezone
from statistics import median

import numpy as np
from sklearn.linear_model import Ridge
from sklearn.model_selection import GroupKFold
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from backend.db import DEFAULT_DB_PATH, get_connection
from backend.scoring import compute_competition_score, compute_demand_score, haversine_m, require_evidence

PROFILE = "birtamode-cafe-mixed-500-v1"
RADIUS = 500
MIN_SITES = 20
MIN_BLOCKS = 4
FEATURES = ("cafes", "institutions", "transit", "commercial", "residential")
SOURCE = "OpenStreetMap Overpass API (Live)"


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def init_study(path=DEFAULT_DB_PATH):
    with get_connection(path) as db:
        db.executescript("""
            CREATE TABLE IF NOT EXISTS cafe_sites (
                id TEXT PRIMARY KEY, profile TEXT NOT NULL, lat REAL NOT NULL, lon REAL NOT NULL,
                observed TEXT NOT NULL, captured TEXT NOT NULL, source TEXT NOT NULL,
                notes TEXT NOT NULL, features TEXT NOT NULL, snapshot TEXT NOT NULL, field_cafes INTEGER,
                UNIQUE(profile,lat,lon)
            );
            CREATE TABLE IF NOT EXISTS cafe_ratings (
                site TEXT REFERENCES cafe_sites(id), rater TEXT, rating INTEGER CHECK(rating BETWEEN 1 AND 5),
                reason TEXT NOT NULL, entered TEXT NOT NULL, PRIMARY KEY(site,rater)
            );
            CREATE TABLE IF NOT EXISTS cafe_models (
                id INTEGER PRIMARY KEY, profile TEXT NOT NULL, model TEXT NOT NULL
            );
        """)


def coordinates(raw):
    try:
        lat, lon = (round(float(x), 6) for x in raw.split(","))
    except (TypeError, ValueError):
        raise ValueError("Enter GPS latitude, longitude as two decimal numbers.") from None
    # Loose sanity check only. The observer must verify the municipal boundary.
    if not (26.48 <= lat <= 26.81 and 87.82 <= lon <= 88.16):
        raise ValueError("Check the GPS order and confirm the location is in Birtamode, Jhapa.")
    return lat, lon


def features(demand, competition):
    return dict(zip(FEATURES, [
        competition["competitorCount"], demand["institutionsCount"], demand["transitCount"],
        demand["commercialCount"], demand["residentialStructureCount"],
    ]))


def add_site(site, gps, observed, notes, response, path=DEFAULT_DB_PATH, field_cafes=None):
    lat, lon = coordinates(gps)
    site = site.strip().upper()
    if field_cafes is not None and (type(field_cafes) is not int or field_cafes < 0):
        raise ValueError("The observed café count must be a non-negative integer or blank.")
    competitors, amenities, source = response
    if not site or not notes.strip() or not observed or not source.startswith(SOURCE):
        raise ValueError("Use a site ID, dated field notes and live OSM evidence.")
    _, demand = compute_demand_score(amenities, lat, lon, RADIUS, "mixed", "cafe")
    _, _, competition = compute_competition_score(competitors, lat, lon, RADIUS)
    require_evidence(demand, competition, RADIUS)
    snapshot = json.dumps({"competitors": competitors, "amenities": amenities}, allow_nan=False)
    with get_connection(path) as db:
        db.execute("BEGIN IMMEDIATE")
        for row in db.execute("SELECT id,lat,lon FROM cafe_sites"):
            if site == row["id"] or haversine_m(lat, lon, row["lat"], row["lon"]) < 10:
                raise ValueError(f"Check for a duplicate of {row['id']} (same ID or within 10 m).")
        db.execute("INSERT INTO cafe_sites VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                   (site, PROFILE, lat, lon, str(observed), now(), source, notes.strip(),
                    json.dumps(features(demand, competition)), snapshot, field_cafes))


def target(ratings):
    if len(ratings) < 2 or (len(ratings) == 2 and abs(ratings[0] - ratings[1]) >= 2):
        return None
    return median(ratings)


def rate(site, rater, rating, reason, path=DEFAULT_DB_PATH):
    rater = rater.strip().upper()
    if not rater or rating not in range(1, 6) or not reason.strip():
        raise ValueError("Enter an anonymous reviewer ID, rating and reason.")
    with get_connection(path) as db:
        db.execute("BEGIN IMMEDIATE")
        rows = db.execute("SELECT rater,rating FROM cafe_ratings WHERE site=?", (site,)).fetchall()
        if target([r["rating"] for r in rows]) is not None:
            raise ValueError("This site has a complete independent rating.")
        if any(r["rater"] == rater for r in rows):
            raise ValueError("This reviewer has already rated this site.")
        db.execute("INSERT INTO cafe_ratings VALUES (?,?,?,?,?)", (site, rater, rating, reason.strip(), now()))


def sites(path=DEFAULT_DB_PATH):
    with get_connection(path) as db:
        rows = db.execute("""SELECT id,lat,lon,profile,observed,captured,source,notes,features,field_cafes
                              FROM cafe_sites WHERE profile=? ORDER BY id""", (PROFILE,))
        result = []
        for row in rows:
            ratings = [r[0] for r in db.execute("SELECT rating FROM cafe_ratings WHERE site=?", (row["id"],))]
            item = dict(row)
            item.update(json.loads(item.pop("features")))
            # Approximately 1 km grid at Birtamode's latitude.
            item["block"] = f"{math.floor(item['lat'] * 111)}-{math.floor(item['lon'] * 100)}"
            item.update(reviews=len(ratings), target=target(ratings))
            result.append(item)
    return result


def evidence(site, path=DEFAULT_DB_PATH):
    with get_connection(path) as db:
        return json.loads(db.execute("SELECT snapshot FROM cafe_sites WHERE id=?", (site,)).fetchone()[0])


def reviews(path=DEFAULT_DB_PATH):
    with get_connection(path) as db:
        return [dict(r) for r in db.execute("SELECT * FROM cafe_ratings ORDER BY site,entered")]


def train(path=DEFAULT_DB_PATH):
    records = [s for s in sites(path) if s["target"] is not None]
    blocks = [s["block"] for s in records]
    if len(records) < MIN_SITES or len(set(blocks)) < MIN_BLOCKS:
        raise ValueError(f"Collect at least {MIN_SITES} rated sites in {MIN_BLOCKS} grid blocks for a pilot.")
    x = np.array([[s[k] for k in FEATURES] for s in records], dtype=float)
    y = np.array([s["target"] for s in records], dtype=float)
    if np.ptp(y) == 0 or not np.ptp(x, axis=0).any():
        raise ValueError("Training needs variation in both site evidence and independent ratings.")
    model = make_pipeline(StandardScaler(), Ridge(alpha=1.0))
    raw, baseline = np.empty_like(y), np.empty_like(y)
    for fit, test in GroupKFold(n_splits=MIN_BLOCKS).split(x, y, groups=blocks):
        model.fit(x[fit], y[fit])
        raw[test] = model.predict(x[test])
        baseline[test] = np.median(y[fit])
    pred = np.clip(raw, 1, 5)
    model.fit(x, y)
    scale, ridge = model.steps[0][1], model.steps[1][1]
    # Portable JSON parameters. No executable pickle files.
    result = dict(profile=PROFILE, trained=now(), n=len(y), blocks=len(set(blocks)),
                  mae=float(np.abs(y - pred).mean()), rmse=float(np.sqrt(np.mean((y - pred)**2))),
                  raw_mae=float(np.abs(y - raw).mean()), baseline_mae=float(np.abs(y - baseline).mean()),
                  mean=scale.mean_.tolist(), scale=scale.scale_.tolist(), weights=ridge.coef_.tolist(),
                  intercept=float(ridge.intercept_), inputs=list(FEATURES),
                  validation=[dict(site=r["id"], block=r["block"], target=r["target"],
                                   predicted=float(pred[i]), raw=float(raw[i]), median=float(baseline[i]))
                              for i, r in enumerate(records)])
    with get_connection(path) as db:
        db.execute("INSERT INTO cafe_models(profile,model) VALUES (?,?)",
                   (PROFILE, json.dumps(result, allow_nan=False)))
    return result


def latest(path=DEFAULT_DB_PATH):
    with get_connection(path) as db:
        row = db.execute("SELECT model FROM cafe_models WHERE profile=? ORDER BY id DESC LIMIT 1",
                         (PROFILE,)).fetchone()
    return json.loads(row[0]) if row else None


def predict(model, values, lat, lon):
    coordinates(f"{lat},{lon}")
    if model["profile"] != PROFILE or model["inputs"] != list(FEATURES):
        raise ValueError("Retrain with the current Birtamode café profile.")
    if model["mae"] >= model["baseline_mae"]:
        raise ValueError("Model withheld. It did not beat the training-fold median on unseen blocks.")
    x = np.array([values[k] for k in FEATURES])
    raw = float(model["intercept"] + np.dot((x - model["mean"]) / model["scale"], model["weights"]))
    return round(25 * (max(1, min(5, raw)) - 1), 1)


def collect_batch(rows, fetch, path=DEFAULT_DB_PATH):
    """One Overpass lookup for a compact group of verified field sites."""
    from datetime import date
    from zoneinfo import ZoneInfo

    if not 1 <= len(rows) <= 25:
        raise ValueError("Use 1–25 verified sites from the same neighbourhood per CSV.")
    today = datetime.now(ZoneInfo("Asia/Kathmandu")).date()
    validated = []
    for i, row in enumerate(rows, 2):
        try:
            lat, lon = coordinates(f"{row['lat']},{row['lon']}")
            observed = date.fromisoformat(row["observed"])
            if not row["id"].strip() or not row["notes"].strip() or observed > today:
                raise ValueError
            count = str(row.get("field_cafes", "")).strip()
            if count and not count.isdecimal():
                raise ValueError
            validated.append((row["id"], lat, lon, observed, row["notes"], int(count) if count else None))
        except (ValueError, KeyError, TypeError, AttributeError):
            raise ValueError(f"Check site ID, GPS, observation date, notes and optional field count on CSV line {i}.") from None
    lat = sum(row[1] for row in validated) / len(validated)
    lon = sum(row[2] for row in validated) / len(validated)
    distance = max(haversine_m(lat, lon, row[1], row[2]) for row in validated)
    if distance > 1500:
        raise ValueError("Split the CSV into smaller neighbourhoods within 1.5 km of their group centre.")
    # Request a single enclosing circle. The fetcher also includes its context buffer.
    response = fetch(lat, lon, math.ceil(distance) + RADIUS, "cafe")
    result = []
    for site, y, x, observed, notes, count in validated:
        try:
            add_site(site, f"{y},{x}", observed, notes, response, path, count)
            status = "Saved"
        except ValueError as exc:
            status = str(exc)
        result.append({"site": site, "result": status})
    return result
