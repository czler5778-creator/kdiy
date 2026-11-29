import unittest

from tools.card_analysis import review_robustness


class ReviewRobustnessTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = review_robustness.run(perturbations=16)

    def test_rank_stability(self):
        self.assertEqual(self.report["cases"], 120)
        self.assertGreaterEqual(self.report["mean_spearman"], 0.98)
        self.assertGreaterEqual(self.report["stable_rate"], 0.85)

    def test_evidence_is_reported(self):
        self.assertIn("low_evidence_cases", self.report)
        self.assertGreaterEqual(self.report["low_evidence_cases"], 0)


if __name__ == "__main__":
    unittest.main()
