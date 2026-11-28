"""两张「buff + 另一效果」卡（goal 轮 100，修"后半句被吞/前半句被吞"）：

  · `respite`「使所有友方单位获得 +1+3。使敌方总部获得 +5 防御力。」——修复前整卡被 `aoe_buff_friendly` 吃掉，
    **敌方总部防御句丢失**；
  · `uss_the_sullivans`「使 1 个单位和卡组顶的单位获得 +1+1。抽 1 张牌。」——修复前整卡被 `draw` 吃掉，
    **双目标 buff 丢失**。
现在：整卡锚定 `aoe_buff_then_enemy_hq_defense`／`buff_target_and_deck_top_then_draw`（`declare_combined`）。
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


class BuffThen2Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _setup(self, card_id, support=()):
        gs = build_state(self.facts, {'self': {'cp': 60, 'slots': 10,
                                               'deck': ['102nd_rifles'] * 8,
                                               'hand': [card_id], 'support': list(support)},
                                      'opp': {'cp': 60, 'slots': 10,
                                              'deck': ['102nd_rifles'] * 8,
                                              'support': ['1005th_rifles']}})
        gs.active = 'self'
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def test_respite_compiles_and_applies_both_clauses(self):
        text = (self.facts.get('respite').get('effect') or '').strip()
        compiled = compile_effect(text, 'order')
        self.assertIsNotNone(compiled)
        self.assertEqual(compiled['name'], 'aoe_buff_then_enemy_hq_defense')
        gs, actions = self._setup('respite', ['101_infantry_regiment'])
        friendly = next(i for i in gs.players['self'].units_on_board())
        enemy_hq_before = gs.players['opp'].hq
        order = next(i for i in gs.players['self'].hand if i.card_id == 'respite')
        res = actions.play_order('self', order)
        actions.drain_events()
        self.assertTrue(res['ok'], res)
        self.assertEqual((friendly.attack_delta, friendly.defense_delta), (1, 3), '全体友方 +1+3')
        self.assertEqual(gs.players['opp'].hq, enemy_hq_before + 5, '敌方总部 +5 防御力')
        self.assertEqual([s['step'] for s in res['steps']], ['aoe_buff', 'enemy_hq_defense'])

    def test_uss_the_sullivans_buffs_both_and_draws(self):
        text = (self.facts.get('uss_the_sullivans').get('effect') or '').strip()
        compiled = compile_effect(text, 'order')
        self.assertIsNotNone(compiled)
        self.assertEqual(compiled['name'], 'buff_target_and_deck_top_then_draw')
        gs, actions = self._setup('uss_the_sullivans', ['101_infantry_regiment'])
        target = next(i for i in gs.players['self'].units_on_board())
        deck_top = gs.players['self'].deck[0]
        hand_before = len(gs.players['self'].hand)
        order = next(i for i in gs.players['self'].hand if i.card_id == 'uss_the_sullivans')
        res = actions.play_order('self', order, target=target)
        actions.drain_events()
        self.assertTrue(res['ok'], res)
        self.assertEqual((target.attack_delta, target.defense_delta), (1, 1), '目标 +1+1')
        self.assertEqual((deck_top.attack_delta, deck_top.defense_delta), (1, 1), '卡组顶单位 +1+1')
        self.assertEqual(len(gs.players['self'].hand), hand_before - 1 + 1, '抽 1 张')
        self.assertEqual([s['step'] for s in res['steps']],
                         ['buff_target', 'buff_deck_top', 'draw'], '按牌文顺序')

    def test_uss_the_sullivans_without_target_refuses(self):
        gs, actions = self._setup('uss_the_sullivans', ['101_infantry_regiment'])
        target = next(i for i in gs.players['self'].units_on_board())
        order = next(i for i in gs.players['self'].hand if i.card_id == 'uss_the_sullivans')
        res = actions.play_order('self', order)
        self.assertFalse(res.get('ok'), res)
        self.assertEqual((target.attack_delta, target.defense_delta), (0, 0), '零改动')

    def test_same_seed_replay_is_identical(self):
        snaps = []
        for _ in range(2):
            gs, actions = self._setup('respite', ['101_infantry_regiment'])
            friendly = next(i for i in gs.players['self'].units_on_board())
            order = next(i for i in gs.players['self'].hand if i.card_id == 'respite')
            actions.play_order('self', order)
            actions.drain_events()
            snaps.append((friendly.attack_delta, friendly.defense_delta, gs.players['opp'].hq))
        self.assertEqual(snaps[0], snaps[1])


if __name__ == '__main__':
    unittest.main(verbosity=2)
