"""W-07 召唤 2 张：272nd_guards／expeditionary_corps（轮 348）。

修复点：「加入牌库/手牌/弃牌堆/敌方卡组」不是召唤单位到场，不再被召唤守卫当成"召唤未接入"。
"""
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "sim"))

import machine_turn_support as mts  # noqa: E402
from actions import Actions  # noqa: E402
from damage import destroy_unit  # noqa: E402
from facts import CardFacts  # noqa: E402
from scenario import build_state  # noqa: E402
from triggers import RuleRegistry  # noqa: E402


class SummonBatchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _sim(self, hand=(), support=(), opp_support=(), deck=('102nd_rifles',)):
        gs = build_state(self.facts, {
            'self': {'cp': 20, 'slots': 10, 'hand': list(hand), 'support': list(support),
                     'deck': list(deck) * 3},
            'opp': {'cp': 20, 'slots': 10, 'support': list(opp_support),
                    'deck': ['101_infantry_regiment'] * 3}})
        gs.active = 'self'
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def test_both_cards_are_supported(self):
        for card_id in ('272nd_guards', 'expeditionary_corps'):
            with self.subTest(card=card_id):
                self.assertTrue(mts.supported_turn_card(self.facts, card_id))
                self.assertNotIn('召唤未接入', mts.turn_card_verdict(self.facts, card_id)[1])

    def test_expeditionary_corps_adds_resistance_to_enemy_deck(self):
        gs, actions = self._sim(hand=['expeditionary_corps'])
        before = len(gs.players['opp'].deck)
        result = actions.deploy('self', gs.players['self'].hand[0])
        actions.drain_events(result.get('event'))
        self.assertTrue(result.get('ok'), result)
        self.assertEqual(len(gs.players['opp'].deck), before + 1, "敌方牌库 +1 张")
        self.assertEqual(gs.players['opp'].deck[-1].card_id, 'resistance_b',
                         "「抵抗」加入牌库底（沿用既有口径：不洗切）")

    def test_272nd_guards_deathrattle_summons_is2(self):
        gs, actions = self._sim(support=['272nd_guards'])
        unit = next(u for u in gs.players['self'].units_on_board()
                    if u.card_id == '272nd_guards')
        destroy_unit(actions, unit, reason='test')
        summoned = [u.card_id for u in gs.players['self'].units_on_board()]
        self.assertIn('iosef_stalin_ii', summoned, "亡计：将 1 个“IS-2”加入支援阵线")

    def test_deck_insertion_is_not_treated_as_spawn(self):
        self.assertIsNone(mts._spawned_unsupported(self.facts, '将 1 张“抵抗”加入敌方卡组。'))
        self.assertIsNone(mts._spawned_unsupported(self.facts, '将 2 张“抵抗”加入手中。'))
        # 真实召唤仍会被检查：
        #  · 名字不在卡池 ⇒ 不猜，返回 None；
        #  · 已支持单位（IS-2）⇒ None；
        # 轮 350（W-01）：不支持单位已清零，'加入支援阵线且目标未支持'的反例不再存在。
        self.assertIsNone(mts._spawned_unsupported(
            self.facts, '将 1 个“不存在的单位”加入支援阵线。'))
        self.assertIsNone(mts._spawned_unsupported(
            self.facts, '将 1 个“%s”加入支援阵线。' % self.facts.get('iosef_stalin_ii')['name']))


if __name__ == '__main__':
    unittest.main(verbosity=2)
