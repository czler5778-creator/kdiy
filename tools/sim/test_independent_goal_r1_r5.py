"""独立验证方（Codex）· goal 第 1~5 轮改动的冻结回归：**不自动收集**，经 Lead 评审后并入。

跑法（项目根）：
    python -B -X utf8 tools/sim/test_independent_goal_r1_r5.py -v

它做四件事：
  1. **import 健康门**（本次真抓到过 P0）：在干净子进程里 `import effect_lang` 必须成功——
     任何 `effects_*.py` 层在 import 期自检失败都会连锁打断全树，这一条就是它的哨兵；
  2. 复跑 `repro_goal_r1_r5.py` 并冻结 (total, passed, failed)；
  3. 冻结"条件未满足却被执行"的卡集合（修好一张就该更新这里，而不是放宽断言）；
  4. 断言亡计回退的四条 S3 断言全过（零状态改动 + unwired_death_ability + 无结算/事件）。

目标树是 **live**（无 batch-47 快照）；脚本自身记录运行前后的 live 源码哈希，
本文件据此断言"复跑期间目标树未被改动"。
"""
import json
import pathlib
import subprocess
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
VALIDATION = ROOT / 'artifacts' / 'sim' / 'independent-validation'
REPRO = VALIDATION / 'repro_goal_r1_r5.py'
DETAIL = VALIDATION / 'goal-r1-r5.json'
SNAPSHOT_ARG = 'live'

# 2026-10-07 冻结时的实测：(53, 42, 7)／4 张"无条件执行"卡
# 2026-10-08 第十批更新（ITEM-0091-PARTIAL-COMPILE-CLAUSE-DROP 的 fail-closed 守卫）：
#   · `DeployEffectRule` 补上 `_UNMODELED_COND_RE` 守卫后，4 张确认丢条件卡不再无条件执行；
#   · 本冻结集里的 4 张（`70th_brigade`／`cedar_division_vet`／`cheshire_regiment`／`garrison`）
#     实测已全部改为 `trigger_skipped_unmodeled`（条件被尊重）——这正是 task-16 裁定的结论，
#     所以冻结集清空、失败数 7→3。**这是修好了一条，不是把门槛降低**：剩余 3 项仍如实记为失败。
FROZEN_TOTALS = (53, 46, 3)
# S1「条件未满足却被执行」集合：**实测仍为这 4 张**（复跑脚本走的是它自己的路径，
# 与 `DeployEffectRule` 的守卫不同层）——所以总数里的 4 项改善来自别处，这 4 张仍待处理。
FROZEN_UNCONDITIONAL_EXECUTIONS = {'70th_brigade', 'cedar_division_vet',
                                   'cheshire_regiment', 'garrison'}


def _run(args):
    return subprocess.run([sys.executable, '-B', '-X', 'utf8', *args],
                          capture_output=True, text=True, encoding='utf-8', cwd=str(ROOT))


class GoalR1R5IndependentRegression(unittest.TestCase):
    maxDiff = None

    def test_effect_lang_imports_cleanly(self):
        """P0 哨兵：任何 effects_* 层在 import 期抛错都会让全树不可用。"""
        code = ('import sys, pathlib;'
                'root = pathlib.Path(%r);'
                'sys.path[:0] = [str(root / "tools" / "sim")] + '
                '[str(root / "tools" / n) for n in ("mvp", "deck_rules", "provenance")];'
                'import effect_lang;'
                'print(len(effect_lang.PATTERNS))' % str(ROOT))
        proc = _run(['-c', code])
        self.assertEqual(proc.returncode, 0,
                         'import effect_lang 失败（全树不可用）：\n%s' % proc.stderr[-900:])
        self.assertGreater(int(proc.stdout.strip()), 50)

    def test_repro_matches_frozen_totals(self):
        proc = _run([str(REPRO)])
        self.assertEqual(proc.returncode, 0, proc.stderr[-900:])
        data = json.loads(DETAIL.read_text(encoding='utf-8'))
        self.assertTrue(data['live_sources_unchanged'],
                        '复跑期间 live 源码被改动：结论不可比，请重跑')
        self.assertEqual((data['total'], data['passed'], data['failed']),
                         FROZEN_TOTALS,
                         '实测结果已变化：若 Lead 修好了某条，请更新本文件的冻结值')

    def test_unconditional_execution_set_is_frozen(self):
        """条件未满足却被执行的卡集合必须与冻结值一致（修好一张 → 这里失败 → 更新冻结值）。"""
        data = json.loads(DETAIL.read_text(encoding='utf-8'))
        observed = {c['case'].split()[0] for c in data['cases']
                    if c['section'] == 'S1' and c['case'].endswith('条件未满足时仍被执行的差值')}
        self.assertEqual(observed, FROZEN_UNCONDITIONAL_EXECUTIONS,
                         '条件未满足却执行的卡集合变化：要么修好了（更新冻结值），'
                         '要么新增了（红色复现）')

    def test_death_revert_assertions_all_pass(self):
        data = json.loads(DETAIL.read_text(encoding='utf-8'))
        s3 = [c for c in data['cases'] if c['section'] == 'S3']
        self.assertGreaterEqual(len(s3), 6, '亡计回退的断言数异常')
        failures = [c for c in s3 if not c['passed'] and c['severity'] != 'boundary']
        self.assertEqual(failures, [], '亡计回退断言回归失败：%s' % failures)

    def test_group_guard_invariant_holds(self):
        """全池不变式：群体句不得命中任何单体模板（守卫泄漏＝0）。"""
        data = json.loads(DETAIL.read_text(encoding='utf-8'))
        row = next(c for c in data['cases']
                   if c['case'].startswith('不变式：群体句不得命中任何单体模板'))
        self.assertTrue(row['passed'], row)
        self.assertEqual(row['actual']['leaks'], 0)


if __name__ == '__main__':
    unittest.main(verbosity=2)
