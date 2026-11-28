"""轮 195 守卫：44th_silesia 计数抽牌修正 ＋ 132nd_omsk 编译通道认账。"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state
import combat_keywords
import card_rule_channels

DRAW = '44th_silesia'
BUFF = '132nd_omsk'
PLAIN = '101_infantry_regiment'


def _qualifying_unit(facts):
    for card_id in sorted(facts.catalog.cards):
        row = facts.get(card_id)
        if row.get('type') in ('infantry', 'tank', 'artillery', 'fighter', 'bomber'):
            count = sum(1 for attr in (row.get('attributes') or ())
                        if combat_keywords.base_attribute(attr) in combat_keywords.KEYWORDS)
            if count >= 2:
                return card_id
    return None


class Batch195Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.qualifying = _qualifying_unit(cls.facts)

    def _setup(self, hand=(), support_self=()):
        gs = build_state(self.facts, {'self': {'cp': 40, 'slots': 12,
                                               'deck': ['102nd_rifles'] * 12,
                                               'hand': list(hand), 'support': list(support_self)},
                                      'opp': {'cp': 40, 'slots': 12,
                                              'deck': ['102nd_rifles'] * 12}})
        gs.active = 'self'
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def _deploy(self, actions, gs, card_id):
        inst = gs.new_instance(card_id, 'self', 'hand')
        gs.players['self'].hand.append(inst)
        result = actions.deploy('self', inst)
        actions.drain_events(result.get('event'))
        records = [row for row in (getattr(gs, 'deploy_triggers', None) or [])
                   if row.get('template') == 'deploy_draw_by_keyword_units']
        return inst, result, (records[-1]['result'] if records else None)

    def test_132nd_channel_credited(self):
        from effect_lang import compile_effect
        row = self.facts.get(BUFF)
        text = (row.get('effect') or '').strip()
        self.assertIsNone(compile_effect(text, row.get('type')),
                          '整句编译不出（既有专项计划派发）')
        hit = card_rule_channels.recognized(text, row.get('type'))
        self.assertIsNotNone(hit)
        self.assertEqual(hit['channel'], 'deploy_special_plan')

    def test_silesia_draws_per_qualifying_unit(self):
        self.assertTrue(self.qualifying)
        gs, actions = self._setup(hand=[DRAW], support_self=[self.qualifying, self.qualifying])
        before = len(gs.players['self'].hand)
        inst, result, applied = self._deploy(actions, gs, DRAW)
        self.assertTrue(result.get('ok'), result)
        self.assertIsNotNone(applied, '应由 deploy_draw_by_keyword_units 计划派发')
        qual_count = sum(1 for u in gs.players['self'].units_on_board()
                         if combat_keywords.count(self.facts, u) >= 2)
        self.assertEqual(applied['applied'], qual_count, '抽牌数＝达标单位数（含自身）')
        self.assertGreaterEqual(len(gs.players['self'].hand), before - 1 + qual_count)

    def test_silesia_does_not_draw_unconditionally_one(self):
        # 回归：旧实现固定抽 1（错）；现在至少按计数（自身达标 ⇒ 1 也合法，须用"多个达标"对照）
        self.assertTrue(self.qualifying)
        gs, actions = self._setup(hand=[DRAW],
                                  support_self=[self.qualifying, self.qualifying, self.qualifying])
        inst, result, applied = self._deploy(actions, gs, DRAW)
        self.assertTrue(result.get('ok'), result)
        qual_count = sum(1 for u in gs.players['self'].units_on_board()
                         if combat_keywords.count(self.facts, u) >= 2)
        self.assertGreaterEqual(qual_count, 3)
        self.assertEqual(applied['applied'], qual_count, '多个达标 ⇒ 抽多张（不是固定 1）')


if __name__ == '__main__':
    unittest.main(verbosity=2)
