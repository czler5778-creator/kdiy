"""轮 296 守卫：条件感知模板两分支（desert_push/punish）、结果绑定+群组临时行动费（breakthrough）、
R60 重复效果（crossfire）。"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state
import revealed_state
import temporary_op_cost as toc
import effects_repeat_until_no_kill as runkill
import receipt_execution_coverage as receipt


class Batch296Tests(unittest.TestCase):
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

    def test_desert_push_repairs_and_unpins(self):
        for pinned in (False, True):
            gs, actions = self._mk({"self": {"cp": 30, "slots": 12, "hand": ["desert_push"],
                                            "support": ["102nd_rifles"]},
                                    "opp": {"cp": 10, "slots": 12}})
            unit = gs.players["self"].units_on_board()[0]
            unit.damage = 1
            unit.suppressed = pinned
            result = self._play(gs, actions, "desert_push", target=unit)
            self.assertTrue(result.get("ok"), result)
            self.assertEqual(unit.damage, 0, "完全修复")
            self.assertFalse(unit.suppressed, "若被压制 ⇒ 移除压制")

    def test_punish_draws_only_if_revealed(self):
        for reveal in (False, True):
            gs, actions = self._mk({"self": {"cp": 30, "slots": 12, "hand": ["punish"],
                                            "deck": ["102_grenadier"] * 5},
                                    "opp": {"cp": 10, "slots": 12,
                                            "hand": ["102nd_rifles"] * 3}})
            if reveal:
                for card in gs.players["opp"].hand:
                    revealed_state.reveal(gs, card)
            deck_before = len(gs.players["self"].deck)
            result = self._play(gs, actions, "punish")
            self.assertTrue(result.get("ok"), result)
            self.assertEqual(len(gs.players["opp"].hand), 2, "敌方随机弃 1 张")
            expected = deck_before - 1 if reveal else deck_before
            self.assertEqual(len(gs.players["self"].deck), expected,
                             "若是明牌才抽 1 张")

    def test_breakthrough_temp_op_cost_on_kill(self):
        for victim, expected in (("101_infantry_regiment", 0), ("102nd_rifles", -1)):
            gs, actions = self._mk({"self": {"cp": 40, "slots": 12,
                                            "hand": ["breakthrough"],
                                            "support": ["102nd_rifles"]},
                                    "opp": {"cp": 10, "slots": 12, "support": [victim]}})
            friendly = gs.players["self"].units_on_board()[0]
            enemy = gs.players["opp"].units_on_board()[0]
            result = self._play(gs, actions, "breakthrough", target=enemy)
            self.assertTrue(result.get("ok"), result)
            self.assertEqual(toc.total_op_cost(gs, friendly), expected,
                             "被消灭才获得 -1 行动花费")

    def test_crossfire_repeats_until_no_kill(self):
        # 低防：一轮全灭 ⇒ 第二轮无消灭即停
        gs, actions = self._mk({"self": {"cp": 30, "slots": 12, "hand": ["crossfire"]},
                                "opp": {"cp": 10, "slots": 12,
                                        "support": ["102nd_rifles", "102nd_rifles"]}})
        result = self._play(gs, actions, "crossfire")
        self.assertTrue(result.get("ok"), result)
        iterations = result["result"]["iterations"]
        self.assertEqual(iterations[0]["killed"], 2)
        self.assertEqual(iterations[-1]["killed"], 0, "无消灭即停")
        # 高防：一轮无消灭 ⇒ 只一轮
        gs, actions = self._mk({"self": {"cp": 30, "slots": 12, "hand": ["crossfire"]},
                                "opp": {"cp": 10, "slots": 12,
                                        "support": ["101_infantry_regiment"]}})
        result = self._play(gs, actions, "crossfire")
        self.assertEqual(len(result["result"]["iterations"]), 1)
        self.assertLessEqual(len(result["result"]["iterations"]), 200, "R60 护栏")

    def test_receipt_states(self):
        for card_id in ("desert_push", "punish", "breakthrough", "crossfire"):
            with self.subTest(card=card_id):
                self.assertEqual(self.states.get(card_id), "触发派发已接线")


if __name__ == "__main__":
    unittest.main(verbosity=2)
