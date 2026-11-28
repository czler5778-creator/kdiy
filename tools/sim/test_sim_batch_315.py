"""轮 315 守卫：敌方反制 +2 花费 / 对战伤害上限 1 与到期 / 前线上限+部署撤退 / 敌方回合总部免疫。"""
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
import turn_flow
import receipt_execution_coverage as receipt


class Batch315Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.states = {row["card_id"]: row["state"] for row in receipt.audit(cls.facts)["rows"]}
        cls.counter = next(cid for cid, card in cls.facts.catalog.cards.items()
                           if card.get("type") == "countermeasure")

    def _mk(self, spec, active="self"):
        gs = build_state(self.facts, spec)
        gs.active = active
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def test_a6m3_zeke_enemy_counter_cost(self):
        gs, _ = self._mk({"self": {"slots": 8, "support": ["a6m3_zeke"]},
                          "opp": {"cp": 40, "slots": 8,
                                  "hand": [self.counter, "102nd_rifles"]}})
        hand = {c.card_id: c for c in gs.players["opp"].hand}
        self.assertEqual(auras.cost_delta(gs, hand[self.counter]), 2, "敌方反制 +2")
        self.assertEqual(auras.cost_delta(gs, hand["102nd_rifles"]), 0, "非反制不受影响")

    def test_desert_raid_caps_combat_damage_and_expires(self):
        gs, actions = self._mk({"self": {"cp": 40, "slots": 8, "hand": ["desert_raid"],
                                        "frontline": ["104th_infantry_regiment"]},
                                "opp": {"cp": 40, "slots": 8, "support": ["1005th_rifles"]}})
        result = actions.play_order("self", gs.players["self"].hand[0])
        self.assertTrue(result.get("ok"), result)
        attacker = gs.players["self"].units_on_board()[0]
        target = gs.players["opp"].units_on_board()[0]
        Combat(actions).attack("self", attacker, target=target)
        self.assertEqual(target.damage, 1, "对战伤害被压到 1")
        gs.turn += 1
        turn_flow.TurnFlow(gs, actions).begin("self")
        self.assertIsNone(getattr(gs, "combat_damage_cap", None), "下个友方回合开始后到期")

    def test_black_prince_retreats_all_frontline(self):
        gs, actions = self._mk({"self": {"cp": 40, "slots": 8, "hand": ["black_prince"],
                                        "frontline": ["102_grenadier"]},
                                "opp": {"cp": 40, "slots": 8,
                                        "frontline": ["1005th_rifles"]}})
        result = actions.deploy("self", gs.players["self"].hand[0])
        self.assertTrue(result.get("ok"), result)
        for side in ("self", "opp"):
            self.assertFalse([u for u in gs.players[side].units_on_board()
                              if u.zone == "frontline"], side)

    def test_15th_motor_rifles_hq_immune_on_enemy_turn(self):
        for active, expected in (("self", False), ("opp", True)):
            gs, _ = self._mk({"self": {"slots": 8, "support": ["15th_motor_rifles"]},
                              "opp": {"slots": 8}}, active)
            self.assertEqual(immunity.hq_immune(gs, "self"), expected, active)

    def test_receipt_states(self):
        for card_id in ("a6m3_zeke", "desert_raid", "black_prince", "15th_motor_rifles"):
            with self.subTest(card=card_id):
                self.assertEqual(self.states.get(card_id), "触发派发已接线")


if __name__ == "__main__":
    unittest.main(verbosity=2)
