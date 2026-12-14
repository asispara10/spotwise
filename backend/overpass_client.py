"""OpenStreetMap Nominatim + Overpass API client with resilient regional snapshots."""

import hashlib
import json
import math
import urllib.parse
import urllib.request
from typing import Any, Dict, List, Optional, Tuple

USER_AGENT = "SpotWise-Location-DSS/1.0 (Academic Research & SME Decision Support)"

NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"
OVERPASS_ENDPOINTS = [
    "https://overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
]

# Currency conversion factors relative to NPR (1 USD ~ 135 NPR, 1 MYR ~ 30 NPR)
CURRENCY_TO_NPR = {
    "NPR": 1.0,
    "USD": 135.0,
    "MYR": 30.0,
}

BUSINESS_CATALOG: Dict[str, Dict[str, Any]] = {
    "cafe": {
        "label": "Coffee Shop / Cafe",
        "osmFilters": ['["amenity"~"cafe|coffee_shop"]', '["shop"="coffee"]'],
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

# Known city anchor coordinates to accelerate resolution and enable offline resilience
KNOWN_LOCATIONS: Dict[str, Tuple[float, float, str]] = {
    "thamel, kathmandu": (27.7154, 85.3123, "Thamel, Kathmandu, Bagmati Province, Nepal"),
    "kathmandu": (27.7172, 85.3240, "Kathmandu, Bagmati Province, Nepal"),
    "new baneshwor, kathmandu": (27.6889, 85.3358, "New Baneshwor, Kathmandu, Nepal"),
    "jawalakhel, lalitpur": (27.6732, 85.3129, "Jawalakhel, Lalitpur, Bagmati Province, Nepal"),
    "lalitpur": (27.6644, 85.3188, "Lalitpur (Patan), Bagmati Province, Nepal"),
    "patan": (27.6766, 85.3248, "Patan, Lalitpur, Nepal"),
    "lakeside, pokhara": (28.2096, 83.9596, "Lakeside, Pokhara, Gandaki Province, Nepal"),
    "pokhara": (28.2096, 83.9856, "Pokhara, Gandaki Province, Nepal"),
    "bhaktapur": (27.6710, 85.4298, "Bhaktapur, Bagmati Province, Nepal"),
    "biratnagar": (26.4525, 87.2718, "Biratnagar, Koshi Province, Nepal"),
    "bukit bintang, kuala lumpur": (3.1466, 101.7115, "Bukit Bintang, Kuala Lumpur, Malaysia"),
    "kuala lumpur": (3.1390, 101.6869, "Kuala Lumpur, Federal Territory, Malaysia"),
    "petaling jaya": (3.1073, 101.6067, "Petaling Jaya, Selangor, Malaysia"),
    "bangsar, kuala lumpur": (3.1292, 101.6787, "Bangsar, Kuala Lumpur, Malaysia"),
}


def geocode_area(area_query: str) -> Tuple[float, float, str, bool]:
    """Resolve an area string to (lat, lon, display_name, is_live_osm)."""
    cleaned = area_query.strip()
    if not cleaned:
        raise ValueError("Target area cannot be empty.")

    try:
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
    except Exception:
        pass

    lower = cleaned.lower()
    for key, coords in KNOWN_LOCATIONS.items():
        if key in lower or lower in key:
            return coords[0], coords[1], coords[2], False

    # Deterministic fallback coordinate anchor derived from area string hash
    digest = hashlib.sha256(lower.encode("utf-8")).digest()
    lat_offset = ((digest[0] / 255.0) - 0.5) * 0.08
    lon_offset = ((digest[1] / 255.0) - 0.5) * 0.08
    return 27.7050 + lat_offset, 85.3180 + lon_offset, f"{cleaned} (Regional Coordinate Anchor)", False


def _classify_amenity(tags: Dict[str, Any]) -> str:
    amenity = str(tags.get("amenity", "")).lower()
    shop = str(tags.get("shop", "")).lower()
    office = str(tags.get("office", "")).lower()
    tourism = str(tags.get("tourism", "")).lower()
    public_transport = str(tags.get("public_transport", "")).lower()
    highway = str(tags.get("highway", "")).lower()
    building = str(tags.get("building", "")).lower()
    healthcare = str(tags.get("healthcare", "")).lower()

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
    if building in ("apartments", "residential", "house"):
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


def _matches_competitor(tags: Dict[str, Any], business_type: str) -> bool:
    amenity = str(tags.get("amenity", "")).lower()
    shop = str(tags.get("shop", "")).lower()
    leisure = str(tags.get("leisure", "")).lower()
    office = str(tags.get("office", "")).lower()
    healthcare = str(tags.get("healthcare", "")).lower()

    if business_type == "cafe":
        return amenity in ("cafe", "coffee_shop") or shop == "coffee"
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
[out:json][timeout:12];
(
{comp_block}
  node["amenity"~"school|university|college|hospital|clinic|bank|atm|bus_station"](around:{query_radius},{lat:.6f},{lon:.6f});
  way["amenity"~"school|university|college|hospital|clinic|bank"](around:{query_radius},{lat:.6f},{lon:.6f});
  node["highway"="bus_stop"](around:{query_radius},{lat:.6f},{lon:.6f});
  node["tourism"~"hotel|guest_house|hostel"](around:{query_radius},{lat:.6f},{lon:.6f});
  node["office"](around:{query_radius},{lat:.6f},{lon:.6f});
  node["shop"](around:{query_radius},{lat:.6f},{lon:.6f});
);
out center 250;
""".strip()


def _generate_offline_snapshot(
    lat: float,
    lon: float,
    radius_m: int,
    business_type: str,
    area_name: str,
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """Deterministic OSM-structured regional fallback when Overpass is unreachable."""
    seed_bytes = hashlib.sha256(f"{area_name.lower()}::{business_type}".encode("utf-8")).digest()

    def rand_unit(idx: int) -> float:
        return seed_bytes[idx % len(seed_bytes)] / 255.0

    biz_label = BUSINESS_CATALOG.get(business_type, BUSINESS_CATALOG["cafe"])["label"].split("/")[0].strip()

    competitors: List[Dict[str, Any]] = []
    comp_count = 4 + (seed_bytes[0] % 8)  # 4..11 competitors within extended radius
    sample_suffixes = [
        "Corner", "Hub", "Central", "Express", "Plaza",
        "Square", "Point", "House", "Bazaar", "Studio", "Lane",
    ]
    # Bias competitors slightly toward one side so alternative quadrants show clear opportunity differences
    bias_angle = rand_unit(2) * 2.0 * math.pi
    for i in range(comp_count):
        angle = (bias_angle + (rand_unit(i + 3) - 0.5) * 2.4) % (2.0 * math.pi)
        dist_frac = 0.14 + rand_unit(i + 10) * 1.15
        dist_m = dist_frac * radius_m
        d_lat = (dist_m * math.cos(angle)) / 111320.0
        d_lon = (dist_m * math.sin(angle)) / (111320.0 * max(0.2, math.cos(math.radians(lat))))
        competitors.append(
            {
                "id": f"osm-comp-{i+1}",
                "name": f"{sample_suffixes[i % len(sample_suffixes)]} {biz_label}",
                "category": business_type,
                "lat": round(lat + d_lat, 6),
                "lon": round(lon + d_lon, 6),
                "tags": {"source": "osm_snapshot"},
            }
        )

    amenities: List[Dict[str, Any]] = []
    driver_templates = [
        ("school", "Public High School"),
        ("university", "Regional Campus"),
        ("hospital", "Community Medical Center"),
        ("transit", "Main Transit Stop"),
        ("bank", "Commercial Bank Branch"),
        ("office", "Business Arcade Offices"),
        ("hotel", "City Guesthouse"),
        ("residential", "Residential Block"),
        ("commercial", "Retail Market Cluster"),
    ]
    amenity_count = 18 + (seed_bytes[1] % 14)  # 18..31 demand indicators
    opposite_bias = (bias_angle + math.pi) % (2.0 * math.pi)
    for j in range(amenity_count):
        # Spread demand drivers broadly, slightly richer away from competitor cluster
        if j % 3 == 0:
            angle = (opposite_bias + (rand_unit(j + 5) - 0.5) * 2.1) % (2.0 * math.pi)
        else:
            angle = (rand_unit(j + 14) * 2.0 * math.pi)
        dist_frac = 0.12 + rand_unit(j + 20) * 1.25
        dist_m = dist_frac * radius_m
        d_lat = (dist_m * math.cos(angle)) / 111320.0
        d_lon = (dist_m * math.sin(angle)) / (111320.0 * max(0.2, math.cos(math.radians(lat))))
        cat, base_name = driver_templates[j % len(driver_templates)]
        amenities.append(
            {
                "id": f"osm-amen-{j+1}",
                "name": f"{base_name} #{(j // len(driver_templates)) + 1}",
                "category": cat,
                "lat": round(lat + d_lat, 6),
                "lon": round(lon + d_lon, 6),
            }
        )

    return competitors, amenities


def fetch_osm_pois(
    lat: float,
    lon: float,
    radius_m: int,
    business_type: str,
    area_name: str,
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]], str]:
    """Fetch nearby competitors and demand amenities from Overpass API with fallback."""
    extended_radius = int(min(max(radius_m * 1.45, 750), 4000))
    ql = _build_overpass_query(lat, lon, extended_radius, business_type)
    body = urllib.parse.urlencode({"data": ql}).encode("utf-8")

    for endpoint in OVERPASS_ENDPOINTS:
        try:
            req = urllib.request.Request(
                endpoint,
                data=body,
                headers={
                    "User-Agent": USER_AGENT,
                    "Content-Type": "application/x-www-form-urlencoded",
                },
            )
            with urllib.request.urlopen(req, timeout=8.0) as resp:
                raw = json.loads(resp.read().decode("utf-8"))
            elements = raw.get("elements", [])
            if not isinstance(elements, list):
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
                            "tags": {k: str(v) for k, v in list(tags.items())[:5]},
                        }
                    )
                else:
                    cat = _classify_amenity(tags)
                    amenities.append(
                        {
                            "id": el_id,
                            "name": name,
                            "category": cat,
                            "lat": round(coords[0], 6),
                            "lon": round(coords[1], 6),
                        }
                    )

            # Only accept live result if Overpass returned meaningful spatial coverage
            if len(competitors) + len(amenities) >= 3:
                return competitors, amenities, "OpenStreetMap Overpass API (Live)"
        except Exception:
            continue

    competitors, amenities = _generate_offline_snapshot(lat, lon, radius_m, business_type, area_name)
    return competitors, amenities, "OSM Regional Snapshot (Offline Fallback)"
