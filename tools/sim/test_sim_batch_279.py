"""轮 279 守卫：动态数值正文（「等同于其行动花费/攻击力」）真实部署流程。"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state
import effects_dynamic_amount_face as dyn
import receipt_execution_coverage as receipt


class Batch279Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.states = {row["card_id"]: row["state"] for row in receipt.audit(cls.facts)["rows"]}

    def _mk(self, spec):
        gs = build_state(self.facts, spec)
        gs.active = "self"
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def test_plan_kinds(self):
        self.assertEqual(dyn.plan("本单位获得等同于其行动花费的攻击力。"), "attack_from_deployed_cost")
        self.assertEqual(dyn.plan("使友方总部获得等同于其行动花费的防御力。"),
                         "hq_defense_from_deployed_cost")
        self.assertEqual(dyn.plan("随机对 1 个敌方目标造成等同于其攻击力的伤害。"),
                         "random_damage_from_deployed_attack")
        self.assertIsNone(dyn.plan("使其获得 +1+1。"))

    def test_attack_from_deployed_cost(self):
        gs, actions = self._mk({"self": {"cp": 40, "slots": 12,
                                         "support": ["1st_cavalry_troop"],
                                         "hand": ["102_grenadier"]},
                                "opp": {"cp": 20, "slots": 12}})
        observer = next(u for u in gs.players["self"].units_on_board()
                        if u.card_id == "1st_cavalry_troop")
        actions.deploy("self", gs.players["self"].hand[0])
        self.assertGreater(observer.attack_delta, 0, "获得等同于被部署单位行动花费的攻击力")

    def test_hq_defense_from_deployed_cost(self):
        gs, actions = self._mk({"self": {"cp": 40, "slots": 12,
                                         "support": ["8e_marocains"],
                                         "hand": ["102_grenadier"]},
                                "opp": {"cp": 20, "slots": 12}})
        hq_before = gs.players["self"].hq
        actions.deploy("self", gs.players["self"].hand[0])
        self.assertGreater(gs.players["self"].hq, hq_before, "友方总部获得等同于行动花费的防御力")

    def test_random_damage_from_deployed_attack(self):
        bombers = [cid for cid, card in self.facts.catalog.cards.items()
                   if card.get("type") == "bomber"][:1]
        gs, actions = self._mk({"self": {"cp": 40, "slots": 12,
                                         "support": ["halifax_b_mk_i"],
                                         "hand": bombers},
                                "opp": {"cp": 20, "slots": 12, "hq": 20,
                                        "support": ["102nd_rifles"]}})
        enemy_hq = gs.players["opp"].hq
        enemy_unit = gs.players["opp"].units_on_board()[0]
        unit_damage = enemy_unit.damage
        actions.deploy("self", gs.players["self"].hand[0])
        total = (enemy_hq - gs.players["opp"].hq) + (enemy_unit.damage - unit_damage)
        self.assertGreater(total, 0, "随机对 1 个敌方目标造成等同于攻击力的伤害")

    def test_receipt_states(self):
        for card_id in ("1st_cavalry_troop", "8e_marocains", "halifax_b_mk_i"):
            with self.subTest(card=card_id):
                self.assertEqual(self.states.get(card_id), "触发派发已接线")


if __name__ == "__main__":
    unittest.main(verbosity=2)
