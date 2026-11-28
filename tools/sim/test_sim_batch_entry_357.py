"""W-14 批量对局入口回归（轮 357）：CLI 一键跑通 + 文档存在。"""
import json
import pathlib
import subprocess
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
CLI = ROOT / "tools" / "sim" / "deck_batch_cli.py"
DOC = ROOT / "docs" / "tasks" / "2026-10-22-ITEM-0091-批量对局入口-W14.md"


class BatchEntryTests(unittest.TestCase):
    def test_cli_runs_and_reports(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = pathlib.Path(tmp) / "batch.json"
            proc = subprocess.run([sys.executable, "-X", "utf8", str(CLI),
                                   "--seeds", "2", "--max-steps", "40",
                                   "--out", str(out)],
                                  capture_output=True, text=True,
                                  encoding="utf-8", errors="replace")
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            self.assertTrue(out.exists())
            payload = json.loads(out.read_text(encoding="utf-8"))
            summary = payload["summary"]
            self.assertEqual(summary["matches"], 2)
            self.assertEqual(summary["illegal_from_legal_list"], 0)
            self.assertEqual(summary["replay_ok"], 2)
            self.assertEqual(summary["decks_valid"], 2)
            self.assertIn("batch_hash", payload)

    def test_capability_doc_exists_and_lists_entries(self):
        self.assertTrue(DOC.exists(), "缺少 W-14 入口文档")
        text = DOC.read_text(encoding="utf-8")
        for token in ("deck_batch_cli.py", "legal_deck_batch", "batch_matches",
                      "deck_eval", "SimulationSession"):
            self.assertIn(token, text)


if __name__ == "__main__":
    unittest.main(verbosity=2)
