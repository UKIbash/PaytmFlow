"""Run with python tests/test_benchmark.py. No browser or database required."""
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import benchmark


class SyntheticComparison(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = benchmark.run()

    def test_real_local_run_is_reproducible(self):
        self.assertEqual(self.report, benchmark.run())
        rows = self.report["rows"]
        self.assertEqual(len(rows), self.report["total"])
        self.assertEqual(len({row["label"] for row in rows}), len(rows))
        self.assertEqual(len(rows), 18)
        for row in rows:
            self.assertTrue(row["reason"])
            for key in ("expected", "actual", "baseline"):
                self.assertRegex(row[key], r"^(?:Hold|INV-[0-9]+)$")
            self.assertEqual(row["ok"], row["expected"] == row["actual"])

    def test_summary_is_derived_from_decisions(self):
        data = self.report
        rows = data["rows"]
        self.assertEqual(data["correct"], sum(row["ok"] for row in rows))
        self.assertEqual(data["wrong"], sum(not row["ok"] for row in rows))
        self.assertEqual(data["held"], sum(row["actual"] == "Hold" for row in rows))
        self.assertEqual(data["unsafe"], sum(not row["ok"] and row["actual"] != "Hold"
                                              for row in rows))
        self.assertEqual(data["baselineCorrect"],
                         sum(row["expected"] == row["baseline"] for row in rows))
        self.assertEqual(data["baselineUnsafe"],
                         sum(row["baseline"] not in ("Hold", row["expected"]) for row in rows))

    def test_baseline_uses_face_value_only(self):
        cases = {row["label"]: row for row in self.report["rows"]}
        for label in ("Currency differs", "Invoice imported twice", "Equal totals · cardamom"):
            self.assertEqual(cases[label]["baseline"], "Hold")
        self.assertEqual(cases["Straightforward full credit"]["baseline"], "INV-601")
        self.assertEqual(cases["Net equals the other invoice"]["baseline"], "INV-607")
        self.assertEqual(cases["Final instalment matches another invoice"]["baseline"], "INV-608")

    def test_recommendation_safety(self):
        self.assertTrue(benchmark._unsafe("INV-601", "Hold"))
        self.assertTrue(benchmark._unsafe("INV-601", "INV-602"))
        self.assertFalse(benchmark._unsafe("Hold", "INV-602"))
        self.assertFalse(benchmark._unsafe("Hold", "Hold"))
        self.assertFalse(benchmark._unsafe("INV-601", "INV-601"))

    def test_all_hold_engine_does_not_earn_perfect_score(self):
        with patch.object(benchmark.engine, "decide",
                          return_value={"ready": False, "title": "Evidence missing"}) as model:
            report = benchmark.run()
        self.assertEqual(model.call_count, report["total"])
        self.assertEqual(report["held"], report["total"])
        self.assertEqual(report["unsafe"], 0)
        self.assertGreater(report["wrong"], 0)
        self.assertEqual(report["correct"], sum(r["expected"] == "Hold" for r in report["rows"]))
        self.assertEqual(report["baselineCorrect"], self.report["baselineCorrect"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
