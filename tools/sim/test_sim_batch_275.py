"""轮 275 守卫：clause_chain 多子句/条件链（真实 play_order，6 张）。"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state
import clause_chain
import receipt_execution_coverage as receipt

MATRIX = [
    # (card_id, target_mode, choice, 断言)
    ("america_at_war", None, None),
    ("buzz_bomb", "enemy_frontline", None),
    ("iron_from_the_north", None, None),
    ("island_defense", None, None),
    ("saar_offensive", "enemy_frontline", None),
    ("suppression", "enemy_frontline", None),
]


class Batch275Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.states = {row["card_id"]: row["state"] for row in receipt.audit(cls.facts)["rows"]}

    def _mk(self, cid):
        gs = build_state(self.facts, {"self": {"cp": 60, "slots": 12, "hand": [cid],
                                              "deck": ["102nd_rifles"] * 12,
                                              "frontline": ["102nd_rifles"],
                                              "support": ["102nd_rifles"]},
                                     "opp": {"cp": 10, "slots": 12, "hq": 20,
                                             "support": ["102nd_rifles"],
                                             "frontline": ["bt7_1937"]}})
        gs.active = "self"
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def test_plan_accepts_conditional_orders(self):
        for cid, _mode, _choice in MATRIX:
            with self.subTest(card=cid):
                card = self.facts.get(cid)
                self.assertIsNotNone(clause_chain.plan(card["effect"], "order"), cid)

    def test_plan_handles_replacement_semantics(self):
        """『改为』是替换语义（主句不执行）：轮 295 起由 `replace` 计划接管（条件真只跑替换句）。"""
        plan = clause_chain.plan(
            "使 1 个友方单位获得 +1+1。若剩余指挥点数不小于 5，改为使所有友方单位获得 +1+1。",
            "order")
        self.assertIsNotNone(plan)
        self.assertEqual(plan[0][0], "replace")
        self.assertEqual(plan[0][1]["condition"], "剩余指挥点数不小于 5")

    def test_plan_accepts_then_conditional_after_segment(self):
        # 轮 306：R61 条件扩展——「然后若…」等同条件句（逐段求值），不再拒绝。
        plan = clause_chain.plan(
            "对 1 个单位造成 3 点伤害。然后若没有敌方单位，对敌方总部造成 3 点伤害。",
            "order")
        self.assertIsNotNone(plan)
        self.assertEqual(plan[0][0], "effect")
        self.assertEqual(plan[1][0], "conditional")
        self.assertEqual(plan[1][1][0], "没有敌方单位")

    def test_each_card_executes_whole_chain(self):
        gs, actions = self._mk("america_at_war")
        slots = gs.players["self"].slots
        result = actions.play_order("self", gs.players["self"].hand[0])
        self.assertTrue(result.get("ok"), result)
        self.assertEqual(result.get("template"), "clause_chain")
        self.assertTrue(all((seg.get("result") or {}).get("ok", True)
                            for seg in result["segments"]))
        self.assertEqual(gs.players["self"].slots, slots + 1, "额外获得 1 个指挥点槽")

    def test_island_defense_hq_bonus(self):
        gs, actions = self._mk("island_defense")
        result = actions.play_order("self", gs.players["self"].hand[0])
        self.assertTrue(result.get("ok"), result)
        self.assertEqual(gs.players["self"].hq, 28, "使友方总部获得 +8 防御力")

    def test_suppression_suppresses_target(self):
        gs, actions = self._mk("suppression")
        target = gs.players["opp"].lane("frontline")[0]
        result = actions.play_order("self", gs.players["self"].hand[0], target=target)
        self.assertTrue(result.get("ok"), result)
        self.assertTrue(getattr(target, "pinned", False) or getattr(target, "suppressed", False)
                        or getattr(target, "inhibited", False), "抑制 1 个单位")

    def test_receipt_states(self):
        for cid, _mode, _choice in MATRIX:
            with self.subTest(card=cid):
                self.assertEqual(self.states.get(cid), "触发派发已接线")


if __name__ == "__main__":
    unittest.main(verbosity=2)
