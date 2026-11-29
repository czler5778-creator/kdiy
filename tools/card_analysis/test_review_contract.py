import unittest

from tools.card_analysis import review_contract


class ReviewContractTest(unittest.TestCase):
    def test_contract_passes(self):
        result = review_contract.run()
        self.assertTrue(result["ok"], result)
        self.assertEqual(result["checks"]["sum_bad"], 0)
        self.assertEqual(result["checks"]["effect_sum_bad"], 0)
        self.assertEqual(result["checks"]["unknown_templates"], 0)
        self.assertEqual(result["checks"]["overlap_bad"], 0)

    def test_unmodeled_effects_are_explicit(self):
        result = review_contract.run()
        self.assertTrue(result["checks"]["directional"]["unmodeled_not_silent_zero"])
        self.assertTrue(result["checks"]["directional"]["unmodeled_not_unknown"])


if __name__ == "__main__":
    unittest.main()
