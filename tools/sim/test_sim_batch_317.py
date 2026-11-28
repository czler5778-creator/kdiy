"""轮 317 守卫：持续加费到期 / 敌方单位自伤 / 卡组词条授予。"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state
import turn_flow
import targeting_surcharge
import receipt_execution_coverage as receipt


class Batch317Tests(unittest.TestCase):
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

    def test_grim_day_surcharge_until_next_friendly_turn(self):
        gs, actions = self._mk({"self": {"cp": 40, "slots": 8, "hand": ["grim_day"],
                                        "support": ["102nd_rifles"]},
                                "opp": {"cp": 40, "slots": 8}})
        self.assertTrue(self._play(gs, actions, "grim_day").get("ok"))
        target = gs.players["self"].units_on_board()[0]
        self.assertEqual(targeting_surcharge.surcharge_for(gs, target), 2)
        gs.turn += 1
        turn_flow.TurnFlow(gs, actions).begin("self")
        self.assertIsNone(getattr(gs, "grim_day", None), "下个友方回合开始后到期")
        self.assertEqual(targeting_surcharge.surcharge_for(gs, target), 0)

    def test_supply_shortage_damages_on_owner_turn_begin(self):
        gs, actions = self._mk({"self": {"cp": 40, "slots": 8, "hand": ["supply_shortage"]},
                                "opp": {"cp": 40, "slots": 8, "support": ["1005th_rifles"]}})
        result = self._play(gs, actions, "supply_shortage")
        self.assertTrue(result.get("ok"), result)
        enemy = gs.players["opp"].units_on_board()[0]
        self.assertEqual(enemy.damage, 0)
        turn_flow.TurnFlow(gs, actions).begin("opp")
        self.assertEqual(enemy.damage, 1, "其所有者回合开始时受 1 点伤害")

    def test_way_of_subjects_grants_bond_and_hq_defense(self):
        gs, actions = self._mk({"self": {"cp": 40, "slots": 8, "hand": ["way_of_subjects"],
                                        "deck": ["ki43iib_otsu", "102nd_rifles"]},
                                "opp": {"cp": 40, "slots": 8}})
        result = self._play(gs, actions, "way_of_subjects")
        self.assertTrue(result.get("ok"), result)
        jp = next(c for c in gs.players["self"].deck if c.card_id == "ki43iib_otsu")
        self.assertIn("bond", jp.granted_keywords, "日本牌获得协力")
        self.assertNotIn("bond", getattr(next(c for c in gs.players["self"].deck
                                              if c.card_id == "102nd_rifles"),
                                         "granted_keywords", set()) or set(), "非日本牌不受影响")
        gs.players["self"].deck.remove(jp)
        jp.move_to("hand")
        gs.players["self"].hand.append(jp)
        hq_before = gs.players["self"].hq
        self.assertTrue(actions.deploy("self", jp).get("ok"))
        self.assertEqual(gs.players["self"].hq, hq_before + 1, "使用时友方总部 +1 防御力")

    def test_receipt_states(self):
        for card_id in ("grim_day", "supply_shortage", "way_of_subjects"):
            with self.subTest(card=card_id):
                self.assertEqual(self.states.get(card_id), "触发派发已接线")


if __name__ == "__main__":
    unittest.main(verbosity=2)
