"""轮 276 守卫：clause_chain 谓词扩展（卡组顶海军/具名友方/未攻击/天气/高行动费）＋ 2 张新认账。"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state
import clause_chain
import receipt_execution_coverage as receipt


class Batch276Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.states = {row["card_id"]: row["state"] for row in receipt.audit(cls.facts)["rows"]}

    def _mk(self, cid, support=None, hand=None, deck=None):
        gs = build_state(self.facts, {"self": {"cp": 60, "slots": 12,
                                              "hand": hand or [cid],
                                              "deck": deck or ["102nd_rifles"] * 12,
                                              "frontline": ["102nd_rifles"],
                                              "support": support or ["102nd_rifles"]},
                                     "opp": {"cp": 10, "slots": 12, "hq": 20,
                                             "support": ["102nd_rifles"],
                                             "frontline": ["bt7_1937"]}})
        gs.active = "self"
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def test_predicate_named_absence_true(self):
        gs, _a = self._mk("frontal_assault")
        self.assertTrue(clause_chain.predicate(gs, self.facts, "self", None,
                                               "没有友方“轻步兵”"))

    def test_predicate_named_presence_false(self):
        gs, _a = self._mk("frontal_assault", support=["light_infantry"])
        self.assertFalse(clause_chain.predicate(gs, self.facts, "self", None,
                                                 "没有友方“轻步兵”"))

    def test_frontal_assault_adds_two_light_infantry(self):
        gs, actions = self._mk("frontal_assault")
        hand_before = len(gs.players["self"].hand)
        result = actions.play_order("self", gs.players["self"].hand[0])
        self.assertTrue(result.get("ok"), result)
        self.assertEqual(result.get("template"), "clause_chain")
        names = [self.facts.get(card.card_id).get("name") for card in gs.players["self"].hand]
        self.assertGreaterEqual(sum(1 for name in names if name == "轻步兵"), 2)

    def test_surprise_engagement_executes_all_segments(self):
        gs, actions = self._mk("surprise_engagement")
        result = actions.play_order("self", gs.players["self"].hand[0])
        self.assertTrue(result.get("ok"), result)
        self.assertTrue(all((seg.get("result") or {}).get("ok", True)
                            for seg in result["segments"]))
        kinds = [seg["kind"] for seg in result["segments"]]
        self.assertEqual(kinds, ["conditional", "effect", "effect"])

    def test_receipt_states(self):
        for card_id in ("frontal_assault", "surprise_engagement"):
            with self.subTest(card=card_id):
                self.assertEqual(self.states.get(card_id), "触发派发已接线")


if __name__ == "__main__":
    unittest.main(verbosity=2)
