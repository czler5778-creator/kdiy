"""轮 238 守卫：R51 后半句——特效伤害也吃「对抗 X 时 +N 攻击力」，但打总部不吃、对战伤害不双计。

机制级测试说明（如实）：当前卡池**没有**同时具备「对抗 X 时 +N 攻击力」与「效果伤害」的卡
（全池仅 `252nd_rifles_vet`／`p39_airacobra` 含对抗+伤害，但那是「受到的对战伤害」减伤），
故用真实卡 `2_pounder` 作为**来源单位**调用伤害入口，验证机制；出现组合卡时复用同一入口。
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import damage
import conditional_attack_bonus as cab
from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts, FRONTLINE
from scenario import build_state

POUNDER = '2_pounder'
TANK = 't34_1942'
INFANTRY = '101_infantry_regiment'


class Batch238Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _setup(self, self_front=None, opp_front=None):
        gs = build_state(self.facts, {'self': {'cp': 40, 'slots': 8, 'deck': ['102nd_rifles'] * 12,
                                               'frontline': list(self_front or [])},
                                      'opp': {'cp': 40, 'slots': 8, 'deck': ['102nd_rifles'] * 12,
                                              'frontline': list(opp_front or [])}})
        gs.active = 'self'
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def test_effect_damage_gets_counter_bonus(self):
        gs, actions = self._setup([POUNDER], [TANK])
        source = gs.players['self'].units_on_board()[0]
        tank = gs.players['opp'].units_on_board()[0]
        dealt = damage.damage_unit(actions, tank, 2, source='效果:测试', source_inst=source)
        self.assertEqual(dealt, 3, '特效伤害也 +1（R51 后半句）')
        self.assertTrue(any(row[0] == 'conditional_attack_bonus_effect' for row in gs.log))

    def test_effect_damage_no_bonus_against_other_types(self):
        gs, actions = self._setup([POUNDER], [INFANTRY])
        source = gs.players['self'].units_on_board()[0]
        infantry = gs.players['opp'].units_on_board()[0]
        dealt = damage.damage_unit(actions, infantry, 2, source='效果:测试', source_inst=source)
        self.assertEqual(dealt, 2, '反例：非坦克不吃加成')

    def test_combat_damage_not_double_counted(self):
        gs, actions = self._setup([POUNDER], [TANK])
        source = gs.players['self'].units_on_board()[0]
        tank = gs.players['opp'].units_on_board()[0]
        dealt = damage.damage_unit(actions, tank, 2, source='对战', source_inst=source)
        self.assertEqual(dealt, 2, '对战伤害不在本入口重复加（combat 侧已加）')

    def test_hq_never_gets_bonus(self):
        self.assertEqual(cab.bonus(None, None, None, opponent_is_hq=True), 0,
                         'R51：打总部不吃对抗加成（damage_hq 不接本加成）')
        gs, _ = self._setup([POUNDER], [TANK])
        source = gs.players['self'].units_on_board()[0]
        self.assertEqual(cab.bonus(gs, source, None, opponent_is_hq=True), 0)


if __name__ == '__main__':
    unittest.main(verbosity=2)
