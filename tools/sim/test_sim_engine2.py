"""第二类引擎（动作回蓝／虎王坦克）回归 —— 验证执行器不是"只为别4 定制"。

跑：python -X utf8 tools/sim/test_sim_engine2.py
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from interface import Simulator  # noqa: E402

TIGER = 'king_tiger'
TIGER_DECK = {'cards': [{'card_id': TIGER, 'count': 1}]}
BE4_DECK = {'cards': [{'card_id': 'beriev_be4', 'count': 3},
                      {'card_id': 'kanazawa_regiment', 'count': 1},
                      {'card_id': 'surveil', 'count': 4},
                      {'card_id': 'no_retreat', 'count': 3}]}


class EngineDetectionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sim = Simulator()

    def test_both_engines_are_detected_and_distinguished(self):
        tiger = self.sim.inspect({TIGER: 1})
        be4 = self.sim.inspect({row['card_id']: row['count'] for row in BE4_DECK['cards']})
        kinds = {e['kind']: e for e in tiger}
        from engines import SLOT_ACTION_CP, SLOT_DEPLOY_RETREAT
        self.assertIn(SLOT_ACTION_CP, kinds)
        self.assertTrue(kinds[SLOT_ACTION_CP]['available'], '虎王坦克应可识别为动作回蓝引擎')
        self.assertFalse(kinds[SLOT_DEPLOY_RETREAT]['available'], '虎王卡组不匹配部署-撤退引擎')
        be4_kinds = {e['kind']: e for e in be4}
        self.assertTrue(be4_kinds[SLOT_DEPLOY_RETREAT]['available'])
        self.assertFalse(be4_kinds[SLOT_ACTION_CP]['available'], '别4 卡组不匹配动作回蓝引擎')


class ActionLoopTests(unittest.TestCase):
    """虎王坦克：行动费 4，回蓝＝2×在场德国单位数。"""

    @classmethod
    def setUpClass(cls):
        cls.sim = Simulator()

    def test_operation_cost_is_four(self):
        result = self.sim.run(TIGER_DECK, TIGER, max_iter=3, garrison=4, cp=20)
        self.assertEqual(result['observed']['action_cost'], 4, '虎王坦克官方行动费＝4')

    def test_with_four_german_units_the_loop_is_sustainable(self):
        """4 个德国单位 → 回蓝 8 > 行动费 4，净 +4 → 同回合可继续。"""
        result = self.sim.run(TIGER_DECK, TIGER, max_iter=6, garrison=3, cp=20)
        obs = result['observed']
        self.assertEqual(obs['german_units_counted'], 4)
        self.assertEqual(obs['cp_gain_per_action'], [8])
        self.assertEqual(obs['net_per_iteration'], [4])
        self.assertTrue(obs['repeatable_within_turn'])
        self.assertIn('可反复行动', result['verdict'])

    def test_with_one_unit_the_loop_is_not_sustainable(self):
        """只有虎王自己时回蓝 2 < 行动费 4 → 净 -2，循环受指挥点约束。"""
        result = self.sim.run(TIGER_DECK, TIGER, max_iter=4, units_on_field=1, cp=20)
        obs = result['observed']
        self.assertEqual(obs['german_units_counted'], 1)
        self.assertFalse(obs['repeatable_within_turn'])
        self.assertIn('不划算', result['verdict'])

    def test_gain_scales_with_army_size(self):
        gains = {}
        for garrison in (3, 5, 7):
            result = self.sim.run(TIGER_DECK, TIGER, max_iter=2, garrison=garrison, cp=30)
            gains[garrison] = result['observed']['cp_gain_per_action'][0]
        self.assertEqual(gains[3], 8)
        self.assertEqual(gains[5], 12)
        self.assertEqual(gains[7], 16)
        self.assertEqual(list(gains.values()), sorted(gains.values()), '部队越多回蓝越多')

    def test_deploy_cost_is_reported(self):
        result = self.sim.run(TIGER_DECK, TIGER, max_iter=2, garrison=4, cp=30)
        self.assertEqual(result['observed']['deploy_cost'], 12)

    def test_rule_sources_and_scope(self):
        result = self.sim.run(TIGER_DECK, TIGER, max_iter=2, garrison=4, cp=30)
        self.assertIn('不产出胜率', result['scope'])
        self.assertIn(result['confidence'], ('规则全部有来源',
                                             '含未确认规则，结论须视为暂定'))


if __name__ == '__main__':
    unittest.main(verbosity=2)
