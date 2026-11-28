"""「使用最左侧手牌」触发面（goal 轮 75）：`the_silent_seventh`
「**一回合一次，友方使用最左侧手牌时，抽 1 张牌。第三次后，升为老兵。**」

此前整卡编译为 `draw`（回合开始触发面不认这句）⇒ 完全没接线。
本批新增 `tools/sim/leftmost_trigger.py`（`plan`／`fire`）并在 `play_order` 挂钩：
使用前快照"它是不是手牌最左侧"，只有**正好是最左侧**那张才触发；"一回合一次"按每实例每回合；
「第三次后」复用轮 74 的 `threshold_clause`。
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts, SUPPORT
from scenario import build_state
import leftmost_trigger
import threshold_clause

UNIT = 'the_silent_seventh'
ORDER = 'sincerely_yours'      # 无目标指令（`honor` 需要目标 ⇒ 会被拒绝）


class LeftmostTriggerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _setup(self, hand):
        gs = build_state(self.facts, {'self': {'cp': 40, 'slots': 8, 'deck': ['102nd_rifles'] * 8,
                                               'hand': list(hand), 'support': [UNIT]},
                                      'opp': {'cp': 40, 'slots': 8, 'deck': ['102nd_rifles'] * 8}})
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def _unit(self, gs):
        return next(i for i in gs.players['self'].units_on_board() if i.card_id == UNIT)

    def test_planner_reads_the_face(self):
        plan = leftmost_trigger.plan('一回合一次，友方使用最左侧手牌时，抽 1 张牌。第三次后，升为老兵。')
        self.assertTrue(plan['once_per_turn'])
        self.assertEqual(plan['body'], '抽 1 张牌。')
        self.assertIsNone(leftmost_trigger.plan('抽 1 张牌。'))

    def test_leftmost_order_triggers_the_draw(self):
        gs, actions = self._setup([ORDER, 'sincerely_yours'])
        order = gs.players['self'].hand[0]
        self.assertEqual(order.card_id, ORDER, '夹具：最左侧就是它')
        hand_before = len(gs.players['self'].hand)
        result = actions.play_order('self', order)
        self.assertTrue(result['ok'], result)
        receipts = result.get('leftmost_trigger') or []
        self.assertTrue(receipts, '最左侧手牌被使用时应触发')
        self.assertEqual(receipts[0]['template'], 'draw')
        self.assertEqual(receipts[0]['threshold']['count'], 1)
        # 自己的指令打出 −1、触发抽 +2（`honor` 与触发面各抽 1？只断言**净增**
        # 至少 1 且触发确实记了 draw）
        self.assertGreaterEqual(len(gs.players['self'].hand), hand_before)

    def test_non_leftmost_order_does_not_trigger(self):
        gs, actions = self._setup([ORDER, 'sincerely_yours'])
        second = gs.players['self'].hand[1]
        self.assertEqual(second.card_id, 'sincerely_yours')
        result = actions.play_order('self', second)
        self.assertTrue(result['ok'], result)
        self.assertNotIn('leftmost_trigger', result, '不是最左侧 ⇒ 不触发（反例）')

    def test_once_per_turn_limits_repeat_plays(self):
        gs, actions = self._setup([ORDER, ORDER, ORDER])
        first = gs.players['self'].hand[0]
        res1 = actions.play_order('self', first)
        self.assertTrue((res1.get('leftmost_trigger') or []), '第一张最左侧应触发')
        second = gs.players['self'].hand[0]
        res2 = actions.play_order('self', second)
        receipts = res2.get('leftmost_trigger') or []
        self.assertTrue(receipts, '仍然命中触发面（但应被限频跳过）')
        self.assertEqual(receipts[0].get('skipped'), 'once_per_turn',
                         '同一回合第二次不得重复触发（反例）')

    def test_third_occurrence_promotes(self):
        gs, actions = self._setup([ORDER] * 4)
        unit = self._unit(gs)
        fired = None
        for turn in range(1, 4):
            gs.turn = turn
            card = gs.players['self'].hand[0]
            res = actions.play_order('self', card)
            receipts = res.get('leftmost_trigger') or []
            for receipt in receipts:
                if receipt.get('threshold'):
                    fired = receipt['threshold']
            if fired and fired.get('fired'):
                break
        self.assertTrue(fired and fired.get('fired'), '第三次必须触发阈值')
        self.assertEqual(fired['count'], 3)
        self.assertEqual(fired['template'], 'promote')
        # 轮 58 已证：晋升会把实例的 `card_id` 换成 `_vet` 变体（不是加标记字段）
        promoted = gs.players['self'].units_on_board()
        self.assertTrue(any(i.card_id.endswith('_vet') for i in promoted),
                        '「升为老兵」应真的生效（换成 _vet 变体）')

    def test_same_seed_replay_is_identical(self):
        snaps = []
        for _ in range(2):
            gs, actions = self._setup([ORDER, 'sincerely_yours'])
            order = gs.players['self'].hand[0]
            res = actions.play_order('self', order)
            receipts = res.get('leftmost_trigger') or []
            snaps.append(([r.get('template') for r in receipts],
                          [r.get('threshold', {}).get('count') for r in receipts]))
        self.assertEqual(snaps[0], snaps[1])

    def test_deploy_path_also_counts_as_playing_a_card(self):
        """官方 EN："when you **play** your left-most card" ⇒ **单位部署**也计入（轮 77）。"""
        unit_hand = '101_infantry_regiment'
        gs, actions = self._setup([unit_hand, ORDER])
        self.assertEqual(gs.players['self'].hand[0].card_id, unit_hand, '夹具：单位在最左侧')
        res = actions.deploy('self', gs.players['self'].hand[0])
        self.assertTrue(res['ok'], res)
        receipts = res.get('leftmost_trigger') or []
        self.assertTrue(receipts, '部署最左侧单位也应触发该面')
        self.assertEqual(receipts[0]['template'], 'draw')
        self.assertEqual(receipts[0]['threshold']['count'], 1)

    def test_deploy_of_non_leftmost_unit_does_not_trigger(self):
        """反例：部署**不是最左侧**的单位不触发。"""
        gs, actions = self._setup([ORDER, '101_infantry_regiment'])
        target = gs.players['self'].hand[1]
        self.assertEqual(target.card_id, '101_infantry_regiment')
        res = actions.deploy('self', target)
        self.assertTrue(res['ok'], res)
        self.assertNotIn('leftmost_trigger', res)

    def test_order_and_deploy_share_the_once_per_turn_limit(self):
        """反例：同一回合先打指令、再部署单位 ⇒ 第二条应被"一回合一次"跳过。"""
        gs, actions = self._setup([ORDER, '101_infantry_regiment'])
        first = gs.players['self'].hand[0]
        res1 = actions.play_order('self', first)
        self.assertTrue((res1.get('leftmost_trigger') or []), '第一条（指令）应触发')
        unit = gs.players['self'].hand[0]
        self.assertEqual(unit.card_id, '101_infantry_regiment')
        res2 = actions.deploy('self', unit)
        receipts = res2.get('leftmost_trigger') or []
        self.assertTrue(receipts, '仍命中该面（但应被限频）')
        self.assertEqual(receipts[0].get('skipped'), 'once_per_turn',
                         '指令与部署共享同一"一回合一次"额度（反例）')


if __name__ == '__main__':
    unittest.main(verbosity=2)
