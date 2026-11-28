"""轮 284 守卫：条件晋升（若<条件>/若有友方“X”，升为老兵）——回合开始两阶段评估。"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state
from turn_flow import TurnFlow
from promotion import Promotion, promotion_trigger
import receipt_execution_coverage as receipt


class Batch284Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.states = {row["card_id"]: row["state"] for row in receipt.audit(cls.facts)["rows"]}

    def _mk(self, spec):
        gs = build_state(self.facts, spec)
        gs.active = "self"
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def test_generic_conditional_trigger_recognised(self):
        unit = type("U", (), {"card_id": "cedar_division"})()
        gs, _a = self._mk({"self": {"cp": 30, "slots": 3,
                                    "support": ["cedar_division"]},
                           "opp": {"cp": 10, "slots": 12}})
        unit = gs.players["self"].units_on_board()[0]
        self.assertEqual(promotion_trigger(self.facts, unit), ("conditional", None))

    def test_mutual_named_conditions_both_promote(self):
        gs, actions = self._mk({"self": {"cp": 30, "slots": 12,
                                         "support": ["119_grenadier", "35_grenadier"]},
                                "opp": {"cp": 10, "slots": 12}})
        TurnFlow(gs, actions).begin("self")
        names = [u.card_id for u in gs.players["self"].units_on_board()]
        self.assertIn("119_grenadier_vet", names)
        self.assertIn("35_grenadier_vet", names, "两阶段评估：互相作为条件也能同时晋升")

    def test_cedar_slots_condition(self):
        gs, actions = self._mk({"self": {"cp": 30, "slots": 2,
                                         "support": ["cedar_division"]},
                                "opp": {"cp": 10, "slots": 12}})
        TurnFlow(gs, actions).begin("self")
        self.assertEqual(gs.players["self"].units_on_board()[0].card_id,
                         "cedar_division_vet", "槽数 ≤ 4 ⇒ 升为老兵")

    def test_cedar_condition_false_keeps_unit(self):
        gs, actions = self._mk({"self": {"cp": 30, "slots": 12,
                                         "support": ["cedar_division"]},
                                "opp": {"cp": 10, "slots": 12}})
        TurnFlow(gs, actions).begin("self")
        self.assertEqual(gs.players["self"].units_on_board()[0].card_id, "cedar_division")

    def test_119_alone_not_promoted(self):
        gs, _a = self._mk({"self": {"cp": 30, "slots": 12, "support": ["119_grenadier"]},
                           "opp": {"cp": 10, "slots": 12}})
        Promotion(gs).on_turn_start("self")
        self.assertEqual(gs.players["self"].units_on_board()[0].card_id, "119_grenadier",
                         "没有第 35 掷弹兵团 ⇒ 不晋升")

    def test_receipt_states(self):
        for card_id in ("119_grenadier", "35_grenadier", "cedar_division"):
            with self.subTest(card=card_id):
                self.assertEqual(self.states.get(card_id), "触发派发已接线")


if __name__ == "__main__":
    unittest.main(verbosity=2)
