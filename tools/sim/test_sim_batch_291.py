"""轮 291 守卫：m4_sherman_pl（本回合用过流亡牌 ⇒ 闪击 + 行动费 0）。"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state
from combat import Combat
import clause_chain
import temporary_op_cost as toc
import receipt_execution_coverage as receipt


class Batch291Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.states = {row["card_id"]: row["state"] for row in receipt.audit(cls.facts)["rows"]}

    def _mk(self, spec):
        gs = build_state(self.facts, spec)
        gs.active = "self"
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def test_exile_used_condition(self):
        gs, actions = self._mk({"self": {"cp": 40, "slots": 12,
                                        "support": ["m4_sherman_pl"],
                                        "hand": ["1st_grenadier_regiment"]},
                                "opp": {"cp": 10, "slots": 12}})
        m4 = gs.players["self"].units_on_board()[0]
        self.assertNotIn("blitz", Combat(actions).keywords(m4))
        self.assertFalse(toc.op_cost_is_zero(gs, m4))
        actions.deploy("self", gs.players["self"].hand[0])
        self.assertIn("blitz", Combat(actions).keywords(m4),
                      "本回合用过流亡牌 ⇒ 闪击")
        self.assertTrue(toc.op_cost_is_zero(gs, m4), "行动花费减为 0")
        self.assertTrue(clause_chain.predicate(gs, self.facts, "self", m4, "友方使用过流亡牌"))

    def test_receipt_state(self):
        self.assertEqual(self.states.get("m4_sherman_pl"), "触发派发已接线")


if __name__ == "__main__":
    unittest.main(verbosity=2)
