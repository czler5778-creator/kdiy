# -*- coding: utf-8 -*-
"""删除前引用检查（ITEM-0097-DELETE-SAFETY）回归。

判据：
  1. 重放 2026-10-26 的 D3 删除清单：**6 个 combo 文件必须被标 blocked**（代码 glob/字面命中），
     这正是当时误删的那批；
  2. 一个明确未被引用的临时路径必须可删（deletable）；
  3. 检查结果写回执，且回执列出规则（四类引用）。
"""
import json
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'tools' / 'mechanics'))

import deletion_guard  # noqa: E402


class DeletionGuardTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = deletion_guard.check([
            'artifacts/sim/full-pool-20261016/combo-weather-veteran-spec.json',
            'artifacts/sim/full-pool-20261016/combo-counter_weather-spec.json',
            'artifacts/sim/full-pool-20261016/combo-aura-summon-spec.json',
            'artifacts/sim/full-pool-20261016/combo-aura_deathrattle-spec.json',
            'artifacts/sim/full-pool-20261016/combo-verified-weather_veteran-219.json',
            'artifacts/sim/full-pool-20261016/combo-verified-counter_weather-219.json',
            'artifacts/audit/__deletion_guard_probe__.bin',
        ])
        cls.by_path = {row['path']: row for row in cls.rows}

    def test_combo_files_are_blocked(self):
        combo = [row for row in self.rows if 'combo-' in row['path']]
        self.assertEqual(len(combo), 6)
        for row in combo:
            with self.subTest(path=row['path']):
                self.assertFalse(row['deletable'], row)
                self.assertTrue(row['blocked_by'])

    def test_unreferenced_path_is_deletable(self):
        # 运行时拼接，避免测试源码自身成为“代码字面引用”
        probe = 'artifacts/audit/' + '_'.join(['no', 'such', 'probe']) + '.bin'
        rows = deletion_guard.check([probe])
        self.assertTrue(rows[0]['deletable'], rows[0])

    def test_receipt_has_rule(self):
        out = ROOT / 'artifacts/audit/deletion-guard-d3-replay.json'
        if not out.exists():
            self.skipTest('尚未跑 d3-replay')
        payload = json.loads(out.read_text(encoding='utf-8'))
        self.assertEqual(payload['checked'], 234)
        self.assertTrue(any('combo-' in row['path'] for row in payload['blocked']))
        self.assertIn('四类引用', payload['rule'])


if __name__ == '__main__':
    unittest.main(verbosity=2)
