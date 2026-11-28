"""`the_tide_turns`（goal 轮 90）：「将所有手牌洗入卡组，抽取等量卡牌。
对所有单位造成等同于洗入的海军牌数的伤害。」此前**整卡编译为 None**（打不出），本轮新增专项模板。

证明：①整卡编译到新模板；②海军牌数＝洗手牌**之前**手里的海军牌数（`naval_rules` 判定）；
③洗入张数＝手牌数−正在打出的这张、并抽回**等量**；④伤害对**双方所有单位**生效；
⑤海军牌数 0 时**零伤害**（反例）；⑥同种子一致。
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state
from effect_lang import compile_effect

CARD = 'the_tide_turns'
TEXT = '将所有手牌洗入卡组，抽取等量卡牌。对所有单位造成等同于洗入的海军牌数的伤害。'


class TideTurnsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _setup(self, extra_hand):
        gs = build_state(self.facts, {'self': {'cp': 60, 'slots': 10,
                                               'deck': ['102nd_rifles'] * 6,
                                               'hand': [CARD, '102nd_rifles'] + list(extra_hand),
                                               'support': ['1005th_rifles']},
                                      'opp': {'cp': 60, 'slots': 10,
                                              'deck': ['102nd_rifles'] * 6,
                                              'support': ['irish_guards']}})
        gs.active = 'self'
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def test_card_compiles_to_the_new_template(self):
        compiled = compile_effect(TEXT, 'order')
        self.assertIsNotNone(compiled, '该卡此前整卡为 None，现在必须有模板')
        self.assertEqual(compiled['name'], 'shuffle_hand_draw_equal_naval_damage')

    def test_naval_cards_deal_damage_to_both_sides(self):
        gs, actions = self._setup(['km_bismarck', 'uss_missouri'])
        mine = next(i for i in gs.players['self'].units_on_board())
        theirs = next(i for i in gs.players['opp'].units_on_board())
        order = next(i for i in gs.players['self'].hand if i.card_id == CARD)
        res = actions.play_order('self', order)
        actions.drain_events()
        self.assertTrue(res['ok'], res)
        self.assertEqual(res['naval_count'], 2, '洗入前手牌里 2 张海军牌')
        self.assertEqual(mine.damage, 2, '「所有单位」含我方')
        self.assertEqual(theirs.damage, 2, '「所有单位」含敌方')

    def test_no_naval_cards_means_zero_damage(self):
        gs, actions = self._setup([])
        mine = next(i for i in gs.players['self'].units_on_board())
        theirs = next(i for i in gs.players['opp'].units_on_board())
        order = next(i for i in gs.players['self'].hand if i.card_id == CARD)
        res = actions.play_order('self', order)
        actions.drain_events()
        self.assertTrue(res['ok'], res)
        self.assertEqual(res['naval_count'], 0)
        self.assertEqual((mine.damage, theirs.damage), (0, 0), '海军牌数 0 ⇒ 零伤害（反例）')

    def test_hand_is_shuffled_in_and_equal_amount_drawn(self):
        gs, actions = self._setup(['km_bismarck'])
        hand_before = len(gs.players['self'].hand)
        order = next(i for i in gs.players['self'].hand if i.card_id == CARD)
        res = actions.play_order('self', order)
        actions.drain_events()
        self.assertTrue(res['ok'], res)
        self.assertEqual(res['shuffled_hand'], hand_before - 1,
                         '正在打出的这张不参与洗入')
        self.assertEqual(len(res['drawn']), res['shuffled_hand'], '抽回等量')

    def test_same_seed_replay_is_identical(self):
        snaps = []
        for _ in range(2):
            gs, actions = self._setup(['km_bismarck'])
            mine = next(i for i in gs.players['self'].units_on_board())
            theirs = next(i for i in gs.players['opp'].units_on_board())
            order = next(i for i in gs.players['self'].hand if i.card_id == CARD)
            res = actions.play_order('self', order)
            actions.drain_events()
            snaps.append((res['naval_count'], len(res['drawn']), mine.damage, theirs.damage))
        self.assertEqual(snaps[0], snaps[1])


if __name__ == '__main__':
    unittest.main(verbosity=2)
