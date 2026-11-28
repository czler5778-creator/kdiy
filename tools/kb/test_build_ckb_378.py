# -*- coding: utf-8 -*-
"""W-25a CKB v1 建库回归（轮 378）：1673 卡、关系/裁定、FTS、JSONL、确定性。"""
import hashlib
import json
import pathlib
import sqlite3
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'tools' / 'mechanics'))
import domain  # noqa: E402
KB = ROOT / "artifacts" / "kb"
DB = KB / "ckb-v1.sqlite3"
JSONL = KB / "ckb-v1.jsonl"
COVERAGE = KB / "ckb-coverage-v1.json"


def _sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


class CkbBuildTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.coverage = json.loads(COVERAGE.read_text(encoding="utf-8"))
        cls.db = sqlite3.connect(DB)
        cls.counts = cls.coverage["counts"]

    @classmethod
    def tearDownClass(cls):
        cls.db.close()

    def test_card_rows_include_library_and_wx(self):
        self.assertEqual(self.counts["cards"], 1673)
        self.assertEqual(self.counts["cards_library"], domain.PINS["cards"])
        self.assertEqual(self.counts["cards_weather"], 27)
        self.assertEqual(self.db.execute("SELECT count(*) FROM cards").fetchone()[0], 1673)
        self.assertEqual(self.db.execute(
            "SELECT count(*) FROM cards WHERE source_kind='weather_variant'").fetchone()[0], 27)

    def test_clauses_relations_rulings_joined(self):
        self.assertGreaterEqual(self.counts["clauses"], 3923)
        self.assertEqual(self.counts["relations"], domain.PINS["relations"])
        self.assertEqual(self.counts["rulings"], 65)
        self.assertGreater(self.counts["card_ruling"], 0)
        self.assertGreater(self.counts["with_template"], 1500)
        self.assertGreaterEqual(self.counts["with_clauses"], 1580)  # 有牌文卡（含 wx 派生）

    def test_fts_search(self):
        rows = self.db.execute(
            "SELECT card_id FROM fts_cards WHERE fts_cards MATCH 'Forecast' LIMIT 5").fetchall()
        self.assertTrue(rows, "FTS 应能按英文正文搜索")
        rows = self.db.execute(
            "SELECT card_id FROM fts_cards WHERE fts_cards MATCH '\"BERIEV\"' LIMIT 5").fetchall()
        self.assertTrue(rows, "FTS 应能按卡名搜索")

    def test_jsonl_one_row_per_card(self):
        lines = JSONL.read_text(encoding="utf-8").splitlines()
        self.assertEqual(len(lines), 1673)
        row = json.loads(lines[0])
        for key in ("card_id", "clauses", "relations", "template", "rulings"):
            self.assertIn(key, row)

    def test_coverage_hashes_match_files(self):
        self.assertEqual(self.coverage["db_sha256"], _sha(DB))
        self.assertEqual(self.coverage["jsonl_sha256"], _sha(JSONL))
        self.assertGreater(self.coverage["coverage"]["cards_with_template"], 0.9)

    def test_versions_bound(self):
        self.assertEqual(self.coverage["version"], 219)
        self.assertEqual(self.db.execute("SELECT DISTINCT version FROM cards").fetchall(), [(219,)])


if __name__ == "__main__":
    unittest.main(verbosity=2)
