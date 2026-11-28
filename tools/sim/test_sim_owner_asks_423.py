# -*- coding: utf-8 -*-
"""轮 423：向所有者提问/裁决格式门禁（RULE-KARDS-0008 / L4 `owner-asks`）回归。

判据：
  1. 当前台账全 PASS（4 条 ask 记录五项齐全）；
  2. 注入“只有编号/状态词”的记录 → FAIL；
  3. 缺“不做的后果” → FAIL；
  4. 指向不存在的工作项 → FAIL；
  5. L4 登记含 owner-asks，gates 注册含 owner.asks-readable（规则不是文档摆设）。

跑：python -X utf8 tools/sim/test_sim_owner_asks_423.py
"""
import json
import pathlib
import sys
import tempfile
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "mechanics"))
sys.path.insert(0, str(ROOT / "collab-system" / "platform"))

import owner_asks  # noqa: E402
import gates  # noqa: E402


def _write(path, records):
    path.write_text(json.dumps({"schema_version": 1, "records": records}, ensure_ascii=False),
                    encoding="utf-8")


def _ask(**overrides):
    row = {
        "id": "ITEM-0017-ASK-TIMING", "item_id": "ITEM-0017",
        "ask_owner": True,
        "ask_content": "三条规则：支援线满后下单位怎么算、兵种矩阵剩余例外、同版本能否重放对局。",
        "ask_action": "知道就说内容；不知道就回不知道。",
        "ask_consequence": "不回复则记为明确未知，不再追。",
    }
    row.update(overrides)
    return row


class OwnerAskFormatTests(unittest.TestCase):
    def _with_records(self, records):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        path = pathlib.Path(folder.name) / "followups.json"
        _write(path, records)
        return path

    def test_current_ledger_passes(self):
        result = owner_asks.check()
        self.assertEqual(result["result"], "PASS", result["problems"])
        self.assertGreaterEqual(result["checked"], 1)

    def test_bare_id_is_rejected(self):
        path = self._with_records([_ask(ask_content="待验证")])
        with mock.patch.object(owner_asks, "FOLLOWUPS", path):
            result = owner_asks.check()
        self.assertEqual(result["result"], "FAIL")
        self.assertTrue(any(any("ask_content" in m for m in row["missing"]) for row in result["items"]))

    def test_missing_consequence_is_rejected(self):
        row = _ask()
        row.pop("ask_consequence")
        path = self._with_records([row])
        with mock.patch.object(owner_asks, "FOLLOWUPS", path):
            result = owner_asks.check()
        self.assertEqual(result["result"], "FAIL")
        self.assertTrue(any(any("ask_consequence" in m for m in row["missing"]) for row in result["items"]))

    def test_unknown_work_item_is_rejected(self):
        path = self._with_records([_ask(item_id="ITEM-9999")])
        with mock.patch.object(owner_asks, "FOLLOWUPS", path):
            result = owner_asks.check()
        self.assertEqual(result["result"], "FAIL")
        self.assertTrue(any(any("item_id" in m for m in row["missing"]) for row in result["items"]))

    def test_l4_and_gate_registration(self):
        l4 = json.loads((ROOT / "platform" / "l4.json").read_text(encoding="utf-8"))
        self.assertTrue(any(row.get("id") == "owner-asks" for row in l4["deliverables"]))
        self.assertIn("owner.asks-readable", [gate["id"] for gate in gates.GATES])
        self.assertTrue((ROOT / "docs/rules/RULE-KARDS-0008-向所有者提问的格式.md").exists())


if __name__ == "__main__":
    unittest.main(verbosity=2)
