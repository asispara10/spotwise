import { type FormEvent } from 'react';
import { MapPin, Search } from 'lucide-react';
import type {
  AnalysisInput,
  AnalysisPreset,
  BusinessTypeOption,
  CurrencyCode,
  CustomerGroupOption,
} from '../types/spotwise';
import type { FormValidationErrors } from '../utils/scoringSummary';

interface AnalysisFormProps {
  value: AnalysisInput;
  onChange: (next: AnalysisInput) => void;
  onSubmit: () => void;
  onSelectPreset: (preset: AnalysisPreset) => void;
  errors: FormValidationErrors;
  businessTypes: BusinessTypeOption[];
  customerGroups: CustomerGroupOption[];
  currencies: CurrencyCode[];
  presets: AnalysisPreset[];
  isAnalyzing: boolean;
}

const RADIUS_OPTIONS = [500, 1000, 1500, 2000];

export function AnalysisForm({
  value,
  onChange,
  onSubmit,
  onSelectPreset,
  errors,
  businessTypes,
  customerGroups,
  currencies,
  presets,
  isAnalyzing,
}: AnalysisFormProps) {
  const handleFormSubmit = (e: FormEvent) => {
    e.preventDefault();
    onSubmit();
  };

  return (
    <aside className="w-full lg:w-[360px] shrink-0 bg-white border border-slate-200 rounded-xl p-5 self-start">
      <div className="mb-5">
        <h2 className="font-display text-base font-semibold text-slate-900">
          Site Analysis Parameters
        </h2>
        <p className="text-xs text-slate-500 mt-1">
          Configure business sector, target location, capital budget, and audience to score market potential.
        </p>
      </div>

      <form onSubmit={handleFormSubmit} noValidate className="space-y-4">
        <div>
          <label htmlFor="business-type" className="block text-xs font-medium text-slate-700 mb-1.5">
            Business Type
          </label>
          <select
            id="business-type"
            value={value.businessType}
            onChange={(e) => onChange({ ...value, businessType: e.target.value })}
            className="w-full h-10 px-3 text-sm bg-white border border-slate-300 rounded-lg text-slate-900 focus:outline-none focus:ring-2 focus:ring-teal-600/20 focus:border-teal-700"
          >
            {businessTypes.map((biz) => (
              <option key={biz.id} value={biz.id}>
                {biz.label}
              </option>
            ))}
          </select>
          {errors.businessType && (
            <p role="alert" className="text-xs text-rose-600 mt-1">
              {errors.businessType}
            </p>
          )}
        </div>

        <div>
          <label htmlFor="target-area" className="block text-xs font-medium text-slate-700 mb-1.5">
            Target City or Area
          </label>
          <div className="relative">
            <MapPin
              className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none"
              aria-hidden="true"
            />
            <input
              id="target-area"
              type="text"
              value={value.targetArea}
              onChange={(e) => onChange({ ...value, targetArea: e.target.value })}
              placeholder="e.g., Thamel, Kathmandu"
              aria-invalid={Boolean(errors.targetArea)}
              className={`w-full h-10 pl-9 pr-3 text-sm bg-white border rounded-lg text-slate-900 placeholder:text-slate-400 focus:outline-none focus:ring-2 focus:ring-teal-600/20 focus:border-teal-700 ${
                errors.targetArea ? 'border-rose-400' : 'border-slate-300'
              }`}
            />
          </div>
          {errors.targetArea && (
            <p role="alert" className="text-xs text-rose-600 mt-1">
              {errors.targetArea}
            </p>
          )}
        </div>

        <div>
          <span className="block text-xs font-medium text-slate-700 mb-1.5">
            Search Radius
          </span>
          <div className="grid grid-cols-4 gap-1 p-1 bg-slate-100 rounded-lg" role="group" aria-label="Search Radius">
            {RADIUS_OPTIONS.map((r) => {
              const selected = value.radiusM === r;
              return (
                <button
                  key={r}
                  type="button"
                  onClick={() => onChange({ ...value, radiusM: r })}
                  aria-pressed={selected}
                  className={`py-1.5 text-xs rounded-md transition-colors tabular-nums whitespace-nowrap ${
                    selected
                      ? 'bg-white text-teal-800 font-semibold border border-slate-300 shadow-xs'
                      : 'text-slate-600 font-medium border border-transparent hover:text-slate-900'
                  }`}
                >
                  {r >= 1000 ? `${(r / 1000).toFixed(1)} km` : `${r} m`}
                </button>
              );
            })}
          </div>
          {errors.radiusM && (
            <p role="alert" className="text-xs text-rose-600 mt-1">
              {errors.radiusM}
            </p>
          )}
        </div>

        <div>
          <label htmlFor="startup-budget" className="block text-xs font-medium text-slate-700 mb-1.5">
            Estimated Startup Budget
          </label>
          <div className="flex gap-2">
            <select
              aria-label="Currency"
              value={value.currency}
              onChange={(e) => onChange({ ...value, currency: e.target.value as CurrencyCode })}
              className="w-24 h-10 px-2.5 text-sm font-medium bg-white border border-slate-300 rounded-lg text-slate-900 focus:outline-none focus:ring-2 focus:ring-teal-600/20 focus:border-teal-700"
            >
              {currencies.map((cur) => (
                <option key={cur} value={cur}>
                  {cur}
                </option>
              ))}
            </select>
            <input
              id="startup-budget"
              type="number"
              min={1}
              step={50000}
              value={Number.isNaN(value.budget) ? '' : value.budget}
              onChange={(e) =>
                onChange({
                  ...value,
                  budget: e.target.value === '' ? 0 : Number(e.target.value),
                })
              }
              aria-invalid={Boolean(errors.budget)}
              className={`flex-1 min-w-0 h-10 px-3 text-sm tabular-nums bg-white border rounded-lg text-slate-900 focus:outline-none focus:ring-2 focus:ring-teal-600/20 focus:border-teal-700 ${
                errors.budget ? 'border-rose-400' : 'border-slate-300'
              }`}
            />
          </div>
          {errors.budget && (
            <p role="alert" className="text-xs text-rose-600 mt-1">
              {errors.budget}
            </p>
          )}
        </div>

        <div>
          <label htmlFor="target-customer" className="block text-xs font-medium text-slate-700 mb-1.5">
            Target Customer Group
          </label>
          <select
            id="target-customer"
            value={value.targetCustomer}
            onChange={(e) => onChange({ ...value, targetCustomer: e.target.value })}
            className="w-full h-10 px-3 text-sm bg-white border border-slate-300 rounded-lg text-slate-900 focus:outline-none focus:ring-2 focus:ring-teal-600/20 focus:border-teal-700"
          >
            {customerGroups.map((group) => (
              <option key={group.id} value={group.id}>
                {group.label}
              </option>
            ))}
          </select>
          {errors.targetCustomer && (
            <p role="alert" className="text-xs text-rose-600 mt-1">
              {errors.targetCustomer}
            </p>
          )}
        </div>

        <button
          type="submit"
          disabled={isAnalyzing}
          className="w-full h-11 inline-flex items-center justify-center gap-2 px-4 py-2 text-sm font-semibold text-white bg-teal-700 hover:bg-teal-800 disabled:opacity-65 rounded-lg transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal-700"
        >
          <Search className="w-4 h-4" aria-hidden="true" />
          <span>{isAnalyzing ? 'Analyzing Location...' : 'Analyze Location'}</span>
        </button>
      </form>

      {presets.length > 0 && (
        <div className="mt-6 pt-5 border-t border-slate-200">
          <h3 className="text-xs font-medium text-slate-500 mb-2.5">
            Quick Location Presets
          </h3>
          <div className="space-y-1.5">
            {presets.map((preset) => (
              <button
                key={preset.label}
                type="button"
                onClick={() => onSelectPreset(preset)}
                className="w-full text-left px-3 py-2 text-xs text-slate-700 hover:text-slate-900 bg-slate-50 hover:bg-slate-100 border border-slate-200 rounded-lg transition-colors truncate"
              >
                {preset.label}
              </button>
            ))}
          </div>
        </div>
      )}
    </aside>
  );
}
