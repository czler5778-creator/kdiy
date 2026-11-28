"""轮 233 守卫：击杀触发授予关键词（204th_guards「本单位对战并消灭 1 个单位后，获得冲击」）。

修正点：`event_hooks.KILL_CLAUSE_RE` 与回执侧同形正则此前只认「（攻击并）消灭」，不认「对战并消灭」
⇒ 击杀后 `on_unit_killed` 直接 return []，授予关键词静默不执行（12 张卡受影响）。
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

KILL_GRANT = '204th_guards'
LETHAL = '102nd_rifles'      # 防御 1
SURVIVOR = '101_infantry_regiment'


class Batch233Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _attack(self, target_card):
        gs = build_state(self.facts, {'self': {'cp': 40, 'slots': 8, 'deck': ['102nd_rifles'] * 12,
                                               'support': [KILL_GRANT]},
                                      'opp': {'cp': 40, 'slots': 8, 'deck': ['102nd_rifles'] * 12,
                                              'support': [target_card]}})
        gs.active = 'self'
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        unit = next(u for u in gs.players['self'].units_on_board() if u.card_id == KILL_GRANT)
        gs.players['self'].support.remove(unit)
        gs.players['self'].frontline[0] = unit
        unit.zone = FRONTLINE
        unit.deployed_turn = -1
        target = gs.players['opp'].units_on_board()[0]
        result = Combat(actions).attack('self', unit, target=target)
        return gs, unit, target, result

    def test_kill_grants_shock(self):
        gs, unit, target, result = self._attack(LETHAL)
        self.assertTrue(result.get('ok'), result)
        self.assertEqual(target.zone, 'discard', '目标应被消灭')
        self.assertIn('shock', getattr(unit, 'granted_keywords', set()) or set(),
                      '击杀后应获得冲击')
        triggers = [e.get('template') for e in (getattr(gs, 'kill_clause_triggers', None) or [])]
        self.assertIn('grant_keyword', triggers)

    def test_no_kill_no_grant(self):
        gs, unit, target, result = self._attack(SURVIVOR)
        self.assertTrue(result.get('ok'), result)
        self.assertNotEqual(target.zone, 'discard', '反例：目标未死')
        self.assertNotIn('shock', getattr(unit, 'granted_keywords', set()) or set(),
                         '未击杀 ⇒ 不应获得冲击')
        self.assertEqual(getattr(gs, 'kill_clause_triggers', None) or [], [],
                         '未击杀 ⇒ 不应有击杀触发记录')


if __name__ == '__main__':
    unittest.main(verbosity=2)
