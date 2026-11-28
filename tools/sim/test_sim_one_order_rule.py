"""`60th_cavalry_regiment`（goal 轮 108）：EN「Players can only give one order each turn.」
中「每回合，双方只能使用至多 1 张指令。」——**双方**每回合各限 1 张指令。

实现：`static_rule_faces.one_order_per_turn_active`（场上任一方持有即生效）＋
`orders_played_this_turn`／`note_order_played`（按 `(回合号, 阵营)` 记账，回合号变即自动归零）＋
`Actions.play_order` 在**任何状态改动之前**校验、成功后记账。编译绑定走 `static_rule_passthrough`。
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

LIMITER = '60th_cavalry_regiment'
TEXT = '每回合，双方只能使用至多 1 张指令。'


class OneOrderRuleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _setup(self, support):
        gs = build_state(self.facts, {'self': {'cp': 80, 'slots': 12,
                                               'deck': ['102nd_rifles'] * 6,
                                               'hand': ['radar', 'sincerely_yours'],
                                               'support': list(support)},
                                      'opp': {'cp': 80, 'slots': 12,
                                              'deck': ['102nd_rifles'] * 6,
                                              'hand': ['radar', 'sincerely_yours']}})
        gs.active = 'self'
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def test_rule_text_compiles_to_the_static_binding(self):
        compiled = compile_effect(TEXT, 'infantry')
        self.assertIsNotNone(compiled)
        self.assertEqual(compiled['name'], 'static_rule_passthrough')
        self.assertEqual(compiled['rule_owner'], LIMITER)

    def test_second_order_is_refused_while_on_board(self):
        gs, actions = self._setup([LIMITER])
        first = next(i for i in gs.players['self'].hand if i.card_id == 'radar')
        res1 = actions.play_order('self', first)
        actions.drain_events()
        self.assertTrue(res1['ok'], res1)
        self.assertEqual(static_rule_faces.orders_played_this_turn(gs, 'self'), 1)
        second = next(i for i in gs.players['self'].hand if i.card_id == 'sincerely_yours')
        res2 = actions.play_order('self', second)
        self.assertFalse(res2.get('ok'), res2)
        self.assertIn('只能使用 1 张指令', res2.get('reason', ''))
        self.assertIn(second.inst, [i.inst for i in gs.players['self'].hand],
                      '被拒的指令必须仍在手牌（零改动）')

    def test_two_orders_allowed_without_the_unit(self):
        """反例：没有该单位在场 ⇒ 同回合可连打两张指令。"""
        gs, actions = self._setup([])
        first = next(i for i in gs.players['self'].hand if i.card_id == 'radar')
        self.assertTrue(actions.play_order('self', first)['ok'])
        actions.drain_events()
        second = next(i for i in gs.players['self'].hand if i.card_id == 'sincerely_yours')
        self.assertTrue(actions.play_order('self', second)['ok'])

    def test_limit_is_per_side(self):
        """「**双方**」⇒ 对手不受我方已打出的影响（各记各的）。"""
        gs, actions = self._setup([LIMITER])
        first = next(i for i in gs.players['self'].hand if i.card_id == 'radar')
        actions.play_order('self', first)
        actions.drain_events()
        opp_first = next(i for i in gs.players['opp'].hand if i.card_id == 'radar')
        self.assertTrue(actions.play_order('opp', opp_first)['ok'],
                        '对方本回合还没打过指令，应可打出')

    def test_counter_belongs_to_the_turn(self):
        """记账按 `(回合号, 阵营)`⇒ 换回合自动归零（无需显式重置）。"""
        gs, actions = self._setup([LIMITER])
        first = next(i for i in gs.players['self'].hand if i.card_id == 'radar')
        actions.play_order('self', first)
        actions.drain_events()
        self.assertEqual(static_rule_faces.orders_played_this_turn(gs, 'self'), 1)
        gs.turn += 1
        self.assertEqual(static_rule_faces.orders_played_this_turn(gs, 'self'), 0,
                         '新回合应从 0 开始')

    def test_same_seed_replay_is_identical(self):
        snaps = []
        for _ in range(2):
            gs, actions = self._setup([LIMITER])
            first = next(i for i in gs.players['self'].hand if i.card_id == 'radar')
            res1 = actions.play_order('self', first)
            actions.drain_events()
            second = next(i for i in gs.players['self'].hand if i.card_id == 'sincerely_yours')
            res2 = actions.play_order('self', second)
            snaps.append((res1['ok'], res2['ok']))
        self.assertEqual(snaps[0], snaps[1])


if __name__ == '__main__':
    unittest.main(verbosity=2)
