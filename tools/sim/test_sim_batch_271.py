"""轮 271 守卫：R56「唯一友方单位」条件光环（171_infantry_regiment）。"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state
import auras
import receipt_execution_coverage as receipt


class Batch271Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.states = {row["card_id"]: row["state"] for row in receipt.audit(cls.facts)["rows"]}

    def _delta(self, support):
        gs = build_state(self.facts, {"self": {"cp": 20, "slots": 12, "support": support},
                                      "opp": {"cp": 20, "slots": 12}})
        gs.active = "self"
        unit = next(u for u in gs.players["self"].units_on_board()
                    if u.card_id == "171_infantry_regiment")
        return auras.attack_delta(gs, unit)

    def test_unique_friendly_gets_bonus(self):
        self.assertEqual(self._delta(["171_infantry_regiment"]), 4)

    def test_second_friendly_disables_bonus(self):
        self.assertEqual(self._delta(["171_infantry_regiment", "102nd_rifles"]), 0)

    def test_receipt_state(self):
        self.assertEqual(self.states.get("171_infantry_regiment"), "光环已接线")


if __name__ == "__main__":
    unittest.main(verbosity=2)
