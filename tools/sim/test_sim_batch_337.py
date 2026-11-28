"""轮 337 Lead 批次测试：43e 动员失去 + compromise 抉择（owner 裁定）。"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state
import damage
import receipt_execution_coverage as receipt


class Batch337Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.states = {row["card_id"]: row["state"] for row in receipt.audit(cls.facts)["rows"]}

    def _mk(self, spec, active="self"):
        gs = build_state(self.facts, spec)
        gs.active = active
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def test_43e_loses_mobilize_on_damage_and_repairs(self):
        gs, actions = self._mk({"self": {"cp": 40, "slots": 8,
                                        "support": ["43e_rgiment_motoris", "102nd_rifles"]},
                                "opp": {"cp": 40, "slots": 8}})
        units = gs.players["self"].units_on_board()
        guard = next(u for u in units if u.card_id == "43e_rgiment_motoris")
        other = next(u for u in units if u.card_id == "102nd_rifles")
        other.damage = 3
        self.assertIn("mobilize", self.facts.effective_attributes(guard))
        damage.damage_unit(actions, guard, 2, source="test")
        self.assertNotIn("mobilize", self.facts.effective_attributes(guard), "受伤后失去动员")
        self.assertEqual(other.damage, 0, "完全修复所有友方单位")
        self.assertEqual(guard.damage, 2, "本体自身伤害保留")

    def test_compromise_first_branch(self):
        gs, actions = self._mk({"self": {"cp": 40, "slots": 8, "hand": ["compromise"],
                                        "deck": ["102nd_rifles"] * 6},
                                "opp": {"cp": 40, "slots": 8}})
        before = gs.players["self"].hq
        result = actions.play_order("self", gs.players["self"].hand[0], choice=0)
        self.assertTrue(result.get("ok"), result)
        self.assertEqual(gs.players["self"].hq, before + 3, "总部 +3 防御力")
        self.assertEqual(gs.players["opp"].hq, 20, "对方不受影响")

    def test_compromise_second_branch_both_twice(self):
        gs, actions = self._mk({"self": {"cp": 40, "slots": 8, "hand": ["compromise"],
                                        "deck": ["102nd_rifles"] * 8},
                                "opp": {"cp": 40, "slots": 8, "deck": ["102nd_rifles"] * 8}})
        result = actions.play_order("self", gs.players["self"].hand[0], choice=1)
        self.assertTrue(result.get("ok"), result)
        self.assertEqual(gs.players["self"].hq, 26, "本方 +3×2")
        self.assertEqual(gs.players["opp"].hq, 26, "对方 +3×2")
        self.assertEqual(len(gs.players["opp"].hand), 2, "对方抽 2 张")

    def test_receipt_states(self):
        with self.subTest(card="43e_rgiment_motoris"):
            self.assertEqual(self.states.get("43e_rgiment_motoris"), "触发派发已接线")
        # 轮 338：compromise 的抉择分支已进编译表 ⇒ 回执归「打出即结算」（同一实现层）。
        with self.subTest(card="compromise"):
            self.assertEqual(self.states.get("compromise"), "打出即结算")


if __name__ == "__main__":
    unittest.main(verbosity=2)
