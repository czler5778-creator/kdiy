# -*- coding: utf-8 -*-
"""轮 423：数据目录（AI 唯一入口，ITEM-0097）回归。

所有者需求：数据不能因为「未被收录 / AI 不知道去哪读 / AI 不读取」导致不同 AI 反复询问同一问题。
本测试锁住"目录可用"这件事：

  1. 每条目录项都有 权威/读取方式/再生成/关键词/适用问题，且路径真实存在（无死链）；
  2. 关键问题域能被 `--query`（模块内 `query()`）命中：组合→ckb、时序→timing-contracts、裁定→rulings、
     已答→player-reports、卡牌属性→official-db、计数→counts；
  3. `check()` 为 PASS；目录被手改/条目变了未重跑 --write 时必须 FAIL（防陈旧）；
  4. 人读版 `docs/DATA-CATALOG.md` 含"问题 → 先读哪份"表与读取命令；
  5. 目录显著位置写明"已答问题禁止重复询问"与"未登记不得据其作结论"。

跑：python -X utf8 tools/sim/test_sim_data_catalog_423.py
"""
import json
import pathlib
import sys
import tempfile
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "mechanics"))

import data_catalog  # noqa: E402


class CatalogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.payload = data_catalog.build_catalog()

    def test_entries_complete_and_paths_exist(self):
        self.assertGreaterEqual(len(self.payload["entries"]), 15)
        for entry in self.payload["entries"]:
            with self.subTest(entry=entry["id"]):
                self.assertTrue(entry["resolved_paths"], "路径全部缺失：%s" % entry["id"])
                self.assertFalse(entry["missing_paths"], entry["missing_paths"])
                for field in ("what", "read", "regenerate", "answer_if", "authority"):
                    self.assertTrue(entry[field], "%s 缺 %s" % (entry["id"], field))
                self.assertGreaterEqual(len(entry["keywords"]), 1)

    def test_authority_vocabulary(self):
        for entry in self.payload["entries"]:
            with self.subTest(entry=entry["id"]):
                self.assertIn(entry["authority"], {"main", "derived", "source", "snapshot"})

    def test_key_question_domains_resolve(self):
        cases = {"组合": "ckb", "反制": "ckb", "时序": "timing-contracts", "裁定": "rulings",
                 "已答": "player-reports", "卡牌": "official-db", "计数": "counts",
                 "仓库": "reaa-answer"}
        for term, expected in cases.items():
            with self.subTest(term=term):
                ids = [entry["id"] for entry in data_catalog.query(term)]
                self.assertIn(expected, ids, "查询 %r 未命中 %s（命中：%s）" % (term, expected, ids))

    def test_unknown_query_returns_nothing(self):
        self.assertEqual(data_catalog.query("绝对不存在的主题xyz"), [])

    def test_check_passes_on_current_catalog(self):
        data_catalog.main(["--write"])
        result = data_catalog.check()
        self.assertEqual(result["result"], "PASS", result["problems"])

    def test_stale_catalog_detected(self):
        with tempfile.TemporaryDirectory() as folder:
            fake = pathlib.Path(folder) / "CATALOG.json"
            fake.write_text(json.dumps({"schema": 1, "catalog_sha256": "deadbeef",
                                        "entries": []}), encoding="utf-8")
            with mock.patch.object(data_catalog, "CATALOG_JSON", fake):
                result = data_catalog.check()
        self.assertEqual(result["result"], "FAIL")
        self.assertTrue(any("陈旧" in problem for problem in result["problems"]), result["problems"])

    def test_unregistered_data_file_is_red(self):
        """收录强制：data/ 下有主库/数据却没进目录 → 覆盖检查必须报红。"""
        with tempfile.TemporaryDirectory() as folder:
            root = pathlib.Path(folder)
            (root / "data" / "rules").mkdir(parents=True)
            (root / "data" / "rules" / "kards-v219.json").write_text("{}", encoding="utf-8")
            with mock.patch.object(data_catalog, "ROOT", root):
                problems, matched = data_catalog.coverage_problems([])
        self.assertEqual(matched, ["data/rules/kards-v219.json"])
        self.assertTrue(any("未被目录收录" in problem for problem in problems), problems)

    def test_exempted_file_is_not_red(self):
        with tempfile.TemporaryDirectory() as folder:
            root = pathlib.Path(folder)
            target = root / "data" / "rules" / "kards-v218.json"
            target.parent.mkdir(parents=True)
            target.write_text("{}", encoding="utf-8")
            with mock.patch.object(data_catalog, "ROOT", root), \
                    mock.patch.dict(data_catalog.EXEMPT, {"data/rules/kards-v218.json": "回滚用"}, clear=False):
                problems, _matched = data_catalog.coverage_problems([])
        self.assertFalse(any("未被目录收录" in problem for problem in problems), problems)

    def test_human_doc_has_lookup_table_and_rules(self):
        text = data_catalog.CATALOG_DOC.read_text(encoding="utf-8")
        self.assertIn("问题 → 先读哪份", text)
        self.assertIn("禁止重复询问", text)
        self.assertIn("未登记", text)
        self.assertIn("ckb_query.py", text)


if __name__ == "__main__":
    unittest.main(verbosity=2)
