"""`retribution_i`（goal 轮 94）：
「造成 3 点伤害。抽 3 张牌。额外获得 3 个指挥点槽。使所有友方单位获得 +3+3。」
官方 EN：「Deal 3 damage. Draw 3 cards. Gain 3 extra kredit slots. Your units get +3+3.」

此前整卡编译为 **None**（裸「造成 3 点伤害」不被 `damage_any_unit` 吃）⇒ 完全打不出。
本轮锚定整句形状按顺序结算四个子句：目标 3 点伤害 → 抽 3 → +3 槽 → 友方全体 +3/+3。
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

CARD = 'retribution_i'
TEXT = '造成 3 点伤害。抽 3 张牌。额外获得 3 个指挥点槽。使所有友方单位获得 +3+3。'


class RetributionCompoundTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _setup(self, hand=None, support=(), deck_size=8, opp_support=('1005th_rifles',)):
        gs = build_state(self.facts, {'self': {'cp': 60, 'slots': 3,
                                               'deck': ['102nd_rifles'] * deck_size,
                                               'hand': list(hand if hand is not None else [CARD]),
                                               'support': list(support)},
                                      'opp': {'cp': 60, 'slots': 6,
                                              'deck': ['102nd_rifles'] * 8,
                                              'support': list(opp_support)}})
        gs.active = 'self'
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def test_card_compiles_to_the_compound_template(self):
        compiled = compile_effect(TEXT, 'order')
        self.assertIsNotNone(compiled, '此前整卡为 None')
        self.assertEqual(compiled['name'], 'retribution_compound')
        self.assertTrue(compiled['requires_target'], '裸「造成 3 点伤害」需指定目标')

    def test_all_four_clauses_execute_in_order(self):
        gs, actions = self._setup(support=['101_infantry_regiment'])
        target = next(i for i in gs.players['opp'].units_on_board())
        friendly = next(i for i in gs.players['self'].units_on_board())
        order = next(i for i in gs.players['self'].hand if i.card_id == CARD)
        hand_before = len(gs.players['self'].hand)
        slots_before = gs.players['self'].slots
        res = actions.play_order('self', order, target=target)
        actions.drain_events()
        self.assertTrue(res['ok'], res)
        steps = [step['step'] for step in res['steps']]
        self.assertEqual(steps, ['damage', 'draw', 'slots', 'buff'], '四子句按牌文顺序')
        self.assertEqual(target.damage, 3, '① 目标受 3 点')
        self.assertEqual(len(gs.players['self'].hand), hand_before - 1 + 3, '② 打出 1 张、抽 3 张')
        self.assertEqual(gs.players['self'].slots, slots_before + 3, '③ +3 个指挥点槽')
        self.assertEqual((friendly.attack_delta, friendly.defense_delta), (3, 3), '④ 友方 +3/+3')

    def test_without_target_it_refuses_with_reason(self):
        """反例：需要目标 ⇒ 不给目标时如实拒绝（不半执行）。"""
        gs, actions = self._setup(support=['101_infantry_regiment'])
        friendly = next(i for i in gs.players['self'].units_on_board())
        order = next(i for i in gs.players['self'].hand if i.card_id == CARD)
        res = actions.play_order('self', order)
        self.assertFalse(res.get('ok'), res)
        self.assertEqual((friendly.attack_delta, friendly.defense_delta), (0, 0), '零改动')

    def test_same_seed_replay_is_identical(self):
        snaps = []
        for _ in range(2):
            gs, actions = self._setup(support=['101_infantry_regiment'])
            target = next(i for i in gs.players['opp'].units_on_board())
            order = next(i for i in gs.players['self'].hand if i.card_id == CARD)
            res = actions.play_order('self', order, target=target)
            actions.drain_events()
            snaps.append((res['ok'], target.damage, len(gs.players['self'].hand),
                          gs.players['self'].slots))
        self.assertEqual(snaps[0], snaps[1])


if __name__ == '__main__':
    unittest.main(verbosity=2)
