# -*- coding: utf-8 -*-
"""轮 423 P3.2：把未跟踪验证器纳入 fast_pins 常跑（ITEM-0096-UNTRACKED-VERIFIERS）。

背景：`tools/mvp/test_radar.py` 从不在 fast_pins（只跑 `tools/sim/test_sim_*.py`），
所以它的档位敏感性回执陈旧 20 天没人发现（13/14 失败），直到本轮全量重验才暴露。

判据：
  1. `EXTRA_SUITES` 里的路径都存在，且都真的会被 fast_pins 收进套件列表（不是摆设）；
  2. `--only-heavy` 时不混入 EXTRA（重活模式语义不变）；
  3. 每个 EXTRA 套件**当前实跑 exit 0**（红着加进去等于每轮必红，所以先确认绿）；
  4. `verify_learning.py` 因链上两个浏览器用例红而**不在** EXTRA（红因登记在 ITEM-0096-BROWSER-TEST-RED）。

跑：python -X utf8 tools/sim/test_sim_fast_pins_extends_423.py
"""
import pathlib
import subprocess
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "sim"))

import fast_pins  # noqa: E402


class FastPinsExtraSuiteTests(unittest.TestCase):
    def test_extra_paths_exist(self):
        self.assertTrue(fast_pins.EXTRA_SUITES)
        for rel in fast_pins.EXTRA_SUITES:
            with self.subTest(rel=rel):
                self.assertTrue((ROOT / rel).exists(), "EXTRA_SUITES 指向不存在的文件：%s" % rel)

    def test_discovery_includes_extra(self):
        """直接复算 main() 的套件列表构造逻辑：EXTRA 必须被包含。"""
        suites = sorted(fast_pins.SIM.glob("test_sim_*.py"))
        suites = [path for path in suites if path.name not in fast_pins.HEAVY]
        suites += [fast_pins.ROOT / rel for rel in fast_pins.EXTRA_SUITES
                   if (fast_pins.ROOT / rel).exists()]
        names = {path.as_posix() for path in suites}
        for rel in fast_pins.EXTRA_SUITES:
            with self.subTest(rel=rel):
                self.assertIn((fast_pins.ROOT / rel).as_posix(), names)

    def test_extra_suites_are_green(self):
        for rel in fast_pins.EXTRA_SUITES:
            with self.subTest(rel=rel):
                completed = subprocess.run([sys.executable, "-X", "utf8", str(ROOT / rel)],
                                           cwd=str(ROOT), capture_output=True, text=True,
                                           encoding="utf-8", errors="replace", timeout=600)
                self.assertEqual(completed.returncode, 0,
                                 "%s 当前不是绿：%s" % (rel, (completed.stdout or "")[-400:]))

    def test_verify_learning_excluded_while_red(self):
        self.assertNotIn("tools/mvp/verify_learning.py", fast_pins.EXTRA_SUITES,
                         "verify_learning 链上有两个浏览器用例红，先修再纳入（见 ITEM-0096-BROWSER-TEST-RED）")


if __name__ == "__main__":
    unittest.main(verbosity=2)
