"""明牌观察者 + 突击队批（goal 轮 166；依据 R41/R42）。

  · `lysander_pl`「敌方使用明牌时，对其总部造成 1 点伤害。」——**观察者面**（与 `the_holy_boys` 同"牌被使用后"通道），
    编译结构性 None、运行时生效；对象＝使用明牌那一方的总部（确定性，R41 不选靶）。
  · `infiltrate`「每个友方突击队随机对 1 个敌方目标造成等同于敌方明牌数的伤害。」——编译绑定；
    「突击队」依据 `card_word_filters`（R26 的 6 张 `*_commando`）；随机目标用引擎 RNG。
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
import card_word_filters
import effects_revealed_observer_batch as observer
import revealed_state

COMMANDO = 'no_10_commando'
COMMANDO_B = 'no_1_commando'


class RevealedObserverTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _setup(self, *, self_hand, self_support=(), opp_support=(), opp_hand=(),
               self_hq=20, opp_hq=20, opp_units=False):
        opp = {'cp': 30, 'slots': 12, 'deck': ['102nd_rifles'] * 6, 'hq': opp_hq,
               'hand': list(opp_hand), 'support': list(opp_support)}
        if opp_units:
            opp['support'] = list(opp_support) + ['101_infantry_regiment']
        gs = build_state(self.facts, {'self': {'cp': 30, 'slots': 12, 'deck': ['102nd_rifles'] * 6,
                                               'hand': list(self_hand), 'support': list(self_support),
                                               'hq': self_hq},
                                      'opp': opp})
        gs.active = 'self'
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    # ① lysander_pl：观察者面可解析；编译结构性 None（通道差异，如实写）
    def test_lysander_plan_and_channel(self):
        text = (self.facts.get('lysander_pl').get('effect') or '').strip()
        self.assertEqual(observer.lysander_plan(text), {'amount': 1})
        # 轮 335：补了编译桥（编译尺可得 plan），运行仍走"牌被使用后"观察者通道。
        plan = compile_effect(text, 'fighter')
        self.assertEqual(plan['name'], 'lysander_pl_compile')

    # ② 敌方使用明牌 ⇒ 使用方总部 -1（差异法隔离该卡自身效果）
    def test_enemy_revealed_play_damages_their_hq(self):
        gs_ctrl, actions_ctrl = self._setup(self_hand=['radar'])
        actions_ctrl.play_order('self', gs_ctrl.players['self'].hand[0])
        actions_ctrl.drain_events()
        hq_control = gs_ctrl.players['self'].hq

        gs, actions = self._setup(self_hand=['radar'], opp_support=['lysander_pl'])
        revealed_state.reveal(gs, gs.players['self'].hand[0])
        result = actions.play_order('self', gs.players['self'].hand[0])
        actions.drain_events()
        receipts = [r for r in (result.get('used_card_face') or []) if r.get('template')]
        self.assertTrue(receipts, '使用明牌应触发观察者回执')
        self.assertEqual(receipts[0]['template'], 'revealed_play_observer')
        self.assertEqual(receipts[0]['amount'], 1)
        self.assertEqual(gs.players['self'].hq, hq_control - 1,
                         '使用明牌的一方总部应比对照态再少 1 点')

    # ③ 未揭示的牌不触发（反例）
    def test_unrevealed_play_does_not_trigger(self):
        gs_ctrl, actions_ctrl = self._setup(self_hand=['radar'])
        actions_ctrl.play_order('self', gs_ctrl.players['self'].hand[0])
        actions_ctrl.drain_events()

        gs, actions = self._setup(self_hand=['radar'], opp_support=['lysander_pl'])
        result = actions.play_order('self', gs.players['self'].hand[0])
        actions.drain_events()
        receipts = result.get('used_card_face') or []
        self.assertTrue(receipts, '观察者仍会给出"未揭示"回执')
        self.assertEqual(receipts[0].get('skipped'), 'not_revealed')
        self.assertEqual(gs.players['self'].hq, gs_ctrl.players['self'].hq,
                         'HQ 与对照态一致（未揭示 ⇒ 零伤害）')

    # ④ infiltrate：编译绑定；每个突击队=敌方明牌数伤害；随机目标
    def test_infiltrate_binds(self):
        text = (self.facts.get('infiltrate').get('effect') or '').strip()
        compiled = compile_effect(text, 'order')
        self.assertEqual(compiled['name'], 'infiltrate_commando_revealed_damage')
        self.assertFalse(compiled['requires_target'], 'R41：被动/自动目标不选靶')

    def test_infiltrate_each_commando_deals_revealed_count(self):
        gs = build_state(self.facts, {'self': {'cp': 30, 'slots': 12, 'deck': ['102nd_rifles'] * 6,
                                               'hand': ['infiltrate'],
                                               'support': [COMMANDO, COMMANDO_B]},
                                      'opp': {'cp': 30, 'slots': 12, 'deck': ['102nd_rifles'] * 6,
                                              'hand': ['radar', 'sincerely_yours'], 'hq': 20}})
        gs.active = 'self'
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        for inst in gs.players['opp'].hand:
            revealed_state.reveal(gs, inst)
        hq_before = gs.players['opp'].hq
        result = actions.play_order('self', gs.players['self'].hand[0])
        actions.drain_events()
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['amount'], 2, '伤害＝敌方明牌数')
        self.assertEqual(len(result['hits']), 2, '每个友方突击队各命中一次')
        self.assertTrue(all(hit['amount'] == 2 for hit in result['hits']))
        # 轮 329：`no_10_commando` 已接线（友方英国指令后随机 1 伤）⇒ 夹具里的该单位会再打 1 点。
        self.assertEqual(gs.players['opp'].hq, hq_before - 4 - 1,
                         '2 个突击队 × 2 点 + no_10_commando 1 点（空场只有 HQ）')

    def test_infiltrate_zero_revealed_is_zero_damage(self):
        gs = build_state(self.facts, {'self': {'cp': 30, 'slots': 12, 'deck': ['102nd_rifles'] * 6,
                                               'hand': ['infiltrate'], 'support': [COMMANDO]},
                                      'opp': {'cp': 30, 'slots': 12, 'deck': ['102nd_rifles'] * 6,
                                              'hq': 20}})
        gs.active = 'self'
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        result = actions.play_order('self', gs.players['self'].hand[0])
        actions.drain_events()
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['amount'], 0)
        # 轮 329：同因，`no_10_commando` 在打英国指令后随机 1 伤（空场 ⇒ 只可能打总部）。
        self.assertEqual(gs.players['opp'].hq, 19)

    def test_infiltrate_without_commando_is_refused(self):
        gs = build_state(self.facts, {'self': {'cp': 30, 'slots': 12, 'deck': ['102nd_rifles'] * 6,
                                               'hand': ['infiltrate'], 'support': ['101_infantry_regiment']},
                                      'opp': {'cp': 30, 'slots': 12, 'deck': ['102nd_rifles'] * 6,
                                              'hq': 20}})
        gs.active = 'self'
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        revealed_state.reveal(gs, gs.players['opp'].hand[0]) if gs.players['opp'].hand else None
        result = actions.play_order('self', gs.players['self'].hand[0])
        actions.drain_events()
        self.assertFalse(result.get('ok'), result)
        self.assertIn('突击队', result.get('reason', ''))

    def test_commando_word_basis(self):
        gs = build_state(self.facts, {'self': {'cp': 10, 'slots': 10, 'deck': ['102nd_rifles'] * 5,
                                               'support': [COMMANDO]},
                                      'opp': {'cp': 10, 'slots': 10, 'deck': ['102nd_rifles'] * 5}})
        unit = next(i for i in gs.players['self'].units_on_board() if i.card_id == COMMANDO)
        self.assertIs(card_word_filters.matches_word(self.facts, unit, '突击队'), True)

    def test_same_seed_random_replay_is_identical(self):
        snaps = []
        for _ in range(2):
            gs = build_state(self.facts, {'self': {'cp': 30, 'slots': 12, 'deck': ['102nd_rifles'] * 6,
                                                   'hand': ['infiltrate'],
                                                   'support': [COMMANDO, COMMANDO_B]},
                                          'opp': {'cp': 30, 'slots': 12, 'deck': ['102nd_rifles'] * 6,
                                                  'hand': ['radar', 'sincerely_yours'],
                                                  'support': ['101_infantry_regiment'], 'hq': 20}})
            gs.active = 'self'
            actions = Actions(gs, RuleRegistry().as_actions_rules())
            for inst in gs.players['opp'].hand:
                revealed_state.reveal(gs, inst)
            result = actions.play_order('self', gs.players['self'].hand[0])
            actions.drain_events()
            snaps.append((result.get('ok'), tuple((h['target'], h['amount']) for h in result.get('hits') or []),
                          gs.players['opp'].hq))
        self.assertEqual(snaps[0], snaps[1])


if __name__ == '__main__':
    unittest.main(verbosity=2)
