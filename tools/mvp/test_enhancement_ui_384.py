# -*- coding: utf-8 -*-
"""W-44/W-46 静态回归：kit 能力循环门禁 + 页面展示入口。"""
import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
KIT = ROOT / "tools" / "round_kit.py"
HTML = ROOT / "tools" / "mvp" / "web" / "index.html"
APP = ROOT / "tools" / "mvp" / "web" / "app.js"


class EnhancementStaticTests(unittest.TestCase):
    def test_kit_has_capability_cycle_gate(self):
        source = KIT.read_text(encoding="utf-8")
        self.assertIn("e2e_capability_cycle", source)
        self.assertIn("capability_cycle", source)
        self.assertIn("cap_ok", source)

    def test_page_has_evidence_section(self):
        html = HTML.read_text(encoding="utf-8")
        for token in ("evidence-section", "deck-sim-btn", "deck-context-btn",
                      "sim-output", "ctx-output", "不推导胜率"):
            self.assertIn(token, html)
        self.assertNotIn("版本 218", html)

    def test_app_js_calls_endpoints(self):
        js = APP.read_text(encoding="utf-8")
        self.assertIn("/api/deck-sim", js)
        self.assertIn("/api/deck-context", js)


if __name__ == "__main__":
    unittest.main(verbosity=2)
