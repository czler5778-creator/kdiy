"""轮 308 守卫：按计数重复（case_blue）与双支抉择（shock_tactics/carrier_cover）。"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state
import receipt_execution_coverage as receipt


class Batch308Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.states = {row["card_id"]: row["state"] for row in receipt.audit(cls.facts)["rows"]}

    def _mk(self, spec):
        gs = build_state(self.facts, spec)
        gs.active = "self"
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def test_case_blue_repeats_by_count(self):
        for strong, expected in ((0, 0), (1, 4), (2, 8)):
            gs, actions = self._mk({"self": {"cp": 40, "slots": 8, "hand": ["case_blue"],
                                            "support": ["1005th_rifles"] * strong},
                                    "opp": {"cp": 40, "slots": 8,
                                            "support": ["101_infantry_regiment"]}})
            target = gs.players["opp"].units_on_board()[0]
            result = actions.play_order("self", gs.players["self"].hand[0], target=target)
            self.assertTrue(result.get("ok"), result)
            self.assertEqual(target.damage, expected, strong)

    def test_shock_tactics_choice_and_forced(self):
        for strong, choice, expect_blitz, expect_shock in (
                (False, 0, True, False), (False, 1, False, True),
                (True, 0, True, True), (True, 1, True, True)):
            gs, actions = self._mk({"self": {"cp": 40, "slots": 8, "hand": ["shock_tactics"],
                                            "support": ["1005th_rifles"] if strong else ["102nd_rifles"]},
                                    "opp": {"cp": 40, "slots": 8,
                                            "support": ["101_infantry_regiment"]}})
            target = gs.players["opp"].units_on_board()[0]
            result = actions.play_order("self", gs.players["self"].hand[0],
                                         target=target, choice=choice)
            self.assertTrue(result.get("ok"), result)
            attrs = self.facts.effective_attributes(target)
            self.assertEqual("blitz" in attrs, expect_blitz, (strong, choice))
            self.assertEqual("shock" in attrs, expect_shock, (strong, choice))

    def test_carrier_cover_both_branches(self):
        gs, actions = self._mk({"self": {"cp": 40, "slots": 8, "hand": ["carrier_cover"],
                                        "support": ["a20_havoc", "a20_havoc"]},
                                "opp": {"cp": 40, "slots": 8}})
        result = actions.play_order("self", gs.players["self"].hand[0], choice=0)
        self.assertTrue(result.get("ok"), result)
        for unit in gs.players["self"].units_on_board():
            self.assertEqual((unit.attack_delta, unit.defense_delta), (1, 1))
        gs, actions = self._mk({"self": {"cp": 40, "slots": 8, "hand": ["carrier_cover"],
                                        "support": ["a20_havoc", "a20_havoc"]},
                                "opp": {"cp": 40, "slots": 8}})
        result = actions.play_order("self", gs.players["self"].hand[0], choice=1)
        self.assertTrue(result.get("ok"), result)
        for unit in gs.players["self"].units_on_board():
            self.assertEqual(unit.zone, "frontline", "全体战斗机移至前线")

    def test_receipt_states(self):
        for card_id in ("case_blue", "shock_tactics", "carrier_cover"):
            with self.subTest(card=card_id):
                self.assertIn(self.states.get(card_id), ("触发派发已接线", "打出即结算"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
