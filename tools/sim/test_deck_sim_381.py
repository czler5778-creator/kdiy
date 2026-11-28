# -*- coding: utf-8 -*-
"""W-39 卡组模拟证据回归（轮 381）。"""
import json
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "sim"))

import deck_sim  # noqa: E402

CODE = "%%43|frmwqDx8;7S85o2wozm;7Wg5zC;5B7Hu4uz"


class DeckSimTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.payload = deck_sim.simulate_deck(CODE, mode="classic", seeds=(1, 2),
                                             max_steps=40)

    def test_summary(self):
        self.assertEqual(self.payload["status"], "ok")
        self.assertEqual(self.payload["summary"]["games"], 2)
        self.assertEqual(self.payload["summary"]["illegal"], 0)
        self.assertEqual(self.payload["summary"]["deterministic_reproduction"], 2)
        self.assertIn("不推导胜率", self.payload["summary"]["warning"])

    def test_games_traceable(self):
        for game in self.payload["games"]:
            self.assertIn(game["seed"], (1, 2))
            self.assertIn("state_hash", game)
            self.assertIn("record_hash", game)
            self.assertIn(game["terminated_by"],
                          ("outcome", "step_cap", "no_legal_action", "illegal_action"))
            self.assertTrue(game["deterministic_reproduction"])

    def test_invalid_deck_rejected(self):
        with self.assertRaises(ValueError):
            deck_sim.simulate_deck("not-a-deck", mode="classic", seeds=(1,))


if __name__ == "__main__":
    unittest.main(verbosity=2)
