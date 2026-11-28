"""独立验证方（Codex）的 batch-46 冻结回归：**不自动收集**，经 Lead 评审后才并入正式套件。

跑法（在项目根）：
    python -B -X utf8 tools/sim/test_independent_batch46.py -v

（`-B` 是刻意的：本文件与它复跑的脚本都不写字节码缓存，保持 tools/sim 与验证目录只有源码/证据文件。）

它做三件事：
  1. 以子进程复跑 independent-validation/ 下 5 个 batch-46 复现脚本（显式 --snapshot batch-46）；
  2. 断言每个脚本**没有改动快照源码**（脚本自带前后哈希比对，JSON 的 sources_unchanged）；
  3. 把"当前实测结果"冻结成数字——**本文件是验证方的期望值，不是实现的自我宣称**。

红例冻结的用途：Lead 修好某条缺陷后这里会失败，提示同步更新冻结值（不要为了让测试变绿而放宽）。
2026-10-07 冻结时的红例：
  · named_battlefield：2 例（同一根因，IND-0091-006 前线同格未与对方互斥）
  · develop_counted ：2 例（同一根因，IND-0091-005 条件从句被当成立刻开发）
"""
import json
import pathlib
import subprocess
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
VALIDATION = ROOT / 'artifacts' / 'sim' / 'independent-validation'
SNAPSHOT = 'batch-46'

# (复现脚本, JSON 明细, 冻结的 (total, passed, failed))
CASES = (
    ('repro_batch46_hq_watch.py', 'batch-46-hq-watch.json', (33, 30, 0)),
    ('repro_batch46_conditional.py', 'batch-46-conditional.json', (33, 32, 0)),
    ('repro_batch46_named_battlefield.py', 'batch-46-named-battlefield.json', (24, 22, 2)),
    ('repro_batch46_aoe_scaled.py', 'batch-46-aoe-scaled.json', (21, 21, 0)),
    ('repro_batch46_develop_counted.py', 'batch-46-develop-counted.json', (24, 22, 2)),
)


def _rerun(script):
    """子进程复跑一个复现脚本，返回它的明细 JSON。"""
    proc = subprocess.run([sys.executable, '-B', '-X', 'utf8', str(VALIDATION / script),
                           '--snapshot', SNAPSHOT],
                          capture_output=True, text=True, encoding='utf-8', cwd=str(ROOT))
    json_name = dict((case[0], case[1]) for case in CASES)[script]
    detail = json.loads((VALIDATION / json_name).read_text(encoding='utf-8'))
    return proc, detail


class Batch46IndependentRegression(unittest.TestCase):
    maxDiff = None

    def test_repros_match_frozen_results(self):
        for script, json_name, (total, passed, failed) in CASES:
            with self.subTest(script=script):
                proc, data = _rerun(script)
                self.assertEqual(proc.returncode, 0,
                                 '%s 退出码 %s\n%s' % (script, proc.returncode,
                                                       proc.stderr[-800:]))
                self.assertEqual(data['snapshot'], SNAPSHOT)
                self.assertTrue(data['sources_unchanged'],
                                '%s：快照源码在运行前后被改动' % script)
                self.assertEqual((data['total'], data['passed'], data['failed']),
                                 (total, passed, failed),
                                 '%s 的实测结果已变化：若 Lead 修好了红例，请更新本文件的冻结值'
                                 % script)

    def test_snapshot_hash_is_verified_by_each_script(self):
        """脚本自带"运行前后快照 .py 哈希一致"的断言；这里再核对明细确实留下了哈希表。"""
        data = json.loads((VALIDATION / 'batch-46-hq-watch.json').read_text(encoding='utf-8'))
        self.assertTrue(data['source_hashes'], '明细里必须留下快照源码哈希')
        self.assertGreater(len(data['source_hashes']), 90,
                           'batch-46 快照约有 100 个 .py，哈希表规模异常')

    def test_known_hollow_credit_stays_zero_executable(self):
        """develop_counted 的"可执行 0"是 MANIFEST 记录的虚增；冻结它，防止被悄悄算成可执行。"""
        data = json.loads(
            (VALIDATION / 'batch-46-develop-counted.json').read_text(encoding='utf-8'))
        self.assertTrue(data['hollow_credit_confirmed'])
        self.assertEqual(data['executable_cards'], 0)


if __name__ == '__main__':
    unittest.main(verbosity=2)
