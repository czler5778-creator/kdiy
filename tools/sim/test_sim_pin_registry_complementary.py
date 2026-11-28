"""补：pin_registry「同一测试多条互补 pin」常量定向回归（轮 172 承接）。"""
import pathlib
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
import sys
sys.path.insert(0, str(ROOT / 'tools' / 'sim'))
import pin_registry  # noqa: E402

TEMPLATE = '''"""合成模块：同一测试两条互补 pin。"""
EXPECTED_SUPPORTED = {supported}
EXPECTED_UNSUPPORTED = {unsupported}


class T:
    def test_guard(self):
        self.assertEqual(guard['supported_units'], EXPECTED_SUPPORTED)
        self.assertEqual(guard['unsupported_units'], EXPECTED_UNSUPPORTED)
'''


class PinRegistryComplementaryTests(unittest.TestCase):
    def test_each_constant_is_rewritten_independently(self):
        """两条互补 pin：改 supported 不得动 unsupported（轮 171 的 547↔548／463↔462 反复误改的回归）。"""
        with tempfile.TemporaryDirectory() as directory:
            path = pathlib.Path(directory) / 'synthetic_two_pins.py'
            path.write_text(TEMPLATE.format(supported=547, unsupported=463), encoding='utf-8')
            self.assertTrue(pin_registry._rewrite_expected(path, 'test_guard', '548', '547'))
            text = path.read_text(encoding='utf-8')
            self.assertIn('EXPECTED_SUPPORTED = 548', text)
            self.assertIn('EXPECTED_UNSUPPORTED = 463', text, '另一条互补 pin 不得被连带改动')
            self.assertTrue(pin_registry._rewrite_expected(path, 'test_guard', '462', '463'))
            text = path.read_text(encoding='utf-8')
            self.assertIn('EXPECTED_SUPPORTED = 548', text)
            self.assertIn('EXPECTED_UNSUPPORTED = 462', text)


if __name__ == '__main__':
    unittest.main(verbosity=2)
