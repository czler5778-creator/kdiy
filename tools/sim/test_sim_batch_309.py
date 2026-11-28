"""轮 309 守卫：目标类型分派（sally）/ 最左条件（z_special_unit）/ 收缴（out_of_the_mist）/
条件手牌花费（naval_bombardment）。"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state
import auras
import receipt_execution_coverage as receipt


class Batch309Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.states = {row["card_id"]: row["state"] for row in receipt.audit(cls.facts)["rows"]}

    def _mk(self, spec):
        gs = build_state(self.facts, spec)
        gs.active = "self"
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def test_sally_type_dispatch(self):
        cases = (("3_7cm_flak_37", "suppress"), ("101_infantry_regiment", "inhibit"),
                 ("10_5_cm_lefh", "destroy"), ("a20_havoc", "retreat"))
        for target_id, expected in cases:
            gs, actions = self._mk({"self": {"cp": 40, "slots": 8, "hand": ["sally"]},
                                    "opp": {"cp": 40, "slots": 8, "support": [target_id]}})
            target = gs.players["opp"].units_on_board()[0]
            result = actions.play_order("self", gs.players["self"].hand[0], target=target)
            self.assertTrue(result.get("ok"), result)
            self.assertEqual(result["result"]["action"], expected, target_id)
            if expected == "suppress":
                self.assertTrue(target.suppressed)
            elif expected == "inhibit":
                self.assertTrue(target.inhibited)
            elif expected == "destroy":
                self.assertEqual(target.zone, "discard")
            else:
                self.assertEqual(target.zone, "hand")

    def test_z_special_leftmost_only(self):
        for leftmost, expected_hq in ((True, 25), (False, 20)):
            gs, actions = self._mk({"self": {"cp": 40, "slots": 8, "hand": ["102nd_rifles"]},
                                    "opp": {"cp": 40, "slots": 8,
                                            "support": ["101_infantry_regiment"]}})
            card = gs.new_instance("z_special_unit", "self", "hand")
            if leftmost:
                gs.players["self"].hand.insert(0, card)
            else:
                gs.players["self"].hand.append(card)
            target = gs.players["opp"].units_on_board()[0]
            result = actions.play_order("self", card, target=target)
            self.assertTrue(result.get("ok"), result)
            self.assertEqual(target.damage, 4)
            self.assertEqual(gs.players["self"].hq, expected_hq, leftmost)

    def test_out_of_the_mist_seizes_on_kill(self):
        gs, actions = self._mk({"self": {"cp": 40, "slots": 8, "hand": ["out_of_the_mist"]},
                                "opp": {"cp": 40, "slots": 8, "support": ["102nd_rifles"]}})
        target = gs.players["opp"].units_on_board()[0]
        result = actions.play_order("self", gs.players["self"].hand[0], target=target)
        self.assertTrue(result.get("ok"), result)
        self.assertEqual(target.zone, "discard")
        seized = result["result"]["seized"]
        self.assertIsNotNone(seized)
        copies = [c for c in gs.players["self"].hand if c.inst == seized]
        self.assertEqual(len(copies), 1, "收缴复制进手牌")
        self.assertIn(seized, gs.seized_copies)

    def test_naval_bombardment_cost_and_bounce(self):
        for has_front, expected_delta in ((False, 0), (True, -2)):
            spec = {"self": {"cp": 40, "slots": 8, "hand": ["naval_bombardment"]},
                    "opp": {"cp": 40, "slots": 8, "support": ["101_infantry_regiment"]}}
            if has_front:
                spec["opp"]["frontline"] = ["102nd_rifles"]
            gs, actions = self._mk(spec)
            card = gs.players["self"].hand[0]
            self.assertEqual(auras.cost_delta(gs, card), expected_delta)
            target = gs.players["opp"].units_on_board()[0]
            result = actions.play_order("self", card, target=target)
            self.assertTrue(result.get("ok"), result)
            self.assertEqual(target.zone, "hand", "返回手牌")

    def test_receipt_states(self):
        for card_id in ("sally", "z_special_unit", "out_of_the_mist", "naval_bombardment"):
            with self.subTest(card=card_id):
                self.assertEqual(self.states.get(card_id), "触发派发已接线")


if __name__ == "__main__":
    unittest.main(verbosity=2)
