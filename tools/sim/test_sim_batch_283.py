"""轮 283 守卫：首个部署触发（somua_s35）与被攻击条件减攻（33rd_livorno）。"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state
from combat import Combat
import effects_dynamic_amount_face as dyn
import receipt_execution_coverage as receipt


class Batch283Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.states = {row["card_id"]: row["state"] for row in receipt.audit(cls.facts)["rows"]}

    def _mk(self, spec, active="self"):
        gs = build_state(self.facts, spec)
        gs.active = active
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def test_somua_first_deploy_buff_and_op_cost(self):
        gs, actions = self._mk({"self": {"cp": 60, "slots": 12,
                                        "support": ["somua_s35"],
                                        "hand": ["102nd_rifles"]},
                                "opp": {"cp": 20, "slots": 12}})
        unit = gs.players["self"].hand[0]
        result = actions.deploy("self", unit)
        self.assertTrue(result.get("ok"), result)
        self.assertEqual((unit.attack_delta, unit.defense_delta,
                          getattr(unit, "action_cost_delta", 0)), (1, 1, -1),
                         "首个部署 ⇒ +1+1 和 -1 行动花费")

    def test_second_deploy_not_buffed(self):
        gs, actions = self._mk({"self": {"cp": 60, "slots": 12,
                                         "support": ["somua_s35"],
                                         "hand": ["102nd_rifles", "102nd_rifles"]},
                                "opp": {"cp": 20, "slots": 12}})
        first = gs.players["self"].hand[0]
        actions.deploy("self", first)
        second = next(c for c in gs.players["self"].hand if c.card_id == "102nd_rifles")
        actions.deploy("self", second)
        self.assertEqual((second.attack_delta, second.defense_delta), (0, 0),
                         "每回合只有第一个部署触发")

    def test_attack_condition_plan(self):
        self.assertEqual(dyn.plan("若攻击力大于 1，获得 -1 攻击力。"), "attacked_attack_gt")

    def test_33rd_attack_reduction(self):
        gs, actions = self._mk({"self": {"cp": 40, "slots": 12,
                                         "support": ["33rd_livorno_regiment"]},
                                "opp": {"cp": 20, "slots": 12, "frontline": ["bt7_1937"]}},
                               active="opp")
        target = gs.players["self"].units_on_board()[0]
        attacker = gs.players["opp"].units_on_board()[0]
        Combat(actions).attack("opp", attacker, target)
        self.assertEqual(target.attack_delta, -1, "被攻击且攻击力>1 ⇒ 获得 -1 攻击力")

    def test_receipt_states(self):
        for card_id in ("somua_s35", "33rd_livorno_regiment"):
            with self.subTest(card=card_id):
                self.assertEqual(self.states.get(card_id), "触发派发已接线")


if __name__ == "__main__":
    unittest.main(verbosity=2)
