"""轮 203 守卫：pin_sync 解析与计划（不跑 fast_pins 的纯函数测试）。"""
import pathlib
import sys
import textwrap
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import pin_sync


class PinSyncParseTests(unittest.TestCase):
    def test_parses_standard_failure_line(self):
        output = ('套件数 321 ｜并发 8\n'
                  ' FAIL test_sim_machine_move_derivation.py | FAIL: test_x (__main__.T) / '
                  'AssertionError: 398 != 394 : 能移动的卡数变了\n'
                  '用时 107s ｜ 失败 1\n')
        failures = pin_sync.parse_failures(output)
        self.assertEqual(len(failures), 1)
        self.assertEqual(failures[0]['suite'], 'test_sim_machine_move_derivation.py')
        self.assertEqual(failures[0]['actual'], '398')
        self.assertEqual(failures[0]['expected'], '394')

    def test_parses_reversed_order_and_floats(self):
        output = (' FAIL test_sim_effect_lang.py | FAIL: t / AssertionError: 0.9208 not less than 0.92\n'
                  ' FAIL test_sim_wording_wiring_adversarial.py | FAIL: t / '
                  'AssertionError: 386 != 391 : goal 第 2 批\n')
        failures = pin_sync.parse_failures(output)
        self.assertEqual(len(failures), 1, '只有 != 形状可解析（not less than 不处理）')
        self.assertEqual(failures[0]['actual'], '386')
        self.assertEqual(failures[0]['expected'], '391')

    def test_ignores_unrelated_lines(self):
        self.assertEqual(pin_sync.parse_failures('OK\nRan 5 tests\n'), [])

    def test_plan_edits_targets_test_files_only(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            sim = pathlib.Path(tmp)
            (sim / 'test_fake_pin.py').write_text(
                textwrap.dedent('''\
                EXPECTED_MOVE_OK = 394   # 轮 200：旧注释
                OTHER = 7
                '''), encoding='utf-8')
            saved = pin_sync.SIM
            pin_sync.SIM = sim
            try:
                plans = pin_sync.plan_edits(
                    [{'suite': 'test_fake_pin.py', 'expected': '394', 'actual': '398', 'raw': ''}], '203')
                self.assertEqual(len(plans), 1)
                self.assertEqual(plans[0]['path'].name, 'test_fake_pin.py')
                self.assertIn('398', plans[0]['new_line'])
                pin_sync.apply_edits(plans)
                text = (sim / 'test_fake_pin.py').read_text(encoding='utf-8')
                self.assertIn('EXPECTED_MOVE_OK = 398', text)
                self.assertNotIn('394', text)
            finally:
                pin_sync.SIM = saved

    def test_plan_edits_ignores_missing_literal(self):
        saved = pin_sync.SIM
        pin_sync.SIM = pathlib.Path('/nonexistent-dir-for-pin-sync')
        try:
            plans = pin_sync.plan_edits(
                [{'suite': 'test_missing.py', 'expected': '1', 'actual': '2', 'raw': ''}], '203')
            self.assertEqual(plans, [])
        finally:
            pin_sync.SIM = saved


if __name__ == '__main__':
    unittest.main(verbosity=2)
