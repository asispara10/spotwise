import test from 'node:test';
import assert from 'node:assert/strict';
import {
  filterCompetitors,
  filterHistoryItems,
  formatCurrency,
  formatDistance,
  getVerdictTone,
  hasValidationErrors,
  summarizeAmenityCategories,
  validateAnalysisInput,
} from './scoringSummary';
import type { HistorySummaryItem } from '../types/spotwise';

test('validateAnalysisInput rejects empty area and non-positive budget', () => {
  const errs = validateAnalysisInput({
    businessType: 'cafe',
    targetArea: ' ',
    radiusM: 1000,
    budget: 0,
    currency: 'NPR',
    targetCustomer: 'students',
  });
  assert.equal(hasValidationErrors(errs), true);
  assert.ok(errs.targetArea);
  assert.ok(errs.budget);
});

test('validateAnalysisInput passes for valid SpotWise inputs', () => {
  const errs = validateAnalysisInput({
    businessType: 'pharmacy',
    targetArea: 'Jawalakhel, Lalitpur',
    radiusM: 1000,
    budget: 1800000,
    currency: 'NPR',
    targetCustomer: 'families',
  });
  assert.equal(hasValidationErrors(errs), false);
});

test('formatCurrency and formatDistance format values predictably', () => {
  assert.equal(formatCurrency(1800000, 'NPR'), 'NPR 1,800,000');
  assert.equal(formatDistance(420), '420 m');
  assert.equal(formatDistance(1450), '1.45 km');
  assert.equal(formatDistance(null), 'N/A');
});

test('getVerdictTone maps probability bands cleanly', () => {
  assert.equal(getVerdictTone(78).label, 'High Potential');
  assert.equal(getVerdictTone(61).label, 'Moderate Potential');
  assert.equal(getVerdictTone(40).label, 'High Risk / Saturated');
});

test('filterHistoryItems filters by text and business type', () => {
  const sample: HistorySummaryItem[] = [
    {
      id: '1',
      businessType: 'cafe',
      businessLabel: 'Coffee Shop / Cafe',
      targetArea: 'Thamel, Kathmandu',
      resolvedArea: 'Thamel, Kathmandu, Nepal',
      radiusM: 800,
      budget: 1800000,
      currency: 'NPR',
      targetCustomer: 'tourists',
      coordinates: { lat: 27.7154, lon: 85.3123 },
      scores: {
        demandScore: 76,
        competitionScore: 62,
        competitionIntensity: 43,
        budgetScore: 84,
        trendScore: 80,
        successProbability: 73.6,
      },
      verdict: 'High Potential',
      dataSource: 'OpenStreetMap Overpass API (Live)',
      createdAt: '2026-12-01T00:00:00Z',
    },
    {
      id: '2',
      businessType: 'pharmacy',
      businessLabel: 'Pharmacy / Medical Store',
      targetArea: 'Lakeside, Pokhara',
      resolvedArea: 'Lakeside, Pokhara, Nepal',
      radiusM: 1000,
      budget: 2000000,
      currency: 'NPR',
      targetCustomer: 'families',
      coordinates: { lat: 28.2096, lon: 83.9596 },
      scores: {
        demandScore: 64,
        competitionScore: 70,
        competitionIntensity: 34,
        budgetScore: 80,
        trendScore: 78,
        successProbability: 70.3,
      },
      verdict: 'Moderate Potential',
      dataSource: 'OpenStreetMap Overpass API (Live)',
      createdAt: '2026-12-01T00:01:00Z',
    },
  ];

  assert.equal(filterHistoryItems(sample, 'thamel', 'all').length, 1);
  assert.equal(filterHistoryItems(sample, '', 'pharmacy').length, 1);
  assert.equal(filterHistoryItems(sample, 'pokhara', 'cafe').length, 0);
});

test('summarizeAmenityCategories and filterCompetitors handle collections', () => {
  const summary = summarizeAmenityCategories([
    { id: '1', name: 'A', category: 'school', lat: 0, lon: 0, distanceM: 100 },
    { id: '2', name: 'B', category: 'school', lat: 0, lon: 0, distanceM: 200 },
    { id: '3', name: 'C', category: 'transit', lat: 0, lon: 0, distanceM: 300 },
  ]);
  assert.deepEqual(summary, [
    { category: 'school', count: 2 },
    { category: 'transit', count: 1 },
  ]);

  const filtered = filterCompetitors(
    [
      { id: 'c1', name: 'Himalayan Java', category: 'cafe', lat: 0, lon: 0, distanceM: 120 },
      { id: 'c2', name: 'Corner Bakery', category: 'bakery', lat: 0, lon: 0, distanceM: 220 },
    ],
    'himalayan'
  );
  assert.equal(filtered.length, 1);
});
