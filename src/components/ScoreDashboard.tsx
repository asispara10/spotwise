import { useState } from 'react';
import { FileDown, MapPin, Navigation } from 'lucide-react';
import type { AnalysisResult } from '../types/spotwise';
import {
  filterCompetitors,
  formatCurrency,
  formatDistance,
  getVerdictTone,
  summarizeAmenityCategories,
} from '../utils/scoringSummary';

interface ScoreDashboardProps {
  analysis: AnalysisResult;
  onFocusPoint: (lat: number, lon: number, label: string) => void;
  onExportPdf: () => void;
  isExportingPdf: boolean;
}

export function ScoreDashboard({
  analysis,
  onFocusPoint,
  onExportPdf,
  isExportingPdf,
}: ScoreDashboardProps) {
  const [poiTab, setPoiTab] = useState<'competitors' | 'amenities'>('competitors');
  const [poiSearch, setPoiSearch] = useState('');

  const tone = getVerdictTone(analysis.scores.successProbability);
  const filteredCompetitors = filterCompetitors(analysis.competitors, poiSearch);
  const filteredAmenities = analysis.amenities.filter((a) => {
    const q = poiSearch.trim().toLowerCase();
    if (!q) return true;
    return a.name.toLowerCase().includes(q) || a.category.toLowerCase().includes(q);
  });
  const amenityBreakdown = summarizeAmenityCategories(analysis.amenities);

  return (
    <div className="space-y-6">
      {/* Unboxed context summary & primary PDF export */}
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="font-display text-2xl font-bold text-slate-900 text-balance">
            {analysis.businessLabel} — {analysis.targetArea}
          </h1>
          <div className="mt-1.5 flex flex-wrap items-center gap-x-2 gap-y-1 text-xs text-slate-500">
            <span>{analysis.radiusM} m radius</span>
            <span aria-hidden="true">·</span>
            <span className="tabular-nums">{formatCurrency(analysis.budget, analysis.currency)}</span>
            <span aria-hidden="true">·</span>
            <span>{analysis.targetCustomerLabel}</span>
            <span aria-hidden="true">·</span>
            <span>{analysis.dataSource}</span>
          </div>
        </div>

        <button
          type="button"
          onClick={onExportPdf}
          disabled={isExportingPdf}
          className="inline-flex items-center gap-2 px-4 py-2 text-sm font-medium text-slate-800 bg-white hover:bg-slate-50 border border-slate-300 rounded-lg transition-colors whitespace-nowrap shrink-0"
        >
          <FileDown className="w-4 h-4 text-teal-700" aria-hidden="true" />
          <span>{isExportingPdf ? 'Generating PDF...' : 'Download PDF Report'}</span>
        </button>
      </div>

      {/* 4-Column KPI Strip */}
      <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4">
        <div className={`border rounded-xl p-4 ${tone.surfaceClass}`}>
          <div className="flex items-center justify-between gap-2">
            <span className="text-xs font-medium text-slate-600">Success Probability</span>
            <span className={`text-xs font-semibold whitespace-nowrap ${tone.textClass}`}>
              {analysis.verdict}
            </span>
          </div>
          <div className="mt-1.5">
            <span className={`font-display text-3xl font-bold tabular-nums ${tone.textClass}`}>
              {analysis.scores.successProbability.toFixed(1)}%
            </span>
          </div>
          <p className="mt-1.5 text-xs text-slate-600">
            Weighted composite across demand, competition, budget, and trend
          </p>
        </div>

        <div className="bg-white border border-slate-200 rounded-xl p-4">
          <div className="text-xs font-medium text-slate-500">Demand Score</div>
          <div className="mt-1.5 flex items-baseline justify-between gap-2">
            <span className="font-display text-3xl font-bold tabular-nums text-slate-900">
              {analysis.scores.demandScore.toFixed(1)}
            </span>
            <span className="text-xs text-slate-500 tabular-nums">/ 100</span>
          </div>
          <p className="mt-1.5 text-xs text-slate-600 tabular-nums">
            {analysis.metrics.institutionsCount} institutions · {analysis.metrics.transitCount} transit nodes
          </p>
        </div>

        <div className="bg-white border border-slate-200 rounded-xl p-4">
          <div className="text-xs font-medium text-slate-500">Competition Headroom</div>
          <div className="mt-1.5 flex items-baseline justify-between gap-2">
            <span className="font-display text-3xl font-bold tabular-nums text-slate-900">
              {analysis.scores.competitionScore.toFixed(1)}
            </span>
            <span className="text-xs text-slate-500 tabular-nums">
              Intensity {analysis.scores.competitionIntensity.toFixed(0)}/100
            </span>
          </div>
          <p className="mt-1.5 text-xs text-slate-600 tabular-nums">
            {analysis.metrics.competitorCount} rivals · Nearest {formatDistance(analysis.metrics.nearestCompetitorM)}
          </p>
        </div>

        <div className="bg-white border border-slate-200 rounded-xl p-4">
          <div className="text-xs font-medium text-slate-500">Budget Suitability</div>
          <div className="mt-1.5 flex items-baseline justify-between gap-2">
            <span className="font-display text-3xl font-bold tabular-nums text-slate-900">
              {analysis.scores.budgetScore.toFixed(1)}
            </span>
            <span className="text-xs text-slate-500 tabular-nums">/ 100</span>
          </div>
          <p className="mt-1.5 text-xs text-slate-600">{analysis.metrics.budgetTier}</p>
        </div>
      </div>

      {/* Explainable Weighted Formula & Strategic Insights */}
      <div className="grid grid-cols-1 xl:grid-cols-12 gap-6">
        <section className="xl:col-span-7 bg-white border border-slate-200 rounded-xl p-5">
          <h2 className="font-display text-sm font-semibold text-slate-900">
            Explainable Weighted Scoring Formula
          </h2>
          <p className="text-xs text-slate-500 mt-0.5 mb-4">
            Transparent contribution of each spatial and financial factor to the final probability
          </p>

          <div className="space-y-4">
            {analysis.formulaBreakdown.map((item) => (
              <div key={item.factor} className="space-y-1.5">
                <div className="flex items-center justify-between gap-4 text-sm">
                  <div className="font-medium text-slate-900">
                    {item.factor}{' '}
                    <span className="text-xs font-normal text-slate-500 tabular-nums">
                      ({Math.round(item.weight * 100)}% weight)
                    </span>
                  </div>
                  <div className="font-mono text-xs font-medium text-slate-700 tabular-nums shrink-0">
                    {item.rawScore.toFixed(1)} &rarr; +{item.weightedPoints.toFixed(1)} pts
                  </div>
                </div>
                <div className="w-full h-2 bg-slate-100 rounded-full overflow-hidden">
                  <div
                    className="h-full bg-teal-700 rounded-full transition-all duration-300"
                    style={{ width: `${Math.min(100, Math.max(4, item.rawScore))}%` }}
                  />
                </div>
                <p className="text-xs text-slate-500">{item.detail}</p>
              </div>
            ))}
          </div>
        </section>

        <section className="xl:col-span-5 bg-white border border-slate-200 rounded-xl p-5">
          <h2 className="font-display text-sm font-semibold text-slate-900">
            Key Findings &amp; Demand Drivers
          </h2>
          <p className="text-xs text-slate-500 mt-0.5 mb-4">
            Actionable interpretation based on mapped local environment
          </p>

          <ul className="space-y-2.5 text-sm text-slate-700">
            {analysis.insights.map((insight, idx) => (
              <li key={idx} className="leading-relaxed pb-2.5 border-b border-slate-100 last:border-b-0 last:pb-0">
                {insight}
              </li>
            ))}
          </ul>

          {amenityBreakdown.length > 0 && (
            <div className="mt-4 pt-4 border-t border-slate-200">
              <div className="text-xs font-medium text-slate-500 mb-2">
                Mapped Demand Indicators ({analysis.metrics.totalAmenities} total)
              </div>
              <div className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-slate-700 tabular-nums">
                {amenityBreakdown.slice(0, 6).map((item) => (
                  <span key={item.category} className="capitalize">
                    {item.category}: <strong className="font-semibold">{item.count}</strong>
                  </span>
                ))}
              </div>
            </div>
          )}
        </section>
      </div>

      {/* Recommended Alternative Locations */}
      <section className="bg-white border border-slate-200 rounded-xl overflow-hidden">
        <div className="px-5 py-4 border-b border-slate-200">
          <h2 className="font-display text-sm font-semibold text-slate-900">
            Alternative Nearby Location Recommendations
          </h2>
          <p className="text-xs text-slate-500 mt-0.5">
            Adjacent sectors evaluated with the same scoring model; select a row to center the map
          </p>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse text-sm">
            <thead>
              <tr className="border-b border-slate-200 bg-slate-50 text-xs font-medium text-slate-500">
                <th className="py-2.5 px-4">Sector</th>
                <th className="py-2.5 px-4 text-right">Distance</th>
                <th className="py-2.5 px-4 text-right">Demand</th>
                <th className="py-2.5 px-4 text-right">Rivals</th>
                <th className="py-2.5 px-4 text-right">Success Prob.</th>
                <th className="py-2.5 px-4 text-right">Delta vs Target</th>
                <th className="py-2.5 px-4 text-right">Map</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-200">
              {analysis.alternatives.map((alt) => {
                const isGain = alt.deltaFromTarget > 0;
                return (
                  <tr key={alt.id} className="hover:bg-slate-50 transition-colors">
                    <td className="py-3 px-4">
                      <div className="font-medium text-slate-900">{alt.name}</div>
                      <div className="text-xs text-slate-500 mt-0.5">{alt.reason}</div>
                    </td>
                    <td className="py-3 px-4 text-right font-mono text-xs text-slate-600 tabular-nums whitespace-nowrap">
                      {formatDistance(alt.distanceFromTargetM)}
                    </td>
                    <td className="py-3 px-4 text-right font-mono text-xs text-slate-700 tabular-nums">
                      {alt.demandScore.toFixed(1)}
                    </td>
                    <td className="py-3 px-4 text-right font-mono text-xs text-slate-700 tabular-nums">
                      {alt.competitorCount}
                    </td>
                    <td className="py-3 px-4 text-right font-mono font-semibold text-slate-900 tabular-nums">
                      {alt.successProbability.toFixed(1)}%
                    </td>
                    <td
                      className={`py-3 px-4 text-right font-mono text-xs font-semibold tabular-nums whitespace-nowrap ${
                        isGain ? 'text-emerald-700' : 'text-slate-600'
                      }`}
                    >
                      {alt.deltaFromTarget >= 0 ? `+${alt.deltaFromTarget.toFixed(1)}%` : `${alt.deltaFromTarget.toFixed(1)}%`}
                    </td>
                    <td className="py-3 px-4 text-right">
                      <button
                        type="button"
                        onClick={() => onFocusPoint(alt.lat, alt.lon, alt.name)}
                        aria-label={`Locate ${alt.name} on map`}
                        className="inline-flex items-center gap-1 px-2.5 py-1.5 text-xs font-medium text-teal-800 hover:bg-teal-50 border border-slate-200 rounded-md transition-colors whitespace-nowrap"
                      >
                        <Navigation className="w-3.5 h-3.5" aria-hidden="true" />
                        <span>Focus</span>
                      </button>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </section>

      {/* Nearby Competitors & Demand Drivers Explorer */}
      <section className="bg-white border border-slate-200 rounded-xl overflow-hidden">
        <div className="px-5 py-4 border-b border-slate-200 flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-1 p-1 bg-slate-100 rounded-lg" role="tablist" aria-label="Mapped Points of Interest">
            <button
              type="button"
              role="tab"
              aria-selected={poiTab === 'competitors'}
              onClick={() => setPoiTab('competitors')}
              className={`px-3 py-1.5 text-xs font-medium rounded-md transition-colors whitespace-nowrap ${
                poiTab === 'competitors'
                  ? 'bg-white text-slate-900 shadow-xs'
                  : 'text-slate-600 hover:text-slate-900'
              }`}
            >
              Direct Competitors ({analysis.competitors.length})
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={poiTab === 'amenities'}
              onClick={() => setPoiTab('amenities')}
              className={`px-3 py-1.5 text-xs font-medium rounded-md transition-colors whitespace-nowrap ${
                poiTab === 'amenities'
                  ? 'bg-white text-slate-900 shadow-xs'
                  : 'text-slate-600 hover:text-slate-900'
              }`}
            >
              Demand Drivers ({analysis.amenities.length})
            </button>
          </div>

          <div className="w-full sm:w-64">
            <label htmlFor="poi-filter" className="sr-only">
              Filter mapped places
            </label>
            <input
              id="poi-filter"
              type="search"
              value={poiSearch}
              onChange={(e) => setPoiSearch(e.target.value)}
              placeholder="Filter by name or category..."
              className="w-full h-9 px-3 text-xs bg-white border border-slate-300 rounded-lg text-slate-900 placeholder:text-slate-400 focus:outline-none focus:ring-2 focus:ring-teal-600/20 focus:border-teal-700"
            />
          </div>
        </div>

        <div className="overflow-x-auto max-h-72 overflow-y-auto">
          <table className="w-full text-left border-collapse text-sm">
            <thead>
              <tr className="border-b border-slate-200 bg-slate-50 text-xs font-medium text-slate-500 sticky top-0">
                <th className="py-2.5 px-4">Name</th>
                <th className="py-2.5 px-4">Category</th>
                <th className="py-2.5 px-4 text-right">Distance</th>
                <th className="py-2.5 px-4 text-right">Coordinates</th>
                <th className="py-2.5 px-4 text-right">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-200">
              {poiTab === 'competitors' ? (
                filteredCompetitors.length === 0 ? (
                  <tr>
                    <td colSpan={5} className="py-8 px-4 text-center text-xs text-slate-500">
                      No direct competitors match your filter within {analysis.radiusM} m.
                    </td>
                  </tr>
                ) : (
                  filteredCompetitors.map((comp) => (
                    <tr key={comp.id} className="hover:bg-slate-50">
                      <td className="py-2.5 px-4 font-medium text-slate-900">{comp.name}</td>
                      <td className="py-2.5 px-4 text-xs text-slate-600 capitalize">{comp.category}</td>
                      <td className="py-2.5 px-4 text-right font-mono text-xs text-slate-600 tabular-nums">
                        {formatDistance(comp.distanceM)}
                      </td>
                      <td className="py-2.5 px-4 text-right font-mono text-xs text-slate-500 tabular-nums">
                        {comp.lat.toFixed(4)}, {comp.lon.toFixed(4)}
                      </td>
                      <td className="py-2.5 px-4 text-right">
                        <button
                          type="button"
                          onClick={() => onFocusPoint(comp.lat, comp.lon, comp.name)}
                          aria-label={`Locate ${comp.name} on map`}
                          className="inline-flex items-center gap-1 px-2 py-1 text-xs font-medium text-slate-700 hover:text-teal-800 hover:bg-slate-100 rounded transition-colors"
                        >
                          <MapPin className="w-3.5 h-3.5" aria-hidden="true" />
                          <span>Pin</span>
                        </button>
                      </td>
                    </tr>
                  ))
                )
              ) : filteredAmenities.length === 0 ? (
                <tr>
                  <td colSpan={5} className="py-8 px-4 text-center text-xs text-slate-500">
                    No demand indicators match your filter.
                  </td>
                </tr>
              ) : (
                filteredAmenities.map((amen) => (
                  <tr key={amen.id} className="hover:bg-slate-50">
                    <td className="py-2.5 px-4 font-medium text-slate-900">{amen.name}</td>
                    <td className="py-2.5 px-4 text-xs text-slate-600 capitalize">{amen.category}</td>
                    <td className="py-2.5 px-4 text-right font-mono text-xs text-slate-600 tabular-nums">
                      {formatDistance(amen.distanceM)}
                    </td>
                    <td className="py-2.5 px-4 text-right font-mono text-xs text-slate-500 tabular-nums">
                      {amen.lat.toFixed(4)}, {amen.lon.toFixed(4)}
                    </td>
                    <td className="py-2.5 px-4 text-right">
                      <button
                        type="button"
                        onClick={() => onFocusPoint(amen.lat, amen.lon, amen.name)}
                        aria-label={`Locate ${amen.name} on map`}
                        className="inline-flex items-center gap-1 px-2 py-1 text-xs font-medium text-slate-700 hover:text-teal-800 hover:bg-slate-100 rounded transition-colors"
                      >
                        <MapPin className="w-3.5 h-3.5" aria-hidden="true" />
                        <span>Pin</span>
                      </button>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}
