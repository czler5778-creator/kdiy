"""轮 227 守卫：持续静态光环族（运行时 auras.board_auras 已生效，本轮补认账）。"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from facts import CardFacts
from scenario import build_state

FILTERED_INF = '511th_regiment_vet'      # 防御力为 1 的友方步兵具有 +2 攻击力
BRITISH_OTHER = '1st_london_brigade'     # 其他友方英国陆军具有 +2 攻击力
ALL_INF = 'type_92_105mm_field_gun'      # 所有友方步兵具有 +1 攻击力


class Batch227Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.stats = {}

    def _stats(self, aura_card, target_card):
        gs = build_state(self.facts, {'self': {'cp': 40, 'slots': 8, 'deck': ['102nd_rifles'] * 12},
                                      'opp': {'cp': 40, 'slots': 8, 'deck': ['102nd_rifles'] * 12}})
        aura = gs.new_instance(aura_card, 'self', 'support')
        gs.players['self'].support.append(aura)
        unit = gs.new_instance(target_card, 'self', 'support')
        gs.players['self'].support.append(unit)
        return unit.current_stats(gs.facts, gs)

    def test_filtered_infantry_aura(self):
        base = self._stats('102nd_rifles', '102nd_rifles').get('attack')
        boosted = self._stats(FILTERED_INF, '102nd_rifles').get('attack')
        self.assertEqual(boosted, base + 2, '防御力 1 的友方步兵获得 +2 攻击')
        # 反例：非步兵不受该光环影响
        tank = next(cid for cid in sorted(self.facts.catalog.cards)
                    if self.facts.get(cid).get('type') == 'tank')
        tank_base = self._stats(tank, tank).get('attack')
        tank_with = self._stats(FILTERED_INF, tank).get('attack')
        self.assertEqual(tank_with, tank_base, '反例：坦克不受「步兵」光环影响')

    def test_other_british_ground_aura(self):
        british = next(cid for cid in sorted(self.facts.catalog.cards)
                       if self.facts.get(cid).get('type') == 'infantry'
                       and self.facts.get(cid).get('faction') == 'Britain'
                       and cid != BRITISH_OTHER)
        base = self._stats(british, british).get('attack')
        boosted = self._stats(BRITISH_OTHER, british).get('attack')
        self.assertEqual(boosted, base + 2, '其他友方英国陆军 +2 攻击')

    def test_all_infantry_aura(self):
        base = self._stats('102nd_rifles', '102nd_rifles').get('attack')
        boosted = self._stats(ALL_INF, '102nd_rifles').get('attack')
        self.assertEqual(boosted, base + 1, '所有友方步兵 +1 攻击')


if __name__ == '__main__':
    unittest.main(verbosity=2)
