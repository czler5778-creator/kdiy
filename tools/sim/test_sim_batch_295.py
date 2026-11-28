"""轮 295 守卫：R61 替换语义（改为）与结果绑定条件（若将其消灭）。"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state
import clause_chain as cc
import receipt_execution_coverage as receipt


class Batch295Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.states = {row["card_id"]: row["state"] for row in receipt.audit(cls.facts)["rows"]}

    def _mk(self, spec):
        gs = build_state(self.facts, spec)
        gs.active = "self"
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def _play(self, gs, actions, cid, **kw):
        card = next(c for c in gs.players["self"].hand if c.card_id == cid)
        return actions.play_order("self", card, **kw)

    def test_replace_semantics_plan(self):
        plan = cc.plan(self.facts.get("armaments")["effect"], "order")
        self.assertIsNotNone(plan)
        self.assertEqual(plan[0][0], "replace")
        self.assertEqual(plan[0][1]["condition"], "在卡组中的回合数不小于 4")

    def test_armaments_two_branches(self):
        for turn, expected in ((1, 4), (9, 8)):
            gs, actions = self._mk({"self": {"cp": 40, "slots": 12, "hand": ["armaments"]},
                                    "opp": {"cp": 10, "slots": 12,
                                            "support": ["101_infantry_regiment"]}})
            gs.turn = turn
            enemy = gs.players["opp"].units_on_board()[0]
            result = self._play(gs, actions, "armaments", target=enemy)
            self.assertTrue(result.get("ok"), result)
            self.assertEqual(enemy.damage, expected,
                             "卡组回合数<4 ⇒ 4 伤；≥4 ⇒ 改为 8 伤")

    def test_air_corps_replace(self):
        # cp 3：只单体 +1+1；cp 6：改为全体 +1+1
        for cp, expected in ((3, [1, 0]), (6, [1, 1])):
            gs, actions = self._mk({"self": {"cp": cp, "slots": 12,
                                            "hand": ["air_corps_ferrying"],
                                            "support": ["102nd_rifles", "102nd_rifles"]},
                                    "opp": {"cp": 10, "slots": 12}})
            units = gs.players["self"].units_on_board()
            result = self._play(gs, actions, "air_corps_ferrying", target=units[0])
            self.assertTrue(result.get("ok"), result)
            self.assertEqual([u.attack_delta for u in units], expected)

    def test_result_binding_kill_draws(self):
        # 高防目标：未消灭 ⇒ 不抽牌
        gs, actions = self._mk({"self": {"cp": 40, "slots": 12, "hand": ["awoken_giant"],
                                        "deck": ["102_grenadier"] * 5,
                                        "frontline": ["102nd_rifles"]},
                                "opp": {"cp": 10, "slots": 12,
                                        "frontline": ["101_infantry_regiment"]}})
        enemy = gs.players["opp"].units_on_board()[0]
        deck_before = len(gs.players["self"].deck)
        result = self._play(gs, actions, "awoken_giant", target=enemy)
        self.assertTrue(result.get("ok"), result)
        self.assertEqual(len(gs.players["self"].deck), deck_before,
                         "未消灭 ⇒ 不抽牌")
        # 低防目标：被消灭 ⇒ 抽 1 张
        gs, actions = self._mk({"self": {"cp": 40, "slots": 12, "hand": ["awoken_giant"],
                                        "deck": ["102_grenadier"] * 5,
                                        "frontline": ["102nd_rifles"]},
                                "opp": {"cp": 10, "slots": 12,
                                        "frontline": ["102nd_rifles"]}})
        enemy = gs.players["opp"].units_on_board()[0]
        deck_before = len(gs.players["self"].deck)
        result = self._play(gs, actions, "awoken_giant", target=enemy)
        self.assertTrue(result.get("ok"), result)
        self.assertEqual(enemy.zone, "discard")
        self.assertEqual(len(gs.players["self"].deck), deck_before - 1,
                         "被消灭 ⇒ 抽 1 张")

    def test_receipt_states(self):
        for card_id in ("armaments", "air_corps_ferrying", "awoken_giant"):
            with self.subTest(card=card_id):
                self.assertEqual(self.states.get(card_id), "触发派发已接线")


if __name__ == "__main__":
    unittest.main(verbosity=2)
