"""轮 304 守卫：R53 天气 6k 九个变体 + jungle_fever_a 字面 + 对战伤害改写。"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state
from combat import Combat
import temporary_op_cost as toc
import receipt_execution_coverage as receipt


class Batch304Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.states = {row["card_id"]: row["state"] for row in receipt.audit(cls.facts)["rows"]}

    def _mk(self, spec, active="self"):
        gs = build_state(self.facts, spec)
        gs.active = active
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def _base(self):
        return {"self": {"cp": 40, "slots": 8, "deck": ["102nd_rifles"] * 10,
                         "hand": ["102nd_rifles", "102_grenadier"],
                         "support": ["102nd_rifles", "101_infantry_regiment"]},
                "opp": {"cp": 40, "slots": 8, "deck": ["102nd_rifles"] * 10,
                        "hand": ["102nd_rifles"] * 2,
                        "support": ["102nd_rifles", "101_infantry_regiment"]}}

    def _play_wx(self, card_id, **kw):
        gs, actions = self._mk(self._base())
        wx = gs.new_instance(card_id, "self", "hand")
        gs.players["self"].hand.append(wx)
        return gs, actions, actions.play_order("self", wx, **kw)

    def test_6a_hand_units_to_battlefield_pinned(self):
        gs, actions, result = self._play_wx("wx_blue_sky_6a")
        self.assertTrue(result.get("ok"), result)
        moved = result["result"]["moved"]
        self.assertEqual(len(moved), 2, "手中 2 个单位加入战场")
        for unit in gs.players["self"].units_on_board():
            if unit.inst in moved:
                self.assertTrue(unit.pin_expires_turn, "压制到回合结束")

    def test_6b_friendly_stats_perm(self):
        gs, actions, result = self._play_wx("wx_blue_sky_6b")
        self.assertTrue(result.get("ok"), result)
        self.assertEqual((gs.players["self"].units_on_board()[0].attack_delta,
                          gs.players["self"].units_on_board()[0].defense_delta), (3, 2))

    def test_6c_air_free_and_hq_hit(self):
        gs, actions = self._mk({"self": {"cp": 40, "slots": 8, "frontline": ["a20_havoc"],
                                        "deck": ["102nd_rifles"] * 5},
                                "opp": {"cp": 40, "slots": 8, "hq": 20,
                                        "support": ["101_infantry_regiment"],
                                        "deck": ["102nd_rifles"] * 5}})
        wx = gs.new_instance("wx_blue_sky_6c", "self", "hand")
        gs.players["self"].hand.append(wx)
        self.assertTrue(actions.play_order("self", wx).get("ok"))
        air = gs.players["self"].units_on_board()[0]
        self.assertLess(toc.total_op_cost(gs, air), 0, "空军行动花费为 0（基础 2 ⇒ 修正 -2）")
        hq_before = gs.players["opp"].hq
        victim = gs.players["opp"].units_on_board()[0]
        self.assertTrue(Combat(actions).attack("self", air, target=victim).get("ok"))
        self.assertLess(gs.players["opp"].hq, hq_before, "攻击时也对敌方总部造成伤害")

    def test_mist6a_remove_two_expensive(self):
        gs, actions, result = self._play_wx("wx_mist_6a")
        self.assertTrue(result.get("ok"), result)
        self.assertEqual(len(result["result"]["removed"]), 2)

    def test_mist6b_all_values_two(self):
        gs, actions, result = self._play_wx("wx_mist_6b")
        self.assertTrue(result.get("ok"), result)
        for unit in gs.players["self"].units_on_board():
            stats = unit.current_stats(self.facts, gs)
            self.assertEqual((stats["attack"], stats["defense"]), (2, 2))
            self.assertEqual(unit.action_cost_delta + 1, 2, "行动花费为 2（基础 1 ⇒ +1 修正）")

    def test_mist6c_infantry_extra_action(self):
        gs, actions = self._mk(self._base())
        infantry = next(u for u in gs.players["self"].units_on_board()
                        if self.facts.get(u.card_id)["type"] == "infantry")
        infantry.action_used = True
        infantry.attack_used = True
        wx = gs.new_instance("wx_mist_6c", "self", "hand")
        gs.players["self"].hand.append(wx)
        self.assertTrue(actions.play_order("self", wx).get("ok"))
        self.assertEqual((infantry.attack_delta, infantry.defense_delta), (2, 2))
        self.assertFalse(infantry.action_used, "能再次行动")
        self.assertFalse(infantry.attack_used, "能再次攻击")

    def test_gale6a_draw_and_hq_damage(self):
        gs, actions, result = self._play_wx("wx_gale_6a")
        self.assertTrue(result.get("ok"), result)
        self.assertGreater(result["result"]["hq_damage"], 0)
        self.assertLess(gs.players["self"].hq, 20)

    def test_gale6b_all_retreat(self):
        gs, actions, result = self._play_wx("wx_gale_6b")
        self.assertTrue(result.get("ok"), result)
        self.assertEqual(len(gs.players["self"].units_on_board()), 0)
        self.assertEqual(len(gs.players["opp"].units_on_board()), 0)

    def test_gale6c_target_and_adjacent(self):
        gs, actions = self._mk(self._base())
        target = gs.players["opp"].units_on_board()[0]
        wx = gs.new_instance("wx_gale_6c", "self", "hand")
        gs.players["self"].hand.append(wx)
        result = actions.play_order("self", wx, target=target)
        self.assertTrue(result.get("ok"), result)
        self.assertEqual(len(result["result"]["adjacent"]), 1, "相邻目标各 2 伤")

    def test_jungle_fever_a_literal(self):
        gs, actions, result = self._play_wx("wx_blue_sky_4a")
        self.assertTrue(result.get("ok"), result)
        for unit in gs.players["self"].units_on_board():
            self.assertEqual(unit.attack_delta, 3, "全体 +3 攻击力")
            self.assertTrue(unit.suppressed, "压制未攻击的友方单位（字面）")

    def test_6th_airlanding_boost(self):
        gs, actions = self._mk({"self": {"cp": 40, "slots": 8, "frontline": ["102nd_rifles"],
                                        "support": ["6th_airlanding_brigade"],
                                        "deck": ["102nd_rifles"] * 5},
                                "opp": {"cp": 40, "slots": 8, "support": ["101_infantry_regiment"],
                                        "hq": 20, "deck": ["102nd_rifles"] * 5}})
        attacker = next(u for u in gs.players["self"].units_on_board()
                        if u.card_id == "102nd_rifles")
        victim = gs.players["opp"].units_on_board()[0]
        result = Combat(actions).attack("self", attacker, target=victim)
        self.assertTrue(result.get("ok"), result)
        self.assertEqual(victim.damage, 3, "1 点对战伤害改为 3 点")

    def test_receipt_state(self):
        self.assertEqual(self.states.get("6th_airlanding_brigade"), "触发派发已接线")


if __name__ == "__main__":
    unittest.main(verbosity=2)
