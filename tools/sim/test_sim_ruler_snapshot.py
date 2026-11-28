"""轮 175 守卫：ruler-snapshot（pin 数字唯一来源）。

背景：轮 165–174 每轮 6–10 分钟耗在"跑套件→改字面量→再跑"的 pin 同步上（慢套件 150–210s 被反复运行）。
本模块把可快速计算的尺读数收敛到 JSON：`compute()` 约 3 秒、`--update` 一条命令 = 唯一更新点。
"""
import json
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'tools' / 'sim'))

import ruler_snapshot  # noqa: E402


class RulerSnapshotTests(unittest.TestCase):
    def test_snapshot_file_exists_and_has_core_keys(self):
        data = ruler_snapshot.load()
        self.assertTrue(data, '快照缺失：先跑 ruler_snapshot.py --update')
        for key in ('compile_complete', 'compile_partial', 'compile_unmatched', 'compile_gap',
                    'receipt_total', 'unwired_total', 'unwired_split', 'play_and_resolve',
                    'deploy_wired', 'grant_wired', 'claims', 'turn_manifest',
                    'order_total', 'order_need_target', 'order_need_target_given'):
            self.assertIn(key, data, key)

    def test_snapshot_matches_recomputed_values(self):
        """快照必须与实测一致（`check()` 返回 0）——这就是旧 pin 的全部保护，但只在一处。"""
        self.assertEqual(ruler_snapshot.check(), 0)

    def test_expected_raises_on_unknown_key(self):
        with self.assertRaises(KeyError):
            ruler_snapshot.expected('__no_such_key__')

    def test_compute_is_fast(self):
        """计算器必须保持"秒级"（若哪天变慢，pin 同步的提速改造就失效了）。"""
        import time
        started = time.monotonic()
        ruler_snapshot.compute()
        elapsed = time.monotonic() - started
        self.assertLess(elapsed, 120, 'compute() 超过 120 秒，说明它开始做重活了')


if __name__ == '__main__':
    unittest.main(verbosity=2)
