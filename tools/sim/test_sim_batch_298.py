"""轮 298 守卫：洗切族（3rd_kure_snlf 洗切后自身临时行动费）。"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions, Event
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state
import effects_trigger_dispatch as td
import temporary_op_cost as toc
import receipt_execution_coverage as receipt


class Batch298Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.states = {row["card_id"]: row["state"] for row in receipt.audit(cls.facts)["rows"]}

    def _mk(self, spec):
        gs = build_state(self.facts, spec)
        gs.active = "self"
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def test_3rd_kure_temp_op_cost_on_shuffle(self):
        gs, actions = self._mk({"self": {"cp": 30, "slots": 12,
                                        "support": ["3rd_kure_snlf"]},
                                "opp": {"cp": 10, "slots": 12}})
        unit = gs.players["self"].units_on_board()[0]
        self.assertEqual(toc.total_op_cost(gs, unit), 0)
        receipts = td.fire_trigger(actions, "self",
                                   Event("deck_shuffled", side="self", ordinal=1))
        self.assertTrue(any(r.get("fired") for r in receipts), receipts)
        self.assertEqual(toc.total_op_cost(gs, unit), -1,
                         "友方洗切 ⇒ 自身 -1 行动花费（当回合）")

    def test_receipt_state(self):
        self.assertEqual(self.states.get("3rd_kure_snlf"), "触发派发已接线")


if __name__ == "__main__":
    unittest.main(verbosity=2)
