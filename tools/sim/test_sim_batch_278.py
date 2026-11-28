"""轮 278 守卫：多效果条件静态（数值＋词条；每帧条件求值，正反例）。"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state
from combat import Combat
import auras
import receipt_execution_coverage as receipt


class Batch278Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.states = {row["card_id"]: row["state"] for row in receipt.audit(cls.facts)["rows"]}

    def _mk(self, spec):
        gs = build_state(self.facts, spec)
        gs.active = "self"
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def _unit(self, gs, card_id):
        return next(u for u in gs.players["self"].units_on_board() if u.card_id == card_id)

    def test_undamaged_attack_and_fury(self):
        gs, actions = self._mk({"self": {"cp": 30, "slots": 12, "support": ["kyushu_j7w3"]},
                                "opp": {"cp": 10, "slots": 12}})
        unit = self._unit(gs, "kyushu_j7w3")
        self.assertEqual(auras.attack_delta(gs, unit), 2)
        self.assertIn("fury", Combat(actions).keywords(unit))
        unit.damage = 1
        self.assertEqual(auras.attack_delta(gs, unit), 0, "受伤后不得再 +2")
        self.assertNotIn("fury", Combat(actions).keywords(unit), "受伤后不得再授予奋战")

    def test_friendly_unit_count_keywords(self):
        gs, actions = self._mk({"self": {"cp": 30, "slots": 12,
                                         "support": ["t3485_1944", "102nd_rifles"],
                                         "frontline": ["bt7_1937"]},
                                "opp": {"cp": 10, "slots": 12}})
        unit = self._unit(gs, "t3485_1944")
        keywords = Combat(actions).keywords(unit)
        self.assertIn("blitz", keywords)
        self.assertIn("guard", keywords)
        gs2, actions2 = self._mk({"self": {"cp": 30, "slots": 12, "support": ["t3485_1944"]},
                                  "opp": {"cp": 10, "slots": 12}})
        unit2 = self._unit(gs2, "t3485_1944")
        keywords2 = Combat(actions2).keywords(unit2)
        self.assertNotIn("blitz", keywords2, "单位数不足 ⇒ 不授予")
        self.assertNotIn("guard", keywords2, "单位数不足 ⇒ 不授予")

    def test_empty_hand_three_keywords(self):
        gs, actions = self._mk({"self": {"cp": 30, "slots": 12,
                                         "support": ["yamagata_regiment"], "hand": []},
                                "opp": {"cp": 10, "slots": 12}})
        unit = self._unit(gs, "yamagata_regiment")
        keywords = Combat(actions).keywords(unit)
        for expected in ("ambush", "blitz", "fury"):
            self.assertIn(expected, keywords)
        gs2, actions2 = self._mk({"self": {"cp": 30, "slots": 12,
                                           "support": ["yamagata_regiment"],
                                           "hand": ["102nd_rifles"]},
                                  "opp": {"cp": 10, "slots": 12}})
        keywords2 = Combat(actions2).keywords(self._unit(gs2, "yamagata_regiment"))
        self.assertNotIn("fury", keywords2, "有手牌 ⇒ 不授予")

    def test_receipt_states(self):
        for card_id in ("kyushu_j7w3", "t3485_1944", "yamagata_regiment"):
            with self.subTest(card=card_id):
                self.assertEqual(self.states.get(card_id), "光环已接线")


if __name__ == "__main__":
    unittest.main(verbosity=2)
