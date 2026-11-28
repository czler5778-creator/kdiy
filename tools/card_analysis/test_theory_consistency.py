import copy
import json
import unittest

from desktop.theory_review import OCCUPANCY
from .theory_consistency import audit_cards


class TheoryConsistencyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.card = json.loads(OCCUPANCY.read_text(encoding="utf-8"))["cards"][0]

    def test_detects_corrupted_total(self):
        card = copy.deepcopy(self.card)
        card["total_points"] += 2
        rules = {item["rule"] for item in audit_cards([card])["structural_problems"]}
        self.assertIn("total_points", rules)

    def test_detects_duplicate_card_id(self):
        rules = {item["rule"] for item in audit_cards([self.card, self.card])["structural_problems"]}
        self.assertIn("unique_nonempty_id", rules)


if __name__ == "__main__":
    unittest.main()
