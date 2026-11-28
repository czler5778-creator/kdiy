"""独立验证方（Codex）· batch-52 冻结回归：**不自动收集**。

跑法（项目根）：
    python -B -X utf8 tools/sim/test_independent_batch52.py -v

复跑 `repro_batch52_r7_r24.py --snapshot batch-52` 并冻结：
  1. 总读数 (29, 29, 0) ＋ 快照源码前后哈希一致（本轮**无红例**）；
  2. ① 亡计批次补全：`damage_all_by_action_cost` 只换阵线顺序结果必须相同且 > 0；
     A1 四例 6／6／3／3 仍成立；`random_damage_split` 的 run 不造成任何死亡（故不需要批次）；
  3. ② 使用指令观察者：放行并触发／方向不触发／方向补证触发／反制仍拒／未接线从句头仍拒／判据按从句头收紧；
  4. ③ `random_damage_split` 6 张逐张如实拒绝（ok=False、零状态改动、有日志），
     且「部署：」句首的 b29/m8 在部署路径上仍有接线记录（如实归类，不是丢失接线）；
  5. 回归面：119 回合结束、打总部派发攻击后、三段顺序强制、群体句守卫、条件槽、24 张拒绝亡计、观察者门控。

2026-10-10 冻结时：**0 条红例**；唯一非通过项是 1 条 boundary（保守守卫的覆盖边界：
415 张未接线从句头卡仍会拦住出牌），属设计选择，不是缺陷。
"""
import json
import pathlib
import subprocess
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
VALIDATION = ROOT / 'artifacts' / 'sim' / 'independent-validation'
REPRO = VALIDATION / 'repro_batch52_r7_r24.py'
DETAIL = VALIDATION / 'batch-52-r7-r24.json'
SNAPSHOT = 'batch-52'
FROZEN_TOTALS = (30, 30, 0)


class Batch52IndependentRegression(unittest.TestCase):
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

    def test_totals_match_frozen_and_no_defects(self):
        self.assertEqual((self.data['total'], self.data['passed'], self.data['failed']),
                         FROZEN_TOTALS)
        defects = [c['case'] for c in self.data['cases']
                   if c['severity'] == 'defect' and not c['passed']]
        self.assertEqual(defects, [], '出现新红例：%s' % defects)

    def test_death_batch_completion(self):
        for prefix in ('S1.a ', "S1.a'", 'S1.b ', 'S1.c ', 'S1.d ', 'S1.e '):
            for row in self._rows(prefix):
                self.assertTrue(row['passed'], row)

    def test_order_observer_session_wiring(self):
        for prefix in ('S2.a ', 'S2.b ', 'S2.b2 ', 'S2.c ', 'S2.d ', 'S2.e ', 'S2.f '):
            for row in self._rows(prefix):
                self.assertTrue(row['passed'], row)

    def test_random_split_honest_refusal(self):
        for prefix in ('S3.1 ', 'S3.2 ', 'S3.3 '):
            for row in self._rows(prefix):
                self.assertTrue(row['passed'], row)

    def test_regressions_hold(self):
        for prefix in ('S4.1 ', 'S4.2 ', 'S4.3 ', 'S4.4 ', 'S4.5 ', 'S4.6 ', 'S4.7 '):
            for row in self._rows(prefix):
                self.assertTrue(row['passed'], row)


if __name__ == '__main__':
    unittest.main(verbosity=2)
