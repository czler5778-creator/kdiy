"""轮 186 守卫：22nd_marines_vet（卡组顶海军⇒双倍）／lovat_scouts（卡组顶算海军）／imperial_decree（下个伤害指令+1）。"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts, SUPPORT
from scenario import build_state
from effect_lang import compile_effect
import card_rule_channels
import naval_rules
import passives
from damage import damage_unit
from combat import Combat

MARINES = '22nd_marines_vet'
LOVAT = 'lovat_scouts'
DECREE = 'imperial_decree'
ATTACKER = '101_infantry_regiment'


class Batch186Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.naval_card = next(cid for cid in sorted(cls.facts.catalog.cards)
                              if naval_rules.is_naval_card(cls.facts, cid))
        cls.plain_card = next(cid for cid in sorted(cls.facts.catalog.cards)
                              if cls.facts.get(cid).get('type') == 'infantry'
                              and not naval_rules.is_naval_card(cls.facts, cid))

    def _setup(self, hand=(), support_self=(), deck=None, opp_support=()):
        gs = build_state(self.facts, {'self': {'cp': 30, 'slots': 12,
                                               'deck': list(deck or ['102nd_rifles'] * 8),
                                               'hand': list(hand), 'support': list(support_self)},
                                      'opp': {'cp': 30, 'slots': 12,
                                              'deck': ['102nd_rifles'] * 8,
                                              'support': list(opp_support)}})
        gs.active = 'self'
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def test_bindings(self):
        row = self.facts.get(MARINES)
        compiled = compile_effect((row.get('effect') or '').strip(), row.get('type'))
        self.assertEqual(compiled['name'], 'double_damage_conditional')
        self.assertEqual(compiled['condition'], {'kind': 'deck_top_naval'})

        row = self.facts.get(LOVAT)
        text = (row.get('effect') or '').strip()
        self.assertIsNone(compile_effect(text, row.get('type')))
        hit = card_rule_channels.recognized(text, row.get('type'))
        self.assertEqual(hit['channel'], 'deck_top_naval_grant')

        row = self.facts.get(DECREE)
        self.assertEqual(compile_effect((row.get('effect') or '').strip(), row.get('type'))['name'],
                         'next_damage_order_bonus')

    def _attack(self, deck):
        gs = build_state(self.facts, {'self': {'cp': 20, 'slots': 12,
                                               'frontline': [MARINES], 'deck': list(deck)},
                                      'opp': {'cp': 20, 'frontline': [ATTACKER]}})
        # build_state 会洗切 ⇒ 显式把选定的牌插到卡组顶（按牌文控制「卡组顶是海军牌」条件）
        top_inst = gs.new_instance(deck[0], 'self', 'deck')
        gs.players['self'].deck.insert(0, top_inst)
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        attacker = gs.players['self'].units_on_board()[0]
        target = gs.players['opp'].frontline[0]
        result = Combat(actions).attack('self', attacker, target=target)
        return result, attacker.current_stats(self.facts, gs)['attack']

    def test_marines_double_when_deck_top_naval(self):
        doubled, base = self._attack([self.naval_card] + [self.plain_card] * 7)
        self.assertEqual(doubled['damage_dealt'], base * 2, '卡组顶是海军牌 ⇒ 双倍')
        self.assertTrue(any(step.get('template') == 'double_damage_conditional'
                            for step in doubled['attacker_passive_steps']))
        plain, base2 = self._attack([self.plain_card] * 8)
        self.assertEqual(plain['damage_dealt'], base2, '反例：卡组顶非海军 ⇒ 不翻倍')
        self.assertEqual(plain['attacker_passive_steps'], [])

    def test_lovat_marks_deck_top_naval_and_removal_clears(self):
        gs, _actions = self._setup(support_self=[LOVAT])
        self.assertTrue(naval_rules.deck_top_is_naval(gs, 'self')[0], 'lovat 在场 ⇒ 卡组顶算海军')
        gs2, _ = self._setup(support_self=[])
        self.assertFalse(naval_rules.deck_top_is_naval(gs2, 'self')[0], '反例：不在场 ⇒ 不算海军')

    def test_imperial_decree_adds_one_to_next_damage_order(self):
        gs, actions = self._setup(hand=[DECREE], opp_support=[ATTACKER])
        target = next(i for i in gs.players['opp'].units_on_board())
        result = actions.play_order('self', gs.players['self'].hand[0])
        actions.drain_events()
        self.assertTrue(result['ok'], result)
        gs.resolving_order_side = 'self'
        try:
            first = damage_unit(actions, target, 1, source='指令')
            second = damage_unit(actions, target, 1, source='指令')
        finally:
            gs.resolving_order_side = None
        self.assertEqual(first, 2, '下个伤害指令首段 +1')
        self.assertEqual(second, 1, '同一指令后续段不再加（一次性）')
        # 反例：没打出 decree 时 1 点就是 1 点
        gs2, actions2 = self._setup(opp_support=[ATTACKER])
        target2 = next(i for i in gs2.players['opp'].units_on_board())
        gs2.resolving_order_side = 'self'
        try:
            plain = damage_unit(actions2, target2, 1, source='指令')
        finally:
            gs2.resolving_order_side = None
        self.assertEqual(plain, 1)


if __name__ == '__main__':
    unittest.main(verbosity=2)
