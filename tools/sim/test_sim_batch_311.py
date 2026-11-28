"""轮 311 守卫：最左使用阈值晋升 / 最左手牌减费下限 / 额外槽三阶阈值。"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions, Event
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state
import auras
import receipt_execution_coverage as receipt


class Batch311Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.states = {row["card_id"]: row["state"] for row in receipt.audit(cls.facts)["rows"]}

    def _mk(self, spec):
        gs = build_state(self.facts, spec)
        gs.active = "self"
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def test_silent_seventh_draw_each_turn_then_veteran(self):
        gs, actions = self._mk({"self": {"cp": 90, "slots": 12,
                                        "support": ["the_silent_seventh"],
                                        "deck": ["102nd_rifles"] * 12,
                                        "hand": ["punish", "punish", "punish"]},
                                "opp": {"cp": 40, "slots": 8,
                                        "hand": ["102nd_rifles"] * 4}})
        unit = gs.players["self"].units_on_board()[0]
        for turn in range(1, 4):
            gs.turn = turn
            before = len(gs.players["self"].deck)
            actions.play_order("self", gs.players["self"].hand[0])
            self.assertEqual(before - len(gs.players["self"].deck), 1, turn)
        self.assertEqual(unit.card_id, "the_silent_seventh_vet", "第三次后升为老兵")

    def test_leftmost_cost_discount_with_floor(self):
        gs, actions = self._mk({"self": {"cp": 40, "slots": 10,
                                        "support": ["the_silent_seventh_vet"],
                                        "hand": ["102nd_rifles", "punish"]},
                                "opp": {"cp": 40, "slots": 10}})
        self.assertEqual(auras.cost_delta(gs, gs.players["self"].hand[0]), -2, "最左 -2")
        self.assertEqual(auras.cost_delta(gs, gs.players["self"].hand[1]), 0, "非最左 0")
        gs, actions = self._mk({"self": {"cp": 40, "slots": 10,
                                        "support": ["the_silent_seventh_vet"],
                                        "hand": ["aa_barrage"]},
                                "opp": {"cp": 40, "slots": 10}})
        cp_before = gs.players["self"].command_points
        result = actions.play_order("self", gs.players["self"].hand[0])
        self.assertTrue(result.get("ok"), result)
        self.assertEqual(cp_before - gs.players["self"].command_points, 1, "至少 1（1 费牌仍花 1）")

    def test_tropic_lightning_three_stages(self):
        gs, actions = self._mk({"self": {"cp": 40, "slots": 10,
                                        "support": ["tropic_lightning"],
                                        "deck": ["102nd_rifles"] * 6},
                                "opp": {"cp": 40, "slots": 10}})
        unit = gs.players["self"].units_on_board()[0]
        before = len(gs.players["self"].deck)
        actions.drain_events(Event("cp_slot_gained", side="self", amount=1, source="self"))
        self.assertEqual(before - len(gs.players["self"].deck), 1, "第一次：抽 1")
        actions.drain_events(Event("cp_slot_gained", side="self", amount=1, source="self"))
        self.assertEqual((unit.attack_delta, unit.defense_delta), (2, 2), "第二次：全体 +2+2")
        actions.drain_events(Event("cp_slot_gained", side="self", amount=1, source="self"))
        self.assertEqual(unit.card_id, "tropic_lightning_vet", "第三次：升为老兵")
        actions.drain_events(Event("cp_slot_gained", side="self", amount=1, source="self"))
        # 晋升后牌文变化（`tropic_lightning_vet`），该效果消失 ⇒ 计数停在 3。
        self.assertEqual(gs.extra_slot_marks["self"], 3, "晋升后效果消失，不再累计")

    def test_receipt_states(self):
        for card_id in ("the_silent_seventh", "the_silent_seventh_vet", "tropic_lightning"):
            with self.subTest(card=card_id):
                self.assertEqual(self.states.get(card_id), "触发派发已接线")


if __name__ == "__main__":
    unittest.main(verbosity=2)
