"""轮 277 守卫：条件静态（若<条件>，具有 ±N …）——clause_chain.predicate 每帧求值，正反例。"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state
import auras
import clause_chain
import receipt_execution_coverage as receipt


class Batch277Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.states = {row["card_id"]: row["state"] for row in receipt.audit(cls.facts)["rows"]}

    def _mk(self, spec):
        gs = build_state(self.facts, spec)
        gs.active = "self"
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def _attack(self, spec, card_id):
        gs, _a = self._mk(spec)
        unit = next(u for u in gs.players["self"].units_on_board() if u.card_id == card_id)
        return auras.attack_delta(gs, unit)

    def _cost(self, spec, card_id):
        gs, _a = self._mk(spec)
        unit = next(u for u in gs.players["self"].hand if u.card_id == card_id)
        return auras.cost_delta(gs, unit)

    def test_friendly_first_cost(self):
        self.assertEqual(self._cost({"self": {"cp": 30, "slots": 12,
                                             "hand": ["185th_folgore"]},
                                     "opp": {"cp": 10, "slots": 12}}, "185th_folgore"), 1)
        gs, _a = self._mk({"self": {"cp": 30, "slots": 12, "hand": ["185th_folgore"]},
                           "opp": {"cp": 10, "slots": 12}})
        gs.first_player = "opp"
        unit = next(u for u in gs.players["self"].hand if u.card_id == "185th_folgore")
        self.assertEqual(auras.cost_delta(gs, unit), 0, "非先手不得 +花费")

    def test_expensive_friendly_cost(self):
        tanks = [cid for cid, card in self.facts.catalog.cards.items()
                 if card.get("type") == "tank" and (self.facts.get(cid).get("cost") or 0) >= 3]
        self.assertEqual(self._cost({"self": {"cp": 30, "slots": 12, "hand": ["b24d"],
                                             "support": tanks[:1]},
                                     "opp": {"cp": 10, "slots": 12}}, "b24d"), -3)
        self.assertEqual(self._cost({"self": {"cp": 30, "slots": 12, "hand": ["b24d"],
                                             "support": ["102_grenadier"]},
                                     "opp": {"cp": 10, "slots": 12}}, "b24d"), 0)

    def test_hand_count_less_attack(self):
        self.assertEqual(self._attack({"self": {"cp": 30, "slots": 12,
                                               "support": ["sakura_regiment"], "hand": []},
                                       "opp": {"cp": 10, "slots": 12,
                                               "hand": ["102nd_rifles"] * 3}},
                                      "sakura_regiment"), 2)
        self.assertEqual(self._attack({"self": {"cp": 30, "slots": 12,
                                               "support": ["sakura_regiment"],
                                               "hand": ["102nd_rifles"] * 3},
                                       "opp": {"cp": 10, "slots": 12}},
                                      "sakura_regiment"), 0)

    def test_last_turn_uk_infantry_attack(self):
        gs, _a = self._mk({"self": {"cp": 30, "slots": 12, "support": ["defiant_mk_i"]},
                           "opp": {"cp": 10, "slots": 12}})
        unit = next(u for u in gs.players["self"].units_on_board()
                    if u.card_id == "defiant_mk_i")
        self.assertEqual(auras.attack_delta(gs, unit), 0)
        gs.deploy_history = [{"turn": gs.turn - 2, "side": "self", "card_id": "102nd_rifles",
                              "type": "infantry", "faction": "Britain"}]
        self.assertEqual(auras.attack_delta(gs, unit), 2, "上回合部署过英国步兵 ⇒ +2")

    def test_friendly_tank_attack(self):
        self.assertEqual(self._attack({"self": {"cp": 30, "slots": 12, "support": ["wespe"],
                                               "frontline": ["bt7_1937"]},
                                       "opp": {"cp": 10, "slots": 12}}, "wespe"), 1)
        self.assertEqual(self._attack({"self": {"cp": 30, "slots": 12, "support": ["wespe"]},
                                       "opp": {"cp": 10, "slots": 12}}, "wespe"), 0)

    def test_receipt_states(self):
        for card_id in ("185th_folgore", "b24d", "sakura_regiment", "defiant_mk_i", "wespe"):
            with self.subTest(card=card_id):
                self.assertEqual(self.states.get(card_id), "光环已接线")


if __name__ == "__main__":
    unittest.main(verbosity=2)
