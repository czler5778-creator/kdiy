# -*- coding: utf-8 -*-
"""A3 回归：数据种类登记表（ITEM-0097-DATA-KIND-REGISTRY）。

判据：
  1. 登记表行数 == 目录条目数（38）；
  2. 每行三列齐全：authority / regenerate / retention；
  3. `docs/DATA-KINDS.md` 存在且含“共 N 条”；
  4. 去掉某个 kind 的保留规则时，登记表必须报红（负例）。
"""
import json
import pathlib
import sys
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'tools' / 'mechanics'))

import data_catalog  # noqa: E402


class DataKindsRegistryTests(unittest.TestCase):
    def test_registry_complete(self):
        rows, problems = data_catalog.kinds_registry()
        self.assertEqual(problems, [])
        self.assertEqual(len(rows), len(data_catalog.CATALOG))
        for row in rows:
            self.assertTrue(row['authority'], row['id'])
            self.assertTrue(row['regenerate'], row['id'])
            self.assertTrue(row['retention'], row['id'])

    def test_doc_written(self):
        doc = ROOT / 'docs' / 'DATA-KINDS.md'
        self.assertTrue(doc.exists())
        text = doc.read_text(encoding='utf-8')
        self.assertIn('共 %d 条' % len(data_catalog.CATALOG), text)
        self.assertIn('数据种类登记表', text)

    def test_missing_retention_is_red(self):
        rules = dict(data_catalog.RETENTION_BY_KIND)
        rules.pop('manifest', None)
        with mock.patch.object(data_catalog, 'RETENTION_BY_KIND', rules):
            _rows, problems = data_catalog.kinds_registry()
        self.assertTrue(any('manifest' in row and '保留规则' in row for row in problems))


if __name__ == '__main__':
    unittest.main(verbosity=2)
