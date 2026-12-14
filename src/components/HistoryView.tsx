import { useState } from 'react';
import { FileDown, FolderOpen, Trash2 } from 'lucide-react';
import type { BusinessTypeOption, HistorySummaryItem } from '../types/spotwise';
import { filterHistoryItems, formatCurrency, getVerdictTone } from '../utils/scoringSummary';

interface HistoryViewProps {
  items: HistorySummaryItem[];
  businessTypes: BusinessTypeOption[];
  isLoading: boolean;
  onLoadAnalysis: (id: string) => void;
  onDeleteAnalysis: (id: string) => void;
  onDownloadPdf: (id: string) => void;
  onGoToAnalyzer: () => void;
}

export function HistoryView({
  items,
  businessTypes,
  isLoading,
  onLoadAnalysis,
  onDeleteAnalysis,
  onDownloadPdf,
  onGoToAnalyzer,
}: HistoryViewProps) {
  const [search, setSearch] = useState('');
  const [bizFilter, setBizFilter] = useState('all');

  const filtered = filterHistoryItems(items, search, bizFilter);

  return (
    <section className="max-w-[1440px] mx-auto px-4 sm:px-6 py-8 space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="font-display text-2xl font-bold text-slate-900">
            Saved Location Analyses
          </h1>
          <p className="text-sm text-slate-500 mt-1">
            Persistent SQLite history of evaluated business sites, scores, and downloadable PDF reports.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-3">
          <div>
            <label htmlFor="history-search" className="sr-only">
              Search saved analyses
            </label>
            <input
              id="history-search"
              type="search"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search city or business..."
              className="h-10 w-60 px-3 text-sm bg-white border border-slate-300 rounded-lg text-slate-900 placeholder:text-slate-400 focus:outline-none focus:ring-2 focus:ring-teal-600/20 focus:border-teal-700"
            />
          </div>

          <div>
            <label htmlFor="history-biz-filter" className="sr-only">
              Filter by business type
            </label>
            <select
              id="history-biz-filter"
              value={bizFilter}
              onChange={(e) => setBizFilter(e.target.value)}
              className="h-10 px-3 text-sm bg-white border border-slate-300 rounded-lg text-slate-900 focus:outline-none focus:ring-2 focus:ring-teal-600/20 focus:border-teal-700"
            >
              <option value="all">All Sectors</option>
              {businessTypes.map((b) => (
                <option key={b.id} value={b.id}>
                  {b.label}
                </option>
              ))}
            </select>
          </div>
        </div>
      </div>

      <div className="bg-white border border-slate-200 rounded-xl overflow-hidden">
        {isLoading ? (
          <div className="p-6 space-y-3" aria-busy="true">
            {[1, 2, 3].map((row) => (
              <div key={row} className="h-11 bg-slate-100 rounded-lg animate-pulse" />
            ))}
          </div>
        ) : filtered.length === 0 ? (
          <div className="py-14 px-6 text-center max-w-md mx-auto">
            <h2 className="font-display text-base font-semibold text-slate-900">
              {items.length === 0 ? 'No saved analyses yet' : 'No matching analyses found'}
            </h2>
            <p className="text-sm text-slate-500 mt-1.5">
              {items.length === 0
                ? 'Run your first location evaluation in the Analyzer workspace to persist results and generate PDF reports.'
                : 'Try clearing your search term or sector filter to view all saved evaluations.'}
            </p>
            <button
              type="button"
              onClick={items.length === 0 ? onGoToAnalyzer : () => { setSearch(''); setBizFilter('all'); }}
              className="mt-4 inline-flex items-center px-4 py-2 text-sm font-medium text-white bg-teal-700 hover:bg-teal-800 rounded-lg transition-colors"
            >
              {items.length === 0 ? 'Go to Analyzer' : 'Reset Filters'}
            </button>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left border-collapse text-sm">
              <thead>
                <tr className="border-b border-slate-200 bg-slate-50 text-xs font-medium text-slate-500">
                  <th className="py-3 px-4">Target Area &amp; Business</th>
                  <th className="py-3 px-4 text-right">Budget</th>
                  <th className="py-3 px-4 text-right">Demand</th>
                  <th className="py-3 px-4 text-right">Competition</th>
                  <th className="py-3 px-4 text-right">Success Prob.</th>
                  <th className="py-3 px-4">Saved Date</th>
                  <th className="py-3 px-4 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-200">
                {filtered.map((item) => {
                  const tone = getVerdictTone(item.scores.successProbability);
                  return (
                    <tr key={item.id} className="hover:bg-slate-50 transition-colors">
                      <td className="py-3.5 px-4">
                        <div className="font-medium text-slate-900">{item.targetArea}</div>
                        <div className="text-xs text-slate-500 mt-0.5">
                          {item.businessLabel} · {item.radiusM} m · {item.verdict}
                        </div>
                      </td>
                      <td className="py-3.5 px-4 text-right font-mono text-xs text-slate-700 tabular-nums whitespace-nowrap">
                        {formatCurrency(item.budget, item.currency)}
                      </td>
                      <td className="py-3.5 px-4 text-right font-mono text-xs text-slate-700 tabular-nums">
                        {item.scores.demandScore.toFixed(1)}
                      </td>
                      <td className="py-3.5 px-4 text-right font-mono text-xs text-slate-700 tabular-nums">
                        {item.scores.competitionScore.toFixed(1)}
                      </td>
                      <td className={`py-3.5 px-4 text-right font-mono font-semibold tabular-nums ${tone.textClass}`}>
                        {item.scores.successProbability.toFixed(1)}%
                      </td>
                      <td className="py-3.5 px-4 text-xs text-slate-500 tabular-nums whitespace-nowrap">
                        {new Date(item.createdAt).toLocaleDateString('en-US', {
                          year: 'numeric',
                          month: 'short',
                          day: 'numeric',
                        })}
                      </td>
                      <td className="py-3.5 px-4 text-right whitespace-nowrap">
                        <div className="inline-flex items-center justify-end gap-1.5">
                          <button
                            type="button"
                            onClick={() => onLoadAnalysis(item.id)}
                            aria-label={`Load analysis for ${item.targetArea}`}
                            className="inline-flex items-center gap-1 px-2.5 py-1.5 text-xs font-medium text-slate-800 hover:bg-slate-100 border border-slate-200 rounded-md transition-colors"
                          >
                            <FolderOpen className="w-3.5 h-3.5 text-teal-700" aria-hidden="true" />
                            <span>Open</span>
                          </button>
                          <button
                            type="button"
                            onClick={() => onDownloadPdf(item.id)}
                            aria-label={`Download PDF report for ${item.targetArea}`}
                            className="inline-flex items-center gap-1 px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-100 border border-slate-200 rounded-md transition-colors"
                          >
                            <FileDown className="w-3.5 h-3.5" aria-hidden="true" />
                            <span>PDF</span>
                          </button>
                          <button
                            type="button"
                            onClick={() => onDeleteAnalysis(item.id)}
                            aria-label={`Delete analysis for ${item.targetArea}`}
                            className="inline-flex items-center p-1.5 text-xs text-slate-500 hover:text-rose-700 hover:bg-rose-50 border border-slate-200 rounded-md transition-colors"
                          >
                            <Trash2 className="w-3.5 h-3.5" aria-hidden="true" />
                          </button>
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </section>
  );
}
