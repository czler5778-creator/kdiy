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

    def test_detects_duplicate_temporary_buff(self):
        card = copy.deepcopy(self.card)
        card["effect"] = "具有 +2 攻击力，直到回合结束。"
        card["effects_detail"] = [
            {"template": "temporary_buff", "value": 2, "points": 2},
            {"template": "attack_delta", "value": 2, "points": 2}]
        rules = {item["rule"] for item in audit_cards([card])["structural_problems"]}
        self.assertIn("duplicate_temporary_buff", rules)

    def test_detects_friendly_cost_surcharge_priced_as_benefit(self):
        card = copy.deepcopy(self.card)
        card["effect"] = "友方卡牌具有 +2 花费。"
        card["effects_detail"] = [{"template": "cost_delta", "value": 2, "points": 3,
                                   "assumption": "cost_scope_frequency_unpriced"}]
        rules = {item["rule"] for item in audit_cards([card])["structural_problems"]}
        self.assertIn("cost_direction", rules)


if __name__ == "__main__":
    unittest.main()
