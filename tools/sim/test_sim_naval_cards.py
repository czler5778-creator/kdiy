"""海军牌判定（所有者 2026-10-17 口径）与「使用海军牌时」观察者。

口径：①牌名前缀＝各国海军缩写（KM/USS/HMS/IJN/RM/ORP/HMAS，德国潜艇 `U-`）；
②有些牌让**卡组顶**"算作海军"（`RM 罗马号`／`betasom` 有限时、`lovat_scouts` 常驻）。
判定层：`naval_rules`（静态 `is_naval_card`、动态 `is_naval_instance`、`grant_deck_top` + `expire`）。
观察者：`used_card_face` 新增 `('naval', True)` 过滤，并支持复合正文按「，」逐句执行。
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state
import naval_rules
import used_card_face

WATCHER = '2_marine_division'        # 一回合一次，友方使用海军牌时，对敌方总部造成 3 点伤害
NAVAL_ORDER = 'km_bismarck'          # KM 前缀 ⇒ 海军牌
NON_NAVAL = 'sincerely_yours'        # 非海军
UBOAT = 'u16'                        # U- 前缀 ⇒ 海军


class NavalCardTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _setup(self, hand, support, opp_support=None):
        gs = build_state(self.facts, {'self': {'cp': 60, 'slots': 10, 'deck': ['102nd_rifles'] * 8,
                                               'hand': list(hand), 'support': list(support)},
                                      'opp': {'cp': 60, 'slots': 10,
                                              'deck': ['102nd_rifles'] * 8,
                                              'support': list(opp_support or [])}})
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def test_static_naval_detection_by_prefix(self):
        for cid in ('km_bismarck', 'uss_missouri', 'hms_belfast', 'ijn_yamato',
                    'rm_roma', 'orp_orze', 'hmas_warramunga', UBOAT):
            with self.subTest(card=cid):
                self.assertTrue(naval_rules.is_naval_card(self.facts, cid),
                                '%s 应判定为海军牌' % cid)
        for cid in (NON_NAVAL, 'bt7', 'pzl_p_7', 'kv1_1939' if 'kv1_1939' in self.facts.catalog.cards else 'pzl_p_7'):
            with self.subTest(card=cid):
                self.assertFalse(naval_rules.is_naval_card(self.facts, cid),
                                 '%s 不应判定为海军牌（反例）' % cid)

    def test_granted_deck_top_counts_as_naval_and_expires(self):
        gs, _actions = self._setup([], [])
        gs.turn = 5
        naval_rules.grant_deck_top(gs, 'self', until_turn=6)
        top = gs.players['self'].deck[0]
        self.assertTrue(naval_rules.is_naval_instance(gs, top), '卡组顶应"算作海军"')
        second = gs.players['self'].deck[1]
        self.assertFalse(naval_rules.is_naval_instance(gs, second), '非卡组顶不算（反例）')
        gs.turn = 7
        self.assertEqual(len(naval_rules.expire(gs, 'self')), 1, '到回合应被清理')
        self.assertFalse(naval_rules.is_naval_instance(gs, top), '到期后不再算海军')

    def test_using_a_naval_card_triggers_the_observer(self):
        """`km_bismarck` 自身也打总部伤害 ⇒ 用**有/无观察者对照差**证明观察者贡献恰好 3。"""
        gs0, actions0 = self._setup([NAVAL_ORDER], [])
        order0 = next(i for i in gs0.players['self'].hand if i.card_id == NAVAL_ORDER)
        res0 = actions0.play_order('self', order0)
        self.assertTrue(res0['ok'], res0)
        hq_without = gs0.players['opp'].hq

        gs, actions = self._setup([NAVAL_ORDER], [WATCHER])
        order = next(i for i in gs.players['self'].hand if i.card_id == NAVAL_ORDER)
        result = actions.play_order('self', order)
        self.assertTrue(result['ok'], result)
        receipts = result.get('used_card_face') or []
        self.assertTrue(receipts, '使用海军牌后应触发观察者')
        self.assertIn('damage_hq', receipts[0]['templates'])
        self.assertEqual(hq_without - gs.players['opp'].hq, 3,
                         '「对敌方总部造成 3 点伤害」应真的生效（对照差＝3）')

    def test_uboat_instance_is_naval_at_the_detection_layer(self):
        """`U-16` 是**指令**且正文含「若」⇒ 指令路径 fail-closed（属其它承接项）。

        本项只验证**判定层**：`U-` 前缀的实例 `is_naval_instance` 为真，
        且 `used_card_face` 的 naval 过滤会把它认成海军牌（这正是那 5 张观察者要的输入）。
        """
        if UBOAT not in self.facts.catalog.cards:
            self.skipTest('卡池没有 U-16')
        gs, _actions = self._setup([], [])
        uboat = gs.new_instance(UBOAT, 'self', 'hand')
        gs.players['self'].hand.append(uboat)
        self.assertTrue(naval_rules.is_naval_instance(gs, uboat), 'U- 前缀应判定为海军牌')
        self.assertTrue(used_card_face._matches_filter(gs, uboat, ('naval', True)),
                        'naval 过滤器应把 U- 潜艇认作海军牌')
        plain = gs.new_instance('101_infantry_regiment', 'self', 'hand')
        gs.players['self'].hand.append(plain)
        self.assertFalse(used_card_face._matches_filter(gs, plain, ('naval', True)),
                         '普通单位不是海军牌（反例）')

    def test_non_naval_card_does_not_trigger(self):
        gs, actions = self._setup([NON_NAVAL], [WATCHER])
        order = next(i for i in gs.players['self'].hand if i.card_id == NON_NAVAL)
        hq_before = gs.players['opp'].hq
        result = actions.play_order('self', order)
        self.assertTrue(result['ok'], result)
        self.assertNotIn('used_card_face', result, '非海军牌不得触发（反例）')
        self.assertEqual(gs.players['opp'].hq, hq_before)

    def test_same_seed_replay_is_identical(self):
        snaps = []
        for _ in range(2):
            gs, actions = self._setup([NAVAL_ORDER], [WATCHER])
            order = next(i for i in gs.players['self'].hand if i.card_id == NAVAL_ORDER)
            res = actions.play_order('self', order)
            snaps.append(([r.get('templates') for r in (res.get('used_card_face') or [])],
                          gs.players['opp'].hq))
        self.assertEqual(snaps[0], snaps[1])


if __name__ == '__main__':
    unittest.main(verbosity=2)
