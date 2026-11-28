# -*- coding: utf-8 -*-
"""所有者澄清：12th_guards_mechanised 自己升为老兵并抽 2 张（轮 399）。"""
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "sim"))

from actions import Actions  # noqa: E402
from facts import CardFacts  # noqa: E402
from scenario import build_state  # noqa: E402
from triggers import RuleRegistry  # noqa: E402


class ObserverPromotionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _deploy(self, observer, tank):
        gs = build_state(self.facts, {
            "self": {"cp": 10, "slots": 12, "support": [observer] if observer else [],
                     "hand": [tank], "deck": ["102nd_rifles"] * 3},
            "opp": {"cp": 10, "slots": 12, "deck": ["102nd_rifles"] * 3}})
        gs.active = "self"
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        hand_before = len(gs.players["self"].hand)
        result = actions.deploy("self", gs.players["self"].hand[0], zone="support")
        ids = [u.card_id for u in gs.players["self"].units_on_board()]
        return gs, result, ids, hand_before

    def test_observer_itself_promotes_and_draws(self):
        gs, result, ids, hand_before = self._deploy("12th_guards_mechanised", "panzer_iiij_late")
        self.assertTrue(result.get("ok"), result)
        self.assertIn("12th_guards_mechanised_vet", ids)
        self.assertIn("panzer_iiij_late", ids)
        self.assertEqual(len(gs.players["self"].hand), hand_before + 1)  # 部署-1、晋升抽2 ⇒ 净+1

    def test_below_threshold_no_promotion(self):
        gs, result, ids, _ = self._deploy("12th_guards_mechanised", "102_grenadier")
        self.assertTrue(result.get("ok"), result)
        self.assertIn("12th_guards_mechanised", ids)
        self.assertNotIn("12th_guards_mechanised_vet", ids)


if __name__ == "__main__":
    unittest.main(verbosity=2)
