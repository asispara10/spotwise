"""Explainable weighted scoring engine and alternative location recommender for SpotWise."""

import math
from typing import Any, Dict, List, Tuple

import pandas as pd
from sklearn.cluster import DBSCAN

from backend.overpass_client import BUSINESS_CATALOG, CURRENCY_TO_NPR

# Transparent model weights matching SpotWise proposal methodology
WEIGHTS = {
    "demand": 0.40,
    "competition": 0.30,
    "budget": 0.15,
    "trend": 0.15,
}

# Customer group multipliers for each demand driver category
CUSTOMER_AFFINITY: Dict[str, Dict[str, float]] = {
    "students": {"school": 1.45, "university": 1.6, "transit": 1.25, "office": 0.9, "hospital": 0.85, "hotel": 0.75, "bank": 1.0, "residential": 1.1, "commercial": 1.1},
    "professionals": {"office": 1.55, "bank": 1.4, "transit": 1.35, "university": 1.1, "hotel": 1.0, "hospital": 1.0, "school": 0.8, "residential": 1.0, "commercial": 1.2},
    "families": {"residential": 1.55, "school": 1.35, "hospital": 1.35, "commercial": 1.2, "transit": 1.15, "bank": 1.1, "office": 0.9, "university": 0.85, "hotel": 0.7},
    "tourists": {"hotel": 1.65, "transit": 1.4, "commercial": 1.35, "bank": 1.15, "hospital": 0.9, "office": 0.8, "school": 0.65, "university": 0.7, "residential": 0.75},
    "mixed": {"school": 1.15, "university": 1.15, "hospital": 1.2, "transit": 1.25, "bank": 1.15, "office": 1.15, "hotel": 1.1, "residential": 1.2, "commercial": 1.15},
}


def haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Great-circle distance between two coordinates in meters."""
    r = 6371000.0
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lon2 - lon1)
    a = (
        math.sin(d_phi / 2.0) ** 2
        + math.cos(phi1) * math.cos(phi2) * (math.sin(d_lambda / 2.0) ** 2)
    )
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(max(0.0, 1.0 - a)))
    return r * c


def _clamp(value: float, low: float = 0.0, high: float = 100.0) -> float:
    return max(low, min(high, value))


MIN_LOCAL_FEATURES = 3


def enough_evidence(demand, competition):
    # An explicit coverage floor, not a statistically established sample size.
    return (demand["totalAmenities"] > 0 and
            demand["totalAmenities"] + competition["competitorCount"] >= MIN_LOCAL_FEATURES)


def require_evidence(demand, competition, radius):
    if not enough_evidence(demand, competition):
        raise ValueError(
            f"Insufficient map evidence within {radius} m. Found {demand['totalAmenities']} "
            f"demand indicators and {competition['competitorCount']} competitors. "
            f"At least {MIN_LOCAL_FEATURES} mapped places including a demand indicator are required. "
            "Check the pin or map coverage. No score was saved."
        )


def _filter_within_radius(
    items: List[Dict[str, Any]],
    center_lat: float,
    center_lon: float,
    radius_m: float,
) -> List[Dict[str, Any]]:
    frame = pd.DataFrame(items)
    if frame.empty or not {"lat", "lon"} <= set(frame.columns):
        return []

    frame["lat"] = pd.to_numeric(frame["lat"], errors="coerce")
    frame["lon"] = pd.to_numeric(frame["lon"], errors="coerce")
    frame = frame.loc[frame["lat"].between(-90, 90) & frame["lon"].between(-180, 180)].copy()
    if frame.empty:
        return []
    if "id" in frame:
        frame = frame.loc[frame["id"].isna() | ~frame["id"].duplicated()].copy()
    frame["distanceM"] = frame.apply(
        lambda row: haversine_m(center_lat, center_lon, row["lat"], row["lon"]), axis=1
    )
    frame = frame.loc[frame["distanceM"] <= radius_m].sort_values("distanceM")
    records = frame.astype(object).where(frame.notna(), None).to_dict(orient="records")
    for record in records:
        record["distanceM"] = round(float(record["distanceM"]))
    return records


def compute_demand_score(
    amenities: List[Dict[str, Any]],
    center_lat: float,
    center_lon: float,
    radius_m: float,
    target_customer: str,
    business_type: str,
) -> Tuple[float, Dict[str, Any]]:
    """Estimate market demand (0-100) from institutions, transit, business density, and customer fit."""
    local = _filter_within_radius(amenities, center_lat, center_lon, radius_m)
    population_features = [
        item for item in local
        if item.get("category") == "population" and item.get("population") is not None
    ]
    local_amenities = [item for item in local if item.get("category") != "population"]
    affinity = CUSTOMER_AFFINITY.get(target_customer, CUSTOMER_AFFINITY["mixed"])
    biz = BUSINESS_CATALOG.get(business_type, BUSINESS_CATALOG["cafe"])
    key_drivers = set(biz["demandDrivers"])

    category_counts: Dict[str, int] = {}
    weighted_points = 0.0

    for item in local_amenities:
        cat = item.get("category", "commercial")
        category_counts[cat] = category_counts.get(cat, 0) + 1
        dist_decay = 1.0 - 0.45 * (item["distanceM"] / max(radius_m, 1.0))
        driver_bonus = 1.30 if cat in key_drivers else 0.90
        cust_mult = affinity.get(cat, 1.0)
        weighted_points += 4.2 * dist_decay * driver_bonus * cust_mult

    # Normalize against area size (km^2) so larger radii don't artificially inflate density
    area_km2 = math.pi * ((radius_m / 1000.0) ** 2)
    density_adjusted = weighted_points / max(0.45, math.sqrt(area_km2))
    # Smooth logistic-like saturation curve for interpretable 0-100 score
    poi_demand_score = 100.0 * (1.0 - math.exp(-density_adjusted / 42.0))
    population_values = [int(item["population"]) for item in population_features]
    population_estimate = max(population_values) if population_values else None
    if population_estimate is not None:
        # OSM population tags are sparse. Use a small, explicit contribution only where a
        # nearby named locality has a direct population tag; never invent a value.
        population_score = 100.0 * (1.0 - math.exp(-population_estimate / 50000.0))
        poi_demand_score = (0.85 * poi_demand_score) + (0.15 * population_score)
    demand_score = round(_clamp(poi_demand_score, 12.0, 96.0), 1)

    institutions_count = (
        category_counts.get("school", 0)
        + category_counts.get("university", 0)
        + category_counts.get("hospital", 0)
    )
    transit_count = category_counts.get("transit", 0)
    commercial_count = (
        category_counts.get("commercial", 0)
        + category_counts.get("office", 0)
        + category_counts.get("bank", 0)
        + category_counts.get("hotel", 0)
    )

    return demand_score, {
        "totalAmenities": len(local_amenities),
        "institutionsCount": institutions_count,
        "transitCount": transit_count,
        "commercialCount": commercial_count,
        "residentialStructureCount": category_counts.get("residential", 0),
        "populationEstimate": population_estimate,
        "populationFeatureCount": len(population_features),
        "categoryCounts": category_counts,
        "localAmenities": local_amenities,
        "populationFeatures": population_features,
    }


def compute_competition_score(
    competitors: List[Dict[str, Any]],
    center_lat: float,
    center_lon: float,
    radius_m: float,
) -> Tuple[float, float, Dict[str, Any]]:
    """
    Calculate Competition Intensity (0-100, higher = more crowded) and
    Competition Favorability Score (0-100, higher = healthier market headroom).
    """
    local = _filter_within_radius(competitors, center_lat, center_lon, radius_m)
    cluster_count = 0
    if len(local) >= 2:
        # DBSCAN's haversine metric consumes radians; 300 m is therefore converted
        # to an angular distance using the mean Earth radius.
        coordinates = [
            [math.radians(item["lat"]), math.radians(item["lon"])] for item in local
        ]
        labels = DBSCAN(
            eps=300.0 / 6371000.0,
            min_samples=2,
            metric="haversine",
        ).fit_predict(coordinates)
        for item, label in zip(local, labels):
            item["clusterId"] = int(label) if int(label) >= 0 else None
        cluster_count = len({int(label) for label in labels if int(label) >= 0})
    count = len(local)

    if count == 0:
        return 50.0, 50.0, {  # Neutral when map coverage cannot establish absence.
            "competitorCount": 0,
            "nearestDistanceM": None,
            "avgDistanceM": None,
            "localCompetitors": [],
            "clusterCount": 0,
        }

    nearest_m = float(local[0]["distanceM"])
    avg_m = sum(c["distanceM"] for c in local) / count

    # Proximity pressure increases when rivals cluster very close to the center
    proximity_pressure = sum(
        math.exp(-c["distanceM"] / max(220.0, radius_m * 0.35)) for c in local
    )
    area_km2 = math.pi * ((radius_m / 1000.0) ** 2)
    density_term = (count / max(0.45, math.sqrt(area_km2))) * 6.5

    intensity = round(_clamp(14.0 + density_term + proximity_pressure * 11.5, 8.0, 96.0), 1)
    # Favorability rewards viable demand validation (1-3 rivals isn't penalized harshly, heavy saturation is)
    favorability = round(_clamp(100.0 - intensity * 0.88, 10.0, 94.0), 1)

    return favorability, intensity, {
        "competitorCount": count,
        "nearestDistanceM": round(nearest_m),
        "avgDistanceM": round(avg_m),
        "localCompetitors": local,
        "clusterCount": cluster_count,
    }


def compute_budget_score(
    budget: float,
    currency: str,
    business_type: str,
    commercial_density: int,
) -> Tuple[float, Dict[str, Any]]:
    """Evaluate startup capital suitability against sector benchmarks and local commercial intensity."""
    rate = CURRENCY_TO_NPR.get(currency.upper(), 1.0)
    budget_npr = float(budget) * rate
    biz = BUSINESS_CATALOG.get(business_type, BUSINESS_CATALOG["cafe"])

    # High-density commercial districts command a modest rent premium
    rent_multiplier = 1.0 + min(0.35, commercial_density * 0.015)
    min_req = biz["minBudgetNpr"] * rent_multiplier
    opt_req = biz["optimalBudgetNpr"] * rent_multiplier

    if budget_npr >= opt_req:
        score = 92.0 + min(6.0, ((budget_npr - opt_req) / opt_req) * 6.0)
        tier = "Optimal Capital Runway"
    elif budget_npr >= min_req:
        ratio = (budget_npr - min_req) / max(1.0, (opt_req - min_req))
        score = 62.0 + ratio * 30.0
        tier = "Viable Capital Fit"
    else:
        ratio = budget_npr / max(1.0, min_req)
        score = 18.0 + ratio * 44.0
        tier = "Under-Capitalized Risk"

    return round(_clamp(score, 15.0, 98.0), 1), {
        "budgetNprEquivalent": round(budget_npr),
        "recommendedMinNpr": round(min_req),
        "recommendedOptimalNpr": round(opt_req),
        "tier": tier,
    }


def compute_trend_score(
    business_type: str,
    target_customer: str,
    demand_score: float,
    competitor_count: int,
) -> float:
    """
    Rule-based sector and customer-fit indicator (0-100), not a time-series forecast.
    """
    biz = BUSINESS_CATALOG.get(business_type, BUSINESS_CATALOG["cafe"])
    base = float(biz["baseTrend"])
    customer_bonus = 9.0 if target_customer in biz["idealCustomers"] else -4.0
    # Slight positive validation when 1-4 similar businesses thrive alongside strong demand
    validation_adj = 4.0 if (1 <= competitor_count <= 4 and demand_score >= 55.0) else 0.0
    if competitor_count > 9:
        validation_adj -= 5.0
    # Shrink the hand-authored sector heuristic toward a neutral baseline.
    raw = base + customer_bonus + validation_adj + (demand_score - 60.0) * 0.12
    shrinkage = 0.88 * raw + 0.12 * 65.0
    return round(_clamp(shrinkage, 25.0, 95.0), 1)


def _derive_verdict(score: float) -> str:
    if score >= 72.0:
        return "High Potential"
    if score >= 54.0:
        return "Moderate Potential"
    return "Lower suitability"


def _build_insights(
    demand_score: float,
    competition_intensity: float,
    budget_score: float,
    trend_score: float,
    demand_meta: Dict[str, Any],
    comp_meta: Dict[str, Any],
    budget_meta: Dict[str, Any],
    business_label: str,
    target_customer_label: str,
) -> List[str]:
    insights: List[str] = []
    inst = demand_meta["institutionsCount"]
    transit = demand_meta["transitCount"]
    comp_count = comp_meta["competitorCount"]
    nearest = comp_meta["nearestDistanceM"]

    if demand_score >= 70:
        insights.append(
            f"Many mapped demand indicators ({inst} schools/hospitals and {transit} transit nodes) align well with {target_customer_label.lower()}."
        )
    elif demand_score >= 48:
        insights.append(
            f"Balanced local demand ({demand_meta['totalAmenities']} mapped amenities), though anchor institutions ({inst}) are moderate."
        )
    else:
        insights.append(
            f"Limited mapped demand generators ({demand_meta['totalAmenities']} amenities) inside the radius; consider shifting closer to transit or institutional hubs."
        )

    if comp_count == 0:
        insights.append(
            f"No direct {business_label.lower()} competitors mapped within the target radius, so check local coverage before assuming low competition."
        )
    elif competition_intensity >= 68:
        insights.append(
            f"Elevated competitive density ({comp_count} rivals, nearest at {nearest} m) requires clear differentiation or evaluating recommended adjacent zones."
        )
    else:
        insights.append(
            f"Manageable competitive presence ({comp_count} rivals, nearest at {nearest} m) needs field verification."
        )

    if budget_score < 60:
        insights.append(
            f"Capital adequacy warning: entered budget falls below the estimated local benchmark for a {business_label.lower()} ({budget_meta['tier']})."
        )
    else:
        insights.append(
            f"Budget assessment is {budget_meta['tier'].lower()} for local commercial density and startup runway."
        )

    if trend_score >= 75:
        insights.append(
            f"Selected customer group has a strong rule-based fit with the {business_label.lower()} sector."
        )

    return insights


def recommend_alternatives(
    target_lat: float,
    target_lon: float,
    radius_m: float,
    all_competitors: List[Dict[str, Any]],
    all_amenities: List[Dict[str, Any]],
    budget: float,
    currency: str,
    business_type: str,
    target_customer: str,
    target_score: float,
) -> List[Dict[str, Any]]:
    """Scan 8 directional sub-zones around the target site and rank top alternative locations."""
    directions = [
        ("North Sector", 0.0),
        ("Northeast Sector", 45.0),
        ("East Sector", 90.0),
        ("Southeast Sector", 135.0),
        ("South Sector", 180.0),
        ("Southwest Sector", 225.0),
        ("West Sector", 270.0),
        ("Northwest Sector", 315.0),
    ]

    offset_m = max(350.0, min(radius_m * 0.72, 1200.0))
    sub_radius_m = max(400.0, radius_m * 0.85)
    candidates: List[Dict[str, Any]] = []

    for label, bearing_deg in directions:
        rad = math.radians(bearing_deg)
        d_lat = (offset_m * math.cos(rad)) / 111320.0
        d_lon = (offset_m * math.sin(rad)) / (111320.0 * max(0.2, math.cos(math.radians(target_lat))))
        cand_lat = round(target_lat + d_lat, 6)
        cand_lon = round(target_lon + d_lon, 6)

        d_score, d_meta = compute_demand_score(
            all_amenities, cand_lat, cand_lon, sub_radius_m, target_customer, business_type
        )
        c_fav, c_int, c_meta = compute_competition_score(
            all_competitors, cand_lat, cand_lon, sub_radius_m
        )
        if not enough_evidence(d_meta, c_meta):
            continue
        b_score, _ = compute_budget_score(
            budget, currency, business_type, d_meta["commercialCount"]
        )
        t_score = compute_trend_score(
            business_type, target_customer, d_score, c_meta["competitorCount"]
        )

        sector_score = round(
            WEIGHTS["demand"] * d_score
            + WEIGHTS["competition"] * c_fav
            + WEIGHTS["budget"] * b_score
            + WEIGHTS["trend"] * t_score,
            1,
        )
        delta = round(sector_score - target_score, 1)

        if delta > 0:
            reason = f"+{delta:.1f} points ({d_meta['totalAmenities']} demand drivers, {c_meta['competitorCount']} rivals)"
        else:
            reason = f"{d_meta['totalAmenities']} demand drivers with {c_meta['competitorCount']} nearby rivals"

        candidates.append(
            {
                "id": f"alt-{label.lower().replace(' ', '-')}",
                "name": label,
                "lat": cand_lat,
                "lon": cand_lon,
                "distanceFromTargetM": round(offset_m),
                "demandScore": d_score,
                "competitionScore": c_fav,
                "competitionIntensity": c_int,
                "suitabilityScore": sector_score,
                "deltaFromTarget": delta,
                "competitorCount": c_meta["competitorCount"],
                "amenityCount": d_meta["totalAmenities"],
                "verdict": _derive_verdict(sector_score),
                "reason": reason,
            }
        )

    candidates.sort(key=lambda item: (item["suitabilityScore"], -item["competitionIntensity"]), reverse=True)
    return candidates[:4]


def run_location_analysis(
    analysis_id: str,
    business_type: str,
    target_area: str,
    resolved_area: str,
    lat: float,
    lon: float,
    radius_m: int,
    budget: float,
    currency: str,
    target_customer: str,
    target_customer_label: str,
    all_competitors: List[Dict[str, Any]],
    all_amenities: List[Dict[str, Any]],
    data_source: str,
    model=None,
) -> Dict[str, Any]:
    """Execute complete SpotWise scoring pipeline and assemble structured output."""
    biz = BUSINESS_CATALOG.get(business_type, BUSINESS_CATALOG["cafe"])

    demand_score, demand_meta = compute_demand_score(
        all_amenities, lat, lon, float(radius_m), target_customer, business_type
    )
    competition_score, competition_intensity, comp_meta = compute_competition_score(
        all_competitors, lat, lon, float(radius_m)
    )
    require_evidence(demand_meta, comp_meta, radius_m)
    budget_score, budget_meta = compute_budget_score(
        budget, currency, business_type, demand_meta["commercialCount"]
    )
    trend_score = compute_trend_score(
        business_type, target_customer, demand_score, comp_meta["competitorCount"]
    )

    suitability_score = round(
        WEIGHTS["demand"] * demand_score
        + WEIGHTS["competition"] * competition_score
        + WEIGHTS["budget"] * budget_score
        + WEIGHTS["trend"] * trend_score,
        1,
    )
    method = "Weighted baseline"
    if model is not None:
        from backend.study import predict, features, RADIUS
        if (business_type, radius_m, target_customer) != ("cafe", RADIUS, "mixed"):
            raise ValueError("The café model requires the study profile.")
        suitability_score = predict(model, features(demand_meta, comp_meta), lat, lon)
        method = "Birtamode café · Ridge"
    verdict = _derive_verdict(suitability_score)
    if model:
        verdict = "Estimated expert rating"

    formula_breakdown = [
        {
            "factor": "Market Demand",
            "weight": WEIGHTS["demand"],
            "rawScore": demand_score,
            "weightedPoints": round(WEIGHTS["demand"] * demand_score, 1),
            "detail": (
                f"{demand_meta['institutionsCount']} institutions, {demand_meta['transitCount']} transit stops, "
                f"{demand_meta['commercialCount']} commercial nodes, "
                f"population tag {demand_meta['populationEstimate'] if demand_meta['populationEstimate'] is not None else 'unavailable'}"
            ),
        },
        {
            "factor": "Competition Headroom",
            "weight": WEIGHTS["competition"],
            "rawScore": competition_score,
            "weightedPoints": round(WEIGHTS["competition"] * competition_score, 1),
            "detail": (
                f"{comp_meta['competitorCount']} direct rivals inside {radius_m} m "
                f"({comp_meta['clusterCount']} DBSCAN clusters; intensity {competition_intensity}/100)"
            ),
        },
        {
            "factor": "Budget Suitability",
            "weight": WEIGHTS["budget"],
            "rawScore": budget_score,
            "weightedPoints": round(WEIGHTS["budget"] * budget_score, 1),
            "detail": f"{budget_meta['tier']} against local commercial benchmark",
        },
        {
            "factor": "Sector & Customer Fit",
            "weight": WEIGHTS["trend"],
            "rawScore": trend_score,
            "weightedPoints": round(WEIGHTS["trend"] * trend_score, 1),
            "detail": f"Aligned for {target_customer_label} in {biz['label']}",
        },
    ]

    # A directional offset is not a verified Birtamode site. Never mix scoring methods.
    alternatives = [] if model else recommend_alternatives(
        lat,
        lon,
        float(radius_m),
        all_competitors,
        all_amenities,
        budget,
        currency,
        business_type,
        target_customer,
        suitability_score,
    )

    insights = _build_insights(
        demand_score,
        competition_intensity,
        budget_score,
        trend_score,
        demand_meta,
        comp_meta,
        budget_meta,
        biz["label"],
        target_customer_label,
    )

    return {
        "id": analysis_id,
        "businessType": business_type,
        "businessLabel": biz["label"],
        "targetArea": target_area,
        "resolvedArea": resolved_area,
        "radiusM": radius_m,
        "budget": budget,
        "currency": currency.upper(),
        "targetCustomer": target_customer,
        "targetCustomerLabel": target_customer_label,
        "coordinates": {"lat": round(lat, 6), "lon": round(lon, 6)},
        "scores": {
            "demandScore": demand_score,
            "competitionScore": competition_score,
            "competitionIntensity": competition_intensity,
            "budgetScore": budget_score,
            "trendScore": trend_score,
            "suitabilityScore": suitability_score,
        },
        "verdict": verdict,
        "dataSource": data_source,
        "metrics": {
            "competitorCount": comp_meta["competitorCount"],
            "nearestCompetitorM": comp_meta["nearestDistanceM"],
            "avgCompetitorM": comp_meta["avgDistanceM"],
            "totalAmenities": demand_meta["totalAmenities"],
            "institutionsCount": demand_meta["institutionsCount"],
            "transitCount": demand_meta["transitCount"],
            "commercialCount": demand_meta["commercialCount"],
            "residentialStructureCount": demand_meta["residentialStructureCount"],
            "populationEstimate": demand_meta["populationEstimate"],
            "populationFeatureCount": demand_meta["populationFeatureCount"],
            "competitorClusterCount": comp_meta["clusterCount"],
            "categoryCounts": demand_meta["categoryCounts"],
            "budgetTier": budget_meta["tier"],
            "recommendedMinNpr": budget_meta["recommendedMinNpr"],
            "recommendedOptimalNpr": budget_meta["recommendedOptimalNpr"],
        },
        "scoreMethod": method,
        "modelInfo": {k: model[k] for k in ("trained", "mae", "baseline_mae", "n")} if model else None,
        "formulaBreakdown": [] if model else formula_breakdown,
        "snapshot": {"competitors": all_competitors, "amenities": all_amenities},
        "insights": insights,
        "competitors": comp_meta["localCompetitors"],
        "amenities": demand_meta["localAmenities"],
        "alternatives": alternatives,
    }
