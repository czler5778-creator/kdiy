"""轮 231 守卫：相邻光环（同阵线相邻格 +N 攻击力；不相邻/不同类型不受）。"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from facts import CardFacts
from scenario import build_state

ENGINEERS = '10th_engineers_battalion'   # 相邻陆军 +2 攻击力
SD_KFZ = 'sd_kfz_222'                    # 相邻陆军 +1 攻击力
GROUND = '10_5_cm_lefh'                  # 炮兵（陆军）
AIR = 'b17f'                             # 轰炸机（非陆军）


class Batch231Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _attack(self, source_card, source_index, target_index, target_card=GROUND):
        gs = build_state(self.facts, {'self': {'cp': 40, 'slots': 8, 'deck': ['102nd_rifles'] * 12},
                                      'opp': {'cp': 40, 'slots': 8, 'deck': ['102nd_rifles'] * 12}})
        lane = gs.players['self'].support
        lane[source_index] = gs.new_instance(source_card, 'self', 'support')
        unit = gs.new_instance(target_card, 'self', 'support')
        lane[target_index] = unit
        unit.zone = 'support'
        return unit.current_stats(gs.facts, gs).get('attack')

    def test_engineers_adjacent_plus_two(self):
        base = self._attack('102nd_rifles', 3, 1)
        self.assertEqual(self._attack(ENGINEERS, 1, 2), base + 2, '相邻陆军 +2 攻击力')

    def test_engineers_far_no_bonus(self):
        base = self._attack('102nd_rifles', 3, 1)
        self.assertEqual(self._attack(ENGINEERS, 3, 0), base, '不相邻 ⇒ 无加成')

    def test_sd_kfz_adjacent_plus_one(self):
        base = self._attack('102nd_rifles', 3, 1)
        self.assertEqual(self._attack(SD_KFZ, 1, 2), base + 1, '相邻陆军 +1 攻击力')

    def test_air_not_affected_by_ground_aura(self):
        air_base = self._attack('102nd_rifles', 3, 1, AIR)
        air_with = self._attack(ENGINEERS, 1, 2, AIR)
        self.assertEqual(air_with, air_base, '反例：空军不属于「陆军」⇒ 不受相邻光环')


if __name__ == '__main__':
    unittest.main(verbosity=2)
