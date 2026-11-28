"""轮 234 守卫：相位条件自光环（友方/敌方回合中，具有 +N 攻击力）。"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from facts import CardFacts
from scenario import build_state

ENEMY_TURN_CARD = 'seaforth_highlanders'   # 敌方回合中，具有 +3 攻击力
OWN_TURN_CARD = 'type_1_chihe'             # 友方回合中，具有 +4 攻击力


class Batch234Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _attack(self, card, active):
        gs = build_state(self.facts, {'self': {'cp': 40, 'slots': 8, 'deck': ['102nd_rifles'] * 12},
                                      'opp': {'cp': 40, 'slots': 8, 'deck': ['102nd_rifles'] * 12}})
        unit = gs.new_instance(card, 'self', 'support')
        gs.players['self'].support[0] = unit
        unit.zone = 'support'
        gs.active = active
        return unit.current_stats(gs.facts, gs).get('attack')

    def test_enemy_turn_bonus(self):
        own = self._attack(ENEMY_TURN_CARD, 'self')
        enemy = self._attack(ENEMY_TURN_CARD, 'opp')
        self.assertEqual(enemy, own + 3, '敌方回合中 +3 攻击力')
        self.assertEqual(own, self._attack(ENEMY_TURN_CARD, 'self'), '反例：友方回合无加成')

    def test_own_turn_bonus(self):
        own = self._attack(OWN_TURN_CARD, 'self')
        enemy = self._attack(OWN_TURN_CARD, 'opp')
        self.assertEqual(own, enemy + 4, '友方回合中 +4 攻击力')
        self.assertEqual(enemy, self._attack(OWN_TURN_CARD, 'opp'), '反例：敌方回合无加成')


if __name__ == '__main__':
    unittest.main(verbosity=2)
