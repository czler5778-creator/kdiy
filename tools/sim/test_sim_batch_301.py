"""轮 301 守卫：R53 预报子系统（预报流程/入手/触发/观察者/天气减费/一回合一天气）。"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state
from movement import Movement
from combat import Combat
import auras
import turn_flow
import weather_forecast as wf
import receipt_execution_coverage as receipt


class Batch301Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.states = {row["card_id"]: row["state"] for row in receipt.audit(cls.facts)["rows"]}

    def _mk(self, spec, active="self"):
        gs = build_state(self.facts, spec)
        gs.active = active
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def test_forecast_flow_and_delivery(self):
        gs, actions = self._mk({"self": {"cp": 30, "slots": 8, "hand": [],
                                        "deck": ["102nd_rifles"] * 10},
                                "opp": {"cp": 30, "slots": 8, "deck": ["102nd_rifles"] * 10}})
        result = wf.forecast(actions, "self", direction="blue_sky", pick=0)
        self.assertTrue(result.get("ok"), result)
        self.assertEqual(len(result["shown"]), 3, "每费档展示 1 张，共 3 张")
        chosen = gs.weather_pending[0]["card_id"]
        gs.turn = 2
        delivered = wf.on_turn_begin(actions, "self")
        self.assertEqual(delivered[0]["card_id"], chosen)
        self.assertIn(chosen, [c.card_id for c in gs.players["self"].hand],
                      "下个友方回合抽牌后入手")

    def _count(self, char, line):  # noqa: unused helper placeholder
        return 0

    def test_observers(self):
        gs, actions = self._mk({"self": {"cp": 30, "slots": 8, "hand": [],
                                        "support": ["kawanishi_h8k", "22nd_pioneers",
                                                    "102nd_rifles"],
                                        "deck": ["102nd_rifles"] * 8},
                                "opp": {"cp": 30, "slots": 8, "deck": ["102nd_rifles"] * 8}})
        hand_before = len(gs.players["self"].hand)
        result = wf.forecast(actions, "self", direction="gale", pick=2)
        kinds = {row["kind"] for row in result["observers"]}
        self.assertIn("draw_one", kinds, "kawanishi_h8k：友方预报 ⇒ 抽 1")
        self.assertIn("group_buff_others", kinds, "22nd_pioneers：友方预报 ⇒ 其他友方 +1+1")
        self.assertEqual(len(gs.players["self"].hand), hand_before + 1)
        units = {u.card_id: (u.attack_delta, u.defense_delta)
                 for u in gs.players["self"].units_on_board()}
        self.assertEqual(units["22nd_pioneers"], (0, 0), "「其他」排除自身")
        self.assertEqual(units["kawanishi_h8k"], (1, 1))
        self.assertEqual(units["102nd_rifles"], (1, 1))

    def test_deploy_forecast_and_weather_discount(self):
        # 部署：预报
        for card_id in ("coastwatchers", "kawanishi_h8k"):
            gs, actions = self._mk({"self": {"cp": 30, "slots": 8, "hand": [card_id],
                                            "deck": ["102nd_rifles"] * 6},
                                    "opp": {"cp": 30, "slots": 8, "deck": ["102nd_rifles"] * 6}})
            self.assertTrue(actions.deploy("self", gs.players["self"].hand[0]).get("ok"))
            self.assertEqual(len(getattr(gs, 'weather_pending', []) or []), 1, card_id)
        # 天气牌 -1 花费
        gs, actions = self._mk({"self": {"cp": 30, "slots": 8, "support": ["coastwatchers"]},
                                "opp": {"cp": 30, "slots": 8}})
        wx = gs.new_instance("wx_blue_sky_2b", "self", "hand")
        gs.players["self"].hand.append(wx)
        self.assertEqual(auras.cost_delta(gs, wx), -1)

    def test_kingfisher_hq_attack_forecast(self):
        gs, actions = self._mk({"self": {"cp": 30, "slots": 8, "frontline": ["kingfisher"],
                                        "deck": ["102nd_rifles"] * 6},
                                "opp": {"cp": 30, "slots": 8, "hq": 30,
                                        "deck": ["102nd_rifles"] * 6}})
        unit = gs.players["self"].units_on_board()[0]
        result = Combat(actions).attack("self", unit, face=True)
        self.assertTrue(result.get("ok"), result)
        self.assertEqual(len(getattr(gs, 'weather_pending', []) or []), 1, '攻击敌方总部后预报')

    def test_duck_frontline_only_friendly_turn(self):
        for active, expected in (("self", (1, 1, 1)), ("opp", (0, 0, 0))):
            gs, actions = self._mk({"self": {"cp": 30, "slots": 8, "support": ["duck"]},
                                    "opp": {"cp": 30, "slots": 8}}, active=active)
            duck = gs.players["self"].units_on_board()[0]
            result = Movement(actions).move("self", duck, "frontline")
            self.assertTrue(result.get("ok"), result)
            self.assertEqual((duck.attack_delta, duck.defense_delta,
                              len(getattr(gs, 'weather_pending', []) or [])), expected, active)

    def test_weather_one_per_turn(self):
        gs, actions = self._mk({"self": {"cp": 30, "slots": 8, "hand": [],
                                        "deck": ["102nd_rifles"] * 8},
                                "opp": {"cp": 30, "slots": 8, "deck": ["102nd_rifles"] * 8}})
        # 入口牌也是"天气牌"（R53 一方一回合只能使用一个天气）
        gs.players["self"].hand.clear()
        first_card = gs.new_instance("blue_sky", "self", "hand")
        gs.players["self"].hand.append(first_card)
        first = actions.play_order("self", first_card)
        self.assertTrue(first.get("ok"), first)
        second_card = gs.new_instance("mist", "self", "hand")
        gs.players["self"].hand.append(second_card)
        second = actions.play_order("self", second_card)
        self.assertFalse(second.get("ok"), second)
        self.assertIn("天气", second.get("reason", ""))

    def test_receipt_states(self):
        for card_id in ("coastwatchers", "kawanishi_h8k", "22nd_pioneers", "duck"):
            with self.subTest(card=card_id):
                self.assertEqual(self.states.get(card_id), "触发派发已接线")
        # 轮 335：`kingfisher` 补了编译模板后，回执链把它归到「攻击后已接线」（同一实现层）。
        with self.subTest(card="kingfisher"):
            self.assertEqual(self.states.get("kingfisher"), "攻击后已接线")


if __name__ == "__main__":
    unittest.main(verbosity=2)
