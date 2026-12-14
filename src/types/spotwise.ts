export type CurrencyCode = 'NPR' | 'USD' | 'MYR';

export interface BusinessTypeOption {
  id: string;
  label: string;
  minBudgetNpr: number;
  optimalBudgetNpr: number;
}

export interface CustomerGroupOption {
  id: string;
  label: string;
}

export interface AnalysisPreset {
  label: string;
  businessType: string;
  targetArea: string;
  radiusM: number;
  budget: number;
  currency: CurrencyCode;
  targetCustomer: string;
}

export interface SpotWiseMetadata {
  businessTypes: BusinessTypeOption[];
  customerGroups: CustomerGroupOption[];
  currencies: CurrencyCode[];
  presets: AnalysisPreset[];
}

export interface AnalysisInput {
  businessType: string;
  targetArea: string;
  radiusM: number;
  budget: number;
  currency: CurrencyCode;
  targetCustomer: string;
}

export interface Coordinates {
  lat: number;
  lon: number;
}

export interface ScoreSet {
  demandScore: number;
  competitionScore: number;
  competitionIntensity: number;
  budgetScore: number;
  trendScore: number;
  successProbability: number;
}

export interface FormulaFactor {
  factor: string;
  weight: number;
  rawScore: number;
  weightedPoints: number;
  detail: string;
}

export interface PoiCompetitor {
  id: string;
  name: string;
  category: string;
  lat: number;
  lon: number;
  distanceM: number;
  tags?: Record<string, string>;
}

export interface PoiAmenity {
  id: string;
  name: string;
  category: string;
  lat: number;
  lon: number;
  distanceM: number;
}

export interface AlternativeLocation {
  id: string;
  name: string;
  lat: number;
  lon: number;
  distanceFromTargetM: number;
  demandScore: number;
  competitionScore: number;
  competitionIntensity: number;
  successProbability: number;
  deltaFromTarget: number;
  competitorCount: number;
  amenityCount: number;
  verdict: string;
  reason: string;
}

export interface AnalysisMetrics {
  competitorCount: number;
  nearestCompetitorM: number | null;
  avgCompetitorM: number | null;
  totalAmenities: number;
  institutionsCount: number;
  transitCount: number;
  commercialCount: number;
  categoryCounts: Record<string, number>;
  budgetTier: string;
  recommendedMinNpr: number;
  recommendedOptimalNpr: number;
}

export interface AnalysisResult {
  id: string;
  businessType: string;
  businessLabel: string;
  targetArea: string;
  resolvedArea: string;
  radiusM: number;
  budget: number;
  currency: CurrencyCode;
  targetCustomer: string;
  targetCustomerLabel: string;
  coordinates: Coordinates;
  scores: ScoreSet;
  verdict: string;
  dataSource: string;
  createdAt: string;
  metrics: AnalysisMetrics;
  formulaBreakdown: FormulaFactor[];
  insights: string[];
  competitors: PoiCompetitor[];
  amenities: PoiAmenity[];
  alternatives: AlternativeLocation[];
}

export interface HistorySummaryItem {
  id: string;
  businessType: string;
  businessLabel: string;
  targetArea: string;
  resolvedArea: string;
  radiusM: number;
  budget: number;
  currency: CurrencyCode;
  targetCustomer: string;
  coordinates: Coordinates;
  scores: ScoreSet;
  verdict: string;
  dataSource: string;
  createdAt: string;
}
