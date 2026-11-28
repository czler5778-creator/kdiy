# -*- coding: utf-8 -*-
"""B 组回归：验证器纳管（UNTRACKED-VERIFIERS）＋测试写产物（TEST-WRITES）＋CKB 去重评估（PHYSICAL-DEDUP）。"""
import json
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'tools' / 'mechanics'))

import ckb_dedup_eval  # noqa: E402
import test_write_audit  # noqa: E402
import verifier_registry  # noqa: E402
import workspace_guard  # noqa: E402


class BGroupTests(unittest.TestCase):
    def test_verifier_registry_complete(self):
        data = verifier_registry.scan()
        self.assertEqual(data['result'], 'PASS', data['problems'])
        files = {row['file'] for row in data['rows']}
        on_disk = {'tools/mvp/' + path.name for path in (ROOT / 'tools' / 'mvp').glob('verify_*.py')}
        self.assertEqual(files, on_disk)
        self.assertEqual(sum(data['counts'].values()), len(data['rows']))

    def test_guard_reads_registry_and_writes(self):
        problems, checks = [], {}
        workspace_guard.check_verifier_registry(problems, checks)
        workspace_guard.check_test_writes(problems, checks)
        self.assertTrue(checks['verifier_registry'], problems)
        self.assertTrue(checks['test_writes'], problems)

    def test_test_writes_review_zero(self):
        report = test_write_audit.scan()
        self.assertEqual(report['summary'].get('review', 0), 0)
        for row in report['rows']:
            self.assertNotEqual(row['kind'], 'review')

    def test_ckb_eval_recorded(self):
        saved = json.loads((ROOT / 'artifacts/audit/ckb-dedup-eval-423.json').read_text(encoding='utf-8'))
        self.assertEqual(saved['decision'], 'defer_physical_dedup')
        self.assertGreaterEqual(saved['consumers']['files'], 20)
        self.assertEqual(len(saved['options']), 3)


if __name__ == '__main__':
    unittest.main(verbosity=2)
