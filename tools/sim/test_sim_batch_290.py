"""轮 290 守卫：katzmann 临时行动费与 6th_marine 天气条件闪击/零费。"""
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


class Batch290Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.states = {row["card_id"]: row["state"] for row in receipt.audit(cls.facts)["rows"]}

    def _mk(self, spec):
        gs = build_state(self.facts, spec)
        gs.active = "self"
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def test_katzmann_temp_op_cost(self):
        gs, actions = self._mk({"self": {"cp": 30, "slots": 12,
                                        "support": ["katzmann_regiment"],
                                        "hand": ["102nd_rifles"]},
                                "opp": {"cp": 10, "slots": 12}})
        katzmann = gs.players["self"].units_on_board()[0]
        self.assertEqual(toc.total_op_cost(gs, katzmann), 0)
        actions.deploy("self", gs.players["self"].hand[0])
        self.assertEqual(toc.total_op_cost(gs, katzmann), 1,
                         "友方使用卡牌 ⇒ 自身 +1 行动花费（当回合）")

    def test_marine_weather_condition(self):
        gs, actions = self._mk({"self": {"cp": 30, "slots": 12,
                                        "support": ["6th_marine_regiment"],
                                        "hand": ["blue_sky"]},
                                "opp": {"cp": 10, "slots": 12}})
        marine = gs.players["self"].units_on_board()[0]
        self.assertNotIn("blitz", Combat(actions).keywords(marine))
        self.assertFalse(toc.op_cost_is_zero(gs, marine))
        actions.play_order("self", gs.players["self"].hand[0])
        self.assertIn("blitz", Combat(actions).keywords(marine),
                      "本回合用过晴天 ⇒ 具有闪击")
        self.assertTrue(toc.op_cost_is_zero(gs, marine), "行动花费为 0")

    def test_receipt_states(self):
        for card_id in ("katzmann_regiment", "6th_marine_regiment"):
            with self.subTest(card=card_id):
                self.assertEqual(self.states.get(card_id), "触发派发已接线")


if __name__ == "__main__":
    unittest.main(verbosity=2)
