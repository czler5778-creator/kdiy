"""轮 323 守卫（Lead 批次）：晋升派发 2 伤 / 两次具名开发。"""
import pathlib
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state
from promotion import Promotion
import card_word_filters
import receipt_execution_coverage as receipt
import develop_capture


class Batch323Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.states = {row["card_id"]: row["state"] for row in receipt.audit(cls.facts)["rows"]}

    def _mk(self, spec, active="self"):
        gs = build_state(self.facts, spec)
        gs.active = active
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def test_49th_damages_enemy_on_promotion(self):
        gs, _ = self._mk({"self": {"slots": 8, "support": ["49th_karachev"]},
                          "opp": {"slots": 8, "support": ["102_grenadier"]}})
        target = gs.players["opp"].units_on_board()[0]
        result = Promotion(gs).promote(target)
        self.assertTrue(result.get("ok"), result)
        self.assertEqual(target.card_id, "102_grenadier_vet")
        self.assertEqual(target.damage, 2, "敌方单位升为老兵时受 2 伤")
        # 反例：没有 49th 在场 ⇒ 不造成伤害
        gs2, _ = self._mk({"self": {"slots": 8}, "opp": {"slots": 8, "support": ["102_grenadier"]}})
        target2 = gs2.players["opp"].units_on_board()[0]
        Promotion(gs2).promote(target2)
        self.assertEqual(target2.damage, 0)

    def test_bpf_two_develops(self):
        gs, actions = self._mk({"self": {"cp": 40, "slots": 8, "hand": ["bpf"]},
                                "opp": {"cp": 40, "slots": 8}})
        result = actions.play_order("self", gs.players["self"].hand[0], choice=0)
        self.assertTrue(result.get("ok"), result)
        first = result["result"]["first"]
        second = result["result"]["second"]
        self.assertIn(first, ("blast", "plan", "production"))
        self.assertNotEqual(first, "rush_production")
        self.assertEqual(self.facts.get(second).get("faction"), "Britain")
        self.assertIs(card_word_filters.matches_word(self.facts, second, "海军"), True)
        hand_ids = [c.card_id for c in gs.players["self"].hand]
        self.assertIn(first, hand_ids)
        self.assertIn(second, hand_ids)

    def test_bpf_named_pool_matches_all_three_printed_names(self):
        _gs, actions = self._mk({"self": {"cp": 40, "slots": 8},
                                 "opp": {"cp": 40, "slots": 8}})
        captured = []

        def capture(_actions, _side, pool, _choice, _label):
            captured.append(tuple(pool))
            return {"ok": True, "developed": pool[0]}

        with patch.object(develop_capture, "_develop_pool", side_effect=capture):
            result = develop_capture.run(actions, "self", self.facts.get("bpf")["effect"])
        self.assertTrue(result["ok"], result)
        self.assertEqual(set(captured[0]), {"blast", "plan", "production"})
        self.assertNotIn("rush_production", captured[0])

    def test_receipt_states(self):
        for card_id in ("49th_karachev", "bpf"):
            with self.subTest(card=card_id):
                self.assertEqual(self.states.get(card_id), "触发派发已接线")


if __name__ == "__main__":
    unittest.main(verbosity=2)
