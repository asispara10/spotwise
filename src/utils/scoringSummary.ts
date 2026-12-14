import type {
  AnalysisInput,
  CurrencyCode,
  HistorySummaryItem,
  PoiAmenity,
  PoiCompetitor,
} from '../types/spotwise';

export interface FormValidationErrors {
  businessType?: string;
  targetArea?: string;
  radiusM?: string;
  budget?: string;
  targetCustomer?: string;
}

export function validateAnalysisInput(input: AnalysisInput): FormValidationErrors {
  const errors: FormValidationErrors = {};

  if (!input.businessType || !input.businessType.trim()) {
    errors.businessType = 'Please choose a business type.';
  }

  const area = input.targetArea.trim();
  if (area.length < 2) {
    errors.targetArea = 'Enter a city, district, or neighborhood (at least 2 characters).';
  }

  if (!Number.isFinite(input.radiusM) || input.radiusM < 250 || input.radiusM > 5000) {
    errors.radiusM = 'Search radius must be between 250 m and 5,000 m.';
  }

  if (!Number.isFinite(input.budget) || input.budget <= 0) {
    errors.budget = 'Enter a positive startup budget greater than zero.';
  }

  if (!input.targetCustomer || !input.targetCustomer.trim()) {
    errors.targetCustomer = 'Please select a target customer group.';
  }

  return errors;
}

export function hasValidationErrors(errors: FormValidationErrors): boolean {
  return Object.keys(errors).length > 0;
}

export function formatCurrency(amount: number, currency: CurrencyCode): string {
  if (!Number.isFinite(amount)) return `${currency} 0`;
  const rounded = Math.round(amount);
  return `${currency} ${rounded.toLocaleString('en-US')}`;
}

export function formatDistance(meters: number | null): string {
  if (meters === null || !Number.isFinite(meters)) return 'N/A';
  if (meters >= 1000) {
    return `${(meters / 1000).toFixed(2)} km`;
  }
  return `${Math.round(meters)} m`;
}

export interface VerdictTone {
  label: string;
  textClass: string;
  surfaceClass: string;
  barClass: string;
}

export function getVerdictTone(probability: number): VerdictTone {
  if (probability >= 72) {
    return {
      label: 'High Potential',
      textClass: 'text-emerald-700',
      surfaceClass: 'bg-emerald-50 border-emerald-200',
      barClass: 'bg-emerald-600',
    };
  }
  if (probability >= 54) {
    return {
      label: 'Moderate Potential',
      textClass: 'text-amber-700',
      surfaceClass: 'bg-amber-50 border-amber-200',
      barClass: 'bg-amber-500',
    };
  }
  return {
    label: 'High Risk / Saturated',
    textClass: 'text-rose-700',
    surfaceClass: 'bg-rose-50 border-rose-200',
    barClass: 'bg-rose-600',
  };
}

export function filterHistoryItems(
  items: HistorySummaryItem[],
  search: string,
  businessType: string
): HistorySummaryItem[] {
  const q = search.trim().toLowerCase();
  const biz = businessType.trim().toLowerCase();
  return items.filter((item) => {
    const matchesBiz = !biz || biz === 'all' || item.businessType.toLowerCase() === biz;
    if (!matchesBiz) return false;
    if (!q) return true;
    return (
      item.targetArea.toLowerCase().includes(q) ||
      item.resolvedArea.toLowerCase().includes(q) ||
      item.businessLabel.toLowerCase().includes(q) ||
      item.verdict.toLowerCase().includes(q)
    );
  });
}

export function summarizeAmenityCategories(
  amenities: PoiAmenity[]
): Array<{ category: string; count: number }> {
  const counts: Record<string, number> = {};
  for (const item of amenities) {
    const cat = item.category || 'commercial';
    counts[cat] = (counts[cat] || 0) + 1;
  }
  return Object.entries(counts)
    .map(([category, count]) => ({ category, count }))
    .sort((a, b) => b.count - a.count);
}

export function filterCompetitors(
  competitors: PoiCompetitor[],
  search: string
): PoiCompetitor[] {
  const q = search.trim().toLowerCase();
  if (!q) return competitors;
  return competitors.filter(
    (c) =>
      c.name.toLowerCase().includes(q) ||
      c.category.toLowerCase().includes(q)
  );
}
