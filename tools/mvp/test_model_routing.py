# -*- coding: utf-8 -*-
"""模型路由回归（ITEM-0012-MODEL-ROUTING）。"""
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "mvp"))

import model_routing  # noqa: E402


class ModelRoutingTests(unittest.TestCase):
    def test_complex_tasks_use_pro(self):
        for task in ("deck_build", "deck_review", "combo_reasoning"):
            self.assertEqual(model_routing.choose(task), "pro")

    def test_batch_uses_flash(self):
        for task in ("card_lookup", "classification", "batch_extract"):
            self.assertEqual(model_routing.choose(task), "flash")

    def test_fallback_to_deterministic(self):
        self.assertEqual(model_routing.choose("deck_build", network=False), "deterministic")
        self.assertEqual(model_routing.choose("deck_build", pro_available=False,
                                              flash_available=False), "deterministic")

    def test_pro_unavailable_uses_flash(self):
        self.assertEqual(model_routing.choose("deck_build", pro_available=False), "flash")

    def test_policy_declares_fallback(self):
        self.assertEqual(model_routing.policy()["fallback"], "deterministic")


if __name__ == "__main__":
    unittest.main(verbosity=2)
