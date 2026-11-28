"""轮 230 守卫：round_kit 的 deploy 计数前置不可回退。

背景：轮 227／228 连续两次因部署支持计数漂移（607→616、616→622）在
`deploy_action_adversarial` 失败并重跑全量；轮 229 把 `deploy_counts_sync`
做成 `round_kit check` 的固定前置。本测试锁住该前置的存在**与顺序**
（必须在套件之前，否则套件仍读旧常量）。
"""
import inspect
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))  # tools/（round_kit.py 所在）

import round_kit


class RoundKitDeployPreflightTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = inspect.getsource(round_kit.cmd_check)

    def test_deploy_sync_step_exists(self):
        self.assertIn('deploy_counts_sync.py', self.source,
                      'round_kit.check 必须固定运行 deploy_counts_sync（否则计数漂移会让全量白跑）')
        self.assertIn("'step': 'deploy_counts_sync'", self.source,
                      'sync 结果必须记进 steps（可审计）')

    def test_deploy_sync_runs_before_suite(self):
        sync_at = self.source.index('deploy_counts_sync.py')
        suite_at = self.source.index('verify_batch18.py')
        self.assertLess(sync_at, suite_at,
                        'deploy_counts_sync 必须在套件之前运行（套件读的是测试文件常量）')

    def test_deploy_sync_failure_aborts(self):
        # 失败必须中止，不得静默继续（否则红树会伪装成计数不一致）
        self.assertIn('dcount.returncode != 0', self.source)
        self.assertIn('return 1', self.source)


if __name__ == '__main__':
    unittest.main(verbosity=2)
