"""独立验证方（Codex）· batch-51 冻结回归：**不自动收集**。

跑法（项目根）：
    python -B -X utf8 tools/sim/test_independent_batch51.py -v

复跑 `repro_batch51_r7_r24.py --snapshot batch-51` 并冻结：
  1. 总读数 (21, 20, 1) ＋ 快照源码前后哈希一致；
  2. 亡计同批机制的所有者 A1 读数必须成立：4 死含 1 无亡计来源 → 6；无来源 → 3；
     来源在本批之前已离场 → 3；阵线顺序不改变已接线路径的结果；
  3. 总部关键词（A2 读数）：授予／拦截（掉血 0、行动费不扣）／无烟幕对照／时限清除／反例面；
  4. 回归面：batch-50 两条红例已修、119 回合结束真结算、打总部派发攻击后、
     受害者三段顺序强制、群体句守卫与条件槽、24 张拒绝亡计零改动。

2026-10-10 冻结时的唯一红例（未接线项，Lead 已知）：
  · IND-B51-001 `damage_all_by_action_cost`（effects_scaling.py:206）等**未接线**群体伤害路径
    没有 begin/end_death_batch → 来源在本批内**先**离场时不再计入：实测 2 次（应为 4），
    且把来源放到阵线最后又变回 4 → 结果依赖阵线顺序。影响面：7 张卡
    （rasputitsa ＋ random_damage_split 族 6 张）。
"""
import json
import pathlib
import subprocess
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
VALIDATION = ROOT / 'artifacts' / 'sim' / 'independent-validation'
REPRO = VALIDATION / 'repro_batch51_r7_r24.py'
DETAIL = VALIDATION / 'batch-51-r7-r24.json'
SNAPSHOT = 'batch-51'
FROZEN_TOTALS = (21, 20, 1)
FROZEN_DEFECT_CASES = {
    'S1.d 未接线群体伤害路径的少计与**顺序依赖**（已接线对照）',
}


class Batch51IndependentRegression(unittest.TestCase):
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

    def test_death_batch_owner_reading_holds(self):
        for prefix in ('S1.a 同批 4 死', "S1.a' 已接线路径", 'S1.b 同批 3 死',
                       'S1.c 来源在本批'):
            for row in self._rows(prefix):
                self.assertTrue(row['passed'], row)

    def test_hq_keyword_reading_holds(self):
        for prefix in ('S2.a 授予', 'S2.b 拦截', 'S2.c 对照', 'S2.d 时限',
                       'S2.e1 反例面', 'S2.e2 反例面'):
            for row in self._rows(prefix):
                self.assertTrue(row['passed'], row)

    def test_regressions_hold(self):
        for prefix in ('S3.1 ', 'S3.2 ', 'S3.3 ', 'S3.4 ', 'S3.5 ', 'S3.6 ', 'S3.7 ', 'S3.8 '):
            for row in self._rows(prefix):
                self.assertTrue(row['passed'], row)


if __name__ == '__main__':
    unittest.main(verbosity=2)
