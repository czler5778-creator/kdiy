# -*- coding: utf-8 -*-
"""W53 案例种子回归（轮 410）：德美大跳 / 美英跳 的引擎组件转成 L3/B spec 并入库。

判据与轮 408/409 相同；另核对 CKB 组合数 ≥13 且全部 verified。
"""
import hashlib
import json
import pathlib
import sqlite3
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
for _path in (ROOT / "tools" / "sim", ROOT / "tools" / "mvp", ROOT / "tools" / "kb"):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))

import capability_spec  # noqa: E402
import combo_verify  # noqa: E402
import ckb_query  # noqa: E402

SPEC_DIR = ROOT / "artifacts" / "sim" / "full-pool-20261016"
DB = ROOT / "artifacts" / "kb" / "ckb-v1.sqlite3"
CASES = (("maus_sweep", "case:14ab7ff1", "思路案例·德美大跳"),
         ("usaaf_filtered_draw", "case:daec32ea", "思路案例·美英跳"))


def _sha(path):
    return hashlib.sha256(pathlib.Path(path).read_bytes()).hexdigest()


class CaseCombo410Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.specs, cls.verified = {}, {}
        for combo_id, _, _ in CASES:
            matches = [path for path in SPEC_DIR.glob("combo-*-spec.json")
                       if json.loads(path.read_text(encoding="utf-8"))["combo_id"] == combo_id]
            cls.specs[combo_id] = json.loads(matches[0].read_text(encoding="utf-8"))
            cls.verified[combo_id] = json.loads(
                (SPEC_DIR / ("combo-verified-%s-219.json" % combo_id)).read_text(encoding="utf-8"))

    def test_specs_valid_and_verified(self):
        for combo_id, _, _ in CASES:
            with self.subTest(combo=combo_id):
                self.assertEqual(capability_spec.validate_spec(self.specs[combo_id],
                                                               handlers=combo_verify.HANDLERS), [])
                self.assertTrue(self.verified[combo_id]["verified"])
                self.assertEqual(self.verified[combo_id]["capability_level"], "L3")
                self.assertEqual(self.verified[combo_id]["evidence_grade"], "B")
                self.assertGreaterEqual(
                    self.verified[combo_id]["verification"]["negatives_count"], 1)

    def test_reverify_is_deterministic(self):
        for combo_id, _, _ in CASES:
            with self.subTest(combo=combo_id):
                again = combo_verify.verify_spec(self.specs[combo_id], write=False)
                self.assertTrue(again["verified"], again["verification"])
                self.assertEqual(again["verification"]["replay_hash"],
                                 self.verified[combo_id]["verification"]["replay_hash"])

    def test_case_sources_traceable(self):
        for combo_id, case_id, case_label in CASES:
            with self.subTest(combo=combo_id):
                source = self.specs[combo_id]["source"]
                self.assertEqual(source["hypothesis_id"], case_id)
                self.assertIn(case_label, source["case"])

    def test_ckb_has_all_case_combos_verified(self):
        connection = sqlite3.connect(DB)
        try:
            total, verified = connection.execute(
                "SELECT COUNT(*), SUM(verified) FROM combos").fetchone()
            self.assertGreaterEqual(total, 13)
            self.assertEqual(verified, total, "全部组合必须 verified")
            for combo_id, _, _ in CASES:
                with self.subTest(combo=combo_id):
                    row = connection.execute(
                        "SELECT capability_level, evidence_grade, verified FROM combos "
                        "WHERE combo_id=?", (combo_id,)).fetchone()
                    self.assertEqual(row, ("L3", "B", 1))
                    evidence = connection.execute(
                        "SELECT path, sha256 FROM combo_evidence WHERE combo_id=? "
                        "AND kind='combo_verified'", (combo_id,)).fetchone()
                    self.assertIsNotNone(evidence)
                    self.assertEqual(_sha(ROOT / evidence[0]), evidence[1])
        finally:
            connection.close()

    def test_query_reaches_new_combos(self):
        for card_id, combo_id in (("maus", "maus_sweep"), ("usaaf", "usaaf_filtered_draw")):
            with self.subTest(card=card_id):
                self.assertIn(combo_id, [row["combo_id"] for row in
                                         ckb_query.combos_with(card_id)["combos"]])


if __name__ == "__main__":
    unittest.main(verbosity=2)
