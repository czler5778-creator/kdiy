"""轮 198 守卫：304_panzergrenadier（条件 +2+2）＋ 7th_brigade（部署句弃最左侧手牌）。"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state
import damage

BUFF = '304_panzergrenadier'
SEVENTH = '7th_brigade'
FILLER = '101_infantry_regiment'


class Batch198Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _setup(self, hand=()):
        gs = build_state(self.facts, {'self': {'cp': 40, 'slots': 6,
                                               'deck': ['102nd_rifles'] * 12, 'hand': list(hand)},
                                      'opp': {'cp': 40, 'slots': 6,
                                              'deck': ['102nd_rifles'] * 12}})
        gs.active = 'self'
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def _deploy_hand(self, actions, gs, index=0):
        inst = gs.players['self'].hand[index]
        result = actions.deploy('self', inst)
        actions.drain_events(result.get('event'))
        return inst, result

    def test_panzergrenadier_buffs_after_enemy_hq_damage(self):
        gs, actions = self._setup(hand=[BUFF])
        damage.damage_hq(actions, 'opp', 2, source='测试')
        inst, result = self._deploy_hand(actions, gs)
        self.assertTrue(result.get('ok'), result)
        base = int(self.facts.get(BUFF).get('attack'))
        self.assertEqual(inst.current_stats(self.facts, gs)['attack'], base + 2,
                         '此前敌方总部受过伤 ⇒ +2+2')
        records = [row for row in (getattr(gs, 'deploy_triggers', None) or [])
                   if row.get('template') == 'deploy_buff_if_enemy_hq_damaged']
        self.assertTrue(records)
        self.assertEqual(records[-1]['result']['applied'], 2)

    def test_panzergrenadier_no_buff_without_hq_damage(self):
        gs, actions = self._setup(hand=[BUFF])
        inst, result = self._deploy_hand(actions, gs)
        self.assertTrue(result.get('ok'), result)
        base = int(self.facts.get(BUFF).get('attack'))
        self.assertEqual(inst.current_stats(self.facts, gs)['attack'], base,
                         '反例：此前敌方总部未受伤 ⇒ 零加成')
        records = [row for row in (getattr(gs, 'deploy_triggers', None) or [])
                   if row.get('template') == 'deploy_buff_if_enemy_hq_damaged']
        self.assertEqual(records[-1]['result']['applied'], 0)

    def test_seventh_brigade_discards_leftmost_hand(self):
        gs, actions = self._setup(hand=[SEVENTH, FILLER])
        inst, result = self._deploy_hand(actions, gs)
        self.assertTrue(result.get('ok'), result)
        remaining = [c.card_id for c in gs.players['self'].hand]
        self.assertNotIn(FILLER, remaining, '其余最左侧手牌应被弃掉')
        self.assertEqual([c.card_id for c in gs.players['self'].discard].count(FILLER), 1,
                         '弃掉的牌进入弃牌堆')

    def test_seventh_brigade_empty_hand_no_crash(self):
        gs, actions = self._setup(hand=[SEVENTH])
        inst, result = self._deploy_hand(actions, gs)
        self.assertTrue(result.get('ok'), result)
        self.assertEqual(len(gs.players['self'].hand), 0, '反例：没有手牌 ⇒ 零动作不报错')

    def test_deploy_rule_chain_order(self):
        import card_rules
        names = [type(rule).__name__ for rule in card_rules.rules_for_variant()['deploy']]
        self.assertLess(names.index('DeployTailDiscardLeftmostRule'),
                        names.index('DeployEffectRule'),
                        '窄规则必须在通用执行器之前（互斥让位）')


if __name__ == '__main__':
    unittest.main(verbosity=2)
