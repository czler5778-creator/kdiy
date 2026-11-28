"""轮 190 守卫：blockade（卡组顶海军⇒AOE 3）／kv1s（按目标自身词条数加成）。"""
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
import combat_keywords

BLOCKADE = 'blockade'
KV1S = 'kv1s'
PLAIN = '101_infantry_regiment'


def _unit_with_keywords(facts, minimum=1):
    for card_id in sorted(facts.catalog.cards):
        row = facts.get(card_id)
        if row.get('type') not in ('infantry', 'tank', 'artillery', 'fighter', 'bomber'):
            continue
        attrs = list(row.get('attributes') or ())
        count = sum(1 for attr in attrs
                    if combat_keywords.base_attribute(attr) in combat_keywords.KEYWORDS)
        if count >= minimum:
            return card_id, count
    return None, 0


class Batch190Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.naval_card = next(cid for cid in sorted(cls.facts.catalog.cards)
                              if naval_rules.is_naval_card(cls.facts, cid))
        cls.plain_card = next(cid for cid in sorted(cls.facts.catalog.cards)
                              if cls.facts.get(cid).get('type') == 'infantry'
                              and not naval_rules.is_naval_card(cls.facts, cid))
        cls.keyword_unit, cls.keyword_count = _unit_with_keywords(cls.facts, 1)

    def _setup(self, hand=(), support_self=(), support_opp=()):
        gs = build_state(self.facts, {'self': {'cp': 30, 'slots': 12,
                                               'deck': ['102nd_rifles'] * 8,
                                               'hand': list(hand), 'support': list(support_self)},
                                      'opp': {'cp': 30, 'slots': 12,
                                              'deck': ['102nd_rifles'] * 8,
                                              'support': list(support_opp)}})
        gs.active = 'self'
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def _set_deck_top(self, gs, card_id):
        inst = gs.new_instance(card_id, 'self', 'deck')
        gs.players['self'].deck.insert(0, inst)
        return inst

    def test_bindings(self):
        row = self.facts.get(BLOCKADE)
        compiled = compile_effect((row.get('effect') or '').strip(), row.get('type'))
        # 轮 190：blockade 由**既有** `aoe_damage_all` ＋ `naval_condition_clause` 条件尾承担（不再新增重复模板）
        self.assertEqual(compiled['name'], 'aoe_damage_all')
        row = self.facts.get(KV1S)
        text = (row.get('effect') or '').strip()
        self.assertIsNone(compile_effect(text, row.get('type')))
        hit = card_rule_channels.recognized(text, row.get('type'))
        self.assertEqual(hit['channel'], 'keyword_scaling_aura')

    def test_blockade_deals_three_when_deck_top_naval(self):
        gs, actions = self._setup(hand=[BLOCKADE], support_opp=[PLAIN])
        self._set_deck_top(gs, self.naval_card)
        enemy = next(i for i in gs.players['opp'].units_on_board() if i.card_id == PLAIN)
        result = actions.play_order('self', gs.players['self'].hand[0])
        actions.drain_events()
        self.assertTrue(result['ok'], result)
        naval = result['naval_condition']
        self.assertTrue(naval['active'], '卡组顶是海军牌 ⇒ 条件成立（%s）' % naval)
        self.assertEqual(enemy.damage, 3)

    def test_blockade_deals_two_otherwise(self):
        gs, actions = self._setup(hand=[BLOCKADE], support_opp=[PLAIN])
        self._set_deck_top(gs, self.plain_card)
        enemy = next(i for i in gs.players['opp'].units_on_board() if i.card_id == PLAIN)
        result = actions.play_order('self', gs.players['self'].hand[0])
        actions.drain_events()
        self.assertTrue(result['ok'], result)
        self.assertFalse(result['naval_condition']['active'], '卡组顶非海军 ⇒ 条件不成立')
        self.assertEqual(enemy.damage, 2, '反例：非海军顶 ⇒ 2 点')

    def test_kv1s_buffs_other_units_by_their_keywords(self):
        self.assertTrue(self.keyword_unit, '卡池应有带对战词条的单位')
        gs, actions = self._setup(support_self=[KV1S, self.keyword_unit])
        unit = next(i for i in gs.players['self'].units_on_board() if i.card_id == self.keyword_unit)
        base = int(self.facts.get(self.keyword_unit).get('attack') or 0)
        expected = base + self.keyword_count
        self.assertEqual(unit.current_stats(self.facts, gs)['attack'], expected,
                         '每 1 个对战词条 +1（%d 个）' % self.keyword_count)
        # 反例：kv1s 自身不获得（"其他"友方）
        kv = next(i for i in gs.players['self'].units_on_board() if i.card_id == KV1S)
        self.assertEqual(kv.current_stats(self.facts, gs)['attack'],
                         int(self.facts.get(KV1S).get('attack') or 0))


    def test_uss_fitch_upgrades_buff_when_deck_top_naval(self):
        gs, actions = self._setup(hand=['uss_fitch'], support_self=[PLAIN])
        friendly = next(i for i in gs.players['self'].units_on_board() if i.card_id == PLAIN)
        base_atk = friendly.current_stats(self.facts, gs)['attack']
        base_def = friendly.current_stats(self.facts, gs)['defense']
        self._set_deck_top(gs, self.naval_card)
        result = actions.play_order('self', gs.players['self'].hand[0])
        actions.drain_events()
        self.assertTrue(result['ok'], result)
        stats = friendly.current_stats(self.facts, gs)
        self.assertEqual(stats['attack'], base_atk + 2, '海军顶 => 改为 +2+2')
        self.assertEqual(stats['defense'], base_def + 2)

    def test_u16_draws_only_with_naval_top(self):
        gs, actions = self._setup(hand=['u16'], support_opp=[PLAIN])
        self._set_deck_top(gs, self.plain_card)
        hand_before = len(gs.players['self'].hand)
        target = next(i for i in gs.players['opp'].units_on_board() if i.card_id == PLAIN)
        result = actions.play_order('self', gs.players['self'].hand[0], target=target)
        actions.drain_events()
        self.assertTrue(result['ok'], result)
        self.assertFalse(result['naval_condition']['active'], '反例：非海军顶 => 不抽牌')
        self.assertEqual(len(gs.players['self'].hand), hand_before - 1)
        gs2, actions2 = self._setup(hand=['u16'], support_opp=[PLAIN])
        self._set_deck_top(gs2, self.naval_card)
        target2 = next(i for i in gs2.players['opp'].units_on_board() if i.card_id == PLAIN)
        result2 = actions2.play_order('self', gs2.players['self'].hand[0], target=target2)
        actions2.drain_events()
        self.assertTrue(result2['ok'], result2)
        self.assertTrue(result2['naval_condition']['active'], '海军顶 => 抽 1 张')
        self.assertEqual(len(gs2.players['self'].hand), 1)


if __name__ == '__main__':
    unittest.main(verbosity=2)
