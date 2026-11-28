# -*- coding: utf-8 -*-
"""W-25b features/card_roles 回归（轮 379）。"""
import json
import pathlib
import sqlite3
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
DB = ROOT / "artifacts" / "kb" / "ckb-v1.sqlite3"
COVERAGE = ROOT / "artifacts" / "kb" / "ckb-coverage-v1.json"


class FeatureLayerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.coverage = json.loads(COVERAGE.read_text(encoding="utf-8"))
        cls.db = sqlite3.connect(DB)

    @classmethod
    def tearDownClass(cls):
        cls.db.close()

    def test_every_clause_has_a_feature_row(self):
        clauses = self.db.execute("SELECT count(*) FROM clauses").fetchone()[0]
        features = self.db.execute("SELECT count(*) FROM features").fetchone()[0]
        self.assertEqual(features, clauses)

    def test_semantic_atom_coverage_at_least_95pct(self):
        self.assertGreaterEqual(
            self.coverage["coverage"]["clauses_with_semantic_atom"], 0.95)
        rows = self.db.execute(
            "SELECT count(*) FROM features WHERE has_semantic=1").fetchone()[0]
        self.assertGreater(rows, 0)

    def test_features_have_sources(self):
        missing = self.db.execute(
            "SELECT count(*) FROM features WHERE source_sha IS NULL OR source_sha=''").fetchone()[0]
        self.assertEqual(missing, 0)

    def test_card_roles_populated(self):
        self.assertGreater(self.coverage["counts"]["cards_with_roles"], 1000)
        row = self.db.execute(
            "SELECT role, hits FROM card_roles WHERE card_id='beriev_be4'").fetchone()
        self.assertIsNotNone(row)

    def test_sample_atoms(self):
        row = self.db.execute(
            "SELECT trigger, role FROM features WHERE card_id='yokosuka_e14y' AND lang='zh'").fetchone()
        self.assertEqual(row[0], "deployment")
        row = self.db.execute(
            "SELECT trigger FROM features WHERE card_id='114th_infantry_regiment' AND lang='zh'").fetchone()
        self.assertIn(row[0], ("deathrattle", "destroyed"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
