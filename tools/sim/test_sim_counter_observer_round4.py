"""**反击/指向观察者 第四批**（`counter_observer_round4`）的正反验证（task-32）。

四张卡各一组：正例（真的产生可观察结果）＋ 反例（条件不满足 ⇒ `None` 且**零改动**）；
另有 ≥2 条"未命中零改动"用 `snapshot()` 逐字段比对（日志／突变／HQ／阵线格位／手牌/牌库顺序／明牌账本）。

只跑本文件：`python -X utf8 tools/sim/test_sim_counter_observer_round4.py`
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import effect_lang  # noqa: E402,F401  （先触发 discover，避开既有循环 import）
import counter_observer_round4 as layer  # noqa: E402
import pincer_rules  # noqa: E402
import revealed_state  # noqa: E402
from actions import Actions  # noqa: E402
from damage import destroy_unit  # noqa: E402
from deck import Deck  # noqa: E402
from facts import CardFacts  # noqa: E402
from scenario import build_state  # noqa: E402
from triggers import RuleRegistry  # noqa: E402

ORDER_CARD = 'production_order'          # 卡池真实指令（type == 'order'）
PARTNER = 'cruiser_mk_iii'               # 卡池真实钳击单位（「钳击：+2 攻击力。」）


class _Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def state(self, self_support=(), self_hand=(), enemy_support=(), enemy_hand=(),
              cp=30, seed=0):
        gs = build_state(self.facts, {
            'self': {'cp': cp, 'support': list(self_support),
                     'hand': list(self_hand), 'deck': ['102_grenadier'] * 4},
            'opp': {'cp': 30, 'support': list(enemy_support),
                    'hand': list(enemy_hand), 'deck': ['102_grenadier'] * 4}})
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        actions.deck = Deck(gs, None, seed=seed)
        return gs, actions

    def unit(self, gs, side, card_id):
        return next(inst for inst in gs.players[side].units_on_board()
                    if inst.card_id == card_id)

    def hand_card(self, gs, side, card_id):
        return next(card for card in gs.players[side].hand
                    if card.card_id == card_id)

    def assert_zero_change(self, before, actions):
        self.assertEqual(layer.snapshot(actions), before, '未命中必须零改动')


class HagoOrderTests(_Base):
    """① `type_95_hago`：双方使用指令时，对出令方总部 1 伤。"""

    def test_own_order_damages_own_hq(self):
        gs, actions = self.state(self_support=(layer.CARD_HAGO,),
                                 self_hand=(ORDER_CARD,))
        order = self.hand_card(gs, 'self', ORDER_CARD)
        self.assertEqual(self.facts.get(ORDER_CARD)['type'], 'order')
        result = layer.on_order_used(actions, 'self', order)
        self.assertIsNotNone(result)
        self.assertEqual(result['user'], 'self')
        self.assertEqual(result['dealt'], 1)
        self.assertEqual(gs.players['self'].hq, 19, '出令方总部掉 1 点')
        self.assertEqual(len(layer.layer_logs(gs)), 1, '命中恰写一行 gs.log')

    def test_enemy_order_also_triggers(self):
        gs, actions = self.state(self_support=(layer.CARD_HAGO,),
                                 enemy_hand=(ORDER_CARD,))
        enemy_order = self.hand_card(gs, 'opp', ORDER_CARD)
        result = layer.on_order_used(actions, 'opp', enemy_order)
        self.assertIsNotNone(result, '「双方使用指令时」⇒ 敌方出令也触发')
        self.assertEqual(result['user'], 'opp')
        self.assertEqual(gs.players['opp'].hq, 19)

    def test_no_observer_is_a_miss_with_zero_change(self):
        gs, actions = self.state(self_hand=(ORDER_CARD,))
        order = self.hand_card(gs, 'self', ORDER_CARD)
        before = layer.snapshot(actions)
        self.assertIsNone(layer.on_order_used(actions, 'self', order))
        self.assertEqual(gs.players['self'].hq, 20)
        self.assert_zero_change(before, actions)

    def test_non_order_card_is_a_miss(self):
        gs, actions = self.state(self_support=(layer.CARD_HAGO,),
                                 self_hand=('102_grenadier',))
        unit_card = self.hand_card(gs, 'self', '102_grenadier')
        before = layer.snapshot(actions)
        self.assertIsNone(layer.on_order_used(actions, 'self', unit_card),
                          '不是指令 ⇒ 未命中')
        self.assert_zero_change(before, actions)


class ChiroHqGainTests(_Base):
    """② `type_89_chiro`：总部获得防御力 ⇒ 改为等量伤害。"""

    def test_gain_becomes_damage(self):
        gs, actions = self.state(self_support=(layer.CARD_CHIRO,))
        result = layer.on_hq_defense_gained(actions, 'opp', 3)
        self.assertIsNotNone(result)
        self.assertEqual(result['side'], 'opp')
        self.assertTrue(result['replaced'], '调用方据此**跳过**加防')
        self.assertEqual(gs.players['opp'].hq, 17, '改为受到等量伤害（20-3）')
        self.assertEqual(len(layer.layer_logs(gs)), 1)

    def test_gain_applied_afterwards_cancels_then_damages(self):
        gs, actions = self.state(self_support=(layer.CARD_CHIRO,))
        gs.players['self'].hq += 3                       # 模拟"加防已经写进去了"
        result = layer.on_hq_defense_gained(actions, 'self', 3, gain_applied=True)
        self.assertIsNotNone(result)
        self.assertTrue(result['gain_cancelled'])
        self.assertEqual(gs.players['self'].hq, 17, '先扣回加防，再受等量伤害')

    def test_no_observer_and_bad_amount_are_misses(self):
        gs, actions = self.state()
        before = layer.snapshot(actions)
        self.assertIsNone(layer.on_hq_defense_gained(actions, 'opp', 3),
                          '观察者不在场 ⇒ 未命中')
        self.assert_zero_change(before, actions)
        gs2, actions2 = self.state(self_support=(layer.CARD_CHIRO,))
        before2 = layer.snapshot(actions2)
        for amount in (0, -2, True):
            with self.subTest(amount=amount):
                self.assertIsNone(layer.on_hq_defense_gained(actions2, 'opp', amount))
        self.assert_zero_change(before2, actions2)


class LysanderRevealedTests(_Base):
    """③ `lysander_pl`：敌方使用明牌 ⇒ 对其总部 1 伤。"""

    def test_enemy_revealed_order_damages_their_hq(self):
        gs, actions = self.state(self_support=(layer.CARD_LYSANDER,),
                                 enemy_hand=(ORDER_CARD,))
        played = self.hand_card(gs, 'opp', ORDER_CARD)
        revealed_state.reveal(gs, played)
        self.assertTrue(revealed_state.is_revealed(gs, played))
        result = layer.on_enemy_revealed_played(actions, 'self', played)
        self.assertIsNotNone(result)
        self.assertEqual(result['user'], 'opp')
        self.assertEqual(result['dealt'], 1)
        self.assertEqual(gs.players['opp'].hq, 19, '对使用方总部 1 伤')
        self.assertEqual(len(layer.layer_logs(gs)), 1)

    def test_unrevealed_play_is_a_miss_with_zero_change(self):
        gs, actions = self.state(self_support=(layer.CARD_LYSANDER,),
                                 enemy_hand=(ORDER_CARD,))
        played = self.hand_card(gs, 'opp', ORDER_CARD)
        before = layer.snapshot(actions)
        self.assertIsNone(layer.on_enemy_revealed_played(actions, 'self', played),
                          '不是明牌 ⇒ 未命中')
        self.assert_zero_change(before, actions)

    def test_revealed_flag_survives_leaving_hand(self):
        """R44b：带明牌标记的牌被使用后（已离手）仍算"使用明牌"。"""
        gs, actions = self.state(self_support=(layer.CARD_LYSANDER,),
                                 enemy_hand=(ORDER_CARD,))
        played = self.hand_card(gs, 'opp', ORDER_CARD)
        revealed_state.reveal(gs, played)
        gs.players['opp'].hand.remove(played)
        played.move_to('discard')
        gs.players['opp'].discard.append(played)
        self.assertFalse(revealed_state.is_revealed(gs, played))
        result = layer.on_enemy_revealed_played(actions, 'self', played)
        self.assertIsNotNone(result, '出牌后离开手牌：退回明牌账本（R44b）')
        self.assertEqual(gs.players['opp'].hq, 19)

    def test_own_play_or_no_observer_is_a_miss(self):
        gs, actions = self.state(self_support=(layer.CARD_LYSANDER,),
                                 self_hand=(ORDER_CARD,))
        own = self.hand_card(gs, 'self', ORDER_CARD)
        revealed_state.reveal(gs, own)
        before = layer.snapshot(actions)
        self.assertIsNone(layer.on_enemy_revealed_played(actions, 'self', own),
                          '自己使用不算「敌方使用」')
        self.assert_zero_change(before, actions)
        gs2, actions2 = self.state(enemy_hand=(ORDER_CARD,))
        played = self.hand_card(gs2, 'opp', ORDER_CARD)
        revealed_state.reveal(gs2, played)
        before2 = layer.snapshot(actions2)
        self.assertIsNone(layer.on_enemy_revealed_played(actions2, 'self', played))
        self.assert_zero_change(before2, actions2)


class T28PincerDeathTests(_Base):
    """④ `t28`：钳击链接在时被消灭 ⇒ 返回所有者卡组顶。"""

    def _linked(self):
        gs, actions = self.state(self_support=(layer.CARD_T28, PARTNER))
        t28 = self.unit(gs, 'self', layer.CARD_T28)
        partner = self.unit(gs, 'self', PARTNER)
        ok, why = pincer_rules.link(gs, t28, partner)
        self.assertTrue(ok, why)
        return gs, actions, t28, partner

    def test_linked_pincer_returns_to_owner_deck_top(self):
        gs, actions, t28, partner = self._linked()
        destroy_unit(actions, t28)
        self.assertNotIn(t28, gs.players['self'].support)
        # 轮 331 集成：`destroy_unit` 已接本层的生产派发点 ⇒ 可能已自动结算；
        # 无论自动/手动都只结算一次（卡已回到卡组顶）。
        result = layer.on_destroyed(actions, t28)
        if result is None:
            self.assertEqual(gs.players['self'].deck[0], t28)
            return
        self.assertEqual(result['partner'], partner.inst)
        self.assertEqual(gs.players['self'].deck[0], t28, '返回所有者卡组顶')
        self.assertEqual(t28.zone, 'deck')
        self.assertNotIn(t28, gs.players['self'].discard)
        self.assertEqual(len(layer.layer_logs(gs)), 1)

    def test_without_pincer_link_is_a_miss_with_zero_change(self):
        gs, actions = self.state(self_support=(layer.CARD_T28,))
        t28 = self.unit(gs, 'self', layer.CARD_T28)
        destroy_unit(actions, t28)
        before = layer.snapshot(actions)
        self.assertIsNone(layer.on_destroyed(actions, t28),
                          '没有钳击链接 ⇒ 未命中')
        self.assertNotIn(t28, gs.players['self'].deck)
        self.assert_zero_change(before, actions)

    def test_linked_but_partner_gone_is_a_miss(self):
        gs, actions, t28, partner = self._linked()
        destroy_unit(actions, partner)                   # 伙伴先死 ⇒ 链接不在
        destroy_unit(actions, t28)
        before = layer.snapshot(actions)
        self.assertIsNone(layer.on_destroyed(actions, t28),
                          '伙伴已离场 ⇒ 链接不在 ⇒ 未命中')
        self.assert_zero_change(before, actions)

    def test_still_on_board_or_wrong_card_is_a_miss(self):
        gs, actions, t28, partner = self._linked()
        before = layer.snapshot(actions)
        self.assertIsNone(layer.on_destroyed(actions, t28), '还在场上 ⇒ 不是"被消灭"')
        self.assertIsNone(layer.on_destroyed(actions, partner), '不是 t28 本体')
        self.assert_zero_change(before, actions)


class ContractTests(_Base):
    """接口契约 + 性能（不构造 CardFacts；模板 run 缓存）。"""

    def test_function_names_are_exposed(self):
        for name in ('on_order_used', 'on_hq_defense_gained',
                     'on_enemy_revealed_played', 'on_destroyed'):
            with self.subTest(name=name):
                self.assertTrue(callable(getattr(layer, name, None)), name)

    def test_removed_instance_is_not_treated_as_on_board(self):
        gs, actions = self.state(self_support=(layer.CARD_HAGO,),
                                 self_hand=(ORDER_CARD,))
        observer = self.unit(gs, 'self', layer.CARD_HAGO)
        order = self.hand_card(gs, 'self', ORDER_CARD)
        gs.players['self'].remove_from_board(observer)
        self.assertIsNotNone(observer.zone)              # `inst.zone` 在 remove 后不变
        before = layer.snapshot(actions)
        self.assertIsNone(layer.on_order_used(actions, 'self', order),
                          '已离场的观察者不算在场（按真实格位判定，不读 inst.zone）')
        self.assert_zero_change(before, actions)

    def test_no_log_on_miss(self):
        gs, actions = self.state()
        layer.on_order_used(actions, 'self', None)
        layer.on_hq_defense_gained(actions, 'self', 0)
        layer.on_enemy_revealed_played(actions, 'self', None)
        layer.on_destroyed(actions, None)
        self.assertEqual(layer.layer_logs(gs), [], '未命中不得写本层日志')

    def test_no_card_facts_construction_per_call(self):
        constructed = []
        original = CardFacts.__init__

        def counting_init(self, *args, **kwargs):
            constructed.append(1)
            return original(self, *args, **kwargs)

        CardFacts.__init__ = counting_init
        try:
            gs, actions = self.state(self_support=(layer.CARD_HAGO, layer.CARD_CHIRO,
                                                   layer.CARD_LYSANDER),
                                     self_hand=(ORDER_CARD,),
                                     enemy_hand=(ORDER_CARD,))
            order = self.hand_card(gs, 'self', ORDER_CARD)
            enemy_order = self.hand_card(gs, 'opp', ORDER_CARD)
            revealed_state.reveal(gs, enemy_order)
            layer.on_order_used(actions, 'self', order)
            layer.on_hq_defense_gained(actions, 'opp', 2)
            layer.on_enemy_revealed_played(actions, 'self', enemy_order)
        finally:
            CardFacts.__init__ = original
        self.assertEqual(constructed, [], '调用期间不得构造 CardFacts')

    def test_template_runs_are_cached(self):
        gs, actions = self.state(self_support=(layer.CARD_HAGO,),
                                 self_hand=(ORDER_CARD,))
        order = self.hand_card(gs, 'self', ORDER_CARD)
        layer.on_order_used(actions, 'self', order)
        first = layer._template_run('bilateral_order_hq_damage',
                                    '双方使用指令时，对其总部造成 1 点伤害。')
        second = layer._template_run('bilateral_order_hq_damage',
                                     '双方使用指令时，对其总部造成 1 点伤害。')
        self.assertIs(first, second, '模板 run 模块级缓存')


if __name__ == '__main__':
    unittest.main(verbosity=2)
