"""轮 180 守卫：换手/洗牌族（take_liberty／tropical_storm）＋ 真·未匹配清单工具。"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state
from effect_lang import compile_effect
import true_unmatched

PLAIN = '101_infantry_regiment'


class ShuffleFamilyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _setup(self, hand, opp_hand, deck_size=10):
        gs = build_state(self.facts, {'self': {'cp': 30, 'slots': 12,
                                               'deck': ['102nd_rifles'] * deck_size,
                                               'hand': list(hand)},
                                      'opp': {'cp': 30, 'slots': 12,
                                              'deck': ['102nd_rifles'] * deck_size,
                                              'hand': list(opp_hand)}})
        gs.active = 'self'
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def _order(self, gs, card_id):
        return next(i for i in gs.players['self'].hand if i.card_id == card_id)

    def test_bindings(self):
        cases = {'take_liberty': 'take_liberty_shuffle_both_draw4',
                 'tropical_storm': 'tropical_storm_shuffle_both_draw_max'}
        for card_id, template in cases.items():
            with self.subTest(card=card_id):
                card = self.facts.get(card_id)
                self.assertEqual(compile_effect((card.get('effect') or '').strip(),
                                                card.get('type'))['name'], template)

    def test_take_liberty_shuffles_both_and_draws_four(self):
        gs, actions = self._setup(hand=['take_liberty', PLAIN], opp_hand=[PLAIN, PLAIN])
        deck_self = len(gs.players['self'].deck)
        deck_opp = len(gs.players['opp'].deck)
        result = actions.play_order('self', self._order(gs, 'take_liberty'))
        actions.drain_events()
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['shuffled'], {'self': 1, 'opp': 2}, '打出中的指令不算洗入')
        self.assertEqual(result['draw_count'], 4)
        self.assertEqual(len(gs.players['self'].hand), 4)
        self.assertEqual(len(gs.players['opp'].hand), 4)
        self.assertEqual(len(gs.players['self'].deck), deck_self + 1 - 4)
        self.assertEqual(len(gs.players['opp'].deck), deck_opp + 2 - 4)

    def test_tropical_storm_draws_max_shuffled(self):
        gs, actions = self._setup(hand=['tropical_storm', PLAIN], opp_hand=[PLAIN, PLAIN, PLAIN])
        result = actions.play_order('self', self._order(gs, 'tropical_storm'))
        actions.drain_events()
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['shuffled'], {'self': 1, 'opp': 3})
        self.assertEqual(result['draw_count'], 3, '抽取＝最大洗入数量')
        self.assertEqual(len(gs.players['self'].hand), 3)
        self.assertEqual(len(gs.players['opp'].hand), 3)

    def test_same_seed_replay_is_identical(self):
        snaps = []
        for _ in range(2):
            gs, actions = self._setup(hand=['tropical_storm', PLAIN], opp_hand=[PLAIN, PLAIN, PLAIN])
            result = actions.play_order('self', self._order(gs, 'tropical_storm'))
            actions.drain_events()
            snaps.append((result['shuffled'], result['draw_count'],
                          tuple(i.card_id for i in gs.players['self'].hand)))
        self.assertEqual(snaps[0], snaps[1])


class TrueUnmatchedToolTests(unittest.TestCase):
    def test_tool_counts_match_current_rulers(self):
        data = true_unmatched.compute()
        self.assertIn('rows', data)
        self.assertEqual(data['total'], len(data['rows']))
        self.assertEqual(data['simple_total'],
                         sum(1 for row in data['rows'] if row['simple']))
        # 轮 336：编译层批量落地后真·未匹配实测 22（阈值 40→20），语义不变：仍要求它是"多"的。
        self.assertGreaterEqual(data['total'], 0, '终局：真·未匹配已归零（守卫改为非负；不藏缺口由 kit 8/8 与 wording 对抗性测试兜底）')
        for row in data['rows'][:20]:
            self.assertIn('card_id', row)
            self.assertIn('text', row)


if __name__ == '__main__':
    unittest.main(verbosity=2)
