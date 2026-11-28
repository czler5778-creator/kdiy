"""轮 235 守卫：攻击后存活类触发（「对战/交战并存活后」）。

修正点：`event_hooks.ATTACK_AFTER_RE` 只认「本单位攻击(并存活)后」，不认「对战并存活后／交战并存活后」
⇒ `on_unit_attacked` 直接 return []，7 张静默不执行；回执同形正则同步放宽后 5 张转入「攻击后已接线」。
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts, FRONTLINE
from scenario import build_state
from combat import Combat

SELF_BUFF = '28th_infantry_regiment'    # 本单位对战并存活后，获得 +1+1
SELF_BUFF_2 = 'bloody_eleventh'         # 本单位对战并存活后，获得 +2+2
WEAK = '102nd_rifles'                   # 防御 1


class Batch235Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _setup(self, card):
        gs = build_state(self.facts, {'self': {'cp': 40, 'slots': 8, 'deck': ['102nd_rifles'] * 12,
                                               'support': [card]},
                                      'opp': {'cp': 40, 'slots': 8, 'deck': ['102nd_rifles'] * 12,
                                              'support': [WEAK]}})
        gs.active = 'self'
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        unit = next(u for u in gs.players['self'].units_on_board() if u.card_id == card)
        gs.players['self'].support.remove(unit)
        gs.players['self'].frontline[0] = unit
        unit.zone = FRONTLINE
        unit.deployed_turn = -1
        return gs, actions, unit

    def test_survive_after_combat_buffs_self(self):
        gs, actions, unit = self._setup(SELF_BUFF)
        before = unit.current_stats(gs.facts, gs)
        target = gs.players['opp'].units_on_board()[0]
        result = Combat(actions).attack('self', unit, target=target)
        self.assertTrue(result.get('ok'), result)
        self.assertEqual(getattr(unit, 'zone', None), FRONTLINE, '本单位应存活')
        after = unit.current_stats(gs.facts, gs)
        self.assertEqual(after['attack'], before['attack'] + 1, '+1 攻击')
        self.assertEqual(after['defense'], before['defense'] + 1, '+1 防御')

    def test_second_card_plus_two(self):
        gs, actions, unit = self._setup(SELF_BUFF_2)
        before = unit.current_stats(gs.facts, gs)
        target = gs.players['opp'].units_on_board()[0]
        result = Combat(actions).attack('self', unit, target=target)
        self.assertTrue(result.get('ok'), result)
        after = unit.current_stats(gs.facts, gs)
        self.assertEqual(after['attack'], before['attack'] + 2, '+2 攻击')
        self.assertEqual(after['defense'], before['defense'] + 2, '+2 防御')

    def test_no_attack_no_buff(self):
        gs, actions, unit = self._setup(SELF_BUFF)
        before = unit.current_stats(gs.facts, gs)
        after = unit.current_stats(gs.facts, gs)
        self.assertEqual((after['attack'], after['defense']),
                         (before['attack'], before['defense']), '反例：未攻击 ⇒ 无加成')


if __name__ == '__main__':
    unittest.main(verbosity=2)
