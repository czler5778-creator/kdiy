"""明牌批（goal 轮 163；所有者裁定 R42「明牌按状态建模」）。

三张卡：`act_on_the_intel`（对 1 个敌方目标造成=敌方明牌数的伤害）／`agency_africa`（随机将 1 张敌方明牌复制入手）／
`orp_orze`（使 1 张敌方明牌 +2 花费）。状态层 `revealed_state.py`：实例级明牌集合，揭示后持续到离开手牌。
`lysander_pl` 为观察者面（编译结构性 None、运行时生效）；`infiltrate` 于轮 166 接通。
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
import revealed_state


class RevealedBatchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _setup(self):
        gs = build_state(self.facts, {'self': {'cp': 30, 'slots': 12,
                                               'deck': ['102nd_rifles'] * 6,
                                               'hand': ['act_on_the_intel', 'agency_africa', 'orp_orze']},
                                      'opp': {'cp': 30, 'slots': 12,
                                              'deck': ['102nd_rifles'] * 6,
                                              'hand': ['radar', 'sincerely_yours'],
                                              'support': ['101_infantry_regiment'], 'hq': 20}})
        gs.active = 'self'
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def _order(self, gs, card_id):
        return next(i for i in gs.players['self'].hand if i.card_id == card_id)

    # ① 绑定（含两张"不做"的反向断言）
    def test_three_cards_bind_and_two_remain_unmatched(self):
        for card_id, template in (('act_on_the_intel', 'intel_revealed_damage'),
                                  ('agency_africa', 'copy_random_enemy_revealed'),
                                  ('orp_orze', 'revealed_cost_delta')):
            with self.subTest(card=card_id):
                text = (self.facts.get(card_id).get('effect') or '').strip()
                self.assertEqual(compile_effect(text, 'order')['name'], template)
        # 轮 335：`lysander_pl` 已补编译桥（`effects_wired_observer_compile`）⇒ 编译出桥模板；
        # 运行仍走既有观察者通道（`effects_revealed_observer_batch`）。
        for card_id, template in (('lysander_pl', 'lysander_pl_compile'),):
            with self.subTest(matched=card_id):
                text = (self.facts.get(card_id).get('effect') or '').strip()
                self.assertEqual(compile_effect(text, self.facts.get(card_id).get('type'))['name'],
                                 template)

    # ② 明牌账本
    def test_revealed_ledger_tracks_hand_cards(self):
        gs, _actions = self._setup()
        first, second = list(gs.players['opp'].hand)
        self.assertEqual(revealed_state.count(gs, 'opp'), 0)
        revealed_state.reveal(gs, first)
        self.assertTrue(revealed_state.is_revealed(gs, first))
        self.assertEqual(revealed_state.count(gs, 'opp'), 1)
        revealed_state.reveal(gs, second)
        self.assertEqual(revealed_state.count(gs, 'opp'), 2)
        first.zone = 'discard'                      # 离开手牌 ⇒ 不再计入明牌
        self.assertEqual(revealed_state.count(gs, 'opp'), 1)

    # ③ act_on_the_intel：伤害＝敌方明牌数；单位/总部两种目标；无明牌 ⇒ 0 伤害
    def test_intel_damage_equals_revealed_count(self):
        gs, actions = self._setup()
        for inst in gs.players['opp'].hand:
            revealed_state.reveal(gs, inst)
        enemy = next(i for i in gs.players['opp'].units_on_board())
        result = actions.play_order('self', self._order(gs, 'act_on_the_intel'), target=enemy)
        actions.drain_events()
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['amount'], 2)
        self.assertEqual(enemy.damage, 2)

    def test_intel_damage_to_hq(self):
        gs, actions = self._setup()
        for inst in gs.players['opp'].hand:
            revealed_state.reveal(gs, inst)
        hq_before = gs.players['opp'].hq
        result = actions.play_order('self', self._order(gs, 'act_on_the_intel'), target='HQ')
        actions.drain_events()
        self.assertTrue(result['ok'], result)
        self.assertEqual(gs.players['opp'].hq, hq_before - 2)

    def test_intel_zero_revealed_deals_no_damage(self):
        gs, actions = self._setup()
        enemy = next(i for i in gs.players['opp'].units_on_board())
        result = actions.play_order('self', self._order(gs, 'act_on_the_intel'), target=enemy)
        actions.drain_events()
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['amount'], 0)
        self.assertEqual(enemy.damage, 0)

    # ④ agency_africa：随机复制敌方明牌；无明牌 ⇒ 拒绝且零改动
    def test_agency_copies_a_revealed_card(self):
        gs, actions = self._setup()
        pool = [inst.card_id for inst in gs.players['opp'].hand]
        revealed_state.reveal(gs, gs.players['opp'].hand[0])
        hand_before = [inst.card_id for inst in gs.players['self'].hand]
        result = actions.play_order('self', self._order(gs, 'agency_africa'))
        actions.drain_events()
        self.assertTrue(result['ok'], result)
        self.assertIn(result['copied'], pool)
        new_cards = [i.card_id for i in gs.players['self'].hand if i.card_id not in hand_before]
        self.assertEqual(new_cards, [result['copied']], '手牌应新增该复制')

    def test_agency_refuses_without_revealed_cards(self):
        gs, actions = self._setup()
        hand_size = len(gs.players['self'].hand)
        result = actions.play_order('self', self._order(gs, 'agency_africa'))
        actions.drain_events()
        self.assertFalse(result.get('ok'), result)
        self.assertIn('明牌', result.get('reason', ''))
        self.assertEqual(len(gs.players['self'].hand), hand_size, '拒绝路径零状态改动')

    # ⑤ orp_orze：明牌 +2 花费；非明牌/友方目标拒绝
    def test_orp_orze_raises_revealed_card_cost(self):
        gs, actions = self._setup()
        target = gs.players['opp'].hand[0]
        revealed_state.reveal(gs, target)
        result = actions.play_order('self', self._order(gs, 'orp_orze'), target=target)
        actions.drain_events()
        self.assertTrue(result['ok'], result)
        self.assertEqual(target.cost_delta, 2)

    def test_orp_orze_refuses_non_revealed_target(self):
        gs, actions = self._setup()
        target = gs.players['opp'].hand[0]
        result = actions.play_order('self', self._order(gs, 'orp_orze'), target=target)
        actions.drain_events()
        self.assertFalse(result.get('ok'), result)
        self.assertEqual(target.cost_delta, 0, '拒绝路径零状态改动')

    # ⑥ 同种子（agency 随机）
    def test_same_seed_random_replay_is_identical(self):
        snaps = []
        for _ in range(2):
            gs, actions = self._setup()
            revealed_state.reveal(gs, gs.players['opp'].hand[0])
            result = actions.play_order('self', self._order(gs, 'agency_africa'))
            actions.drain_events()
            snaps.append((result.get('ok'), result.get('copied')))
        self.assertEqual(snaps[0], snaps[1])


if __name__ == '__main__':
    unittest.main(verbosity=2)
