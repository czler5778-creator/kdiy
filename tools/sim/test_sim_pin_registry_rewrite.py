"""轮 216 守卫：`pin_registry._rewrite_expected` 只改断言/pin 定义，**不得**改 import 注释/noqa 行。

正例：断言行/模块级 pin 常量被正确改写；
反例：`# noqa: E402` 注释里的数字**零改动**（轮 215 实测被误改成 E403）。
"""
import pathlib
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import pin_registry

TEMPLATE = '''# -*- coding: utf-8 -*-
import actions as actions_mod  # noqa: E402


class T(unittest.TestCase):
    def test_pin(self):
        got = 403
        self.assertEqual(got, 402)   # 断言 pin：应被改写为 403
'''

CONST_TEMPLATE = '''# -*- coding: utf-8 -*-
EXPECTED_MOVE_OK = 402   # pin 常量：应被改写为 403


class T(unittest.TestCase):
    def test_pin(self):
        self.assertEqual(move_ok(), EXPECTED_MOVE_OK)
'''


class PinRegistryRewriteTests(unittest.TestCase):
    def _rewrite(self, template, actual='403', expected='402'):
        with tempfile.TemporaryDirectory() as tmp:
            path = pathlib.Path(tmp) / 'test_tmp_pin.py'
            path.write_text(template, encoding='utf-8')
            changed = pin_registry._rewrite_expected(path, 'test_pin', actual, expected)
            return changed, path.read_text(encoding='utf-8')

    def test_assertion_line_is_rewritten(self):
        changed, text = self._rewrite(TEMPLATE)
        self.assertTrue(changed, '断言行里的 pin 应被改写')
        self.assertIn('self.assertEqual(got, 403)', text)

    def test_noqa_comment_is_never_touched(self):
        # 轮 215 实测：`# noqa: E402` 曾被误改。先触发一次改写，再断言注释未变。
        with tempfile.TemporaryDirectory() as tmp:
            path = pathlib.Path(tmp) / 'test_tmp_pin.py'
            path.write_text(TEMPLATE, encoding='utf-8')
            pin_registry._rewrite_expected(path, 'test_pin', '403', '402')
            text = path.read_text(encoding='utf-8')
        self.assertIn('# noqa: E402', text, 'import 注释里的 noqa 编号不得被改写')

    def test_module_level_pin_constant_is_rewritten(self):
        changed, text = self._rewrite(CONST_TEMPLATE)
        self.assertTrue(changed)
        self.assertIn('EXPECTED_MOVE_OK = 403', text, '模块级 pin 常量应被改写')
        self.assertIn('# pin 常量：应被改写为 403', text)


if __name__ == '__main__':
    unittest.main(verbosity=2)
