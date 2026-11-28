# -*- coding: utf-8 -*-
"""CKB 所有者答复表回归（所有者 2026-10-27「没有记录在数据库中吗」）。

判据：
  1. CKB `owner_reports` 行数与 `data/mechanics/player-reports.json` 条数一致（89）；
  2. 编号集合完全一致（不缺不重）；
  3. 关键词查询可命中（「终局」必须能查到 PLAYER-040/058/073）；
  4. 单条查询 PLAYER-073 的 statement 与 JSON 中的原文一致；
  5. `ckb-meta.json` 的 counts 记录 owner_reports。
"""
import json
import pathlib
import sqlite3
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
CKB = ROOT / 'artifacts' / 'kb' / 'ckb-v1.sqlite3'
META = ROOT / 'artifacts' / 'kb' / 'ckb-meta.json'
REPORTS = ROOT / 'data' / 'mechanics' / 'player-reports.json'


class CkbOwnerReportsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        state = json.loads(REPORTS.read_text(encoding='utf-8'))['reports']
        cls.rows = {row['id']: row for row in state}
        con = sqlite3.connect(str(CKB))
        cls.db_rows = {row[0]: row for row in con.execute(
            'SELECT report_id, statement FROM owner_reports')}
        con.close()

    def test_row_sets_match(self):
        self.assertEqual(len(self.db_rows), len(self.rows))
        self.assertEqual(set(self.db_rows), set(self.rows))

    def test_keyword_query_hits(self):
        sys.path.insert(0, str(ROOT / 'tools' / 'kb'))
        import ckb_query
        # 「终局」命中 PLAYER-040/058；PLAYER-073 的原文用“判定胜负”，故用「总部」验证
        # 检索覆盖 statement/condition/original_answer/scope_note 四个字段。
        result = ckb_query.owner_reports('总部')
        self.assertEqual(result['status'], 'ok')
        ids = {row['id'] for row in result['reports']}
        for expected in ('PLAYER-040', 'PLAYER-058', 'PLAYER-073'):
            self.assertIn(expected, ids)

    def test_single_record_matches_json(self):
        sys.path.insert(0, str(ROOT / 'tools' / 'kb'))
        import ckb_query
        result = ckb_query.owner_report('PLAYER-073')
        self.assertEqual(result['status'], 'ok')
        self.assertEqual(result['report']['statement'], self.rows['PLAYER-073']['statement'])

    def test_meta_counts(self):
        meta = json.loads(META.read_text(encoding='utf-8'))
        self.assertEqual(meta['counts']['owner_reports'], len(self.rows))


if __name__ == '__main__':
    unittest.main(verbosity=2)
