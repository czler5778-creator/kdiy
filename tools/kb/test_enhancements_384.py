# -*- coding: utf-8 -*-
"""W-47/W-48/W-49 回归（轮 384）：候选发现、反馈回流、升级 hook。"""
import json
import os
import pathlib
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "kb"))

import discover_candidates  # noqa: E402
import feedback_intake  # noqa: E402
import stale_pipeline  # noqa: E402
import upgrade_hook  # noqa: E402
sys.path.insert(0, str(ROOT / 'tools' / 'provenance'))
import layout  # noqa: E402
VERSION = layout.game_version()


class DiscoveryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.payload = discover_candidates.build()

    def test_queue_nonempty_and_deduped(self):
        self.assertGreater(self.payload["count"], 0)
        cards = {c for item in self.payload["items"] for c in item["cards"]}
        self.assertFalse({"beriev_be4", "no_retreat"} <= cards and
                         any(item["kind"] == "case_seed" and
                             "bie4" in item["source"].lower()
                             for item in self.payload["items"]))

    def test_items_have_sources_and_levels(self):
        for item in self.payload["items"]:
            self.assertTrue(item["source"])
            self.assertEqual(item["evidence_grade"], "C")
            self.assertIn("capability_level", item)
            self.assertTrue(item["cards"])


class FeedbackTests(unittest.TestCase):
    def test_record_and_summarize(self):
        old_log, old_out = feedback_intake.LOG, feedback_intake.OUT
        with tempfile.TemporaryDirectory() as tmp:
            feedback_intake.LOG = pathlib.Path(tmp) / "feedback.jsonl"
            feedback_intake.OUT = pathlib.Path(tmp) / "feedback-hypotheses.json"
            try:
                feedback_intake.record("refused", {"question": "未知组合"}, "refused", "no_evidence")
                feedback_intake.record("no_citation", {"request": {"op": "x"}}, "answered", "无引用")
                summary = feedback_intake.summarize()
                self.assertEqual(summary["total"], 2)
                self.assertEqual(summary["buckets"], {"refused": 1, "no_citation": 1})
                self.assertEqual(len(summary["hypotheses"]), 2)
                self.assertTrue(feedback_intake.OUT.exists())
            finally:
                feedback_intake.LOG, feedback_intake.OUT = old_log, old_out


class UpgradeHookTests(unittest.TestCase):
    def setUp(self):
        self.tmp = pathlib.Path(tempfile.mkdtemp()) / "ckb.sqlite3"
        stale_pipeline.copy_db(ROOT / "artifacts" / "kb" / "ckb-v1.sqlite3", self.tmp)

    def test_changed_cards_mark_stale(self):
        payload = upgrade_hook.run(["beriev_be4"], VERSION, self.tmp)
        self.assertTrue(payload["ok"])
        self.assertIn("bie4_otk", payload["stale_combos"])
        self.assertFalse(payload["report"]["gate_ok"])

    def test_unknown_changed_invalidates_all_combos(self):
        payload = upgrade_hook.run([], VERSION, self.tmp)
        self.assertEqual(len(payload["stale_combos"]), 2)


if __name__ == "__main__":
    unittest.main(verbosity=2)
