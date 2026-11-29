import unittest

from tools.card_analysis import deck_calibration


class DeckCalibrationTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = deck_calibration.run()

    def test_all_cases_are_valid(self):
        self.assertEqual(self.report["total"], 120)
        self.assertEqual(self.report["valid"], 120)

    def test_issue_and_band_rates_are_measured(self):
        self.assertGreaterEqual(self.report["within_one_rate"], 0.75)
        self.assertGreaterEqual(self.report["issue_rate"], 0.70)
        self.assertEqual(self.report["severity_monotonic_rate"], 1.0)
        self.assertGreater(self.report["base_score"], 0)

    def test_grade_responds_to_fragmentation(self):
        rows = {row["id"]: row for row in self.report["cases"]}
        self.assertLessEqual(rows["fragment_16"]["score"], rows["base"]["score"])
        self.assertIn("FRAGMENTED", rows["fragment_16"]["findings"])

    def test_top_changes_expose_curve_issue(self):
        rows = {row["id"]: row for row in self.report["cases"]}
        self.assertTrue(any("曲线" in action for action in rows["high_8"]["top_actions"]))


if __name__ == "__main__":
    unittest.main()
