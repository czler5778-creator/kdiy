"""裁定台账 + 提问守卫回归（2026-10-22 所有者要求：避免重复询问已答口径）。

覆盖：
  ① 统一台账可加载、id 唯一、字段齐全、来源文件存在；
  ② 已知问题（含 2026-10-22 被重复询问的「动员」「随机分配」）必须判为已答；
  ③ 无关问题必须判为"无记录"（可以问，但需登记 pending）；
  ④ CLI 退出码：已答=2（禁止再问）、无记录=0。
"""
import json
import pathlib
import subprocess
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "mechanics"))

import ask_guard  # noqa: E402

LEDGER = ROOT / "data" / "rules" / "rulings-unified.json"
GUARD = ROOT / "tools" / "mechanics" / "ask_guard.py"


class RulingLedgerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ledger = ask_guard.load(LEDGER)

    def test_ledger_shape_and_unique_ids(self):
        rows = self.ledger["rulings"]
        self.assertGreaterEqual(len(rows), 60, "裁定台账应覆盖 R1–R67 与两条未编号答复")
        ids = [r["id"] for r in rows]
        self.assertEqual(len(ids), len(set(ids)), "裁定 id 必须唯一")
        for row in rows:
            with self.subTest(id=row["id"]):
                for field in ("id", "topic", "quote", "effect", "status", "source"):
                    self.assertIn(field, row)
                self.assertEqual(row["status"], "answered")
        pending = self.ledger.get("pending") or []
        self.assertIsInstance(pending, list)
        for row in pending:
            self.assertIn("id", row); self.assertIn("question", row)
            self.assertEqual(row.get("status"), "pending")

    def test_new_incident_questions_are_answered(self):
        """2026-10-22 被重复询问的两条（R65 随机分配、R66 动员）以及 R67 空地基线。"""
        cases = {
            "随机分配伤害怎么算": "DOC-R65",
            "动员单位怎么结算": "DOC-R66",
            "陆军能攻击空军吗": "DOC-R67",
            "c6n 反制无法触发是什么意思": "DOC-R67",
            "panzer_ib_vet 加哪张": "SP-20261022",
            "情报叠加怎么处理": "R44-intel",
            "收缴的 1/1 复制怎么算": "DOC-R44",
            "天气一共多少张": "DOC-R53",
            "明牌能随时看吗": "DOC-R47",
        }
        for question, expected in cases.items():
            with self.subTest(question=question):
                verdict, hits = ask_guard.classify(question, self.ledger)
                self.assertEqual(verdict, "answered", "应命中已答")
                ids = [h["id"] for h in hits]
                self.assertTrue(any(i.startswith(expected) for i in ids),
                                "应命中 %s，实际 %s" % (expected, ids))

    def test_unknown_question_is_not_answered(self):
        verdict, hits = ask_guard.classify("火星殖民地的重力参数是多少", self.ledger)
        self.assertEqual(verdict, "none")
        self.assertEqual(hits, [])

    def test_cli_exit_codes(self):
        answered = subprocess.run([sys.executable, "-X", "utf8", str(GUARD),
                                   "check", "动员怎么结算"], capture_output=True,
                                  text=True, encoding="utf-8", errors="replace")
        self.assertEqual(answered.returncode, 2, answered.stdout)
        self.assertIn("禁止再问", answered.stdout)
        unknown = subprocess.run([sys.executable, "-X", "utf8", str(GUARD),
                                  "check", "火星殖民地的重力参数是多少"], capture_output=True,
                                 text=True, encoding="utf-8", errors="replace")
        self.assertEqual(unknown.returncode, 0, unknown.stdout)

    def test_audit_no_near_duplicates(self):
        proc = subprocess.run([sys.executable, "-X", "utf8", str(GUARD), "audit"],
                              capture_output=True, text=True, encoding="utf-8", errors="replace")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)


if __name__ == "__main__":
    unittest.main(verbosity=2)
