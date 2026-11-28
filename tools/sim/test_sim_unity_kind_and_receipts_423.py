# -*- coding: utf-8 -*-
"""A1/A2 回归：受检种类从目录派生（UNITY-KIND-COVERAGE）＋删除回执门禁（DELETE-RECEIPT-GATE）。"""
import json
import pathlib
import sys
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'tools' / 'mechanics'))

import data_catalog  # noqa: E402
import data_unity  # noqa: E402
import workspace_guard  # noqa: E402


class UnityKindCoverageTests(unittest.TestCase):
    def test_expectations_come_from_catalog(self):
        expectations, problems = data_catalog.binding_expectations()
        self.assertEqual(problems, [])
        self.assertGreaterEqual(len(expectations), 12)
        derived = data_unity.derived_bindings()
        self.assertEqual(derived['unbound'], [])
        self.assertEqual(derived['declarations']['count'], len(expectations))

    def test_new_catalog_binding_is_auto_enforced(self):
        fake = {'id': 'tmp-derived', 'paths': ['data/mechanics/__tmp_derived__.json'],
                'binding': ['generated_from']}
        with mock.patch.object(data_catalog, 'CATALOG', data_catalog.CATALOG + [fake]):
            expectations, problems = data_catalog.binding_expectations()
            derived = data_unity.derived_bindings()
        self.assertIn('data/mechanics/__tmp_derived__.json', expectations)
        self.assertIn('data/mechanics/__tmp_derived__.json', derived['unbound'])

    def test_missing_declared_path_is_reported(self):
        declarations = dict(data_catalog.BINDING_DECLARATIONS)
        declarations['data/mechanics/__no_such_file__.json'] = ('generated_from',)
        with mock.patch.object(data_catalog, 'BINDING_DECLARATIONS', declarations):
            _expectations, problems = data_catalog.binding_expectations()
        self.assertTrue(any('不存在' in row for row in problems))


class DeleteReceiptGateTests(unittest.TestCase):
    def _fixture(self, tmp, with_receipt):
        audit = tmp / 'artifacts' / 'audit'
        audit.mkdir(parents=True)
        executed = {'deleted': [{'path': 'artifacts/x/a.bin'}, {'path': 'artifacts/x/b.bin'}], 'kept': []}
        (audit / 'orphan-demo-executed-423.json').write_text(
            json.dumps(executed), encoding='utf-8')
        if with_receipt:
            receipt = {'rule': '四类引用全不命中才可删：工作项/文档/交付物哈希/代码（字面+glob）',
                       'deletable': [{'path': 'artifacts/x/a.bin'}, {'path': 'artifacts/x/b.bin'}],
                       'blocked': []}
            (audit / 'deletion-guard-demo.json').write_text(json.dumps(receipt), encoding='utf-8')

    def test_missing_receipt_is_red(self):
        import tempfile
        with tempfile.TemporaryDirectory() as folder:
            tmp = pathlib.Path(folder)
            self._fixture(tmp, with_receipt=False)
            problems, checks = [], {}
            with mock.patch.object(workspace_guard, 'ROOT', tmp):
                workspace_guard.check_delete_receipts(problems, checks)
        self.assertFalse(checks['delete_receipts'])
        self.assertTrue(any('缺少 deletion_guard 回执' in row for row in problems))

    def test_covered_receipt_is_green(self):
        import tempfile
        with tempfile.TemporaryDirectory() as folder:
            tmp = pathlib.Path(folder)
            self._fixture(tmp, with_receipt=True)
            problems, checks = [], {}
            with mock.patch.object(workspace_guard, 'ROOT', tmp):
                workspace_guard.check_delete_receipts(problems, checks)
        self.assertTrue(checks['delete_receipts'], problems)

    def test_current_workspace_has_receipts(self):
        problems, checks = [], {}
        workspace_guard.check_delete_receipts(problems, checks)
        self.assertTrue(checks['delete_receipts'], problems)


if __name__ == '__main__':
    unittest.main(verbosity=2)
