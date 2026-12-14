interface MethodologyViewProps {
  onGoToAnalyzer: () => void;
}

export function MethodologyView({ onGoToAnalyzer }: MethodologyViewProps) {
  const steps = [
    {
      index: '01.',
      title: 'OpenStreetMap Geolocation & Overpass Query',
      body: 'Target city or neighborhood queries are resolved to latitude and longitude coordinates via OpenStreetMap Nominatim. The Python backend then queries the Overpass API around that coordinate to gather live competitors, schools, universities, hospitals, transit stops, offices, and commercial clusters.',
    },
    {
      index: '02.',
      title: 'Demand & Customer Affinity Estimation',
      body: 'Each nearby institution and transit node is weighted by Haversine distance decay and aligned against your selected Target Customer Group (such as Students, Office Commuters, Families, or Tourists) and area density to yield a normalized Demand Score (0–100).',
    },
    {
      index: '03.',
      title: 'Competition Intensity & Headroom Analysis',
      body: 'Direct competitors within the search radius are counted and measured by proximity. High clustering near the target coordinate elevates Competitive Intensity, while Competition Headroom rewards viable demand validation without severe oversaturation.',
    },
    {
      index: '04.',
      title: 'Transparent Weighted Success Probability',
      body: 'Instead of opaque black-box predictions, SpotWise computes Success Probability using an explainable weighted model: 40% Market Demand + 30% Competition Headroom + 15% Budget Suitability + 15% Sector Trend & Audience Fit.',
    },
    {
      index: '05.',
      title: 'Alternative Nearby Sector Recommendation',
      body: 'SpotWise scans eight surrounding directional sectors around your target point using the same spatial scoring logic and highlights higher-scoring nearby zones alongside score deltas, rival counts, and map coordinates.',
    },
  ];

  return (
    <section className="max-w-4xl mx-auto px-4 sm:px-6 py-8 space-y-8">
      <div className="flex flex-wrap items-start justify-between gap-4 border-b border-slate-200 pb-6">
        <div>
          <h1 className="font-display text-2xl font-bold text-slate-900">
            SpotWise Scoring Methodology
          </h1>
          <p className="text-sm text-slate-600 mt-1.5 max-w-2xl">
            Explainable location decision support combining OpenStreetMap Overpass geospatial data, Python spatial analytics, SQLite persistence, and downloadable PDF reporting.
          </p>
        </div>
        <button
          type="button"
          onClick={onGoToAnalyzer}
          className="px-4 py-2 text-sm font-medium text-white bg-teal-700 hover:bg-teal-800 rounded-lg transition-colors whitespace-nowrap shrink-0"
        >
          Open Analyzer
        </button>
      </div>

      <div className="space-y-4">
        {steps.map((step) => (
          <article key={step.index} className="bg-white border border-slate-200 rounded-xl p-5">
            <h2 className="font-display text-base font-semibold text-slate-900">
              <span className="text-teal-700 font-mono mr-2">{step.index}</span>{' '}
              {step.title}
            </h2>
            <p className="text-sm text-slate-600 leading-relaxed mt-2">{step.body}</p>
          </article>
        ))}
      </div>

      <div className="bg-white border border-slate-200 rounded-xl p-5">
        <h2 className="font-display text-sm font-semibold text-slate-900 mb-3">
          Weighted Formula Reference
        </h2>
        <div className="font-mono text-xs sm:text-sm bg-slate-50 border border-slate-200 rounded-lg p-4 text-slate-800 overflow-x-auto">
          Success Probability = (0.40 &times; Demand) + (0.30 &times; Competition Headroom) + (0.15 &times; Budget Suitability) + (0.15 &times; Sector Trend)
        </div>
        <div className="mt-4 grid grid-cols-1 sm:grid-cols-3 gap-4 text-xs text-slate-600">
          <div>
            <strong className="text-emerald-700">72% – 100%: High Potential</strong>
            <p className="mt-0.5">Strong demand indicators, healthy headroom, and viable capital fit.</p>
          </div>
          <div>
            <strong className="text-amber-700">54% – 71.9%: Moderate Potential</strong>
            <p className="mt-0.5">Viable site with manageable competition or budget optimization needed.</p>
          </div>
          <div>
            <strong className="text-rose-700">Below 54%: High Risk / Saturated</strong>
            <p className="mt-0.5">Oversaturated market or low mapped foot-traffic indicators.</p>
          </div>
        </div>
      </div>
    </section>
  );
}
