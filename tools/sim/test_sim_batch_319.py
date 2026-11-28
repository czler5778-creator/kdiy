"""轮 319 守卫：升老兵+2+4 / 具名 2 个入场（优先前线）/ 条件费用 4 / 回合内友方死亡派发。"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state
from damage import destroy_unit
import auras
import turn_flow
import receipt_execution_coverage as receipt


class Batch319Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.states = {row["card_id"]: row["state"] for row in receipt.audit(cls.facts)["rows"]}

    def _mk(self, spec, active="self"):
        gs = build_state(self.facts, spec)
        gs.active = active
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def _play(self, gs, actions, card_id, **kw):
        card = next(c for c in gs.players["self"].hand if c.card_id == card_id)
        return actions.play_order("self", card, **kw)

    def test_battle_valor_promotes_and_buffs(self):
        gs, actions = self._mk({"self": {"cp": 40, "slots": 8, "hand": ["battle_valor"],
                                        "support": ["102nd_rifles"]},
                                "opp": {"cp": 40, "slots": 8}})
        target = gs.players["self"].units_on_board()[0]
        result = self._play(gs, actions, "battle_valor", target=target)
        self.assertTrue(result.get("ok"), result)
        self.assertEqual(target.card_id, "102nd_rifles_vet", "升为老兵")
        self.assertEqual((target.attack_delta, target.defense_delta), (2, 4))

    def test_air_cover_two_units_frontline_first(self):
        gs, actions = self._mk({"self": {"cp": 40, "slots": 8, "hand": ["air_cover"]},
                                "opp": {"cp": 40, "slots": 8}})
        self.assertTrue(self._play(gs, actions, "air_cover").get("ok"))
        units = [(u.card_id, u.zone) for u in gs.players["self"].units_on_board()]
        self.assertEqual(len(units), 2)
        for card_id, zone in units:
            self.assertEqual(card_id, "brewster_f2a")
            self.assertEqual(zone, "frontline", "前线有空位优先加入前线")

    def test_home_defense_cost_and_named_units(self):
        for hq, expected_delta in ((10, -4), (15, 0)):
            gs, actions = self._mk({"self": {"cp": 40, "slots": 8, "hand": ["home_defense"]},
                                    "opp": {"cp": 40, "slots": 8}})
            gs.players["self"].hq = hq
            card = gs.players["self"].hand[0]
            self.assertEqual(auras.cost_delta(gs, card), expected_delta, hq)
            result = actions.play_order("self", card)
            self.assertTrue(result.get("ok"), result)
            ids = [u.card_id for u in gs.players["self"].units_on_board()]
            self.assertIn("type_3_chinu", ids)
            self.assertIn("aichi_d3a2", ids)

    def test_do_or_die_adds_named_on_friendly_death(self):
        gs, actions = self._mk({"self": {"cp": 40, "slots": 8, "hand": ["do_or_die"],
                                        "support": ["102nd_rifles"]},
                                "opp": {"cp": 40, "slots": 8}})
        self.assertTrue(self._play(gs, actions, "do_or_die").get("ok"))
        unit = gs.players["self"].units_on_board()[0]
        destroy_unit(actions, unit, reason="test")
        hand_ids = [c.card_id for c in gs.players["self"].hand]
        self.assertIn("blast", hand_ids)
        self.assertIn("production", hand_ids)
        # 到期后不再派发
        gs.turn += 1
        turn_flow.TurnFlow(gs, actions).begin("self")
        self.assertIsNone(getattr(gs, "do_or_die", None))

    def test_receipt_states(self):
        for card_id in ("battle_valor", "air_cover", "home_defense", "do_or_die"):
            with self.subTest(card=card_id):
                self.assertEqual(self.states.get(card_id), "触发派发已接线")


if __name__ == "__main__":
    unittest.main(verbosity=2)
