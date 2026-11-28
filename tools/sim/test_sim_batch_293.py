"""轮 293 守卫：shock_attack（本回合失去烟幕 ⇒ +2+2，回合结束回收）。"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state
from movement import Movement
from turn_flow import TurnFlow
import receipt_execution_coverage as receipt


class Batch293Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.states = {row["card_id"]: row["state"] for row in receipt.audit(cls.facts)["rows"]}

    def _mk(self, spec):
        gs = build_state(self.facts, spec)
        gs.active = "self"
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def test_smoke_loss_temporary_buff(self):
        gs, actions = self._mk({"self": {"cp": 40, "slots": 12, "hand": ["shock_attack"],
                                        "support": ["104th_infantry_regiment"],
                                        "frontline": ["102nd_rifles"]},
                                "opp": {"cp": 10, "slots": 12}})
        unit = gs.players["self"].units_on_board()[0]
        self.assertIn("smokescreen", self.facts.effective_attributes(unit))
        card = next(c for c in gs.players["self"].hand if c.card_id == "shock_attack")
        self.assertTrue(actions.play_order("self", card).get("ok"))
        self.assertTrue(Movement(actions).move("self", unit, "frontline").get("ok"))
        self.assertTrue(getattr(unit, "lost_smokescreen", False))
        self.assertEqual((unit.attack_delta, unit.defense_delta), (2, 2))
        TurnFlow(gs, actions).end("self")
        self.assertEqual((unit.attack_delta, unit.defense_delta), (0, 0),
                         "回合结束 ⇒ 临时增益回收")

    def test_receipt_state(self):
        self.assertEqual(self.states.get("shock_attack"), "触发派发已接线")


if __name__ == "__main__":
    unittest.main(verbosity=2)
