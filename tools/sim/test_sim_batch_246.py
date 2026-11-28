"""轮 246 守卫：`pzl_p_7`「敌方单位移至前线时，本单位撤退。」（本体从句 fallback）。

R41：被动触发不选靶——「本单位」回指观察者自己，不得把被移动的敌方单位当目标。
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts, FRONTLINE
from scenario import build_state
from movement import Movement

OBSERVER = 'pzl_p_7'
ENEMY_UNIT = '102nd_rifles'


class Batch246Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _setup(self):
        gs = build_state(self.facts, {'self': {'slots': 12, 'cp': 30, 'support': [OBSERVER]},
                                      'opp': {'slots': 12, 'cp': 30, 'support': [ENEMY_UNIT]}})
        gs.active = 'self'
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def _move(self, gs, actions, side, unit):
        return Movement(actions).move(side, unit, FRONTLINE, index=None, as_action=False)

    def test_enemy_move_makes_observer_retreat(self):
        gs, actions = self._setup()
        observer = gs.players['self'].units_on_board()[0]
        enemy = gs.players['opp'].units_on_board()[0]
        result = self._move(gs, actions, 'opp', enemy)
        self.assertTrue(result.get('ok'), result)
        self.assertEqual(enemy.zone, FRONTLINE)
        self.assertNotEqual(observer.zone, 'support', '敌方移至前线 ⇒ 本单位撤退（离开支援阵线）')
        records = getattr(gs, 'move_observer_triggers', None) or []
        self.assertTrue(any(r.get('template') == 'retreat_self' for r in records), records)

    def test_friendly_move_does_not_trigger(self):
        gs, actions = self._setup()
        friendly = gs.new_instance(ENEMY_UNIT, 'self', 'support')
        gs.players['self'].place(friendly, 'support', 1)
        observer = gs.players['self'].units_on_board()[0]
        self._move(gs, actions, 'self', friendly)
        self.assertEqual(observer.zone, 'support', '反例：友方移动不触发「敌方单位移至前线时」')

    def test_fragment_template_is_self_referential(self):
        import effect_lang
        compiled = effect_lang.compile_effect('本单位撤退。', 'order')
        self.assertIsNotNone(compiled)
        self.assertEqual(compiled['name'], 'retreat_self')
        self.assertTrue(compiled.get('self_instance'), '「本单位」必须回指观察者自身（R41）')


if __name__ == '__main__':
    unittest.main(verbosity=2)
