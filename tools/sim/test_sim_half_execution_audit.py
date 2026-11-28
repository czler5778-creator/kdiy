"""半执行审计工具（goal 轮 152 建立；轮 153 降噪与置信度复核）。

守卫三点：
  ① `split_clauses` 在引号/括号内不切句（否则会产生假子句）；
  ② 产物里 H1 是**高置信**候选池、H2 明确标 **low** 置信且带运行时抽样结论（4/4 假阳性）；
  ③ H2 降噪有实际效果（`h2_noise_filtered > 0`），且 H1 数量与 `candidates` 一致。
"""
import json
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'tools' / 'analysis'))

import half_execution_audit  # noqa: E402

ARTIFACT = ROOT / 'artifacts/sim/full-pool-20261016/half-execution-candidates.json'


class HalfExecutionAuditTests(unittest.TestCase):
    def test_split_clauses_keeps_quoted_periods_together(self):
        text = '将 1 张“A。B”加入手牌。抽 1 张牌。'
        clauses = half_execution_audit.split_clauses(text)
        self.assertEqual(len(clauses), 2, clauses)
        self.assertIn('A。B', clauses[0])

    def test_artifact_has_confidence_labels(self):
        payload = json.loads(ARTIFACT.read_text(encoding='utf-8'))
        self.assertEqual(payload['h2_confidence'], 'low',
                         'H2 必须标低置信（抽样 4/4 假阳性）')
        sampling = payload['h2_runtime_sampling']
        self.assertEqual(sampling['verified'], sampling['false_positive'])
        self.assertIn('逐卡运行时', sampling['finding'])

    def test_artifact_counts_are_consistent(self):
        payload = json.loads(ARTIFACT.read_text(encoding='utf-8'))
        self.assertGreaterEqual(payload['h1_first_clause_gap'], 40)
        self.assertGreater(payload['h2_noise_filtered'], 0, '降噪应真的过滤掉一些条目')
        h1 = [row for row in payload['candidates']
              if any(reason.startswith('H1') for reason in row['reasons'])]
        self.assertEqual(len(h1), payload['h1_first_clause_gap'])

    def test_every_candidate_has_reason(self):
        payload = json.loads(ARTIFACT.read_text(encoding='utf-8'))
        for row in payload['candidates']:
            self.assertTrue(row['reasons'], row['card_id'])
            self.assertTrue(row['card_id'])


if __name__ == '__main__':
    unittest.main(verbosity=2)
