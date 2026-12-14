"""Unit tests for SpotWise Python scoring, SQLite persistence, and PDF report generation."""

import os
import tempfile
import unittest

from backend.db import delete_analysis, get_analysis, init_db, list_analyses, save_analysis
from backend.pdf_report import generate_analysis_pdf
from backend.scoring import (
    compute_budget_score,
    compute_competition_score,
    compute_demand_score,
    haversine_m,
    run_location_analysis,
)


class TestSpotWiseBackend(unittest.TestCase):
    def test_haversine_distance_accuracy(self) -> None:
        # ~1.11 km per 0.01 deg latitude
        d = haversine_m(27.7154, 85.3123, 27.7254, 85.3123)
        self.assertTrue(1090.0 <= d <= 1130.0)

    def test_demand_and_competition_scoring(self) -> None:
        amenities = [
            {"id": "a1", "name": "Campus", "category": "university", "lat": 27.7160, "lon": 85.3125},
            {"id": "a2", "name": "Transit", "category": "transit", "lat": 27.7158, "lon": 85.3130},
            {"id": "a3", "name": "Hospital", "category": "hospital", "lat": 27.7165, "lon": 85.3118},
            {"id": "a4", "name": "Office", "category": "office", "lat": 27.7149, "lon": 85.3129},
        ]
        competitors = [
            {"id": "c1", "name": "Rival Cafe", "category": "cafe", "lat": 27.7155, "lon": 85.3124},
        ]
        d_score, d_meta = compute_demand_score(amenities, 27.7154, 85.3123, 1000.0, "students", "cafe")
        c_fav, c_int, c_meta = compute_competition_score(competitors, 27.7154, 85.3123, 1000.0)
        b_score_opt, b_meta_opt = compute_budget_score(2500000, "NPR", "cafe", d_meta["commercialCount"])
        b_score_viable, b_meta_viable = compute_budget_score(1500000, "NPR", "cafe", d_meta["commercialCount"])
        b_score_low, b_meta_low = compute_budget_score(400000, "NPR", "cafe", d_meta["commercialCount"])

        self.assertGreater(d_score, 20.0)
        self.assertEqual(c_meta["competitorCount"], 1)
        self.assertGreater(c_fav, 50.0)
        self.assertLess(c_int, 50.0)
        self.assertGreater(b_score_opt, 90.0)
        self.assertEqual(b_meta_opt["tier"], "Optimal Capital Runway")
        self.assertEqual(b_meta_viable["tier"], "Viable Capital Fit")
        self.assertEqual(b_meta_low["tier"], "Under-Capitalized Risk")
        self.assertLess(b_score_low, 50.0)

    def test_full_pipeline_sqlite_and_pdf(self) -> None:
        amenities = [
            {"id": f"a{i}", "name": f"Node {i}", "category": "school" if i % 2 == 0 else "transit", "lat": 27.7154 + i * 0.0005, "lon": 85.3123 + i * 0.0004}
            for i in range(8)
        ]
        competitors = [
            {"id": "c1", "name": "Bean Corner", "category": "cafe", "lat": 27.7158, "lon": 85.3127},
            {"id": "c2", "name": "Roast Hub", "category": "cafe", "lat": 27.7162, "lon": 85.3131},
        ]
        analysis = run_location_analysis(
            analysis_id="test-analysis-1",
            business_type="cafe",
            target_area="Thamel, Kathmandu",
            resolved_area="Thamel, Kathmandu, Nepal",
            lat=27.7154,
            lon=85.3123,
            radius_m=1000,
            budget=1800000,
            currency="NPR",
            target_customer="tourists",
            target_customer_label="Tourists & Visitors",
            all_competitors=competitors,
            all_amenities=amenities,
            data_source="OSM Regional Snapshot (Offline Fallback)",
        )
        self.assertIn("successProbability", analysis["scores"])
        self.assertEqual(len(analysis["formulaBreakdown"]), 4)
        self.assertEqual(len(analysis["alternatives"]), 4)

        with tempfile.TemporaryDirectory() as tmp:
            db_path = os.path.join(tmp, "test.db")
            init_db(db_path)
            save_analysis(analysis, db_path)
            listed = list_analyses(search="Thamel", db_path=db_path)
            self.assertEqual(len(listed), 1)
            loaded = get_analysis("test-analysis-1", db_path)
            self.assertIsNotNone(loaded)
            self.assertEqual(loaded["targetArea"], "Thamel, Kathmandu")
            self.assertTrue(delete_analysis("test-analysis-1", db_path))
            self.assertIsNone(get_analysis("test-analysis-1", db_path))

        pdf_bytes = generate_analysis_pdf(analysis)
        self.assertTrue(pdf_bytes.startswith(b"%PDF-1.4"))
        self.assertIn(b"%%EOF", pdf_bytes)
        self.assertGreater(len(pdf_bytes), 800)


if __name__ == "__main__":
    unittest.main()
