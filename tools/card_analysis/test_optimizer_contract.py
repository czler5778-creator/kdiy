import unittest

from tools.card_analysis import optimizer_contract


class OptimizerContractTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.result = optimizer_contract.run()

    def test_contract_passes(self):
        self.assertTrue(self.result["ok"], self.result)

    def test_suggestion_improves_and_is_valid(self):
        checks = self.result["checks"]
        self.assertTrue(checks["score_improves"])
        self.assertTrue(checks["valid"])
        self.assertTrue(checks["deterministic"])

    def test_alternatives_are_dominated(self):
        self.assertTrue(self.result["checks"]["alternatives_not_better"])


if __name__ == "__main__":
    unittest.main()
