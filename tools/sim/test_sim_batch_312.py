"""轮 312 守卫：友方回合免疫 / 无敌方空军 +2 攻 / 非英国加费 + 被指向或攻击自增益。"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state
from combat import Combat
import auras
import immunity
import receipt_execution_coverage as receipt


class Batch312Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.states = {row["card_id"]: row["state"] for row in receipt.audit(cls.facts)["rows"]}

    def _mk(self, spec, active="self"):
        gs = build_state(self.facts, spec)
        gs.active = active
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def test_turn_scoped_immunity(self):
        for active, expected in (("self", True), ("opp", False)):
            gs, _ = self._mk({"self": {"slots": 8, "support": ["8th_cavalry_regiment"]},
                              "opp": {"slots": 8, "support": ["102nd_rifles"]}}, active)
            self.assertEqual(immunity.hq_immune(gs, "self"), expected, active)
            gs, _ = self._mk({"self": {"slots": 8, "support": ["ki100_goshikisen"]},
                              "opp": {"slots": 8}}, active)
            unit = gs.players["self"].units_on_board()[0]
            self.assertEqual(immunity.unit_immune(gs, unit), expected, active)

    def test_ki43_attack_conditioned(self):
        cases = ((False, "self", 5), (True, "self", 3), (False, "opp", 3))
        for enemy_air, active, expected in cases:
            gs, _ = self._mk({"self": {"slots": 8, "support": ["ki43iib_otsu"]},
                              "opp": {"slots": 8,
                                      "support": ["a20_havoc"] if enemy_air
                                      else ["101_infantry_regiment"]}}, active)
            unit = gs.players["self"].units_on_board()[0]
            self.assertEqual(unit.current_stats(self.facts, gs)["attack"], expected,
                             (enemy_air, active))

    def test_non_uk_cost_aura(self):
        for source, expected in (("layforce", 1), ("raf_mustang", 2)):
            gs, _ = self._mk({"self": {"cp": 40, "slots": 8, "support": [source],
                                       "hand": ["punish", "the_bleeders"]},
                              "opp": {"cp": 40, "slots": 8}})
            by_id = {c.card_id: c for c in gs.players["self"].hand}
            self.assertEqual(auras.cost_delta(gs, by_id["punish"]), expected, source)
            self.assertEqual(auras.cost_delta(gs, by_id["the_bleeders"]), 0, "英国牌不加费")

    def test_targeted_passives_self_effects(self):
        # layforce：被敌方指令指向 ⇒ +1+1
        gs, actions = self._mk({"self": {"slots": 8, "support": ["layforce"]},
                                "opp": {"cp": 40, "slots": 8, "hand": ["tactical_strike"]}},
                               "opp")
        target = gs.players["self"].units_on_board()[0]
        result = actions.play_order("opp", gs.players["opp"].hand[0], target=target)
        self.assertTrue(result.get("ok"), result)
        self.assertEqual((target.attack_delta, target.defense_delta), (1, 1))
        # raf_mustang：被敌方空军攻击 ⇒ 抽 1
        gs, actions = self._mk({"self": {"slots": 8, "support": ["raf_mustang"],
                                         "deck": ["102nd_rifles"] * 4},
                                "opp": {"cp": 40, "slots": 8, "frontline": ["a20_havoc"]}},
                               "opp")
        target = gs.players["self"].units_on_board()[0]
        before = len(gs.players["self"].deck)
        result = Combat(actions).attack("opp", gs.players["opp"].units_on_board()[0],
                                        target=target)
        self.assertTrue(result.get("ok"), result)
        self.assertEqual(before - len(gs.players["self"].deck), 1, "被攻击 ⇒ 抽 1")

    def test_receipt_states(self):
        for card_id in ("8th_cavalry_regiment", "ki100_goshikisen", "ki43iib_otsu",
                        "layforce", "raf_mustang"):
            with self.subTest(card=card_id):
                self.assertEqual(self.states.get(card_id), "触发派发已接线")


if __name__ == "__main__":
    unittest.main(verbosity=2)
