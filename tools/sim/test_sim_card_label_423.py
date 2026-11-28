# -*- coding: utf-8 -*-
"""ITEM-0066 回归：关键牌渲染三种输入形状（node 层，跑真实 cardLabel 源码）。

外壳只负责调用 node 并把结果折成 unittest，便于进 fast_pins 常跑；
用例本身在 `tools/mvp/test_card_label_423.cjs`（直接抽取 web/understanding.js 的 cardLabel）。
"""
import pathlib
import shutil
import subprocess
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "tools" / "mvp" / "test_card_label_423.cjs"


class CardLabelTests(unittest.TestCase):
    def test_node_suite(self):
        node = shutil.which("node")
        if node is None:
            self.skipTest("本机没有 node，无法跑渲染函数测试")
        result = subprocess.run([node, str(SCRIPT)], capture_output=True, text=True, timeout=120)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("PASS", result.stdout)
        self.assertNotIn("FAIL", result.stdout)
        for line in result.stdout.splitlines():
            if line.startswith("ok"):
                self.assertNotIn("[object Object]", line, line)
        self.assertIn("6 个输入形状", result.stdout)


if __name__ == "__main__":
    unittest.main(verbosity=2)
