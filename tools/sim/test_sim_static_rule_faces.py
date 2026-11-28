"""静态规则面（goal 轮 91）：

  · `kagoshima_regiment`「HQs cannot gain defense.」（双方总部无法获得防御力）⇒ 获得防御力的效果**零改动拒绝**；
  · `big_red_one`「Cards in your hand cost 4 kredits.」⇒ **友方手牌**费用固定为 4（不适用则按原费用）。
两张都是"单位在场即生效"的静态规则：在场生效、不在场无效（正反例）。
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
import static_rule_faces

BLOCKER = 'kagoshima_regiment'
COST_CARD = 'big_red_one'


class StaticRuleFaceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _setup(self, support=(), hand=(), opp_support=()):
        gs = build_state(self.facts, {'self': {'cp': 60, 'slots': 10, 'deck': ['102nd_rifles'] * 8,
                                               'hand': list(hand), 'support': list(support)},
                                      'opp': {'cp': 60, 'slots': 10,
                                              'deck': ['102nd_rifles'] * 8,
                                              'support': list(opp_support)}})
        gs.active = 'self'
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    # ① kagoshima_regiment
    def test_hq_defense_blocked_while_on_board(self):
        gs, actions = self._setup(support=[BLOCKER])
        before = gs.players['self'].hq
        compiled = compile_effect('使友方总部获得 +6 防御力。')
        self.assertIsNotNone(compiled)
        result = compiled['run'](actions, 'self')
        self.assertFalse(result['ok'], '获得防御力应被禁止（零改动拒绝）')
        self.assertIn('无法获得防御力', result['reason'])
        self.assertEqual(gs.players['self'].hq, before, 'HQ 防御力不得变化')

    def test_hq_defense_works_when_blocker_absent(self):
        gs, actions = self._setup()
        before = gs.players['self'].hq
        compiled = compile_effect('使友方总部获得 +6 防御力。')
        result = compiled['run'](actions, 'self')
        self.assertTrue(result['ok'], result)
        self.assertEqual(gs.players['self'].hq, before + 6, '无阻断源时应正常 +6（反例）')

    def test_blocker_blocks_both_sides(self):
        """「**双方**总部」⇒ 对敌方总部同样阻断。"""
        gs, actions = self._setup(opp_support=[BLOCKER])
        before = gs.players['self'].hq
        compiled = compile_effect('使友方总部获得 +6 防御力。')
        result = compiled['run'](actions, 'self')
        self.assertFalse(result['ok'], '敌方场上有阻断源时，我方总部也不能获得防御力')
        self.assertEqual(gs.players['self'].hq, before)

    # ② big_red_one
    def test_hand_cost_overridden_to_four(self):
        gs, _actions = self._setup(support=[COST_CARD], hand=['102nd_rifles'])
        card = next(i for i in gs.players['self'].hand if i.card_id == '102nd_rifles')
        self.assertEqual(card.current_cost(gs.facts, gs=gs), 4, '手牌费用应被覆盖为 4')

    def test_hand_cost_unchanged_without_the_unit(self):
        gs, _actions = self._setup(hand=['102nd_rifles'])
        card = next(i for i in gs.players['self'].hand if i.card_id == '102nd_rifles')
        base = gs.facts.get('102nd_rifles')['cost']
        self.assertEqual(card.current_cost(gs.facts, gs=gs), base, '无该单位时费用不变（反例）')

    def test_board_unit_cost_not_overridden(self):
        """覆盖只针对**手牌**：场上单位不受影响。"""
        gs, _actions = self._setup(support=[COST_CARD, '101_infantry_regiment'])
        on_board = next(i for i in gs.players['self'].units_on_board()
                        if i.card_id == '101_infantry_regiment')
        self.assertIsNone(static_rule_faces.hand_cost_override(gs, on_board))
        base = gs.facts.get('101_infantry_regiment')['cost']
        self.assertEqual(on_board.current_cost(gs.facts, gs=gs), base)

    def test_same_seed_replay_is_identical(self):
        snaps = []
        for _ in range(2):
            gs, actions = self._setup(support=[BLOCKER])
            compiled = compile_effect('使友方总部获得 +6 防御力。')
            res = compiled['run'](actions, 'self')
            snaps.append((res['ok'], gs.players['self'].hq))
        self.assertEqual(snaps[0], snaps[1])


if __name__ == '__main__':
    unittest.main(verbosity=2)
