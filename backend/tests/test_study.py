"""Offline fixtures only. Never write to the operator's research database."""

import json
import tempfile
import unittest
from pathlib import Path

from backend import db, study
from backend.pdf_report import generate_analysis_pdf
from backend.scoring import run_location_analysis


def points(n, lat=26.64, lon=87.99, category="school"):
    return [dict(id=f"{category}-{i}", name=f"Place {i}", category=category,
                 lat=lat + i * 0.000001, lon=lon) for i in range(n)]


def analyze(amenities, competitors=None, model=None):
    return run_location_analysis("id", "cafe", "Field pin", "Birtamode", 26.64, 87.99, 500,
                                 1800000, "NPR", "mixed", "Mixed", competitors or [], amenities,
                                 "test", model)


class TestStudy(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = str(Path(folder.name) / "sample.db")
        db.init_db(self.path)
        study.init_study(self.path)

    def test_coverage_guard(self):
        for items in ([], points(5, lat=26.646), points(2), points(1) * 4,
                      points(4, category="population"), [{"lat":float("nan"), "lon":87}]):
            with self.assertRaisesRegex(ValueError, "Insufficient map evidence"):
                analyze(items)
        with self.assertRaises(ValueError):
            analyze([], points(7, category="cafe"))
        result = analyze(points(3))
        self.assertEqual(result["scores"]["competitionScore"], 50)
        for zone in result["alternatives"]:
            self.assertGreaterEqual(zone["amenityCount"], 3)
        self.assertEqual(analyze(points(3, lat=26.644))["alternatives"][0]["name"], "North Sector")

    def test_full_snapshot_and_history(self):
        population = dict(id="p", category="population", lat=26.64, lon=87.99, population=200)
        result = analyze(points(71) + [population] + points(1, lat=26.647, category="office"),
                         points(45, category="cafe"))
        db.save_analysis(result, self.path)
        loaded = db.get_analysis("id", self.path)
        self.assertEqual(len(loaded["competitors"]), 45)
        self.assertEqual(len(loaded["amenities"]), 71)
        self.assertEqual(len(db.get_snapshot("id", self.path)["amenities"]), 73)
        self.assertEqual(db.list_analyses(db_path=self.path)[0]["scoreMethod"], "Weighted baseline")
        db.delete_analysis("id", self.path)
        self.assertIsNone(db.get_snapshot("id", self.path))

    def test_previous_database_still_opens(self):
        db.save_analysis(analyze(points(4)), self.path)
        old = db.get_analysis("id", self.path)
        old.pop("scoreMethod")
        for d in [old["scores"], *old["alternatives"]]:
            d["successProbability"] = d.pop("suitabilityScore")
        with db.get_connection(self.path) as conn:
            conn.execute("UPDATE analyses SET payload_json=?", (json.dumps(old),))
        row = db.get_analysis("id", self.path)
        self.assertIn("suitabilityScore", row["scores"])
        self.assertTrue(generate_analysis_pdf(row).startswith(b"%PDF"))

    def add(self, i):
        lat, lon = 26.61 + (i // 5) * .015, 87.98 + (i % 5) * .002
        response = ([], points(3 + i % 5, lat, lon), study.SOURCE)
        study.add_site(str(i), f"{lat},{lon}", "2026-12-20", "Test only", response, self.path)

    def test_rater_rules(self):
        self.add(0)
        with self.assertRaises(ValueError):
            self.add(0)
        with self.assertRaises(ValueError):
            study.coordinates("27.71,85.32")
        study.rate("0", "A", 1, "test", self.path)
        with self.assertRaises(ValueError):
            study.rate("0", "a", 5, "test", self.path)
        study.rate("0", "B", 4, "test", self.path)
        self.assertIsNone(study.sites(self.path)[0]["target"])
        study.rate("0", "C", 5, "test", self.path)
        self.assertEqual(study.sites(self.path)[0]["target"], 4)
        with self.assertRaises(ValueError):
            study.rate("0", "D", 3, "test", self.path)
        with self.assertRaises(ValueError):
            study.train(self.path)
        self.assertIsNone(study.latest(self.path))

    def test_batch_uses_one_lookup_and_individual_radii(self):
        from unittest.mock import Mock

        fetch = Mock(return_value=([], points(3), study.SOURCE))
        rows = [dict(id=str(n), lat=lat, lon=87.99, observed="2025-01-01", notes="test only")
                for n, lat in enumerate([26.64, 26.647, 26.64])]
        results = study.collect_batch(rows, fetch, self.path)
        fetch.assert_called_once()
        self.assertEqual(results[0]["result"], "Saved")
        self.assertIn("Insufficient", results[1]["result"])
        self.assertIn("duplicate", results[2]["result"])
        self.assertEqual(len(study.sites(self.path)), 1)
        with self.assertRaises(ValueError):
            study.collect_batch([{}], fetch, self.path)
        fetch.assert_called_once()

    def test_pilot_model(self):
        for i in range(20):
            self.add(i)
            for rater in ("A", "B"):
                study.rate(str(i), rater, i % 5 + 1, "test", self.path)
        study.train(self.path)
        model = study.latest(self.path)
        self.assertLess(model["mae"], model["baseline_mae"])
        self.assertEqual(len(model["validation"]), 20)
        result = analyze(points(5), model=model)
        self.assertAlmostEqual(result["scores"]["suitabilityScore"], 50, delta=1)
        self.assertEqual(result["formulaBreakdown"], [])
        self.assertFalse(result["alternatives"])
        self.assertTrue(generate_analysis_pdf(result).startswith(b"%PDF"))
        model["mae"] = model["baseline_mae"]
        with self.assertRaises(ValueError):
            analyze(points(5), model=model)
