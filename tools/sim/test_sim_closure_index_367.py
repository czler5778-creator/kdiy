"""收口证据索引回归（轮 367）。"""
import json
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "sim"))
sys.path.insert(0, str(ROOT / "collab-system" / "platform"))

import closure_index as ci  # noqa: E402

ARTIFACT = ROOT / "artifacts" / "sim" / "full-pool-20261016" / "closure-index-367.json"
DOC = ROOT / "docs" / "tasks" / "2026-10-22-ITEM-0091-收口-证据索引与验收缺口.md"
OBJECTIVE_W = ("W01", "W02", "W03", "W04", "W05", "W06", "W07", "W08", "W09", "W10",
               "W11", "W12", "W13", "W14", "W15", "W16", "W17", "W18", "W19", "W20",
               "W21", "W22", "W23", "W24", "W27", "W28", "W29", "W30", "W31")


class ClosureIndexTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.payload = json.loads(ARTIFACT.read_text(encoding="utf-8"))

    def test_every_item_has_existing_evidence(self):
        self.assertEqual(self.payload["counts"]["items"], 21)
        self.assertEqual(self.payload["counts"]["missing_evidence"], [])
        for row in self.payload["items"]:
            with self.subTest(item=row["item"]):
                self.assertTrue(row["exists"], row["evidence_path"])
                self.assertTrue(row["notes"])

    def test_acceptance_gaps_are_explicit(self):
        self.assertEqual(self.payload["counts"]["acceptance_3_gaps"], 2)
        self.assertEqual(self.payload["counts"]["acceptance_4_gaps"], 2)
        gap4 = "\n".join(self.payload["acceptance_4"]["gaps"] + self.payload["acceptance_4"]["covered"])
        for token in ("219 版本迁移已完成", "ITEM-0031", "CKB", "回滚"):
            self.assertIn(token, gap4)
        gap3 = "\n".join(self.payload["acceptance_3"]["gaps"])
        self.assertIn("确定性随机", gap3)

    def test_readings_match_terminal_state(self):
        self.assertIn("1553/0/0", self.payload["readings"])
        self.assertIn("unwired_total 0", self.payload["readings"])
        self.assertIn("fast_pins 0 失败", self.payload["readings"])

    def test_objective_items_resolved_in_platform(self):
        import followups
        records = {r["id"]: r for r in followups.load(ROOT)["records"]}
        for code in OBJECTIVE_W:
            rid = "ITEM-0091-" + code
            with self.subTest(item=rid):
                self.assertEqual(records[rid]["status"], "resolved")

    def test_doc_contains_index_and_gaps(self):
        text = DOC.read_text(encoding="utf-8")
        for heading in ("逐项证据索引", "验收③", "验收④", "未完成缺口"):
            self.assertIn(heading, text)
        self.assertIn("不推导", text)

    def test_build_is_deterministic(self):
        again = ci.build()
        self.assertEqual(again["counts"], self.payload["counts"])
        self.assertEqual(again["readings"], self.payload["readings"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
