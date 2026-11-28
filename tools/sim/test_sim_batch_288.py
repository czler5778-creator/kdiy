"""轮 288 守卫：条件静态新句式（在支援阵线时 / 本单位不具有<词条>时）。"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state
from combat import Combat
from movement import Movement
import clause_chain
import receipt_execution_coverage as receipt


class Batch288Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.states = {row["card_id"]: row["state"] for row in receipt.audit(cls.facts)["rows"]}

    def _mk(self, spec):
        gs = build_state(self.facts, spec)
        gs.active = "self"
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def test_zone_condition_keywords(self):
        gs, actions = self._mk({"self": {"cp": 30, "slots": 12,
                                        "support": ["type_3_chinu"]},
                                "opp": {"cp": 10, "slots": 12}})
        unit = gs.players["self"].units_on_board()[0]
        self.assertEqual(set(Combat(actions).keywords(unit)) & {"ambush", "guard"},
                         {"ambush", "guard"}, "支援阵线时 ⇒ 伏击和守护")
        Movement(actions).move("self", unit, "frontline")
        self.assertFalse(set(Combat(actions).keywords(unit)) & {"ambush", "guard"},
                         "移至前线 ⇒ 不再具有")

    def test_not_keyword_condition(self):
        gs, actions = self._mk({"self": {"cp": 30, "slots": 12,
                                         "support": ["48e_rgiment_dinfanterie"]},
                                "opp": {"cp": 10, "slots": 12}})
        unit = gs.players["self"].units_on_board()[0]
        # 原生带动员 ⇒ 不具有"动员"为假 ⇒ 无守护
        self.assertNotIn("guard", Combat(actions).keywords(unit),
                         "具有动员 ⇒ 不获得守护")
        unit.removed_keywords = {"mobilize"}
        self.assertIn("guard", Combat(actions).keywords(unit),
                      "不具有动员 ⇒ 获得守护")

    def test_predicates(self):
        gs, _a = self._mk({"self": {"cp": 30, "slots": 12,
                                    "support": ["type_3_chinu"]},
                           "opp": {"cp": 10, "slots": 12}})
        unit = gs.players["self"].units_on_board()[0]
        self.assertTrue(clause_chain.predicate(gs, self.facts, "self", unit, "在支援阵线时"))
        self.assertFalse(clause_chain.predicate(gs, self.facts, "self", unit, "本单位不具有动员时") is True)

    def test_receipt_states(self):
        for card_id in ("type_3_chinu", "48e_rgiment_dinfanterie"):
            with self.subTest(card=card_id):
                self.assertEqual(self.states.get(card_id), "触发派发已接线")


if __name__ == "__main__":
    unittest.main(verbosity=2)
