"""独立验证方（Codex）· batch-48（目标第 1~24 轮）冻结回归：**不自动收集**。

跑法（项目根）：
    python -B -X utf8 tools/sim/test_independent_goal_r7_r24.py -v

它复跑 `repro_batch48_r7_r24.py --snapshot batch-48` 并冻结：
  1. 总读数 (76, 71, 4) ＋ 快照源码前后哈希一致（结论与快照同批次可比）；
  2. **已知缺陷的精确集合**——修好一条这里就会失败，提示更新冻结值（不得为了变绿而放宽）；
  3. 十类接线里"形状② 7 张全部派发"与"24 张拒绝亡计零状态改动"这两组必须全过。

2026-10-09 冻结时的 4 条红例（2 条根因）：
  · 回合结束族：119_grenadier_vet 被 turn_flow.end 的群体句守卫当"未建模"跳过 → 永不结算；
  · 攻击后族：攻击**总部**时 combat.attack 的 face 分支提前 return → 攻击后执行器不派发
    （heinkel_he_111／heinkel_he_115；攻击单位时正常）。
"""
import json
import pathlib
import subprocess
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
VALIDATION = ROOT / 'artifacts' / 'sim' / 'independent-validation'
REPRO = VALIDATION / 'repro_batch48_r7_r24.py'
DETAIL = VALIDATION / 'batch-48-r7-r24.json'
SNAPSHOT = 'batch-48'
FROZEN_TOTALS = (76, 71, 4)
FROZEN_DEFECT_CASES = {
    'A4 回合结束：119_grenadier_vet 使所有敌方单位 -1-2',
    'A4b 回合结束执行器是否把该卡当"未建模"跳过（根因定位）',
    'A8 攻击后：heinkel_he_111 攻击总部 时被通用攻击后执行器结算',
    'A8 攻击后：heinkel_he_115 攻击总部 时被通用攻击后执行器结算',
}


class Batch48IndependentRegression(unittest.TestCase):
    maxDiff = None

    @classmethod
    def setUpClass(cls):
        proc = subprocess.run([sys.executable, '-B', '-X', 'utf8', str(REPRO),
                               '--snapshot', SNAPSHOT],
                              capture_output=True, text=True, encoding='utf-8', cwd=str(ROOT))
        cls.proc = proc
        cls.data = json.loads(DETAIL.read_text(encoding='utf-8'))

    def test_repro_runs_and_sources_unchanged(self):
        self.assertEqual(self.proc.returncode, 0, self.proc.stderr[-900:])
        self.assertTrue(self.data['sources_unchanged'],
                        '复跑期间 batch-48 快照源码被改动：结论不可比')
        self.assertEqual(self.data['snapshot'], SNAPSHOT)

    def test_totals_match_frozen(self):
        self.assertEqual((self.data['total'], self.data['passed'], self.data['failed']),
                         FROZEN_TOTALS,
                         '实测结果已变化：若 Lead 修好了某条，请更新本文件的冻结值')

    def test_known_defects_are_exactly_the_frozen_set(self):
        observed = {c['case'] for c in self.data['cases']
                    if c['severity'] == 'defect' and not c['passed']}
        self.assertEqual(observed, FROZEN_DEFECT_CASES,
                         '缺陷集合变化：修好了就更新冻结集，新增了就是新红例')

    def test_shape2_family_all_dispatched(self):
        """形状②（对总部伤害）7 张必须全部派发且 ok=True。"""
        rows = [c for c in self.data['cases']
                if c['case'].startswith('A5 形状② 攻击敌方总部触发')]
        self.assertEqual(len(rows), 7, '形状② 正例数应为 7')
        bad = [c['case'] for c in rows if not c['passed']]
        self.assertEqual(bad, [], '形状② 有未派发的卡：%s' % bad)

    def test_shape2_negative_unit_attacks_do_not_fire(self):
        rows = [c for c in self.data['cases']
                if c['case'].startswith('A5- 形状② 攻击**单位**不得触发')]
        self.assertEqual(len(rows), 7)
        self.assertEqual([c['case'] for c in rows if not c['passed']], [],
                         '形状② 在攻击单位时被误触发')

    def test_refused_deathrattles_change_nothing(self):
        """24 张拒绝亡计逐张：零状态改动 ＋ 记 unwired_death_ability ＋ 无结算。"""
        rows = [c for c in self.data['cases']
                if c['case'].startswith('B2 拒绝亡计零状态改动')]
        self.assertEqual(len(rows), 24, '拒绝亡计抽样数应为 24')
        bad = [c['case'] for c in rows if not c['passed']]
        self.assertEqual(bad, [], '拒绝亡计出现状态改动或漏记日志：%s' % bad)

    def test_death_observer_is_not_confused_with_own_deathrattle(self):
        rows = [c for c in self.data['cases']
                if c['case'].startswith('A6- 死亡观察者自己死亡不得触发自己')]
        self.assertEqual(len(rows), 3)
        self.assertEqual([c['case'] for c in rows if not c['passed']], [])

    def test_robustness_target_left_before_damage(self):
        rows = [c for c in self.data['cases']
                if c['case'].startswith('D1 受击前反应把目标移出战场')]
        self.assertEqual(len(rows), 1)
        self.assertTrue(rows[0]['passed'], rows[0])


if __name__ == '__main__':
    unittest.main(verbosity=2)
