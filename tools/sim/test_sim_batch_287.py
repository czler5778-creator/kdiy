"""轮 287 守卫：冲击后晋升（matilda_mk_iv）真实攻击流程。"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state
from combat import Combat
import receipt_execution_coverage as receipt


class Batch287Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.states = {row["card_id"]: row["state"] for row in receipt.audit(cls.facts)["rows"]}

    def _mk(self, spec):
        gs = build_state(self.facts, spec)
        gs.active = "self"
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def test_shock_attack_promotes(self):
        gs, actions = self._mk({"self": {"cp": 30, "slots": 12,
                                        "frontline": ["matilda_mk_iv"]},
                                "opp": {"cp": 10, "slots": 12,
                                        "frontline": ["102nd_rifles"]}})
        matilda = next(u for u in gs.players["self"].units_on_board()
                       if u.card_id == "matilda_mk_iv")
        enemy = gs.players["opp"].units_on_board()[0]
        self.assertIn("shock", Combat(actions).keywords(matilda))
        result = Combat(actions).attack("self", matilda, enemy)
        self.assertTrue(result.get("ok"), result)
        self.assertTrue(getattr(matilda, "shock_spent", False))
        self.assertEqual(matilda.card_id, "matilda_mk_iv_vet", "冲击后 ⇒ 升为老兵")

    def test_non_shock_attack_does_not_promote(self):
        gs, actions = self._mk({"self": {"cp": 30, "slots": 12,
                                         "frontline": ["102nd_rifles"],
                                         "support": ["matilda_mk_iv"]},
                                "opp": {"cp": 10, "slots": 12,
                                        "frontline": ["102nd_rifles"]}})
        attacker = next(u for u in gs.players["self"].units_on_board()
                        if u.card_id == "102nd_rifles")
        watcher = next(u for u in gs.players["self"].units_on_board()
                       if u.card_id == "matilda_mk_iv")
        enemy = gs.players["opp"].units_on_board()[0]
        Combat(actions).attack("self", attacker, enemy)
        self.assertEqual(watcher.card_id, "matilda_mk_iv", "非冲击攻击不触发")

    def test_receipt_state(self):
        self.assertEqual(self.states.get("matilda_mk_iv"), "触发派发已接线")


if __name__ == "__main__":
    unittest.main(verbosity=2)
