"""轮 326 守卫（Lead 批次）：晋升抽 1 / 友方击杀抽 1 单位。"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state
from promotion import Promotion
import damage
import receipt_execution_coverage as receipt


class Batch326Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.states = {row["card_id"]: row["state"] for row in receipt.audit(cls.facts)["rows"]}

    def _mk(self, spec, active="self"):
        gs = build_state(self.facts, spec)
        gs.active = active
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def test_green_howards_draws_on_enemy_promotion(self):
        gs, _ = self._mk({"self": {"slots": 8, "support": ["green_howards"],
                                  "deck": ["102nd_rifles"] * 4},
                          "opp": {"slots": 8, "support": ["102_grenadier"]}})
        before = len(gs.players["self"].deck)
        result = Promotion(gs).promote(gs.players["opp"].units_on_board()[0])
        self.assertTrue(result.get("ok"), result)
        self.assertEqual(len(gs.players["self"].deck), before - 1, "单位升为老兵时抽 1")
        # 反例：没有 green_howards ⇒ 不抽
        gs2, _ = self._mk({"self": {"slots": 8, "deck": ["102nd_rifles"] * 4},
                           "opp": {"slots": 8, "support": ["102_grenadier"]}})
        before2 = len(gs2.players["self"].deck)
        Promotion(gs2).promote(gs2.players["opp"].units_on_board()[0])
        self.assertEqual(len(gs2.players["self"].deck), before2)

    def test_marder_draws_unit_on_friendly_kill(self):
        gs, actions = self._mk({"self": {"slots": 8, "support": ["marder_iii_h"],
                                        "deck": ["102nd_rifles"] * 4},
                                "opp": {"slots": 8, "support": ["1005th_rifles"]}})
        killer = gs.players["self"].units_on_board()[0]
        victim = gs.players["opp"].units_on_board()[0]
        before = len(gs.players["self"].hand)
        damage.destroy_unit(actions, victim, reason="test", killer=killer)
        self.assertEqual(len(gs.players["self"].hand), before + 1, "击杀敌方单位 ⇒ 抽 1 张单位")
        self.assertEqual(self.facts.get(gs.players["self"].hand[-1].card_id).get("type"), "infantry")
        # 反例：友方单位被消灭 ⇒ 不抽
        gs2, actions2 = self._mk({"self": {"slots": 8, "support": ["marder_iii_h", "1005th_rifles"]},
                                  "opp": {"slots": 8, "support": ["102nd_rifles"]}})
        before2 = len(gs2.players["self"].hand)
        own = next(u for u in gs2.players["self"].units_on_board() if u.card_id == "1005th_rifles")
        enemy = gs2.players["opp"].units_on_board()[0]
        damage.destroy_unit(actions2, own, reason="test", killer=enemy)
        self.assertEqual(len(gs2.players["self"].hand), before2)


    def test_m3a3_honey_on_friendly_draw(self):
        gs, actions = self._mk({"self": {"cp": 40, "slots": 8, "support": ["m3a3_honey"],
                                        "deck": ["102nd_rifles"] * 4},
                                "opp": {"cp": 40, "slots": 8}})
        before = gs.players["self"].hq
        actions.deck.draw("self", 1, actions)
        self.assertEqual(gs.players["self"].hq, before + 1, "友方抽 1 ⇒ 总部 +1 防御")

    def test_one_roof_with_two_lost_slots(self):
        import draw_trigger_family as dtf
        gs, actions = self._mk({"self": {"cp": 10, "slots": 0, "hand": ["one_roof"],
                                        "deck": ["102nd_rifles"] * 5},
                                "opp": {"cp": 40, "slots": 8}})
        dtf.record_slot_loss(actions, "self", 1)
        dtf.record_slot_loss(actions, "self", 1)
        deck_before = len(gs.players["self"].deck)
        cp_before = gs.players["self"].command_points
        result = actions.play_order("self", gs.players["self"].hand[0])
        self.assertTrue(result.get("ok"), result)
        self.assertEqual(len(gs.players["self"].deck), deck_before - 2, "抽 2 张")
        cost = int(self.facts.get("one_roof")["cost"])
        self.assertEqual(gs.players["self"].command_points, cp_before - cost + 4, "失去槽≥2 ⇒ +4 CP")

    def test_stiff_upper_lip_extra_draw_with_guard(self):
        gs, actions = self._mk({"self": {"cp": 40, "slots": 8, "hand": ["stiff_upper_lip"],
                                        "support": ["101st_bezhitsa"],
                                        "deck": ["102nd_rifles"] * 6},
                                "opp": {"cp": 40, "slots": 8}})
        before = len(gs.players["self"].deck)
        result = actions.play_order("self", gs.players["self"].hand[0])
        self.assertTrue(result.get("ok"), result)
        self.assertEqual(len(gs.players["self"].deck), before - 2, "有守护 ⇒ 抽 2")

    def test_synthetic_oil_grants_cp_next_turn(self):
        import turn_flow
        gs, actions = self._mk({"self": {"cp": 10, "slots": 8, "hand": ["synthetic_oil"],
                                        "deck": ["102nd_rifles"] * 6},
                                "opp": {"cp": 40, "slots": 8}})
        gs.turn = 3
        result = actions.play_order("self", gs.players["self"].hand[0])
        self.assertTrue(result.get("ok"), result)
        flow = turn_flow.TurnFlow(gs, actions)
        gs.turn = 5
        deck_before = len(gs.players["self"].deck)
        flow.begin("self")
        self.assertGreaterEqual(gs.players["self"].command_points, 10, "获得 10 个指挥点")
        self.assertLess(len(gs.players["self"].deck), deck_before, "并抽 1 张牌")

    def test_draw_trigger_receipt_states(self):
        for card_id in ("m3a3_honey", "one_roof", "stiff_upper_lip", "synthetic_oil"):
            with self.subTest(card=card_id):
                self.assertEqual(self.states.get(card_id), "触发派发已接线")


    def test_su100_attack_bonus_when_damaged(self):
        gs, actions = self._mk({"self": {"slots": 8, "support": ["su100"]},
                                "opp": {"cp": 40, "slots": 8}})
        unit = gs.players["self"].units_on_board()[0]
        base = unit.current_stats(self.facts, gs)["attack"]
        damage.damage_unit(actions, unit, 1, source="对战")
        self.assertEqual(unit.current_stats(self.facts, gs)["attack"], base + 4,
                         "受伤时 +4 攻击力")

    def test_winter_regiment_repairs_after_seize(self):
        from combat import Combat
        gs, actions = self._mk({"self": {"cp": 40, "slots": 8,
                                        "frontline": ["winter_regiment"]},
                                "opp": {"cp": 40, "slots": 8, "support": ["102nd_rifles"]}})
        unit = gs.players["self"].units_on_board()[0]
        unit.damage = 2
        target = gs.players["opp"].units_on_board()[0]
        result = Combat(actions).attack("self", unit, target=target)
        self.assertTrue(result.get("ok"), result)
        self.assertNotEqual(target.zone, "support", "目标被消灭（收缴成立）")
        self.assertEqual(unit.damage, 0, "收缴后完全修复本单位")

    def test_sapporo_gains_when_unit_leaves_without_destroy(self):
        import combat_keywords
        gs, actions = self._mk({"self": {"slots": 8,
                                        "support": ["sapporo_regiment", "1005th_rifles"]},
                                "opp": {"cp": 40, "slots": 8}})
        observer = next(u for u in gs.players["self"].units_on_board()
                        if u.card_id == "sapporo_regiment")
        mover = next(u for u in gs.players["self"].units_on_board()
                     if u.card_id == "1005th_rifles")
        before = combat_keywords.count(self.facts, observer)
        actions.retreat("self", mover)
        self.assertEqual((observer.attack_delta, observer.defense_delta), (1, 1))
        self.assertEqual(combat_keywords.count(self.facts, observer), before + 1,
                         "并获得 1 个随机对战词条")

    def test_damage_state_receipt_states(self):
        for card_id in ("su100", "winter_regiment", "sapporo_regiment"):
            with self.subTest(card=card_id):
                self.assertEqual(self.states.get(card_id), "触发派发已接线")

    def test_receipt_states(self):
        for card_id in ("green_howards", "marder_iii_h"):
            with self.subTest(card=card_id):
                self.assertEqual(self.states.get(card_id), "触发派发已接线")


if __name__ == "__main__":
    unittest.main(verbosity=2)
