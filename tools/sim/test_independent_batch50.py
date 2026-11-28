"""独立验证方（Codex）· batch-50 冻结回归：**不自动收集**。

跑法（项目根）：
    python -B -X utf8 tools/sim/test_independent_batch50.py -v

复跑 `repro_batch50_r7_r24.py --snapshot batch-50` 并冻结：
  1. 总读数 (38, 35, 3) ＋ 快照源码前后哈希一致；
  2. IND-B49-001 修复的**双面**复核（面 A 单位不再获得 smokescreen；面 B 执行期如实拒绝且零副作用）
     ＋ 自指卡仍正常；
  3. 观察者新族的正例（109th 对象＝被移动者、35th 只加自己一方）与反例（跨方向、条件槽、群体句）；
  4. batch-49 三项回归（回合结束真结算／face 分支派发／受害者顺序强制）与全池不变式仍成立；
  5. 已知缺陷集合精确冻结（修好就更新，不得放宽）。

2026-10-09 冻结时的 3 条红例（2 条根因，均在**新的观察者族**）：
  · IND-B50-001 `on_unit_moved_observers` 没有"目标必须是前线"的门控 → 支援→支援／前线→支援（撤退）
    也会派发观察者（109th 给被移动者 +1 攻击力；35th 在敌方撤退时给己方全体 +1+1）；
  · IND-B50-002 敌方移动分支把 target 置空 → `74th_silesian_regiment`「将其压制」拿不到被移动者，执行期拒绝。
"""
import json
import pathlib
import subprocess
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
VALIDATION = ROOT / 'artifacts' / 'sim' / 'independent-validation'
REPRO = VALIDATION / 'repro_batch50_r7_r24.py'
DETAIL = VALIDATION / 'batch-50-r7-r24.json'
SNAPSHOT = 'batch-50'
FROZEN_TOTALS = (38, 35, 3)
FROZEN_DEFECT_CASES = {
    'S4.6b 反例：移动目标是**支援阵线**时观察者也**不得**触发',
    'S4.6c 真实场景：敌方从前线**撤退到支援**时 35th 也不得给我方全体 +1+1',
    'S4.9 「敌方单位移至前线时，**将其**压制」的对象是否传给了被移动者',
}


class Batch50IndependentRegression(unittest.TestCase):
    maxDiff = None

    @classmethod
    def setUpClass(cls):
        proc = subprocess.run([sys.executable, '-B', '-X', 'utf8', str(REPRO),
                               '--snapshot', SNAPSHOT],
                              capture_output=True, text=True, encoding='utf-8', cwd=str(ROOT))
        cls.proc = proc
        cls.data = json.loads(DETAIL.read_text(encoding='utf-8'))

    def _rows(self, prefix):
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

    def test_ind_b49_001_double_sided(self):
        for prefix in ('S4.2 面 A', 'S4.2 面 B', 'S4.1 自指卡仍正常'):
            for row in self._rows(prefix):
                self.assertTrue(row['passed'], row)

    def test_move_observer_family_positives(self):
        for prefix in ('S4.3 观察者正例', 'S4.4 观察者正例'):
            for row in self._rows(prefix):
                self.assertTrue(row['passed'], row)

    def test_move_observer_family_negatives(self):
        for prefix in ('S4.5 反例', 'S4.5b 反例', 'S4.6a 反例', 'S4.7 反例',
                       'S4.8 条件槽', 'S4.8b 条件槽'):
            for row in self._rows(prefix):
                self.assertTrue(row['passed'], row)

    def test_batch49_fixes_still_hold(self):
        for prefix in ('S1.1 ', 'S1.2a ', 'S1.2b ', 'S1.3 ', 'S1.3b ', 'S1.4 ',
                       'S2.1 ', 'S2.2 ', 'S2.3 ', 'S2.4 ', 'S2.5 ', 'S2.6 ',
                       'S3.1 ', 'S3.2 ', 'S3.3 ', 'S3.4 ', 'S3.5 '):
            for row in self._rows(prefix):
                self.assertTrue(row['passed'], row)

    def test_refused_deathrattles_still_change_nothing(self):
        for row in self._rows('S5.2 回归：前 24 张被拒绝亡计'):
            self.assertTrue(row['passed'], row)


if __name__ == '__main__':
    unittest.main(verbosity=2)
