# -*- coding: utf-8 -*-
"""W-36 CKB 能力图谱回归（轮 379）：组合/协同/反制/证据。"""
import hashlib
import json
import pathlib
import sqlite3
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
DB = ROOT / "artifacts" / "kb" / "ckb-v1.sqlite3"


def _sha(path):
    return hashlib.sha256(pathlib.Path(path).read_bytes()).hexdigest()


class CapabilityGraphTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.db = sqlite3.connect(DB)

    @classmethod
    def tearDownClass(cls):
        cls.db.close()

    def test_combo_row(self):
        row = self.db.execute(
            "SELECT combo_id, name, version, capability_level, evidence_grade, verified "
            "FROM combos WHERE combo_id='bie4_otk'").fetchone()
        self.assertIsNotNone(row)
        self.assertEqual(row[0], "bie4_otk")
        self.assertEqual(row[2], 219)
        self.assertEqual(row[3], "L3")
        self.assertEqual(row[4], "B")
        self.assertEqual(row[5], 1)

    def test_combo_cards_and_failure_modes(self):
        cards = self.db.execute(
            "SELECT card_id, count FROM combo_cards WHERE combo_id='bie4_otk'").fetchall()
        self.assertGreaterEqual(len(cards), 2)
        modes = self.db.execute(
            "SELECT mode FROM failure_modes WHERE combo_id='bie4_otk'").fetchall()
        self.assertGreaterEqual(len(modes), 2)

    def test_synergy_and_counter_edges(self):
        edges = self.db.execute(
            "SELECT card_id, other_id, relation FROM synergy_edges").fetchall()
        self.assertTrue(any(e[0] == "beriev_be4" and e[1] == "no_retreat" for e in edges))
        self.assertGreater((self.db.execute(
            "SELECT count(*) FROM counter_edges").fetchone()[0]), 1)

    def test_combo_evidence_hash_matches_file(self):
        row = self.db.execute(
            "SELECT path, sha256 FROM combo_evidence WHERE combo_id='bie4_otk'").fetchone()
        self.assertIsNotNone(row)
        self.assertEqual(row[1], _sha(ROOT / row[0]))

    def test_no_d_grade_evidence(self):
        self.assertEqual(self.db.execute(
            "SELECT count(*) FROM evidence WHERE grade='D'").fetchone()[0], 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
