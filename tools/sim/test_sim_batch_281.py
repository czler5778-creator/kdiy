"""轮 281 守卫：反制触发类手牌被动（sturmbrigade/mig_3）＋ 友方死亡后部署费 0（35th_rifle）。"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state
import auras
import damage
import effects_hand_passive as hand_passive
import receipt_execution_coverage as receipt


class Batch281Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.states = {row["card_id"]: row["state"] for row in receipt.audit(cls.facts)["rows"]}

    def _mk(self, spec):
        gs = build_state(self.facts, spec)
        gs.active = "self"
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def _cost(self, gs, card_id):
        card = next(c for c in gs.players["self"].hand if c.card_id == card_id)
        return auras.cost_delta(gs, card)

    def test_friendly_counter_cost(self):
        gs, actions = self._mk({"self": {"cp": 40, "slots": 12,
                                         "hand": ["sturmbrigade_rhodos", "sisu"]},
                                "opp": {"cp": 10, "slots": 12}})
        sisu = next(c for c in gs.players["self"].hand if c.card_id == "sisu")
        self.assertTrue(actions.activate_counter("self", sisu).get("ok"))
        self.assertEqual(self._cost(gs, "sturmbrigade_rhodos"), 0)
        damage.damage_hq(actions, "self", 2, source="测试")
        self.assertEqual(self._cost(gs, "sturmbrigade_rhodos"), -2, "友方反制触发 ⇒ -2")

    def test_enemy_counter_cost(self):
        gs, actions = self._mk({"self": {"cp": 40, "slots": 12, "hand": ["mig_3"]},
                                "opp": {"cp": 40, "slots": 12, "hand": ["sisu"]}})
        gs.active = "opp"
        opp_sisu = next(c for c in gs.players["opp"].hand if c.card_id == "sisu")
        self.assertTrue(actions.activate_counter("opp", opp_sisu).get("ok"))
        gs.active = "self"
        self.assertEqual(self._cost(gs, "mig_3"), 0)
        damage.damage_hq(actions, "opp", 2, source="测试")
        self.assertEqual(self._cost(gs, "mig_3"), -2, "敌方反制触发 ⇒ -2")

    def test_zero_deploy_cost_after_friendly_death(self):
        gs, actions = self._mk({"self": {"cp": 40, "slots": 12,
                                         "hand": ["35th_rifle_regiment"],
                                         "support": ["102nd_rifles"]},
                                "opp": {"cp": 10, "slots": 12}})
        card = next(c for c in gs.players["self"].hand if c.card_id == "35th_rifle_regiment")
        printed = self.facts.get("35th_rifle_regiment").get("cost")
        self.assertGreater(printed or 0, 0)
        self.assertEqual(actions.deploy_cost("self", card), printed)
        damage.destroy_unit(actions, gs.players["self"].units_on_board()[0])
        self.assertEqual(actions.deploy_cost("self", card), 0,
                         "本回合有友方单位被消灭 ⇒ 部署花费为 0")

    def test_zero_cost_rule_is_not_always_on(self):
        gs, _a = self._mk({"self": {"cp": 40, "slots": 12, "hand": ["35th_rifle_regiment"]},
                            "opp": {"cp": 10, "slots": 12}})
        self.assertFalse(hand_passive.zero_cost_active(
            gs, next(c for c in gs.players["self"].hand if c.card_id == "35th_rifle_regiment")))

    def test_receipt_states(self):
        for card_id in ("sturmbrigade_rhodos", "mig_3", "35th_rifle_regiment"):
            with self.subTest(card=card_id):
                self.assertEqual(self.states.get(card_id), "触发派发已接线")


if __name__ == "__main__":
    unittest.main(verbosity=2)
