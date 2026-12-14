import { useEffect, useRef, useState } from 'react';
import L from 'leaflet';
import type { AnalysisResult } from '../types/spotwise';

interface LocationMapProps {
  analysis: AnalysisResult | null;
  focusedPoint: { lat: number; lon: number; label: string } | null;
}

export function LocationMap({ analysis, focusedPoint }: LocationMapProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<L.Map | null>(null);
  const layerGroupRef = useRef<L.LayerGroup | null>(null);

  const [showCompetitors, setShowCompetitors] = useState(true);
  const [showAmenities, setShowAmenities] = useState(true);
  const [showAlternatives, setShowAlternatives] = useState(true);

  useEffect(() => {
    if (!containerRef.current || mapRef.current) return;

    const map = L.map(containerRef.current, {
      center: [27.7154, 85.3123],
      zoom: 14,
      zoomControl: true,
    });

    L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
      attribution: '&copy; OpenStreetMap contributors',
      maxZoom: 19,
    }).addTo(map);

    const group = L.layerGroup().addTo(map);
    mapRef.current = map;
    layerGroupRef.current = group;

    return () => {
      map.remove();
      mapRef.current = null;
      layerGroupRef.current = null;
    };
  }, []);

  useEffect(() => {
    const map = mapRef.current;
    const group = layerGroupRef.current;
    if (!map || !group) return;

    group.clearLayers();

    if (!analysis) {
      map.setView([27.7154, 85.3123], 13);
      return;
    }

    const { lat, lon } = analysis.coordinates;

    // Target radius circle
    L.circle([lat, lon], {
      radius: analysis.radiusM,
      color: '#0f766e',
      weight: 2,
      fillColor: '#0f766e',
      fillOpacity: 0.08,
    }).addTo(group);

    // Target location center marker
    L.circleMarker([lat, lon], {
      radius: 9,
      color: '#ffffff',
      weight: 2.5,
      fillColor: '#0f766e',
      fillOpacity: 1,
    })
      .bindPopup(
        `<div class="text-slate-900">
          <div class="font-semibold">${escapeHtml(analysis.targetArea)}</div>
          <div class="text-xs text-slate-600 mt-0.5">Target Site &middot; Success Prob: <strong>${analysis.scores.successProbability.toFixed(1)}%</strong></div>
        </div>`
      )
      .addTo(group);

    if (showAmenities) {
      for (const amen of analysis.amenities) {
        L.circleMarker([amen.lat, amen.lon], {
          radius: 5,
          color: '#ffffff',
          weight: 1.5,
          fillColor: '#0284c7',
          fillOpacity: 0.88,
        })
          .bindPopup(
            `<div class="text-slate-900">
              <div class="font-semibold">${escapeHtml(amen.name)}</div>
              <div class="text-xs text-slate-600 mt-0.5">Demand Driver (${escapeHtml(amen.category)}) &middot; ${amen.distanceM} m</div>
            </div>`
          )
          .addTo(group);
      }
    }

    if (showCompetitors) {
      for (const comp of analysis.competitors) {
        L.circleMarker([comp.lat, comp.lon], {
          radius: 6,
          color: '#ffffff',
          weight: 1.5,
          fillColor: '#dc2626',
          fillOpacity: 0.92,
        })
          .bindPopup(
            `<div class="text-slate-900">
              <div class="font-semibold">${escapeHtml(comp.name)}</div>
              <div class="text-xs text-slate-600 mt-0.5">Direct Competitor &middot; ${comp.distanceM} m from target</div>
            </div>`
          )
          .addTo(group);
      }
    }

    if (showAlternatives) {
      for (const alt of analysis.alternatives) {
        const isBetter = alt.deltaFromTarget > 0;
        L.circleMarker([alt.lat, alt.lon], {
          radius: 8,
          color: '#ffffff',
          weight: 2,
          fillColor: isBetter ? '#16a34a' : '#d97706',
          fillOpacity: 0.95,
        })
          .bindPopup(
            `<div class="text-slate-900">
              <div class="font-semibold">${escapeHtml(alt.name)}</div>
              <div class="text-xs text-slate-600 mt-0.5">Success: <strong>${alt.successProbability.toFixed(1)}%</strong> (${alt.deltaFromTarget >= 0 ? '+' : ''}${alt.deltaFromTarget.toFixed(1)}%)</div>
              <div class="text-xs text-slate-500 mt-0.5">${escapeHtml(alt.reason)}</div>
            </div>`
          )
          .addTo(group);
      }
    }

    const zoom = analysis.radiusM <= 600 ? 15 : analysis.radiusM <= 1200 ? 14 : 13;
    map.setView([lat, lon], zoom);
    setTimeout(() => map.invalidateSize(), 60);
  }, [analysis, showCompetitors, showAmenities, showAlternatives]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map || !focusedPoint) return;
    map.flyTo([focusedPoint.lat, focusedPoint.lon], 15, { duration: 0.45 });
  }, [focusedPoint]);

  return (
    <section className="bg-white border border-slate-200 rounded-xl overflow-hidden">
      <div className="px-4 py-3 border-b border-slate-200 flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="font-display text-sm font-semibold text-slate-900">
            Interactive Spatial Map
          </h2>
          <p className="text-xs text-slate-500">
            {analysis
              ? `${analysis.resolvedArea} · ${analysis.coordinates.lat.toFixed(4)}, ${analysis.coordinates.lon.toFixed(4)}`
              : 'Select parameters or load a preset to inspect mapped competitors and demand generators'}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2" role="group" aria-label="Map Layers">
          <button
            type="button"
            onClick={() => setShowCompetitors((v) => !v)}
            aria-pressed={showCompetitors}
            className={`px-2.5 py-1 text-xs font-medium rounded-md border transition-colors whitespace-nowrap ${
              showCompetitors
                ? 'bg-rose-50 border-rose-200 text-rose-800'
                : 'bg-white border-slate-200 text-slate-500 hover:text-slate-800'
            }`}
          >
            Competitors ({analysis?.competitors.length ?? 0})
          </button>
          <button
            type="button"
            onClick={() => setShowAmenities((v) => !v)}
            aria-pressed={showAmenities}
            className={`px-2.5 py-1 text-xs font-medium rounded-md border transition-colors whitespace-nowrap ${
              showAmenities
                ? 'bg-sky-50 border-sky-200 text-sky-800'
                : 'bg-white border-slate-200 text-slate-500 hover:text-slate-800'
            }`}
          >
            Demand Drivers ({analysis?.amenities.length ?? 0})
          </button>
          <button
            type="button"
            onClick={() => setShowAlternatives((v) => !v)}
            aria-pressed={showAlternatives}
            className={`px-2.5 py-1 text-xs font-medium rounded-md border transition-colors whitespace-nowrap ${
              showAlternatives
                ? 'bg-emerald-50 border-emerald-200 text-emerald-800'
                : 'bg-white border-slate-200 text-slate-500 hover:text-slate-800'
            }`}
          >
            Alternatives ({analysis?.alternatives.length ?? 0})
          </button>
        </div>
      </div>

      <div
        ref={containerRef}
        data-testid="location-map"
        className="w-full h-[360px] lg:h-[400px] bg-slate-100"
      />

      <div className="px-4 py-2.5 bg-slate-50 border-t border-slate-200 flex flex-wrap items-center gap-x-5 gap-y-1 text-xs text-slate-600">
        <span className="inline-flex items-center gap-1.5">
          <span className="w-2.5 h-2.5 rounded-full bg-teal-700 inline-block" aria-hidden="true" />
          Target Site
        </span>
        <span className="inline-flex items-center gap-1.5">
          <span className="w-2.5 h-2.5 rounded-full bg-red-600 inline-block" aria-hidden="true" />
          Direct Competitor
        </span>
        <span className="inline-flex items-center gap-1.5">
          <span className="w-2.5 h-2.5 rounded-full bg-sky-600 inline-block" aria-hidden="true" />
          Institution / Transit / Commercial
        </span>
        <span className="inline-flex items-center gap-1.5">
          <span className="w-2.5 h-2.5 rounded-full bg-emerald-600 inline-block" aria-hidden="true" />
          Recommended Alternative
        </span>
      </div>
    </section>
  );
}

function escapeHtml(raw: string): string {
  return raw
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');
}
