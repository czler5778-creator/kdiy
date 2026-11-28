"""轮 187 守卫：慢套件计数同步工具（只做静态/常量自检，不跑 132s 扫描）。"""
import pathlib
import re
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import deploy_counts_sync as sync

UNITS_TOTAL = 1009  # 219 迁移：tactical_retreat 反制→指令
COUNTER_CARDS = 50  # 219 迁移：反制 51→50


class DeployCountsSyncTests(unittest.TestCase):
    def test_patterns_find_three_constants(self):
        text = sync.TEST_FILE.read_text(encoding='utf-8')
        for name, pattern in sync.PATTERNS.items():
            with self.subTest(name=name):
                self.assertIsNotNone(re.search(pattern, text), name)

    def test_current_constants_satisfy_conservation(self):
        values = sync.current_constants()
        self.assertEqual(values['supported_units'] + values['unsupported_units'], UNITS_TOTAL)
        self.assertEqual(values['unsupported_units'] - values['own_blocked'], COUNTER_CARDS)

    def test_compute_is_reused_not_reimplemented(self):
        """扫描必须复用慢套件自己的 `_scan_card`（不复制判定口径）。"""
        source = pathlib.Path(sync.__file__).read_text(encoding='utf-8')
        self.assertIn('adversarial._scan_card', source)
        self.assertIn('parallel_cards.map_items', source)


if __name__ == '__main__':
    unittest.main(verbosity=2)
