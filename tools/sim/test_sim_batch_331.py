"""轮 331 守卫（Lead 批次）。"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state
import naval_rules
import turn_flow
import receipt_execution_coverage as receipt


class Batch331Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.states = {row["card_id"]: row["state"] for row in receipt.audit(cls.facts)["rows"]}

    def _mk(self, spec, active="self"):
        gs = build_state(self.facts, spec)
        gs.active = active
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def test_asw_patrol_slots_and_ally_kill(self):
        usa = next(cid for cid, c in self.facts.catalog.cards.items()
                   if c.get("faction") == "USA")
        germany = next(cid for cid, c in self.facts.catalog.cards.items()
                       if c.get("faction") == "Germany")
        gs, actions = self._mk({"self": {"cp": 40, "slots": 4, "hand": ["asw_patrol"],
                                        "deck": [germany] * 6 + [usa]},
                                "opp": {"cp": 40, "slots": 8,
                                        "support": ["1005th_rifles"]}})
        before = gs.players["self"].slots
        result = actions.play_order("self", gs.players["self"].hand[0])
        self.assertTrue(result.get("ok"), result)
        self.assertEqual(gs.players["self"].slots, before + 3, "+3 指挥点槽")
        self.assertEqual(gs.players["opp"].units_on_board(), [], "美国是盟国 ⇒ 随机消灭 1 个敌方单位")

    def test_royal_fusiliers_swaps_attack_and_action_cost(self):
        gs, actions = self._mk({"self": {"cp": 40, "slots": 8,
                                        "support": ["royal_fusiliers"],
                                        "hand": ["tactical_strike"]},
                                "opp": {"cp": 40, "slots": 8,
                                        "support": ["1005th_rifles"]}})
        unit = gs.players["self"].units_on_board()[0]
        self.assertEqual(unit.current_stats(self.facts, gs)["attack"], 0)
        result = actions.play_order("self", gs.players["self"].hand[0],
                                    target=gs.players["opp"].units_on_board()[0])
        self.assertTrue(result.get("ok"), result)
        self.assertEqual(unit.current_stats(self.facts, gs)["attack"], 3,
                         "攻击力与行动花费交换（0↔3）")
        self.assertEqual(unit.action_cost_delta, -3)

    def test_betasom_naval_until_next_turn_end(self):
        gs, actions = self._mk({"self": {"cp": 40, "slots": 8, "hand": ["betasom"],
                                        "deck": ["102nd_rifles"] * 6},
                                "opp": {"cp": 40, "slots": 8}})
        gs.turn = 4
        result = actions.play_order("self", gs.players["self"].hand[0], choice=0)
        self.assertTrue(result.get("ok"), result)
        developed = result["result"]["developed"]
        self.assertIn(developed, ("uss_the_sullivans", "uss_wasp", "hms_hermes") or (developed,))
        top = gs.players["self"].deck[0]
        self.assertTrue(naval_rules.is_naval_instance(gs, top), "卡组顶算作海军")
        flow = turn_flow.TurnFlow(gs, actions)
        gs.turn = 5
        flow.end("self")
        self.assertFalse(naval_rules.is_naval_instance(gs, top), "下个友方回合结束回收")


    def test_pact_of_steel_four_rounds(self):
        gs, actions = self._mk({"self": {"cp": 40, "slots": 8, "hand": ["pact_of_steel"],
                                        "deck": ["102nd_rifles"] * 8},
                                "opp": {"cp": 40, "slots": 8,
                                        "deck": ["102_grenadier"] * 8}})
        result = actions.play_order("self", gs.players["self"].hand[0])
        self.assertTrue(result.get("ok"), result)
        self.assertGreaterEqual(len(gs.players["self"].discard), 4, "4 轮各弃 1")
        self.assertGreaterEqual(len(gs.players["opp"].discard), 4)

    def test_scrap_metal_discard_and_seized_cp(self):
        unit = "1005th_rifles"
        for seized, want_cp in ((False, 2), (True, 6)):
            gs, actions = self._mk({"self": {"cp": 3, "slots": 8,
                                            "hand": ["scrap_metal", unit],
                                            "deck": ["102nd_rifles"] * 4},
                                    "opp": {"cp": 40, "slots": 8}})
            target = next(c for c in gs.players["self"].hand if c.card_id == unit)
            if seized:
                gs.seized_copies = {target.inst}
            card = next(c for c in gs.players["self"].hand if c.card_id == "scrap_metal")
            result = actions.play_order("self", card, target=target)
            self.assertTrue(result.get("ok"), result)
            self.assertIn(target, gs.players["self"].discard, "单位被弃掉")
            self.assertEqual(gs.players["self"].command_points, want_cp,
                             "收缴单位 ⇒ +4 指挥点（已扣 1 费）")

    def test_universal_carrier_plan(self):
        gs, actions = self._mk({"self": {"cp": 40, "slots": 8,
                                        "support": ["universal_carrier"], "hand": ["plan"]},
                                "opp": {"cp": 40, "slots": 8}})
        result = actions.play_order("self", gs.players["self"].hand[0])
        self.assertTrue(result.get("ok"), result)
        self.assertEqual(result.get("cost"), 1, "计划 -1 花费（2→1）")
        self.assertEqual([c.card_id for c in gs.players["self"].hand], ["blast"],
                         "使用计划 ⇒ 加 1 张爆破")

    def test_token_upgrade_receipt_states(self):
        for card_id in ("pact_of_steel", "scrap_metal", "universal_carrier"):
            with self.subTest(card=card_id):
                self.assertEqual(self.states.get(card_id), "触发派发已接线")


    def test_hago_damages_order_player_hq(self):
        gs, actions = self._mk({"self": {"cp": 40, "slots": 8, "support": ["type_95_hago"]},
                                "opp": {"cp": 40, "slots": 8,
                                        "hand": ["precision_bombing"], "hq": 20}}, "opp")
        result = actions.play_order("opp", gs.players["opp"].hand[0],
                                    target=gs.players["self"].units_on_board()[0])
        self.assertTrue(result.get("ok"), result)
        self.assertEqual(gs.players["opp"].hq, 19, "出令方总部 1 伤")

    def test_t28_returns_to_deck_on_pincer_death(self):
        import damage
        import pincer_rules
        gs, actions = self._mk({"self": {"cp": 40, "slots": 8,
                                        "support": ["t28", "101_infantry_regiment"]},
                                "opp": {"cp": 40, "slots": 8}})
        t28 = next(u for u in gs.players["self"].units_on_board() if u.card_id == "t28")
        partner = next(u for u in gs.players["self"].units_on_board()
                       if u.card_id == "101_infantry_regiment")
        pincer_rules.link(gs, t28, partner)
        damage.destroy_unit(actions, t28, reason="test")
        self.assertEqual(t28.zone, "deck", "返回所有者卡组顶")
        self.assertIs(gs.players["self"].deck[0], t28)

    def test_counter_observer_receipt_states(self):
        for card_id in ("type_95_hago", "lysander_pl", "t28"):
            with self.subTest(card=card_id):
                self.assertEqual(self.states.get(card_id), "触发派发已接线")

    def test_receipt_states(self):
        for card_id in ("asw_patrol", "betasom"):  # 轮 335：royal_fusiliers 回执桶改为「使用指令观察者已接线」
            with self.subTest(card=card_id):
                self.assertEqual(self.states.get(card_id), "触发派发已接线")

        # 轮 335：编译器桥接后回执把它归入「使用指令观察者已接线」（同一实现层，非缺口）。
        with self.subTest(card="royal_fusiliers"):
            self.assertEqual(self.states.get("royal_fusiliers"), "使用指令观察者已接线")

if __name__ == "__main__":
    unittest.main(verbosity=2)
