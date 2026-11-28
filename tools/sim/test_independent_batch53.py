"""独立验证方（Codex）· batch-53 冻结回归：**不自动收集**。

跑法（项目根）：
    python -B -X utf8 tools/sim/test_independent_batch53.py -v

复跑 `repro_batch53_r7_r24.py --snapshot batch-53` 并冻结：
  1. 总读数 (23, 20, 3) ＋ 快照源码前后哈希一致；
  2. S1 引擎出牌路径：正例（扣费/离手/弃牌/广播）＋ 5 类反例零状态改动 ＋ 与会话路径一致；
  3. S2 授予限制：no_retreat（两个标志＋Actions.retreat 拒绝＋抑制模板拒绝）、firewall（face 拒绝且不扣费）、
     无消费者分句整条拒绝；
  4. S3 授予亡计：greater_purpose（**红例**：授予无消费者）、duty_is_a_mountain（乘数来源命中）；
  5. S4 总部阈值：ats 挂对手总部、2 点不触发、累计 3 触发一次（对手抽 1）、同回合不重复、
     回合开始重置后可再触发；
  6. S5 计数口径：「卡片规则已接线（授予）9」（receipt 与我的独立枚举一致；其中 1 张空头）、
     「打出即结算」注记仍在、观察者计数已按可执行口径改为 3。

2026-10-10 冻结时的 3 条红例（同一根因）：
  · IND-B53-001 `greater_purpose` 的「亡计：抽 1 张牌」被写入 `gs.granted_deathrattles` 但**没有任何消费者**
    → 被授予者死亡时抽 **0** 张（应 1 张）；结构核对：全快照除写入点外无读取方；
    因此「卡片规则已接线（授予）9 张」里 `greater_purpose` 是空头（实为 8 真 + 1 空）。
    Lead 的判断「既有死亡层本就会执行被授予亡计」经实测**不成立**（删除重复代码时把唯一执行路径也删掉了）。
"""
import json
import pathlib
import subprocess
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
VALIDATION = ROOT / 'artifacts' / 'sim' / 'independent-validation'
REPRO = VALIDATION / 'repro_batch53_r7_r24.py'
DETAIL = VALIDATION / 'batch-53-r7-r24.json'
SNAPSHOT = 'batch-53'
FROZEN_TOTALS = (23, 20, 3)
FROZEN_DEFECT_CASES = {
    'S3.1 greater_purpose：被授予者死亡时应**只抽 1 张**（不得双倍、也不得为 0）',
    'S3.1b 结构核对：除写入点 actions.py 外，是否有模块读取 gs.granted_deathrattles',
    'S5.2 九张里是否有「空头」（有接线计数、无消费者）',
}


class Batch53IndependentRegression(unittest.TestCase):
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

    def test_totals_and_frozen_defects(self):
        self.assertEqual((self.data['total'], self.data['passed'], self.data['failed']),
                         FROZEN_TOTALS)
        observed = {c['case'] for c in self.data['cases']
                    if c['severity'] == 'defect' and not c['passed']}
        self.assertEqual(observed, FROZEN_DEFECT_CASES,
                         '缺陷集合变化：修好就更新冻结集，新增了就是新红例')

    def test_play_order_engine_path(self):
        for prefix in ('S1.1 ', 'S1.2 ', 'S1.3 '):
            for row in self._rows(prefix):
                self.assertTrue(row['passed'], row)

    def test_grant_restrictions(self):
        for prefix in ('S2.1 ', 'S2.2 ', 'S2.3 ', 'S2.4 '):
            for row in self._rows(prefix):
                self.assertTrue(row['passed'], row)

    def test_granted_deathrattle_multiplier(self):
        for prefix in ('S3.0 ', 'S3.2 '):
            for row in self._rows(prefix):
                self.assertTrue(row['passed'], row)

    def test_hq_threshold(self):
        for prefix in ('S4.1 ', 'S4.2 ', 'S4.3 ', 'S4.4 '):
            for row in self._rows(prefix):
                self.assertTrue(row['passed'], row)

    def test_counting_caliber(self):
        for prefix in ('S5.1 ', 'S5.3 ', 'S5.4 '):
            for row in self._rows(prefix):
                self.assertTrue(row['passed'], row)


if __name__ == '__main__':
    unittest.main(verbosity=2)
