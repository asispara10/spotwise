"""Folium map construction for the Streamlit SpotWise interface."""

from html import escape
from typing import Any, Dict

import folium


def build_preview_map() -> folium.Map:
    """Show a map canvas before an analysis has supplied verified coordinates."""
    return folium.Map(location=[26.643037, 87.991865], zoom_start=13, control_scale=True)


def build_analysis_map(analysis: Dict[str, Any]) -> folium.Map:
    coordinates = analysis["coordinates"]
    center = [float(coordinates["lat"]), float(coordinates["lon"])]
    map_view = folium.Map(location=center, zoom_start=14, control_scale=True)

    folium.Circle(
        location=center,
        radius=int(analysis["radiusM"]),
        color="#0f766e",
        fill=True,
        fill_opacity=0.08,
        tooltip=f"Analysis radius: {analysis['radiusM']} m",
    ).add_to(map_view)

    folium.Marker(
        location=center,
        tooltip="Target location",
        popup=folium.Popup(escape(str(analysis["targetArea"])), max_width=300),
        icon=folium.Icon(color="darkgreen", icon="flag"),
    ).add_to(map_view)

    competitors = folium.FeatureGroup(name="Direct competitors", show=True)
    cluster_colors = ["red", "orange", "purple", "darkred", "cadetblue"]
    for competitor in analysis.get("competitors", []):
        cluster_id = competitor.get("clusterId")
        color = (
            cluster_colors[int(cluster_id) % len(cluster_colors)]
            if cluster_id is not None
            else "gray"
        )
        folium.Marker(
            location=[competitor["lat"], competitor["lon"]],
            tooltip=escape(str(competitor["name"])),
            popup=folium.Popup(
                f"{escape(str(competitor['name']))}<br>Cluster: "
                f"{cluster_id if cluster_id is not None else 'isolated'}",
                max_width=300,
            ),
            icon=folium.Icon(color=color, icon="shopping-cart", prefix="fa"),
        ).add_to(competitors)
    competitors.add_to(map_view)
    if analysis.get("competitors"):
        from folium.plugins import HeatMap
        HeatMap([[c["lat"], c["lon"]] for c in analysis["competitors"]],
                name="Competitor density", show=False, radius=24).add_to(map_view)

    amenities = folium.FeatureGroup(name="Demand indicators", show=True)
    for amenity in analysis.get("amenities", []):
        folium.CircleMarker(
            location=[amenity["lat"], amenity["lon"]],
            radius=5,
            color="#0284c7",
            fill=True,
            fill_opacity=0.85,
            tooltip=f"{escape(str(amenity['name']))} ({escape(str(amenity['category']))})",
        ).add_to(amenities)
    amenities.add_to(map_view)

    alternatives = folium.FeatureGroup(name="Alternative sectors", show=True)
    for alternative in analysis.get("alternatives", []):
        folium.Marker(
            location=[alternative["lat"], alternative["lon"]],
            tooltip=f"{escape(str(alternative['name']))}: "
            f"{alternative['suitabilityScore']:.1f}/100 baseline",
            icon=folium.Icon(color="green" if alternative["deltaFromTarget"] > 0 else "beige"),
        ).add_to(alternatives)
    alternatives.add_to(map_view)

    folium.LayerControl(collapsed=False).add_to(map_view)
    return map_view
