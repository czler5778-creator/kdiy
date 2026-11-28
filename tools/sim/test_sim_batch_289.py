"""轮 289 守卫：临时行动花费（群体 ±攻/行动费直到回合结束）与回合结束完全修复。"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state
from turn_flow import TurnFlow
import temporary_op_cost as toc
import receipt_execution_coverage as receipt


class Batch289Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.states = {row["card_id"]: row["state"] for row in receipt.audit(cls.facts)["rows"]}

    def _mk(self, spec):
        gs = build_state(self.facts, spec)
        gs.active = "self"
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def _play(self, gs, actions, cid):
        card = next(c for c in gs.players["self"].hand if c.card_id == cid)
        return actions.play_order("self", card)

    def test_for_the_emperor(self):
        japan = "106th_infantry_regiment"
        gs, actions = self._mk({"self": {"cp": 30, "slots": 12,
                                        "hand": ["for_the_emperor"], "support": [japan]},
                                "opp": {"cp": 10, "slots": 12}})
        unit = gs.players["self"].units_on_board()[0]
        result = self._play(gs, actions, "for_the_emperor")
        self.assertTrue(result.get("ok"), result)
        self.assertEqual(unit.attack_delta, 1)
        self.assertEqual(toc.total_op_cost(gs, unit), -1)
        TurnFlow(gs, actions).end("self")
        self.assertEqual(unit.attack_delta, 0, "回合结束 ⇒ 临时攻击回收")

    def test_campaign_trail_repair(self):
        gs, actions = self._mk({"self": {"cp": 30, "slots": 12,
                                        "hand": ["campaign_trail"],
                                        "support": ["102nd_rifles"]},
                                "opp": {"cp": 10, "slots": 12}})
        unit = gs.players["self"].units_on_board()[0]
        unit.damage = 1
        result = self._play(gs, actions, "campaign_trail")
        self.assertTrue(result.get("ok"), result)
        self.assertEqual(toc.total_op_cost(gs, unit), -2)
        TurnFlow(gs, actions).end("self")
        self.assertEqual(unit.damage, 0, "回合结束时完全修复")

    def test_out_of_the_sun(self):
        gs, actions = self._mk({"self": {"cp": 30, "slots": 12,
                                        "hand": ["out_of_the_sun", "blue_sky"]},
                                "opp": {"cp": 10, "slots": 12}})
        fighter = gs.new_instance("a20_havoc", "self", "support")
        gs.players["self"].place(fighter, "support", 0)
        self.assertTrue(self._play(gs, actions, "blue_sky").get("ok"))
        result = self._play(gs, actions, "out_of_the_sun")
        self.assertTrue(result.get("ok"), result)
        self.assertEqual(toc.total_op_cost(gs, fighter), -1)
        self.assertEqual(fighter.attack_delta, 2, "本回合用过晴天 ⇒ 空军 +2 攻")

    def test_blitzkrieg_frontline(self):
        gs, actions = self._mk({"self": {"cp": 30, "slots": 12,
                                        "hand": ["blitzkrieg"],
                                        "frontline": ["102nd_rifles"]},
                                "opp": {"cp": 10, "slots": 12}})
        front = gs.players["self"].units_on_board()[0]
        result = self._play(gs, actions, "blitzkrieg")
        self.assertTrue(result.get("ok"), result)
        self.assertEqual(front.attack_delta, 3)
        self.assertEqual(toc.total_op_cost(gs, front), -1)

    def test_unknown_text_not_intercepted(self):
        self.assertIsNone(toc.plan("使所有友方单位获得 +1+1。"))

    def test_receipt_states(self):
        for card_id in ("for_the_emperor", "campaign_trail", "out_of_the_sun", "blitzkrieg"):
            with self.subTest(card=card_id):
                self.assertEqual(self.states.get(card_id), "触发派发已接线")


if __name__ == "__main__":
    unittest.main(verbosity=2)
