"""W-22 卡组评价回归（轮 354）。"""
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "sim"))

import deck_eval  # noqa: E402
import deckbuilder  # noqa: E402


class DeckEvalTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.a = deckbuilder.build_deck("Germany", ally=None, seed=21)
        cls.b = deckbuilder.build_deck("Soviet", ally=None, seed=22)
        cls.seeds = [1, 2, 3]
        cls.report = deck_eval.evaluate(cls.a, cls.b, cls.seeds, max_steps=80)

    def test_report_shape_and_scope(self):
        report = self.report
        self.assertEqual(report["summary"]["n"], 3)
        self.assertEqual(report["traceability"]["policy"], "batch_matches._choose（确定性随机）")
        self.assertEqual(report["traceability"]["seeds"], self.seeds)
        self.assertFalse(report["officially_verified"])
        self.assertIn("不据此推导胜率", report["scope"])
        for side in ("self", "opp"):
            self.assertTrue(report["decks"][side]["validation"]["valid"])
            self.assertEqual(report["decks"][side]["validation"]["cards"], 39)
            self.assertTrue(report["decks"][side]["signature"])

    def test_environment_readings_are_clean(self):
        summary = self.report["summary"]
        self.assertEqual(summary["illegal_from_legal_list"], 0)
        self.assertEqual(summary["replay_ok"], 3)
        self.assertEqual(summary["no_legal_action"], 0)
        self.assertGreater(summary["steps_total"], 0)
        for row in self.report["rows"]:
            self.assertIn(row["terminated_by"], ("outcome", "step_cap"))

    def test_same_seeds_same_report(self):
        again = deck_eval.evaluate(self.a, self.b, self.seeds, max_steps=80)
        self.assertEqual(again["batch_hash"], self.report["batch_hash"])
        self.assertEqual(again["summary"], self.report["summary"])

    def test_variant_retest_under_same_conditions(self):
        # 从德国基础版卡组里换 1 张（选择卡组里真实存在的卡）
        holder = next(e for e in self.a["deck"]["cards"] if e["count"] >= 2)
        from_id = holder["card_id"]
        to_id = next(e["card_id"] for e in self.a["deck"]["cards"]
                     if e["card_id"] != from_id)
        result = deck_eval.evaluate_variant(self.a, self.b, from_id, to_id,
                                            [1, 2], max_steps=80)
        self.assertTrue(result["diff"]["signature_changed"])
        self.assertTrue(result["diff"]["replay_ok_both"])
        self.assertEqual(result["base"]["traceability"]["seeds"],
                         result["variant"]["traceability"]["seeds"])
        self.assertIn("note", result["diff"])
        self.assertFalse(result["officially_verified"])

    def test_replace_card_is_deterministic(self):
        holder = next(e for e in self.a["deck"]["cards"] if e["count"] >= 2)
        modified = deck_eval.replace_card(self.a, holder["card_id"], holder["card_id"])
        self.assertEqual(deck_eval.deck_signature(modified),
                         deck_eval.deck_signature(self.a))

    def test_artifact_is_machine_checkable(self):
        import json
        path = ROOT / "artifacts" / "sim" / "full-pool-20261016" / "deck-eval-354.json"
        self.assertTrue(path.exists(), "缺少 deck-eval-354.json")
        payload = json.loads(path.read_text(encoding="utf-8"))
        base = payload["evaluation"]
        self.assertEqual(base["summary"]["n"], 8)
        self.assertEqual(base["summary"]["illegal_from_legal_list"], 0)
        self.assertEqual(base["summary"]["replay_ok"], 8)
        self.assertFalse(base["officially_verified"])
        variant = payload["variant"]
        self.assertTrue(variant["diff"]["signature_changed"])
        self.assertTrue(variant["diff"]["replay_ok_both"])
        self.assertIn("不代表强弱", variant["diff"]["note"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
