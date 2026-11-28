"""`eastern_front_bound`（goal 轮 113）：中「使所有友方山地单位获得 +1+1，抽 1 张山地单位。」
EN「Give your Alpine units +1+1. Draw an Alpine unit from your deck.」

此前整卡编译为 None（两句都不单独匹配整卡）；本轮加整句锚定模板 `alpine_buff_then_draw_alpine`
（`declare_combined` 独家结算），两句按牌文顺序：友方**山地**单位永久 +1/+1 → 抽 1 张山地牌。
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

CARD = 'eastern_front_bound'


class AlpineBuffDrawTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.alpine = None
        for cid, raw in cls.facts.catalog.cards.items():
            attrs = [str(a) for a in (raw.get('attributes') or [])]
            if 'alpine' in attrs and raw.get('type') in ('infantry', 'tank', 'artillery'):
                cls.alpine = cid
                break

    def _setup(self):
        deck = [self.alpine] + ['102nd_rifles'] * 5 if self.alpine else ['102nd_rifles'] * 6
        gs = build_state(self.facts, {'self': {'cp': 60, 'slots': 10,
                                               'deck': deck,
                                               'hand': [CARD],
                                               'support': [self.alpine, '101_infantry_regiment']},
                                      'opp': {'cp': 60, 'slots': 10,
                                              'deck': ['102nd_rifles'] * 6}})
        gs.active = 'self'
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def test_card_compiles_to_the_anchored_template(self):
        text = (self.facts.get(CARD).get('effect') or '').strip()
        compiled = compile_effect(text, 'order')
        self.assertIsNotNone(compiled, '此前整卡为 None')
        self.assertEqual(compiled['name'], 'alpine_buff_then_draw_alpine')
        self.assertFalse(compiled['requires_target'])

    def test_alpine_units_get_buffed_others_do_not(self):
        if self.alpine is None:
            self.skipTest('卡池没有山地单位')
        gs, actions = self._setup()
        alpine = next(i for i in gs.players['self'].units_on_board()
                      if i.card_id == self.alpine)
        other = next(i for i in gs.players['self'].units_on_board()
                     if i.card_id == '101_infantry_regiment')
        order = next(i for i in gs.players['self'].hand if i.card_id == CARD)
        res = actions.play_order('self', order)
        actions.drain_events()
        self.assertTrue(res['ok'], res)
        self.assertEqual([s['step'] for s in res['steps']], ['buff_units', 'draw'])
        self.assertEqual((alpine.attack_delta, alpine.defense_delta), (1, 1),
                         '山地单位应 +1/+1')
        self.assertEqual((other.attack_delta, other.defense_delta), (0, 0),
                         '非山地单位不受影响（反例）')

    def test_draw_actually_moves_a_card(self):
        if self.alpine is None:
            self.skipTest('卡池没有山地单位')
        gs, actions = self._setup()
        hand_before = len(gs.players['self'].hand)
        deck_before = len(gs.players['self'].deck)
        order = next(i for i in gs.players['self'].hand if i.card_id == CARD)
        res = actions.play_order('self', order)
        actions.drain_events()
        self.assertTrue(res['ok'], res)
        self.assertEqual(len(gs.players['self'].hand), hand_before - 1 + 1,
                         '打出 1 张、抽 1 张 ⇒ 手牌净不变')
        self.assertEqual(len(gs.players['self'].deck), deck_before - 1, '牌库应少 1 张')

    def test_same_seed_replay_is_identical(self):
        if self.alpine is None:
            self.skipTest('卡池没有山地单位')
        snaps = []
        for _ in range(2):
            gs, actions = self._setup()
            alpine = next(i for i in gs.players['self'].units_on_board()
                          if i.card_id == self.alpine)
            order = next(i for i in gs.players['self'].hand if i.card_id == CARD)
            res = actions.play_order('self', order)
            actions.drain_events()
            snaps.append((res['ok'], alpine.attack_delta, len(gs.players['self'].deck)))
        self.assertEqual(snaps[0], snaps[1])


if __name__ == '__main__':
    unittest.main(verbosity=2)
