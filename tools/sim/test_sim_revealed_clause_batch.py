"""轮 168 守卫：`punish` 整句模板（修半执行）＋`7th_recon` 绑定（亡计派发待接）。"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state
from effect_lang import compile_effect
import revealed_state


class RevealedClauseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _setup(self, opp_hand=('radar',), self_deck=6):
        gs = build_state(self.facts, {'self': {'cp': 30, 'slots': 12,
                                               'deck': ['102nd_rifles'] * self_deck,
                                               'hand': ['punish']},
                                      'opp': {'cp': 30, 'slots': 12,
                                              'deck': ['102nd_rifles'] * 6,
                                              'hand': list(opp_hand), 'hq': 20}})
        gs.active = 'self'
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def test_punish_binds_to_full_template(self):
        text = (self.facts.get('punish').get('effect') or '').strip()
        compiled = compile_effect(text, 'order')
        self.assertEqual(compiled['name'], 'discard_random_enemy_then_draw_if_revealed',
                         '整句锚定模板必须压过子句 enemy_discard（否则第二句条件被静默丢弃）')
        self.assertFalse(compiled['requires_target'])

    def test_punish_draws_when_discarded_card_was_revealed(self):
        gs, actions = self._setup()
        revealed_state.reveal(gs, gs.players['opp'].hand[0])
        hand_before = len(gs.players['self'].hand)
        result = actions.play_order('self', next(i for i in gs.players['self'].hand if i.card_id == 'punish'))
        actions.drain_events()
        self.assertTrue(result['ok'], result)
        self.assertTrue(result['was_revealed'])
        self.assertTrue((result.get('draw') or {}).get('ok'), '明牌被弃 ⇒ 友方抽 1 张')
        self.assertEqual(len(gs.players['self'].hand), hand_before, '打出 1 张 + 抽 1 张 ⇒ 手牌数不变')

    def test_punish_does_not_draw_when_not_revealed(self):
        gs, actions = self._setup()
        hand_before = len(gs.players['self'].hand)
        result = actions.play_order('self', next(i for i in gs.players['self'].hand if i.card_id == 'punish'))
        actions.drain_events()
        self.assertTrue(result['ok'], result)
        self.assertFalse(result['was_revealed'])
        self.assertIsNone(result.get('draw'), '非明牌 ⇒ 不抽（反例）')
        self.assertEqual(len(gs.players['self'].hand), hand_before - 1)

    def test_7th_recon_condition_clause_binds(self):
        """`7th_recon` 的亡计条件子句现在有专属模板（此前被 `draw` 丢弃条件）。"""
        text = (self.facts.get('7th_recon').get('effect') or '').strip()
        compiled = compile_effect(text, 'infantry')
        self.assertEqual(compiled['name'], 'draw_if_enemy_revealed')
        self.assertIn('亡计', text)

    def test_same_seed_replay_is_identical(self):
        snaps = []
        for _ in range(2):
            gs, actions = self._setup(opp_hand=('radar', 'sincerely_yours'))
            revealed_state.reveal(gs, gs.players['opp'].hand[1])
            result = actions.play_order('self', next(i for i in gs.players['self'].hand if i.card_id == 'punish'))
            actions.drain_events()
            snaps.append((result.get('ok'), result.get('discarded'), result.get('was_revealed'),
                          (result.get('draw') or {}).get('ok')))
        self.assertEqual(snaps[0], snaps[1])


if __name__ == '__main__':
    unittest.main(verbosity=2)
