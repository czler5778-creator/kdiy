"""轮 167 守卫：情报 → 明牌账本桥接（R42）。

调查结论：卡池 11 张 EN 含 "reveal" 的卡全是**隐蔽(covert)揭示**，与"明牌"（敌方手牌身份已知）不同；
池内没有直接"把敌方手牌变明牌"的卡 ⇒ 明牌来源＝**情报(Intel)**。本层把情报读数接进 `revealed_state`：
台上单位 `intelN` 合计 ⇒ 对方手牌前 N 张视为明牌（与 `randomness.visible_hand` 同口径），并与显式揭示账本取并集。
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
import revealed_intel_bridge as bridge
import revealed_state

INTEL_UNIT = '10th_recon'          # intel1
INTEL_UNIT_2 = '56th_recon'        # intel1
COMMANDO = 'no_10_commando'


class RevealedIntelBridgeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _setup(self, *, support=(), hand=(), opp_hand=('radar', 'sincerely_yours', 'punish'), opp_support=()):
        gs = build_state(self.facts, {'self': {'cp': 30, 'slots': 12, 'deck': ['102nd_rifles'] * 6,
                                               'hand': list(hand), 'support': list(support)},
                                      'opp': {'cp': 30, 'slots': 12, 'deck': ['102nd_rifles'] * 6,
                                              'hand': list(opp_hand), 'support': list(opp_support),
                                              'hq': 20}})
        gs.active = 'self'
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    # ① 情报读数与可见槽位
    def test_intel_value_stacks(self):
        """R44a：情报**可叠加**（情报1＋情报2＝3）。"""
        gs, _actions = self._setup(support=[INTEL_UNIT])
        self.assertEqual(bridge.intel_value(gs, 'self'), 1)
        gs2, _ = self._setup(support=[INTEL_UNIT, INTEL_UNIT_2])
        self.assertEqual(bridge.intel_value(gs2, 'self'), 2, '情报按场上单位合计')
        gs3, _ = self._setup(support=[])
        self.assertEqual(bridge.intel_value(gs3, 'self'), 0)
        self.assertEqual(bridge.count(gs3, 'opp'), 0, '无情报无揭示 ⇒ 明牌 0')

    def test_intel_marks_random_unseen_cards_persistently(self):
        """R44a：随机看**未看见**的 N 张并**标记为明牌**（持久账本，不是位置推演）。"""
        gs, _actions = self._setup(support=[INTEL_UNIT, INTEL_UNIT_2])
        marked = bridge.revealed_in_hand(gs, 'opp')
        self.assertEqual(len(marked), 2, '情报合计 2 ⇒ 标记 2 张')
        hand_ids = {getattr(inst, 'inst', id(inst)) for inst in gs.players['opp'].hand}
        self.assertTrue({getattr(inst, 'inst', id(inst)) for inst in marked} <= hand_ids)
        # 持久：再次读取不重复补看，标记保持
        again = bridge.revealed_in_hand(gs, 'opp')
        self.assertEqual([getattr(i, 'inst', id(i)) for i in again],
                         [getattr(i, 'inst', id(i)) for i in marked], '同回合不重复补看（惰性一次/回合）')

    def test_count_merges_explicit_and_intel_marks(self):
        gs, _actions = self._setup(opp_hand=('radar', 'sincerely_yours', 'punish'))
        revealed_state.reveal(gs, gs.players['opp'].hand[2])   # 显式揭示一张
        self.assertEqual(bridge.count(gs, 'opp'), 1, '尚无情报 ⇒ 只有显式 1 张')
        bridge.sync_intel(gs, 'self')                          # 无情报单位 ⇒ 不补看
        self.assertEqual(bridge.count(gs, 'opp'), 1)

    # ② 消费者现在**无需手工揭示**也能工作
    def test_act_on_intel_uses_intel_derived_revealed(self):
        gs, actions = self._setup(support=[INTEL_UNIT], hand=['act_on_the_intel'],
                                  opp_support=['101_infantry_regiment'])
        enemy = next(i for i in gs.players['opp'].units_on_board())
        result = actions.play_order('self', gs.players['self'].hand[0], target=enemy)
        actions.drain_events()
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['amount'], 1, '情报 1 ⇒ 明牌 1')
        self.assertEqual(enemy.damage, 1)

    def test_agency_copies_intel_visible_card(self):
        gs, actions = self._setup(support=[INTEL_UNIT], hand=['agency_africa'])
        result = actions.play_order('self', gs.players['self'].hand[0])
        actions.drain_events()
        self.assertTrue(result['ok'], result)
        marked = {inst.card_id for inst in bridge.revealed_in_hand(gs, 'opp')}
        self.assertIn(result['copied'], marked, 'R44：复制到的必须是已标记为明牌的牌之一（随机取）')
        self.assertIn(result['copied'], {inst.card_id for inst in gs.players['opp'].hand})

    def test_infiltrate_damage_scales_with_intel(self):
        gs, actions = self._setup(support=[INTEL_UNIT, COMMANDO], hand=['infiltrate'],
                                  opp_hand=('radar', 'sincerely_yours'))
        hq_before = gs.players['opp'].hq
        result = actions.play_order('self', gs.players['self'].hand[0])
        actions.drain_events()
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['amount'], 1)
        # 轮 329：夹具里的 COMMANDO=`no_10_commando` 已接线（友方英国指令后随机 1 伤，空场只能打总部）
        # ⇒ 期望值再 -1。
        self.assertEqual(gs.players['opp'].hq, hq_before - 1 - 1, '空场目标只有 HQ（含 no_10_commando 1 伤）')

    def test_lysander_requires_explicit_reveal_not_just_intel(self):
        """**仅有情报不算"使用明牌"**：情报只推导"哪些手牌可见"（静态计数）；"被使用的牌当初是否明牌"
        需要出牌前位置信息（引擎未保留）⇒ 待所有者裁定；裁定前只认显式账本、宁可不触发也不猜。
        （`lysander_pl` 自带 intel2：若按"情报≥1⇒明牌"的保守近似，它会对自己任何敌方出牌恒触发——明显不符牌文。）
        """
        gs, actions = self._setup(hand=['radar'], opp_support=['lysander_pl', INTEL_UNIT])
        result = actions.play_order('self', gs.players['self'].hand[0])
        actions.drain_events()
        receipts = [r for r in (result.get('used_card_face') or []) if r.get('template')]
        self.assertEqual(receipts, [], '情报可见不等于该张牌是明牌（保守口径）')
        # radar 自身会改 HQ ⇒ 用同种子**对照态**（无观察者）比较，隔离观察者伤害
        gs_ctrl, actions_ctrl = self._setup(hand=['radar'])
        actions_ctrl.play_order('self', gs_ctrl.players['self'].hand[0])
        actions_ctrl.drain_events()
        self.assertEqual(gs.players['self'].hq, gs_ctrl.players['self'].hq,
                         '不应有观察者伤害（情报可见≠明牌）')

    def test_lysander_triggers_on_explicit_revealed_play(self):
        """显式揭示账本命中的牌被使用 ⇒ 触发（与轮 166 的差异法一致）。"""
        gs, actions = self._setup(hand=['radar'], opp_support=['lysander_pl'])
        revealed_state.reveal(gs, gs.players['self'].hand[0])
        result = actions.play_order('self', gs.players['self'].hand[0])
        actions.drain_events()
        receipts = [r for r in (result.get('used_card_face') or []) if r.get('template')]
        self.assertTrue(receipts, '显式明牌被使用应触发观察者')
        self.assertEqual(receipts[0]['amount'], 1)


    # ③ 轮 168 已修的两张"半执行"（此前条件句被静默丢弃）
    def test_half_execution_cards_now_bind_full_templates(self):
        """`punish`/`7th_recon` 在轮 168 已改绑整句模板（条件不再被丢弃）。"""
        cases = {'punish': ('order', 'discard_random_enemy_then_draw_if_revealed'),
                 '7th_recon': ('infantry', 'draw_if_enemy_revealed')}
        for card_id, (card_type, template) in cases.items():
            with self.subTest(card=card_id):
                card = self.facts.get(card_id)
                compiled = compile_effect((card.get('effect') or '').strip(), card_type)
                self.assertEqual(compiled['name'], template)

    def test_same_seed_replay_is_identical(self):
        snaps = []
        for _ in range(2):
            gs, actions = self._setup(support=[INTEL_UNIT, COMMANDO], hand=['infiltrate'],
                                      opp_hand=('radar', 'sincerely_yours'))
            result = actions.play_order('self', gs.players['self'].hand[0])
            actions.drain_events()
            snaps.append((result.get('ok'), result.get('amount'),
                          tuple((h['target'], h['amount']) for h in result.get('hits') or [])))
        self.assertEqual(snaps[0], snaps[1])


if __name__ == '__main__':
    unittest.main(verbosity=2)
