# -*- coding: utf-8 -*-
"""A4 回归：池修订调用（ITEM-0096-POOL-REVISION-CALLERS）。

判据：
  1. `current_rules.save_followups` 可成功写入（带 expected_revision，不再报修订冲突）；
  2. `current_rules.record_verdict` 对已完成项不回写、不改状态（历史工具不得把「完成」打回「待验证」）；
  3. 平台 `core.record_verdict` 经工作项池事务包装，缺修订号时拒绝写入。
"""
import json
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'tools' / 'mechanics'))
sys.path.insert(0, str(ROOT / 'collab-system' / 'platform'))

import current_rules  # noqa: E402
import core  # noqa: E402


class PoolRevisionCallerTests(unittest.TestCase):
    def test_save_followups_writes(self):
        current_rules.save_followups('test-pool-revision-423')
        records = json.loads((ROOT / 'platform' / 'followups.json').read_text(encoding='utf-8'))['records']
        ids = {row['id'] for row in records}
        self.assertIn('ITEM-0017-U008', ids)

    def test_record_verdict_does_not_reopen_completed_item(self):
        before = next(row for row in core.registry() if row['id'] == 'ITEM-0017')['status']
        if before != '完成':
            self.skipTest('ITEM-0017 不是完成状态；本用例只验证已完成的保护')
        current_rules.record_verdict('test-pool-revision-423')
        after = next(row for row in core.registry() if row['id'] == 'ITEM-0017')['status']
        self.assertEqual(after, '完成')

    def test_core_record_verdict_passes_revision(self):
        # core.py is a facade; the work-pool wrapper owns the revision check.
        self.assertEqual(core.record_verdict.__wrapped__.__module__, 'core_items')
        with self.assertRaisesRegex(ValueError, 'expected_revision'):
            core.record_verdict({'id': 'ITEM-0017', 'results': []})


if __name__ == '__main__':
    unittest.main(verbosity=2)
