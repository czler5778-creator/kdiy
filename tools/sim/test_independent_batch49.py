"""独立验证方（Codex）· batch-49 冻结回归：**不自动收集**。

跑法（项目根）：
    python -B -X utf8 tools/sim/test_independent_batch49.py -v

复跑 `repro_batch49_r7_r24.py --snapshot batch-49` 并冻结：
  1. 总读数 (29, 28, 1) ＋ 快照源码前后哈希一致；
  2. 三处修复的复核必须全过（119 回合结束真结算／face 分支派发攻击后／相反顺序注入同结果）；
  3. 全池不变式与条件槽回归必须全过（群体句不落单体模板、单体模板只改自己或拒绝、
     含若/如果的 10 张回合开始卡仍被跳过）；
  4. 已知缺陷集合精确冻结（修好就更新，不得放宽）。

2026-10-09 冻结时的唯一红例：
  · 1st_marines「移至前线时，**使友方总部**具有烟幕」→ `on_unit_moved` 无条件传 target=inst，
    把 smokescreen 加到了**被移动的单位**上（应为总部／或拒绝）。影响 1 张。
"""
import json
import pathlib
import subprocess
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
VALIDATION = ROOT / 'artifacts' / 'sim' / 'independent-validation'
REPRO = VALIDATION / 'repro_batch49_r7_r24.py'
DETAIL = VALIDATION / 'batch-49-r7-r24.json'
SNAPSHOT = 'batch-49'
FROZEN_TOTALS = (31, 30, 1)
FROZEN_DEFECT_CASES = {'S4.2 1st_marines 的施加对象是否与牌文一致（牌文：**友方总部**具有烟幕）'}


class Batch49IndependentRegression(unittest.TestCase):
    maxDiff = None

    @classmethod
    def setUpClass(cls):
        proc = subprocess.run([sys.executable, '-B', '-X', 'utf8', str(REPRO),
                               '--snapshot', SNAPSHOT],
                              capture_output=True, text=True, encoding='utf-8', cwd=str(ROOT))
        cls.proc = proc
        cls.data = json.loads(DETAIL.read_text(encoding='utf-8'))
        cls.rows = {c['case']: c for c in cls.data['cases']}

    def _row(self, prefix):
        matches = [c for c in self.data['cases'] if c['case'].startswith(prefix)]
        self.assertTrue(matches, '缺少用例：%s' % prefix)
        return matches

    def test_repro_runs_and_sources_unchanged(self):
        self.assertEqual(self.proc.returncode, 0, self.proc.stderr[-900:])
        self.assertTrue(self.data['sources_unchanged'], '快照源码在复跑期间被改动')
        self.assertEqual(self.data['snapshot'], SNAPSHOT)

    def test_totals_match_frozen(self):
        self.assertEqual((self.data['total'], self.data['passed'], self.data['failed']),
                         FROZEN_TOTALS,
                         '实测结果已变化：若 Lead 修好了红例，请更新本文件的冻结值')

    def test_known_defects_are_exactly_the_frozen_set(self):
        observed = {c['case'] for c in self.data['cases']
                    if c['severity'] == 'defect' and not c['passed']}
        self.assertEqual(observed, FROZEN_DEFECT_CASES)

    def test_fix_1_turn_end_group_now_settles(self):
        rows = self._row('S1.1 119_grenadier_vet')
        self.assertTrue(all(c['passed'] for c in rows), rows)

    def test_fix_1_full_pool_invariants_hold(self):
        for prefix in ('S1.2a 全池不变式', 'S1.2b 行为反查', 'S1.3 群体句执行时',
                       'S1.3b 回合结束群体句', 'S1.4 含「若/如果」'):
            for row in self._row(prefix):
                self.assertTrue(row['passed'], row)

    def test_fix_2_face_attack_dispatches_after_and_others_do_not(self):
        for prefix in ('S2.1 ', 'S2.2 ', 'S2.3 ', 'S2.4 ', 'S2.5 ', 'S2.6 '):
            for row in self._row(prefix):
                self.assertTrue(row['passed'], row)

    def test_fix_3_order_is_enforced_and_versus_not_scrambled(self):
        for prefix in ('S3.1 ', 'S3.2 ', 'S3.3 ', 'S3.4 ', 'S3.5 '):
            for row in self._row(prefix):
                self.assertTrue(row['passed'], row)

    def test_new_move_family_positives_and_negatives(self):
        positives = self._row('S4.1 正例：')
        self.assertEqual(len(positives), 4)
        self.assertTrue(all(c['passed'] for c in positives), positives)
        for prefix in ('S4.3 反例', 'S4.4 反例', 'S4.5 反例', 'S4.6 条件槽'):
            for row in self._row(prefix):
                self.assertTrue(row['passed'], row)


    def test_refused_deathrattles_still_change_nothing(self):
        for row in self._row('S5.2 回归：前 24 张被拒绝亡计'):
            self.assertTrue(row['passed'], row)


if __name__ == '__main__':
    unittest.main(verbosity=2)
