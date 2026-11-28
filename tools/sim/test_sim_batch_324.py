"""轮 324 守卫（Lead 批次）：第四回合抽 1 + 奇费德国牌减费。"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state
import auras
import turn_flow
import receipt_execution_coverage as receipt


class Batch324Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.states = {row["card_id"]: row["state"] for row in receipt.audit(cls.facts)["rows"]}
        cls.odd_german = next(cid for cid, card in cls.facts.catalog.cards.items()
                              if card.get("faction") == "Germany"
                              and int(card.get("cost") or 0) % 2 == 1)

    def _mk(self, spec, active="self"):
        gs = build_state(self.facts, spec)
        gs.active = active
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def test_odd_german_cost_discount_and_turn4_draw(self):
        gs, actions = self._mk({"self": {"cp": 40, "slots": 8,
                                        "hand": ["front_and_homeland", self.odd_german],
                                        "deck": [self.odd_german] * 4},
                                "opp": {"cp": 40, "slots": 8}})
        card = next(c for c in gs.players["self"].hand if c.card_id == "front_and_homeland")
        result = actions.play_order("self", card)
        self.assertTrue(result.get("ok"), result)
        odd = next(c for c in gs.players["self"].hand if c.card_id == self.odd_german)
        self.assertEqual(auras.cost_delta(gs, odd), -1, "奇费德国牌 -1 花费")
        flow = turn_flow.TurnFlow(gs, actions)
        gs.turn = 4
        before = len(gs.players["self"].deck)
        flow.begin("self")
        self.assertEqual(gs.front_and_homeland["drawn_turn"], 4, "第 4 回合开始抽 1")
        self.assertLess(len(gs.players["self"].deck), before)

    def test_receipt_state(self):
        self.assertEqual(self.states.get("front_and_homeland"), "触发派发已接线")


if __name__ == "__main__":
    unittest.main(verbosity=2)
