"""轮 302 守卫：R53 天气牌效果本体（2k 九个变体）与两张真卡。"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state
import temporary_op_cost as toc
import receipt_execution_coverage as receipt


class Batch302Tests(unittest.TestCase):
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
                         "hand": ["102nd_rifles"], "support": ["102nd_rifles"]},
                "opp": {"cp": 40, "slots": 8, "deck": ["102nd_rifles"] * 10,
                        "hand": ["102nd_rifles"] * 2,
                        "support": ["101_infantry_regiment"]}}

    def _play_wx(self, card_id, **kw):
        spec = self._base()
        gs, actions = self._mk(spec)
        wx = gs.new_instance(card_id, "self", "hand")
        gs.players["self"].hand.append(wx)
        return gs, actions, actions.play_order("self", wx, **kw)

    def test_blue_sky_2a_stats_by_type(self):
        gs, actions, result = self._play_wx("wx_blue_sky_2a")
        self.assertTrue(result.get("ok"), result)
        ground = gs.players["self"].units_on_board()[0]
        self.assertEqual(ground.attack_delta, 2, "陆军 +2")

    def test_blue_sky_2b_temp_op_cost(self):
        gs, actions, result = self._play_wx("wx_blue_sky_2b")
        self.assertTrue(result.get("ok"), result)
        unit = gs.players["self"].units_on_board()[0]
        self.assertEqual(unit.attack_delta, 1)
        self.assertEqual(toc.total_op_cost(gs, unit), -1)

    def test_blue_sky_2c_deploy_random_damage(self):
        spec = self._base()
        gs, actions = self._mk(spec)
        wx = gs.new_instance("wx_blue_sky_2c", "self", "hand")
        gs.players["self"].hand.append(wx)
        self.assertTrue(actions.play_order("self", wx).get("ok"))
        deploy_card = gs.players["self"].hand[0]
        self.assertTrue(actions.deploy("self", deploy_card).get("ok"))
        self.assertTrue(any(row[0] == "weather_deploy_damage" for row in gs.log),
                        "部署时随机对敌方目标造成等同攻击力伤害")

    def test_mist_2a_defense_distribute(self):
        gs, actions, result = self._play_wx("wx_mist_2a")
        self.assertTrue(result.get("ok"), result)
        total = sum(u.defense_delta for u in gs.players["self"].units_on_board())
        self.assertEqual(total, 6, "6 点防御力随机分配（全部落在友方单位上）")

    def test_mist_2b_inhibit_and_draw(self):
        spec = self._base()
        gs, actions = self._mk(spec)
        wx = gs.new_instance("wx_mist_2b", "self", "hand")
        gs.players["self"].hand.append(wx)
        target = gs.players["opp"].units_on_board()[0]
        deck_before = len(gs.players["self"].deck)
        result = actions.play_order("self", wx, target=target)
        self.assertTrue(result.get("ok"), result)
        self.assertTrue(target.inhibited)
        self.assertEqual(len(gs.players["self"].deck), deck_before - 1)

    def test_mist_2c_enemy_attack_down(self):
        gs, actions, result = self._play_wx("wx_mist_2c")
        self.assertTrue(result.get("ok"), result)
        self.assertEqual(gs.players["opp"].units_on_board()[0].attack_delta, -1)

    def test_gale_2a_damage_distribute(self):
        gs, actions, result = self._play_wx("wx_gale_2a")
        self.assertTrue(result.get("ok"), result)
        self.assertTrue(result["result"]["dealt"], "至少分配一次伤害")

    def test_gale_2b_hand_cost_swap(self):
        gs, actions, result = self._play_wx("wx_gale_2b")
        self.assertTrue(result.get("ok"), result)
        deltas = [c.cost_delta for c in gs.players["opp"].hand]
        self.assertIn(1, deltas, "随机 1 张敌方手牌 +1 花费")

    def test_gale_2c_random_enemy_damage(self):
        gs, actions, result = self._play_wx("wx_gale_2c")
        self.assertTrue(result.get("ok"), result)
        self.assertIn("victim", result["result"])

    def test_task_force_leftmost_branch(self):
        for leftmost, expected in ((True, 3), (False, 2)):
            gs, actions = self._mk({"self": {"cp": 40, "slots": 8, "hand": ["102nd_rifles"],
                                            "deck": ["102nd_rifles"] * 8},
                                    "opp": {"cp": 40, "slots": 8,
                                            "support": ["101_infantry_regiment"]}})
            card = gs.new_instance("task_force_44", "self", "hand")
            if leftmost:
                gs.players["self"].hand.insert(0, card)
            else:
                gs.players["self"].hand.append(card)
            target = gs.players["opp"].units_on_board()[0]
            before = target.damage
            result = actions.play_order("self", card, target=target)
            self.assertTrue(result.get("ok"), result)
            self.assertEqual(target.damage - before, expected, leftmost)
            self.assertEqual(len(getattr(gs, "weather_pending", []) or []), 1, "预报已登记")

    def test_us_weather_bureau_choice(self):
        for choice, expect_pending, expect_hand_delta in ((0, 1, -1), (1, 0, 0)):
            gs, actions = self._mk({"self": {"cp": 40, "slots": 8, "hand": [],
                                            "deck": ["102nd_rifles"] * 8},
                                    "opp": {"cp": 40, "slots": 8,
                                            "deck": ["102nd_rifles"] * 8}})
            card = gs.new_instance("us_weather_bureau", "self", "hand")
            gs.players["self"].hand.append(card)
            hand_before = len(gs.players["self"].hand)
            result = actions.play_order("self", card, choice=choice)
            self.assertTrue(result.get("ok"), result)
            self.assertEqual(len(getattr(gs, "weather_pending", []) or []), expect_pending)
            self.assertEqual(len(gs.players["self"].hand) - hand_before, expect_hand_delta)

    def test_receipt_states(self):
        for card_id in ("task_force_44", "us_weather_bureau"):
            with self.subTest(card=card_id):
                self.assertIn(self.states.get(card_id), ("触发派发已接线", "打出即结算"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
