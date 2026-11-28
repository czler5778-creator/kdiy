# -*- coding: utf-8 -*-
"""DRAW-NAMED：同名随机取一张并洗切（R14，注入 RNG）；轮 389。"""
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "sim"))

import effect_lang  # noqa: E402
from actions import Actions  # noqa: E402
from facts import CardFacts  # noqa: E402
from randomness import Rng  # noqa: E402
from scenario import build_state  # noqa: E402
from triggers import RuleRegistry  # noqa: E402


class DrawNamedTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _arena(self, seed):
        gs = build_state(self.facts, {
            "self": {"cp": 10, "slots": 10, "support": [],
                     "hand": [], "deck": ["mito_regiment", "mito_regiment",
                                          "102nd_rifles", "1_infantry_regiment"]},
            "opp": {"cp": 10, "slots": 10, "support": [], "deck": ["102nd_rifles"] * 3}})
        gs.active = "self"
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        actions.rng = Rng(seed)
        return gs, actions

    def test_named_draw_uses_rng_and_shuffles(self):
        plan = effect_lang.compile_effect("抽 1 张“水户联队”。")
        self.assertIsNotNone(plan)
        gs, actions = self._arena(7)
        result = plan["run"](actions, "self")
        self.assertTrue(result.get("ok"), result)
        self.assertEqual(len(result["drawn"]), 1)
        self.assertGreaterEqual(actions.rng.calls, 1)
        self.assertEqual([c.card_id for c in gs.players["self"].hand].count("mito_regiment"), 1)
        self.assertIn("随机", result["assumption"])

    def test_missing_named_card_not_invented(self):
        plan = effect_lang.compile_effect("抽 1 张“水户联队”。")
        gs = build_state(self.facts, {
            "self": {"cp": 10, "slots": 10, "hand": [],
                     "deck": ["102nd_rifles"] * 3},
            "opp": {"cp": 10, "slots": 10, "deck": ["102nd_rifles"] * 3}})
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        result = plan["run"](actions, "self")
        self.assertFalse(result.get("ok"))
        self.assertEqual(gs.players["self"].hand, [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
