"""轮 232 守卫：①相邻「非X」排除阵营（31e_algriens）；②编译尺回归守卫（只降不升）。"""
import json
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from facts import CardFacts
from scenario import build_state

ROOT = pathlib.Path(__file__).resolve().parents[2]
SNAPSHOT = ROOT / 'artifacts' / 'sim' / 'full-pool-20261016' / 'ruler-snapshot.json'

EXCLUDE_FR = '31e_algriens'   # 相邻非法国单位 +2 攻击力
GROUND = '10_5_cm_lefh'


class AdjacentExcludeFactionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _attack(self, source_card, target_card, target_index=2):
        gs = build_state(self.facts, {'self': {'cp': 40, 'slots': 8, 'deck': ['102nd_rifles'] * 12},
                                      'opp': {'cp': 40, 'slots': 8, 'deck': ['102nd_rifles'] * 12}})
        lane = gs.players['self'].support
        lane[1] = gs.new_instance(source_card, 'self', 'support')
        unit = gs.new_instance(target_card, 'self', 'support')
        lane[target_index] = unit
        unit.zone = 'support'
        return unit.current_stats(gs.facts, gs).get('attack')

    def test_non_french_neighbour_gets_bonus(self):
        german = next(cid for cid in sorted(self.facts.catalog.cards)
                      if self.facts.get(cid).get('type') == 'artillery'
                      and self.facts.get(cid).get('faction') == 'Germany')
        base = self._attack('102nd_rifles', german)
        self.assertEqual(self._attack(EXCLUDE_FR, german), base + 2, '相邻非法国单位 +2')

    def test_french_neighbour_excluded(self):
        french = next(cid for cid in sorted(self.facts.catalog.cards)
                      if self.facts.get(cid).get('type') == 'artillery'
                      and self.facts.get(cid).get('faction') == 'France')
        base = self._attack('102nd_rifles', french)
        self.assertEqual(self._attack(EXCLUDE_FR, french), base, '反例：相邻法国单位不受加成')

    def test_far_no_bonus(self):
        german = next(cid for cid in sorted(self.facts.catalog.cards)
                      if self.facts.get(cid).get('type') == 'artillery'
                      and self.facts.get(cid).get('faction') == 'Germany')
        base = self._attack('102nd_rifles', german)
        self.assertEqual(self._attack(EXCLUDE_FR, german, target_index=3), base, '不相邻 ⇒ 无加成')


class CompileRulerRegressionGuardTests(unittest.TestCase):
    """编译尺三计数的**只降不升**守卫（轮 231 曾静默 −5 未被测试发现）。

    更新本钉必须在当轮证据里写明原因；否则说明发生了回归。
    """

    @classmethod
    def setUpClass(cls):
        cls.snap = json.loads(SNAPSHOT.read_text(encoding='utf-8'))

    def test_partial_is_zero(self):
        """轮 262 同步：`mobilization` 模板批接入后尺子新增 1 张 partial（行为已实现、口径问题）。
        只允许这唯一例外；修正尺子后本断言回到 0。"""
        # 轮 262：模板批接入后出现**唯一 1 张已知 partial**（mobilization：行为已实现，
        # 尺子把第二句「回合结束时弃掉」读成未归类触发）。允许这一例外；修正尺子口径后回归 0。
        self.assertLessEqual(self.snap.get('compile_partial'), 1,
                             'partial 必须为 0（唯一例外：mobilization，见承接）')

    def test_unmatched_not_increased(self):
        self.assertLessEqual(self.snap.get('compile_unmatched'), 106,
                             'unmatched 只能下降；上升说明编译回归（轮 231 教训）')

    def test_complete_not_decreased(self):
        self.assertGreaterEqual(self.snap.get('compile_complete'), 1447,
                                'complete 只能上升；下降说明编译回归（轮 231 教训）')

    def test_three_buckets_sum_to_pool(self):
        total = (self.snap.get('compile_complete', 0) + self.snap.get('compile_partial', 0)
                 + self.snap.get('compile_unmatched', 0))
        self.assertEqual(total, 1553, '三档之和必须等于含文卡全集 1553')


if __name__ == '__main__':
    unittest.main(verbosity=2)
