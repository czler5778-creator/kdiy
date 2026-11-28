# -*- coding: utf-8 -*-
"""ITEM-0015 回归：程序辅助评价记录（四维 + 接受/拒绝 + 程序/主观分离）。

判据：
  1. 产物 `artifacts/understanding/program-evaluation-423.json` 存在且 result=PASS；
  2. 四维分数各 1-5、note 都带“程序辅助”标记（不冒充所有者判断）；
  3. 学习库里对应案例的新修订有 evaluation/decision/model/decks 四段，且 evaluation 的 note 标明程序辅助；
  4. decision.reason 写明“接受与否仍以所有者判断为准”。
"""
import json
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'tools' / 'mvp'))
sys.path.insert(0, str(ROOT / 'tools' / 'provenance'))

from learning import default_store  # noqa: E402

ARTIFACT = ROOT / 'artifacts' / 'understanding' / 'program-evaluation-423.json'
MARK = '程序辅助'
DIMS = ('legality', 'goal_fit', 'explanation', 'usability')


class ProgramEvaluationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = json.loads(ARTIFACT.read_text(encoding='utf-8'))

    def test_artifact_and_scores(self):
        self.assertEqual(self.report['result'], 'PASS')
        for dim in DIMS:
            row = self.report['evaluation'][dim]
            self.assertTrue(1 <= row['score'] <= 5, dim)
            self.assertIn(MARK, row['note'], dim)

    def test_store_revision_has_separated_fields(self):
        store = default_store()
        case = store.get(self.report['case_id'])
        self.assertIsNotNone(case)
        draft = case['revisions'][-1]['draft']
        self.assertIn('evaluation', draft)
        self.assertIn('decision', draft)
        self.assertIn('model', draft)
        self.assertIn('decks', draft)
        for dim in DIMS:
            self.assertIn(MARK, draft['evaluation'][dim]['note'], dim)
        self.assertIn('所有者判断', draft['decision']['reason'])
        # 程序验证与主观评价分开：revision 的程序侧字段仍在
        self.assertEqual(case['revisions'][-1]['validation'], 'current_official_rules_checked')

    def test_limits_are_disclosed(self):
        self.assertTrue(any('不证明' in row or '不是' in row for row in self.report['limits']))


if __name__ == '__main__':
    unittest.main(verbosity=2)
