"""轮 322 守卫（teammate 并行首批）：复制族 4 张 + 观察者族 3 张的端到端集成。"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state
from combat import Combat
from movement import Movement
import copy_family_round2 as cfr
import turn_flow
import receipt_execution_coverage as receipt


class Batch322Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.states = {row["card_id"]: row["state"] for row in receipt.audit(cls.facts)["rows"]}

    def _mk(self, spec, active="self"):
        gs = build_state(self.facts, spec)
        gs.active = active
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def _play(self, gs, actions, card_id, **kw):
        card = next(c for c in gs.players["self"].hand if c.card_id == card_id)
        return actions.play_order("self", card, **kw)

    def test_colossus_copies_enemy_orders_into_deck(self):
        gs, actions = self._mk({"self": {"cp": 40, "slots": 8, "hand": ["colossus"],
                                        "deck": ["102nd_rifles"] * 5},
                                "opp": {"cp": 40, "slots": 8, "deck": ["punish"] * 5}})
        before = len(gs.players["self"].deck)
        result = self._play(gs, actions, "colossus")
        self.assertTrue(result.get("ok"), result)
        self.assertEqual(len(gs.players["self"].deck) - before, 3, "3 张敌方指令复制洗入")
        copies = [c for c in gs.players["self"].deck if c.card_id == "punish"]
        self.assertEqual(len(copies), 3)
        for copy in copies:
            self.assertIn("抽 1 张牌。", copy.granted_ability_text)

    def test_hell_on_wheels_copies_tank(self):
        gs, actions = self._mk({"self": {"cp": 40, "slots": 8, "hand": ["hell_on_wheels"],
                                        "support": ["m4_sherman"]},
                                "opp": {"cp": 40, "slots": 8}})
        tank = gs.players["self"].units_on_board()[0]
        hand_before = len(gs.players["self"].hand)
        result = self._play(gs, actions, "hell_on_wheels", target=tank)
        self.assertTrue(result.get("ok"), result)
        copy = next(c for c in gs.players["self"].hand if c.card_id == "m4_sherman")
        self.assertEqual(copy.action_cost_delta, -2, "-2 行动花费")
        self.assertTrue(result["result"]["doubled"], "谢尔曼攻击力翻倍")
        self.assertEqual(copy.current_stats(self.facts, gs)["attack"],
                         int(self.facts.get("m4_sherman").get("attack")) * 2)

    def test_second_front_returns_and_copies(self):
        gs, actions = self._mk({"self": {"cp": 40, "slots": 8, "hand": ["second_front"]},
                                "opp": {"cp": 40, "slots": 8,
                                        "support": ["104_panzergrenadier"]}})
        flow = turn_flow.TurnFlow(gs, actions)
        target = gs.players["opp"].units_on_board()[0]
        result = self._play(gs, actions, "second_front", target=target)
        self.assertTrue(result.get("ok"), result)
        self.assertEqual(len(gs.players["opp"].units_on_board()), 0, "先移除")
        gs.turn = 3
        flow.end("opp")
        gs.turn = 4
        flow.end("self")
        ids = [u.card_id for u in gs.players["opp"].units_on_board()]
        self.assertEqual(ids.count("104_panzergrenadier"), 2, "返回 1 + 复制 1")

    def test_38th_independent_restriction_and_slot_copy(self):
        gs, actions = self._mk({"self": {"cp": 40, "slots": 6,
                                        "support": ["38th_independent"],
                                        "hand": ["38th_independent", "38th_independent"],
                                        "deck": ["38th_independent"]},
                                "opp": {"cp": 40, "slots": 8}})
        unit = gs.players["self"].units_on_board()[0]
        self.assertFalse(Movement(actions).move("self", unit, "frontline").get("ok"),
                         "无法攻击或移动")
        cfr.copy_on_slot_loss(actions, "self")
        self.assertEqual(cfr.copy_count(gs, "self", "38th_independent"), 5)
        self.assertTrue(unit.inhibited, "复制数 ≥4 ⇒ 抑制本单位")

    def test_27_fsiliers_discounts_german_drawn_card(self):
        gs, actions = self._mk({"self": {"cp": 40, "slots": 8, "support": ["27_fsiliers"],
                                        "deck": ["stuka_87g"] * 2},
                                "opp": {"cp": 40, "slots": 8}})
        gs.players["self"].hand.clear()
        actions.deck.draw("self", 1, actions, normal_turn_draw=False)
        drawn = gs.players["self"].hand[-1]
        self.assertEqual(drawn.card_id, "stuka_87g")
        self.assertEqual(drawn.cost_delta, -1, "德国单位入手 ⇒ -1 花费")

    def test_2nd_michigan_gains_cp_on_expensive_action(self):
        gs, actions = self._mk({"self": {"cp": 10, "slots": 8, "support": ["2nd_michigan"],
                                        "frontline": ["116th_infantry_regiment"]},
                                "opp": {"cp": 40, "slots": 8}})
        unit = next(u for u in gs.players["self"].units_on_board()
                    if u.card_id == "116th_infantry_regiment")
        before = gs.players["self"].command_points
        result = actions.act("self", unit)
        self.assertTrue(result.get("ok"), result)
        self.assertEqual(result["cost"], 3)
        self.assertEqual(gs.players["self"].command_points, before - 3 + 2, "行动费 ≥3 ⇒ +2 CP")

    def test_511th_airborne_discounts_after_shock(self):
        gs, actions = self._mk({"self": {"cp": 40, "slots": 8, "frontline": ["511th_airborne"]},
                                "opp": {"cp": 40, "slots": 8,
                                        "support": ["101_infantry_regiment"]}})
        unit = gs.players["self"].units_on_board()[0]
        result = Combat(actions).attack("self", unit,
                                        target=gs.players["opp"].units_on_board()[0])
        self.assertTrue(result.get("ok"), result)
        self.assertTrue(getattr(unit, "shock_spent", False), "冲击已消耗")
        self.assertEqual(unit.action_cost_delta, -3, "冲击后 -3 行动花费")

    def test_receipt_states(self):
        for card_id in ("colossus", "hell_on_wheels", "second_front", "38th_independent",
                        "27_fsiliers", "2nd_michigan", "511th_airborne"):
            with self.subTest(card=card_id):
                self.assertEqual(self.states.get(card_id), "触发派发已接线")


if __name__ == "__main__":
    unittest.main(verbosity=2)
