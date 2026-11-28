# -*- coding: utf-8 -*-
"""轮 423：数据资产盘点（ITEM-0097 阶段 4.1）回归。

判据：
  1. 盘点结果 PASS 且覆盖面合理（>10,000 个数据文件、>1 GB、16 个 SQLite 库都被分类）；
  2. **唯一真相候选表全部可解析**（没有"声明了主库但文件不存在"）；
  3. 分类器语义正确：database / snapshot / backup / archive / declared_evidence /
     referenced_by_code / data_source / orphan_candidate 八类各有正例；
  4. 全量 CSV 与 JSON 汇总一致（行数＝文件数），且盘点指纹可复算；
  5. 产物存在且带限制说明。

跑：python -X utf8 tools/sim/test_sim_data_inventory_423.py
"""
import csv
import hashlib
import json
import pathlib
import sys
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "mechanics"))

import data_inventory  # noqa: E402


class ClassifierTests(unittest.TestCase):
    declared = {"artifacts/kb/ckb-v1.sqlite3", "artifacts/sim/full-pool-20261016/x.json"}

    def test_eight_categories(self):
        tokens = ({"tools/sim/effect_lang.py"}, {"effect_lang.py"})
        cases = {
            "data/cards/official-abc.sqlite3": "database",
            "artifacts/sim/snapshots/v1/a.json": "snapshot",
            "artifacts/mechanics/item0017-20261008/before/b.json": "snapshot",
            "artifacts/sim/upgrade-219-backup/MANIFEST.json": "backup",
            "artifacts/archive/scratch/r253/x.json": "archive",
            "artifacts/sim/full-pool-20261016/x.json": "declared_evidence",
            "tools/sim/effect_lang.py": "referenced_by_code",
            "data/rules/kards-v219.json": "data_source",
            "artifacts/random/unused-thing.json": "orphan_candidate",
        }
        for rel, expected in cases.items():
            with self.subTest(rel=rel):
                self.assertEqual(data_inventory.classify(rel, tokens, self.declared), expected)


class RealInventoryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = data_inventory.scan()
        cls.report = data_inventory.inventory(cls.rows)

    def test_result_and_scale(self):
        self.assertEqual(self.report["result"], "PASS", self.report["checks"])
        summary = self.report["summary"]
        self.assertGreater(summary["files"], 10000)
        self.assertGreater(summary["bytes"], 1_000_000_000)
        self.assertGreaterEqual(summary["by_category"].get("database", {}).get("count", 0), 10)

    def test_every_file_has_category(self):
        for row in self.rows:
            with self.subTest(path=row["path"]):
                self.assertIn(row["category"],
                              {"database", "snapshot", "backup", "archive", "declared_evidence",
                               "referenced_by_code", "data_source", "orphan_candidate"})

    def test_primary_candidates_all_resolve(self):
        missing = [row["kind"] for row in self.report["primary_candidates"] if not row["exists"]]
        self.assertEqual(missing, [], "唯一真相候选表里有解析不到的条目")
        self.assertGreaterEqual(len(self.report["primary_candidates"]), 10)
        for row in self.report["primary_candidates"]:
            self.assertTrue(row["regenerate"], row["kind"])

    def test_fingerprint_recomputable(self):
        expected = hashlib.sha256(json.dumps(
            [[row["path"], row["bytes"], row["category"]] for row in self.rows],
            ensure_ascii=False).encode("utf-8")).hexdigest()
        self.assertEqual(self.report["inventory_sha256"], expected)

    def test_written_artifacts_match_summary(self):
        """写产物必须写**临时路径**：测试不得覆盖生产盘点（否则会踩坏 orphan-disposition 的快照绑定）。"""
        import tempfile
        with tempfile.TemporaryDirectory() as folder:
            out_json = pathlib.Path(folder) / "inventory.json"
            out_csv = pathlib.Path(folder) / "inventory.csv"
            with mock.patch.object(data_inventory, "OUT_JSON", out_json), \
                    mock.patch.object(data_inventory, "OUT_CSV", out_csv):
                data_inventory.write_artifacts(self.report, self.rows)
            saved = json.loads(out_json.read_text(encoding="utf-8"))
            self.assertEqual(saved["result"], "PASS")
            self.assertTrue(saved["limits"])
            self.assertEqual(saved["inventory_sha256"], self.report["inventory_sha256"])
            with out_csv.open(encoding="utf-8") as handle:
                rows = list(csv.DictReader(handle))
        self.assertEqual(len(rows), saved["summary"]["files"])
        self.assertEqual(int(rows[0]["bytes"]) > 0, True)


if __name__ == "__main__":
    unittest.main(verbosity=2)
