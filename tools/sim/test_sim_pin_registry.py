"""轮 162 守卫：pin_registry（pin 自动同步工具）的解析与改写回归。

覆盖上一轮（161）暴露的两个缺陷：
  ① `--sync` 每迭代重跑**全部**套件（含慢套件）⇒ 收敛慢；本轮改为"只重跑被改套件"＋`--skip-slow`
  ② 同一测试内两条 `BASE−N` 增量断言互相误改（196↔376 抖动）⇒ 只挑"计算值等于 expected"的那条
"""
import pathlib
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'tools' / 'sim'))

import pin_registry  # noqa: E402

SAMPLE_FAILURE = (
    'FAIL: test_all_claimed_counters_match_runtime (__main__.X)\n'
    'Traceback (most recent call last):\n'
    '  File "x.py", line 1, in test\n'
    'AssertionError: 193 != 196\n'
)

SAMPLE_TUPLE = (
    'FAIL: test_unwired_split (__main__.X)\n'
    'AssertionError: Tuples differ: (408, 5, 19) != (408, 5, 18)\n'
)


class PinRegistryParseTests(unittest.TestCase):
    def test_parses_assertion_numbers(self):
        failures = pin_registry._failures(SAMPLE_FAILURE)
        self.assertEqual(failures, [('test_all_claimed_counters_match_runtime', '193', '196')])

    def test_parses_tuple_diffs(self):
        failures = pin_registry._failures(SAMPLE_TUPLE)
        self.assertEqual(failures, [('test_unwired_split', '(408, 5, 19)', '(408, 5, 18)')])

    def test_slow_suites_are_declared(self):
        self.assertIn('test_sim_deploy_action_adversarial.py', pin_registry.SLOW_SUITES)
        self.assertIn('test_sim_caliber_a_audit.py', pin_registry.SLOW_SUITES)

    def test_skip_slow_still_verifies_slow_suites(self):
        """轮 163 教训：`--skip-slow` 只应**延后**慢套件、不得永久跳过。

        直接单测分派纯函数（不触发真实套件运行，避免耗时）。
        """
        fast = pathlib.Path('/tmp/test_a.py')
        slow = pathlib.Path('/tmp/test_sim_caliber_a_audit.py')
        other_slow = pathlib.Path('/tmp/test_sim_deploy_action_adversarial.py')
        got_fast, got_slow = pin_registry.split_suites([fast, slow, other_slow])
        self.assertEqual(got_fast, [fast])
        self.assertEqual(set(path.name for path in got_slow), {slow.name, other_slow.name})


MODULE_TEMPLATE = '''"""合成模块：module-level pin 常量。"""
EXPECTED_COMPILE_GAP = {gap}
EXPECTED_COMPILE_GAP_BEFORE = 472
EXPECTED_PLAY_AND_RESOLVE = 376
EXPECTED_PLAY_AND_RESOLVE_BEFORE = 299


class T:
    def test_counters(self):
        self.assertEqual(counts['compile_gap'], EXPECTED_COMPILE_GAP)
        self.assertEqual(counts['compile_gap'], EXPECTED_COMPILE_GAP_BEFORE - {gap_delta})
        self.assertEqual(counts['play_and_resolve'], EXPECTED_PLAY_AND_RESOLVE)
        self.assertEqual(counts['play_and_resolve'], EXPECTED_PLAY_AND_RESOLVE_BEFORE + {play_delta})
'''


class PinRegistryRewriteTests(unittest.TestCase):
    def _write(self, directory, gap=196, gap_delta=276, play_delta=77):
        path = pathlib.Path(directory) / 'synthetic_pin_test.py'
        path.write_text(MODULE_TEMPLATE.format(gap=gap, gap_delta=gap_delta, play_delta=play_delta),
                        encoding='utf-8')
        return path

    def test_module_level_constant_is_rewritten(self):
        with tempfile.TemporaryDirectory() as directory:
            path = self._write(directory)
            changed = pin_registry._rewrite_expected(path, 'test_counters', '193', '196')
            self.assertTrue(changed)
            text = path.read_text(encoding='utf-8')
            self.assertIn('EXPECTED_COMPILE_GAP = 193', text)
            self.assertNotIn('EXPECTED_COMPILE_GAP = 196', text)

    def test_arithmetic_delta_is_solved_from_actual(self):
        """`BASE - N` 断言：一次调用修常量、下一次（同步循环）修增量 ⇒ N = BASE - actual（472-193=279）。"""
        with tempfile.TemporaryDirectory() as directory:
            path = self._write(directory)
            self.assertTrue(pin_registry._rewrite_expected(path, 'test_counters', '193', '196'))
            # 同步循环：套件复跑后仍会在增量断言上红（常量已改），第二次调用修增量
            self.assertTrue(pin_registry._rewrite_expected(path, 'test_counters', '193', '196'))
            text = path.read_text(encoding='utf-8')
            self.assertIn('EXPECTED_COMPILE_GAP_BEFORE - 279', text)

    def test_two_deltas_do_not_cross_talk(self):
        """两条增量断言互不误改：改 compile_gap（含增量）后 play_and_resolve 的增量必须保持 77。"""
        with tempfile.TemporaryDirectory() as directory:
            path = self._write(directory)
            pin_registry._rewrite_expected(path, 'test_counters', '193', '196')
            pin_registry._rewrite_expected(path, 'test_counters', '193', '196')
            text = path.read_text(encoding='utf-8')
            self.assertIn('EXPECTED_PLAY_AND_RESOLVE_BEFORE + 77', text,
                          '另一条增量断言不得被连带改动')


MULTILINE_TEMPLATE = '''"""合成模块：跨行断言。"""
EXPECTED_PLAY_AND_RESOLVE = 379
EXPECTED_PLAY_AND_RESOLVE_BEFORE = 299


class T:
    def test_play(self):
        self.assertEqual(
            counts['play_and_resolve'],
            EXPECTED_PLAY_AND_RESOLVE_BEFORE + {delta})
'''


class PinRegistryMultilineTests(unittest.TestCase):
    def test_multiline_assert_delta_is_rewritten(self):
        """跨行断言（`assertEqual(` 换行 + `BASE + N)`）：轮 163 实测工具曾在单行查找而漏改。"""
        with tempfile.TemporaryDirectory() as directory:
            path = pathlib.Path(directory) / 'synthetic_multiline_test.py'
            path.write_text(MULTILINE_TEMPLATE.format(delta=77), encoding='utf-8')
            changed = pin_registry._rewrite_expected(path, 'test_play', '379', '376')
            self.assertTrue(changed, '跨行断言的增量应能被反解改写')
            text = path.read_text(encoding='utf-8')
            self.assertIn('EXPECTED_PLAY_AND_RESOLVE_BEFORE + 80', text)   # 379-299


if __name__ == '__main__':
    unittest.main(verbosity=2)
