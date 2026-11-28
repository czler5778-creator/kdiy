"""轮 307 守卫：压制移除+攻击力 / 计数增益 / 卡组回合数替换式。"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state
import receipt_execution_coverage as receipt


class Batch307Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.states = {row["card_id"]: row["state"] for row in receipt.audit(cls.facts)["rows"]}

    def _mk(self, spec):
        gs = build_state(self.facts, spec)
        gs.active = "self"
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def test_recuperation_unpins_and_buffs(self):
        for pinned, expected in ((False, 2), (True, 4)):
            gs, actions = self._mk({"self": {"cp": 40, "slots": 8, "hand": ["recuperation"],
                                            "support": ["102nd_rifles"]},
                                    "opp": {"cp": 40, "slots": 8}})
            target = gs.players["self"].units_on_board()[0]
            target.suppressed = pinned
            result = actions.play_order("self", gs.players["self"].hand[0], target=target)
            self.assertTrue(result.get("ok"), result)
            self.assertEqual(target.attack_delta, expected)
            self.assertFalse(target.suppressed, "移除压制")

    def test_field_recon_counts_covert(self):
        for covert, expected in ((1, 2), (2, 4)):
            gs, actions = self._mk({"self": {"cp": 40, "slots": 8, "hand": ["field_recon"],
                                            "support": ["394th_infantry_regiment"] * covert
                                            + ["102nd_rifles"]},
                                    "opp": {"cp": 40, "slots": 8}})
            target = next(u for u in gs.players["self"].units_on_board()
                          if u.card_id == "102nd_rifles")
            result = actions.play_order("self", gs.players["self"].hand[0], target=target)
            self.assertTrue(result.get("ok"), result)
            self.assertEqual((target.attack_delta, target.defense_delta), (expected, expected))

    def test_counter_offensive_counts_damaged(self):
        for damaged, expected in ((1, (2, 1)), (2, (4, 2))):
            gs, actions = self._mk({"self": {"cp": 40, "slots": 8,
                                            "hand": ["counter_offensive"],
                                            "support": ["102nd_rifles"]},
                                    "opp": {"cp": 40, "slots": 8,
                                            "support": ["101_infantry_regiment"] * 2}})
            for unit in gs.players["opp"].units_on_board()[:damaged]:
                unit.damage = 1
            target = gs.players["self"].units_on_board()[0]
            result = actions.play_order("self", gs.players["self"].hand[0], target=target)
            self.assertTrue(result.get("ok"), result)
            self.assertEqual((target.attack_delta, target.defense_delta), expected)

    def test_materials_deck_turn_replacement(self):
        for turn, expected in ((1, 4), (9, 8)):
            gs, actions = self._mk({"self": {"cp": 40, "slots": 8, "hand": ["materials"],
                                            "deck": ["102nd_rifles"] * 20},
                                    "opp": {"cp": 40, "slots": 8,
                                            "deck": ["102nd_rifles"] * 20}})
            card = gs.players["self"].hand[0]
            card.deck_entered_turn = 1
            gs.turn = turn
            hand_before = len(gs.players["self"].hand)
            result = actions.play_order("self", card)
            self.assertTrue(result.get("ok"), result)
            drawn = len(gs.players["self"].hand) - hand_before + 1
            self.assertEqual(drawn, expected, turn)

    def test_receipt_states(self):
        for card_id in ("recuperation", "field_recon", "counter_offensive", "materials"):
            with self.subTest(card=card_id):
                self.assertEqual(self.states.get(card_id), "触发派发已接线")


if __name__ == "__main__":
    unittest.main(verbosity=2)
