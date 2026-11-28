"""第六批修正回归：敌方随机弃牌必须真正改变 `inst.zone` 并留下 Mutation。

背景（第 4 轮队友实测报缺陷，Lead 复核确认）：`effect_lang._enemy_discard` 原实现只做
`hand.remove` ＋ `discard.append`，**没有** `move_to('discard')` 也没有 Mutation，
于是被弃掉的牌 `inst.zone` 仍是 `hand`——重放/校验看不到这次弃牌，任何按 zone 判断的
逻辑（可见性、手牌触发、"从手牌弃掉"类效果）都会读到过时状态。
本模板另有 11 张已接线卡在用，所以这是**引擎级**修正，不只是死计族的问题。
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions  # noqa: E402
from facts import CardFacts, HAND, DISCARD  # noqa: E402
from scenario import build_state  # noqa: E402
from triggers import RuleRegistry  # noqa: E402

import effect_lang  # noqa: E402


class EnemyDiscardZoneTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def discard_once(self, seed=3):
        gs = build_state(self.facts, {'self': {'slots': 12, 'cp': 20},
                                      'opp': {'slots': 12, 'cp': 20,
                                              'hand': ['102nd_rifles', 'mito_regiment',
                                                       't80', 'kikka']}})
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        compiled = effect_lang.compile_effect('敌方随机弃 1 张牌。', 'order')
        self.assertIsNotNone(compiled)
        self.assertEqual(compiled['name'], 'enemy_discard')
        outcome = compiled['run'](actions, 'self')
        return gs, actions, outcome

    def test_discarded_card_zone_is_discard(self):
        gs, actions, outcome = self.discard_once()
        self.assertTrue(outcome['ok'])
        self.assertEqual(len(gs.players['opp'].discard), 1)
        card = gs.players['opp'].discard[0]
        self.assertEqual(card.zone, DISCARD,
                         '被弃牌的 zone 必须是 discard（原缺陷：仍是 hand）')
        self.assertNotIn(card, gs.players['opp'].hand)
        for inst in gs.players['opp'].hand:
            self.assertEqual(inst.zone, HAND)

    def test_discard_is_recorded_as_a_mutation(self):
        gs, actions, outcome = self.discard_once()
        kinds = [m.kind for m in actions.mutations]
        self.assertIn('discard', kinds, '弃牌必须留下 Mutation，否则重放/校验看不到')

    def test_two_cards_discard_two(self):
        gs = build_state(self.facts, {'self': {'slots': 12, 'cp': 20},
                                      'opp': {'slots': 12, 'cp': 20,
                                              'hand': ['102nd_rifles', 'mito_regiment', 't80']}})
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        compiled = effect_lang.compile_effect('敌方随机弃 2 张牌。', 'order')
        outcome = compiled['run'](actions, 'self')
        self.assertEqual(sorted(outcome['discarded']), sorted(
            inst.inst for inst in gs.players['opp'].discard))
        self.assertEqual([inst.zone for inst in gs.players['opp'].discard], [DISCARD, DISCARD])

    def test_empty_hand_is_not_an_error(self):
        gs = build_state(self.facts, {'self': {'slots': 12, 'cp': 20},
                                      'opp': {'slots': 12, 'cp': 20}})
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        compiled = effect_lang.compile_effect('敌方随机弃 1 张牌。', 'order')
        outcome = compiled['run'](actions, 'self')
        self.assertTrue(outcome['ok'])
        self.assertEqual(outcome['discarded'], [])


if __name__ == '__main__':
    unittest.main(verbosity=2)
