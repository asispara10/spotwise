import { useCallback, useEffect, useState } from 'react';
import { AnalysisForm } from './components/AnalysisForm';
import { HistoryView } from './components/HistoryView';
import { LocationMap } from './components/LocationMap';
import { MethodologyView } from './components/MethodologyView';
import { ScoreDashboard } from './components/ScoreDashboard';
import { TopBar, type ActiveTab } from './components/TopBar';
import type {
  AnalysisInput,
  AnalysisPreset,
  AnalysisResult,
  HistorySummaryItem,
  SpotWiseMetadata,
} from './types/spotwise';
import {
  hasValidationErrors,
  validateAnalysisInput,
  type FormValidationErrors,
} from './utils/scoringSummary';

const FALLBACK_METADATA: SpotWiseMetadata = {
  businessTypes: [
    { id: 'cafe', label: 'Coffee Shop / Cafe', minBudgetNpr: 800000, optimalBudgetNpr: 2200000 },
    { id: 'restaurant', label: 'Restaurant / Bistro', minBudgetNpr: 1200000, optimalBudgetNpr: 3500000 },
    { id: 'pharmacy', label: 'Pharmacy / Medical Store', minBudgetNpr: 1000000, optimalBudgetNpr: 2500000 },
    { id: 'grocery', label: 'Grocery / Minimart', minBudgetNpr: 900000, optimalBudgetNpr: 2400000 },
    { id: 'bakery', label: 'Bakery / Patisserie', minBudgetNpr: 700000, optimalBudgetNpr: 1800000 },
    { id: 'bookstore', label: 'Bookstore & Stationery', minBudgetNpr: 600000, optimalBudgetNpr: 1600000 },
    { id: 'gym', label: 'Fitness Studio / Gym', minBudgetNpr: 1500000, optimalBudgetNpr: 4000000 },
    { id: 'clothing', label: 'Apparel & Clothing Boutique', minBudgetNpr: 1100000, optimalBudgetNpr: 3000000 },
    { id: 'electronics', label: 'Tech & Electronics Store', minBudgetNpr: 1400000, optimalBudgetNpr: 3800000 },
    { id: 'salon', label: 'Salon & Wellness Studio', minBudgetNpr: 650000, optimalBudgetNpr: 1750000 },
    { id: 'coworking', label: 'Co-working & Study Lounge', minBudgetNpr: 1600000, optimalBudgetNpr: 4200000 },
  ],
  customerGroups: [
    { id: 'mixed', label: 'Mixed / General Public' },
    { id: 'students', label: 'Students & Youth' },
    { id: 'professionals', label: 'Office Commuters & Professionals' },
    { id: 'families', label: 'Local Families & Residents' },
    { id: 'tourists', label: 'Tourists & Visitors' },
  ],
  currencies: ['NPR', 'USD', 'MYR'],
  presets: [
    {
      label: 'Thamel, Kathmandu — Coffee Shop',
      businessType: 'cafe',
      targetArea: 'Thamel, Kathmandu',
      radiusM: 1000,
      budget: 1800000,
      currency: 'NPR',
      targetCustomer: 'tourists',
    },
    {
      label: 'Jawalakhel, Lalitpur — Pharmacy',
      businessType: 'pharmacy',
      targetArea: 'Jawalakhel, Lalitpur',
      radiusM: 1000,
      budget: 2000000,
      currency: 'NPR',
      targetCustomer: 'families',
    },
  ],
};

const INITIAL_FORM: AnalysisInput = {
  businessType: 'cafe',
  targetArea: 'Thamel, Kathmandu',
  radiusM: 1000,
  budget: 1800000,
  currency: 'NPR',
  targetCustomer: 'tourists',
};

export default function App() {
  const [activeTab, setActiveTab] = useState<ActiveTab>('analyzer');
  const [metadata, setMetadata] = useState<SpotWiseMetadata>(FALLBACK_METADATA);
  const [formInput, setFormInput] = useState<AnalysisInput>(INITIAL_FORM);
  const [formErrors, setFormErrors] = useState<FormValidationErrors>({});

  const [analysis, setAnalysis] = useState<AnalysisResult | null>(null);
  const [focusedPoint, setFocusedPoint] = useState<{ lat: number; lon: number; label: string } | null>(null);

  const [isAnalyzing, setIsAnalyzing] = useState(false);
  const [apiError, setApiError] = useState<string | null>(null);
  const [isExportingPdf, setIsExportingPdf] = useState(false);

  const [historyItems, setHistoryItems] = useState<HistorySummaryItem[]>([]);
  const [isLoadingHistory, setIsLoadingHistory] = useState(false);

  const fetchHistory = useCallback(async () => {
    setIsLoadingHistory(true);
    try {
      const res = await fetch('/api/analyses');
      if (res.ok) {
        const data = (await res.json()) as { items?: HistorySummaryItem[] };
        setHistoryItems(data.items ?? []);
      }
    } catch {
      // Handled gracefully
    } finally {
      setIsLoadingHistory(false);
    }
  }, []);

  const runAnalysis = useCallback(
    async (inputToRun: AnalysisInput) => {
      const errors = validateAnalysisInput(inputToRun);
      setFormErrors(errors);
      if (hasValidationErrors(errors)) {
        return;
      }

      setIsAnalyzing(true);
      setApiError(null);
      try {
        const res = await fetch('/api/analyze', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(inputToRun),
        });
        const body = (await res.json()) as AnalysisResult & {
          error?: string;
          fieldErrors?: FormValidationErrors;
        };
        if (!res.ok) {
          if (body.fieldErrors) {
            setFormErrors(body.fieldErrors);
          }
          throw new Error(body.error || 'Failed to analyze location.');
        }
        setAnalysis(body);
        setFocusedPoint({
          lat: body.coordinates.lat,
          lon: body.coordinates.lon,
          label: body.targetArea,
        });
        setActiveTab('analyzer');
        void fetchHistory();
      } catch (err) {
        setApiError(err instanceof Error ? err.message : 'Unable to complete analysis.');
      } finally {
        setIsAnalyzing(false);
      }
    },
    [fetchHistory]
  );

  useEffect(() => {
    let active = true;
    fetch('/api/metadata')
      .then((res) => (res.ok ? res.json() : null))
      .then((data: SpotWiseMetadata | null) => {
        if (active && data && data.businessTypes?.length) {
          setMetadata(data);
        }
      })
      .catch(() => {});

    void fetchHistory();

    const params = new URLSearchParams(window.location.search);
    if (params.get('autostart') === '1') {
      void runAnalysis(INITIAL_FORM);
    }

    return () => {
      active = false;
    };
  }, [fetchHistory, runAnalysis]);

  const handleSelectPreset = (preset: AnalysisPreset) => {
    const next: AnalysisInput = {
      businessType: preset.businessType,
      targetArea: preset.targetArea,
      radiusM: preset.radiusM,
      budget: preset.budget,
      currency: preset.currency,
      targetCustomer: preset.targetCustomer,
    };
    setFormInput(next);
    setFormErrors({});
    void runAnalysis(next);
  };

  const handleLoadHistoryItem = async (id: string) => {
    setIsAnalyzing(true);
    setApiError(null);
    try {
      const res = await fetch(`/api/analyses/${encodeURIComponent(id)}`);
      if (!res.ok) {
        throw new Error('Could not load saved analysis.');
      }
      const loaded = (await res.json()) as AnalysisResult;
      setAnalysis(loaded);
      setFormInput({
        businessType: loaded.businessType,
        targetArea: loaded.targetArea,
        radiusM: loaded.radiusM,
        budget: loaded.budget,
        currency: loaded.currency,
        targetCustomer: loaded.targetCustomer,
      });
      setFocusedPoint({
        lat: loaded.coordinates.lat,
        lon: loaded.coordinates.lon,
        label: loaded.targetArea,
      });
      setActiveTab('analyzer');
    } catch (err) {
      setApiError(err instanceof Error ? err.message : 'Failed to load analysis.');
    } finally {
      setIsAnalyzing(false);
    }
  };

  const handleDeleteHistoryItem = async (id: string) => {
    try {
      const res = await fetch(`/api/analyses/${encodeURIComponent(id)}`, {
        method: 'DELETE',
      });
      if (res.ok) {
        setHistoryItems((prev) => prev.filter((item) => item.id !== id));
        if (analysis?.id === id) {
          setAnalysis(null);
        }
      }
    } catch {
      // Ignore network hiccup
    }
  };

  const handleDownloadPdf = async (reportId: string) => {
    setIsExportingPdf(true);
    setApiError(null);
    try {
      const res = await fetch(`/api/reports/${encodeURIComponent(reportId)}/pdf`);
      if (!res.ok) {
        throw new Error('Failed to generate PDF report.');
      }
      const blob = await res.blob();
      const url = URL.createObjectURL(blob);
      const link = document.createElement('a');
      link.href = url;
      link.download = `SpotWise_Report_${reportId.slice(0, 8)}.pdf`;
      document.body.appendChild(link);
      link.click();
      link.remove();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch (err) {
      setApiError(err instanceof Error ? err.message : 'Failed to download PDF.');
    } finally {
      setIsExportingPdf(false);
    }
  };

  return (
    <div className="min-h-screen flex flex-col bg-slate-50 text-slate-900">
      <TopBar
        activeTab={activeTab}
        onSelectTab={(tab) => {
          setActiveTab(tab);
          if (tab === 'history') {
            void fetchHistory();
          }
        }}
        hasActiveAnalysis={Boolean(analysis)}
        onExportPdf={() => {
          if (analysis) void handleDownloadPdf(analysis.id);
        }}
        onQuickStart={() => void runAnalysis(formInput)}
        isExportingPdf={isExportingPdf}
      />

      <main className="flex-1">
        {activeTab === 'analyzer' && (
          <div className="max-w-[1440px] mx-auto px-4 sm:px-6 py-6 flex flex-col lg:flex-row items-start gap-6">
            <AnalysisForm
              value={formInput}
              onChange={(next) => {
                setFormInput(next);
                if (Object.keys(formErrors).length > 0) {
                  setFormErrors(validateAnalysisInput(next));
                }
              }}
              onSubmit={() => void runAnalysis(formInput)}
              onSelectPreset={handleSelectPreset}
              errors={formErrors}
              businessTypes={metadata.businessTypes}
              customerGroups={metadata.customerGroups}
              currencies={metadata.currencies}
              presets={metadata.presets}
              isAnalyzing={isAnalyzing}
            />

            <div className="flex-1 min-w-0 w-full space-y-6">
              {apiError && (
                <div
                  role="alert"
                  className="bg-rose-50 border border-rose-200 text-rose-800 rounded-xl px-4 py-3 text-sm"
                >
                  {apiError}
                </div>
              )}

              <LocationMap analysis={analysis} focusedPoint={focusedPoint} />

              {isAnalyzing ? (
                <div className="space-y-4" aria-busy="true" aria-label="Loading analysis results">
                  <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4">
                    {[1, 2, 3, 4].map((idx) => (
                      <div key={idx} className="h-28 bg-white border border-slate-200 rounded-xl p-4 animate-pulse" />
                    ))}
                  </div>
                  <div className="h-56 bg-white border border-slate-200 rounded-xl animate-pulse" />
                </div>
              ) : analysis ? (
                <ScoreDashboard
                  analysis={analysis}
                  onFocusPoint={(lat, lon, label) => setFocusedPoint({ lat, lon, label })}
                  onExportPdf={() => void handleDownloadPdf(analysis.id)}
                  isExportingPdf={isExportingPdf}
                />
              ) : (
                <section className="bg-white border border-slate-200 rounded-xl p-6 sm:p-8">
                  <h1 className="font-display text-xl font-bold text-slate-900">
                    Evaluate a Business Location Before Investing
                  </h1>
                  <p className="text-sm text-slate-600 mt-2 max-w-2xl leading-relaxed">
                    Enter your business category, target city or neighborhood, estimated capital, and target customer group on the left. SpotWise queries OpenStreetMap data via its Python scoring engine to compute Demand Score, Competition Headroom, Success Probability, alternative nearby zones, and a downloadable PDF report.
                  </p>
                  <div className="mt-5 flex flex-wrap items-center gap-3">
                    <button
                      type="button"
                      onClick={() => void runAnalysis(formInput)}
                      className="px-4 py-2 text-sm font-semibold text-white bg-teal-700 hover:bg-teal-800 rounded-lg transition-colors"
                    >
                      {formInput.targetArea.trim()
                        ? `Run Analysis for ${formInput.targetArea.trim()}`
                        : 'Run Location Analysis'}
                    </button>
                    {historyItems.length > 0 && (
                      <button
                        type="button"
                        onClick={() => setActiveTab('history')}
                        className="px-4 py-2 text-sm font-medium text-slate-700 hover:text-slate-900 bg-white border border-slate-300 hover:bg-slate-50 rounded-lg transition-colors"
                      >
                        View {historyItems.length} Saved {historyItems.length === 1 ? 'Analysis' : 'Analyses'}
                      </button>
                    )}
                  </div>
                </section>
              )}
            </div>
          </div>
        )}

        {activeTab === 'history' && (
          <HistoryView
            items={historyItems}
            businessTypes={metadata.businessTypes}
            isLoading={isLoadingHistory}
            onLoadAnalysis={(id) => void handleLoadHistoryItem(id)}
            onDeleteAnalysis={(id) => void handleDeleteHistoryItem(id)}
            onDownloadPdf={(id) => void handleDownloadPdf(id)}
            onGoToAnalyzer={() => setActiveTab('analyzer')}
          />
        )}

        {activeTab === 'methodology' && (
          <MethodologyView onGoToAnalyzer={() => setActiveTab('analyzer')} />
        )}
      </main>

      <footer className="border-t border-slate-200 bg-white mt-12">
        <div className="max-w-[1440px] mx-auto px-4 sm:px-6 py-4 flex flex-wrap items-center justify-between gap-2 text-xs text-slate-500">
          <span>SpotWise — AI-Assisted Business Location &amp; Market Opportunity Analysis System</span>
          <span>OpenStreetMap Overpass Data · SQLite Persistence · PDF Reporting</span>
        </div>
      </footer>
    </div>
  );
}
