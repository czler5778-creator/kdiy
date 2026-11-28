# -*- coding: utf-8 -*-
"""W53 案例种子回归（轮 408）：虎王 OTK / 美英铺场小跳 的引擎组件转成 L3/B spec 并入库。

判据：
  1. 两个 spec 通过 `capability_spec.validate_spec`（handler 已注册）；
  2. 重跑 `combo_verify.verify_spec` 得到 verified=true，且 replay_hash 与已存工件一致（确定性）；
  3. CKB 的 combos/combo_evidence 同时入库，能力级 L3、证据级 B、verified=1，证据文件 sha 与磁盘一致；
  4. 案例来源写进 spec.source（可追溯到假设队列的 case id），且 CKB 查询可按卡检索到。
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
CASES = (("king_tiger_ramp", "case:feed65e6", "思路案例·虎王 OTK"),
         ("engineers_frontline_ramp", "case:872dfa5b", "思路案例·美英铺场小跳"))


def _sha(path):
    return hashlib.sha256(pathlib.Path(path).read_bytes()).hexdigest()


class CaseComboTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.specs = {}
        cls.verified = {}
        for combo_id, _, _ in CASES:
            matches = [path for path in SPEC_DIR.glob("combo-*-spec.json")
                       if json.loads(path.read_text(encoding="utf-8"))["combo_id"] == combo_id]
            cls.specs[combo_id] = json.loads(matches[0].read_text(encoding="utf-8"))
            cls.verified[combo_id] = json.loads(
                (SPEC_DIR / ("combo-verified-%s-219.json" % combo_id)).read_text(encoding="utf-8"))

    def test_specs_valid_and_registered(self):
        for combo_id, _, _ in CASES:
            with self.subTest(combo=combo_id):
                errors = capability_spec.validate_spec(self.specs[combo_id],
                                                       handlers=combo_verify.HANDLERS)
                self.assertEqual(errors, [])
                self.assertEqual(self.specs[combo_id]["capability_level"], "L3")
                self.assertEqual(self.specs[combo_id]["evidence_grade"], "B")

    def test_reverify_is_deterministic(self):
        for combo_id, _, _ in CASES:
            with self.subTest(combo=combo_id):
                again = combo_verify.verify_spec(self.specs[combo_id], write=False)
                self.assertTrue(again["verified"], again["verification"])
                self.assertEqual(again["verification"]["replay_hash"],
                                 self.verified[combo_id]["verification"]["replay_hash"])
                self.assertTrue(again["verification"]["negatives_ok"])

    def test_case_sources_traceable(self):
        for combo_id, case_id, case_label in CASES:
            with self.subTest(combo=combo_id):
                source = self.specs[combo_id]["source"]
                self.assertEqual(source["hypothesis_id"], case_id)
                self.assertIn(case_label, source["case"])

    def test_ckb_rows_and_evidence_hashes(self):
        connection = sqlite3.connect(DB)
        try:
            for combo_id, _, _ in CASES:
                with self.subTest(combo=combo_id):
                    row = connection.execute(
                        "SELECT capability_level, evidence_grade, verified FROM combos "
                        "WHERE combo_id=?", (combo_id,)).fetchone()
                    self.assertIsNotNone(row, "CKB 未导入组合")
                    self.assertEqual(row, ("L3", "B", 1))
                    evidence = connection.execute(
                        "SELECT path, sha256 FROM combo_evidence WHERE combo_id=? "
                        "AND kind='combo_verified'", (combo_id,)).fetchone()
                    self.assertIsNotNone(evidence)
                    path = ROOT / evidence[0]
                    self.assertTrue(path.exists())
                    self.assertEqual(_sha(path), evidence[1])
                    cards = [card_id for card_id, _ in connection.execute(
                        "SELECT card_id, count FROM combo_cards WHERE combo_id=?",
                        (combo_id,)).fetchall()]
                    self.assertTrue(cards)
        finally:
            connection.close()

    def test_query_reaches_new_combos(self):
        self.assertIn("king_tiger_ramp",
                      [row["combo_id"] for row in ckb_query.combos_with("king_tiger")["combos"]])
        self.assertIn("engineers_frontline_ramp",
                      [row["combo_id"] for row in ckb_query.combos_with("15th_engineers")["combos"]])


if __name__ == "__main__":
    unittest.main(verbosity=2)
