"""轮 206 守卫：部署条件分支（bf_109e7_trop／spitfire_mk_iia）。"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state
import combat_keywords

BF = 'bf_109e7_trop'
SPIT = 'spitfire_mk_iia'
TANK = '101st_airborne'
INFANTRY = '101_infantry_regiment'


class Batch206Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        facts = CardFacts()
        cls.facts = facts
        # 找一个坦克/步兵卡 id（按类型取）
        def first_of(kind):
            for cid in sorted(facts.catalog.cards):
                if facts.get(cid).get('type') == kind:
                    return cid
            return None
        cls.tank = first_of('tank')
        cls.infantry = first_of('infantry')
        cls.enemy_fighter = first_of('fighter')

    def _setup(self, hand, support_self=(), support_opp=(), cp=40):
        gs = build_state(self.facts, {'self': {'cp': cp, 'slots': 8, 'deck': ['102nd_rifles'] * 12,
                                               'hand': list(hand), 'support': list(support_self)},
                                      'opp': {'cp': cp, 'slots': 8, 'deck': ['102nd_rifles'] * 12,
                                              'support': list(support_opp)}})
        gs.active = 'self'
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def _deploy(self, actions, gs):
        inst = gs.players['self'].hand[0]
        result = actions.deploy('self', inst)
        actions.drain_events(result.get('event'))
        records = [row for row in (getattr(gs, 'deploy_triggers', None) or [])
                   if (row.get('template') or '').startswith('deploy_branch_')]
        return inst, result, (records[-1]['result'] if records else None)

    def test_bf_tank_only_plus_one(self):
        gs, actions = self._setup([BF], support_self=[self.tank])
        inst, result, applied = self._deploy(actions, gs)
        self.assertTrue(result.get('ok'), result)
        self.assertIsNotNone(applied, '应由窄规则执行分支')
        self.assertEqual(applied['bonus'], 1, '只有坦克 ⇒ +1+1')

    def test_bf_tank_and_infantry_plus_three(self):
        gs, actions = self._setup([BF], support_self=[self.tank, self.infantry])
        inst, result, applied = self._deploy(actions, gs)
        self.assertTrue(result.get('ok'), result)
        self.assertEqual(applied['bonus'], 3, '两者都有 ⇒ 改为 +3+3')

    def test_bf_neither_zero(self):
        gs, actions = self._setup([BF])
        inst, result, applied = self._deploy(actions, gs)
        self.assertTrue(result.get('ok'), result)
        self.assertEqual(applied['bonus'], 0, '反例：都没有 ⇒ 零加成')

    def test_spitfire_buffs_with_enemy_air(self):
        gs, actions = self._setup([SPIT], support_opp=[self.enemy_fighter])
        inst, result, applied = self._deploy(actions, gs)
        self.assertTrue(result.get('ok'), result)
        self.assertEqual(applied['branch'], 'buff', '有敌方空军 ⇒ +2+2')
        self.assertEqual(applied['bonus'], 2)

    def test_spitfire_fury_without_enemy_air(self):
        gs, actions = self._setup([SPIT])
        inst, result, applied = self._deploy(actions, gs)
        self.assertTrue(result.get('ok'), result)
        self.assertEqual(applied['branch'], 'fury', '否则 ⇒ 获得奋战（fury）')
        self.assertTrue(combat_keywords.has_keyword(self.facts, inst, 'fury'),
                        '奋战＝fury（R42）')


if __name__ == '__main__':
    unittest.main(verbosity=2)
