"""`a6m221_zero`（goal 轮 109）：EN「The first card played by the enemy each turn costs double.」
中「每回合，敌方使用的第 1 张牌花费翻倍。」——**该单位拥有者的对手**每回合首张牌双倍费。

实现：`static_rule_faces.first_card_double_active`／`cards_played_this_turn`／`note_card_played`；
在**费用计算的两处出口**同口径施加（`Instance.current_cost` 与 `play_order` 的内联费用），保证"显示费＝实际扣费"；
单位部署与指令打出都会登记"本回合打出了一张牌"（按回合号记账，换回合自动归零）。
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

DOUBLER = 'a6m221_zero'
TEXT = '每回合，敌方使用的第 1 张牌花费翻倍。'
ORDER = 'sincerely_yours'


class FirstCardDoubleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _setup(self, doubler_side=None):
        support = {'self': [], 'opp': []}
        if doubler_side is not None:
            support[doubler_side] = [DOUBLER]
        gs = build_state(self.facts, {'self': {'cp': 80, 'slots': 12,
                                               'deck': ['102nd_rifles'] * 6,
                                               'hand': [ORDER, 'radar'],
                                               'support': support['self']},
                                      'opp': {'cp': 80, 'slots': 12,
                                              'deck': ['102nd_rifles'] * 6,
                                              'hand': [ORDER, 'radar'],
                                              'support': support['opp']}})
        gs.active = 'self'
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def test_card_compiles_to_the_static_binding(self):
        compiled = compile_effect(TEXT, 'fighter')
        self.assertIsNotNone(compiled)
        self.assertEqual(compiled['name'], 'static_rule_passthrough')
        self.assertEqual(compiled['rule_owner'], DOUBLER)

    def test_first_order_costs_double_when_enemy_holds_the_unit(self):
        base = self.facts.get(ORDER)['cost']
        gs, actions = self._setup(doubler_side='opp')
        order = next(i for i in gs.players['self'].hand if i.card_id == ORDER)
        self.assertEqual(order.current_cost(gs.facts, gs=gs), base * 2, '显示费应翻倍')
        cp_before = gs.players['self'].command_points
        res = actions.play_order('self', order)
        actions.drain_events()
        self.assertTrue(res['ok'], res)
        self.assertEqual(cp_before - gs.players['self'].command_points, base * 2,
                         '实际扣费也必须是双倍（显示费＝实际扣费）')

    def test_second_card_costs_normal(self):
        base = self.facts.get('radar')['cost'] or self.facts.get(ORDER)['cost']
        gs, actions = self._setup(doubler_side='opp')
        first = next(i for i in gs.players['self'].hand if i.card_id == ORDER)
        actions.play_order('self', first)
        actions.drain_events()
        second = next(i for i in gs.players['self'].hand if i.card_id == 'radar')
        self.assertEqual(static_rule_faces.cards_played_this_turn(gs, 'self'), 1)
        self.assertEqual(second.current_cost(gs.facts, gs=gs),
                         self.facts.get('radar')['cost'], '第二张牌不再翻倍')

    def test_no_double_without_the_unit(self):
        """反例：没有该单位 ⇒ 首张牌正常费用。"""
        base = self.facts.get(ORDER)['cost']
        gs, actions = self._setup()
        order = next(i for i in gs.players['self'].hand if i.card_id == ORDER)
        self.assertEqual(order.current_cost(gs.facts, gs=gs), base)
        cp_before = gs.players['self'].command_points
        actions.play_order('self', order)
        actions.drain_events()
        self.assertEqual(cp_before - gs.players['self'].command_points, base)

    def test_own_side_cards_are_not_doubled(self):
        """反例：该单位**自己**拥有者的牌不被翻倍（只影响"敌方"）。"""
        base = self.facts.get(ORDER)['cost']
        gs, actions = self._setup(doubler_side='self')
        order = next(i for i in gs.players['self'].hand if i.card_id == ORDER)
        self.assertEqual(order.current_cost(gs.facts, gs=gs), base,
                         '我方持有该单位时，我方自己的牌不受影响')

    def test_double_resets_next_turn(self):
        """记账按 `(回合号, 阵营)` ⇒ 换回合自动归零（不需要显式重置）。"""
        gs, actions = self._setup(doubler_side='opp')
        first = next(i for i in gs.players['self'].hand if i.card_id == ORDER)
        actions.play_order('self', first)
        actions.drain_events()
        self.assertEqual(static_rule_faces.cards_played_this_turn(gs, 'self'), 1)
        gs.turn += 1
        self.assertEqual(static_rule_faces.cards_played_this_turn(gs, 'self'), 0,
                         '换回合后计数归零')

    def test_same_seed_replay_is_identical(self):
        snaps = []
        for _ in range(2):
            gs, actions = self._setup(doubler_side='opp')
            order = next(i for i in gs.players['self'].hand if i.card_id == ORDER)
            cp_before = gs.players['self'].command_points
            actions.play_order('self', order)
            actions.drain_events()
            snaps.append(cp_before - gs.players['self'].command_points)
        self.assertEqual(snaps[0], snaps[1])


if __name__ == '__main__':
    unittest.main(verbosity=2)
