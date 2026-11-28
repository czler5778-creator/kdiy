# -*- coding: utf-8 -*-
"""W-39/W-26 产品接口静态回归：路由存在、无硬编码版本。"""
import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
SERVER = ROOT / "tools" / "mvp" / "server.py"


class ProductRouteTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = SERVER.read_text(encoding="utf-8")

    def test_deck_sim_route(self):
        self.assertIn("/api/deck-sim", self.source)
        self.assertIn("deck_sim", self.source)

    def test_deck_context_route(self):
        self.assertIn("/api/deck-context", self.source)
        self.assertIn("ai_deck_integration", self.source)

    def test_no_hardcoded_version(self):
        self.assertNotIn("game_version':218", self.source)
        self.assertNotIn('game_version":218', self.source)


if __name__ == "__main__":
    unittest.main(verbosity=2)
