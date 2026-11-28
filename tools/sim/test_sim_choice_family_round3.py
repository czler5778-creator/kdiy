# -*- coding: utf-8 -*-
"""`choice_family_round3` 的自测（共享任务 task-25）。

覆盖：5 张卡 × 1 正例 + 1 反例；另加 ≥2 条"未命中／非法输入 ⇒ 零改动"；再钉住纪律：
  · 「加入手牌」预检 `HAND_LIMIT`（手牌满整卡拒绝、零改动）；
  · 「喷火」走 `cost_aura_round3.is_spitfire`（排除喷火坦克）；
  · `naval_battle` 按印刷 cost 奇偶、双方场上都算；
  · 代码里不得构造 `CardFacts()`（性能纪律，ast 断言）。

运行：`python -X utf8 tools/sim/test_sim_choice_family_round3.py`
"""
import ast
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions  # noqa: E402
from deck import Deck  # noqa: E402
from facts import HAND, SUPPORT, CardFacts  # noqa: E402
from scenario import build_state  # noqa: E402
from triggers import RuleRegistry  # noqa: E402

import choice_family_round3 as layer  # noqa: E402
from choice_family_round3 import (run_naval_battle, run_planned_attack,  # noqa: E402
                                 run_rationing, run_red_dawn, run_refit)

FACTS = CardFacts()
ODD_UNIT = '102_grenadier'             # 印刷 cost 1（奇数）
EVEN_UNIT = '1005th_rifles'            # 印刷 cost 4（偶数，且自带 ambush）
SPITFIRE = 'spitfire_mk_ia'            # 「喷火」＝fighter 且卡名含喷火
NON_SPITFIRE = 'dingo'
BOND_CARD = next(card_id for card_id, raw in FACTS.catalog.cards.items()
                 if 'bond' in (raw.get('attributes') or ()))


class Harness:
    def __init__(self, seed=7):
        self.seed = seed

    def setup(self, spec):
        gs = build_state(FACTS, spec)
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        actions.deck = Deck(gs, None, seed=self.seed)
        return gs, actions

    def put(self, gs, side, card_id, zone):
        inst = gs.new_instance(card_id, side, zone)
        if zone in (SUPPORT,):
            gs.players[side].place(inst, zone)
        elif zone == HAND:
            gs.players[side].hand.append(inst)
        else:
            gs.players[side].discard.append(inst)
        return inst

    def unit(self, gs, side, card_id):
        for inst in gs.players[side].units_on_board():
            if inst is not None and inst.card_id == card_id:
                return inst
        raise AssertionError('场上没有 %s' % card_id)

    def log_lines(self, gs, kind=layer.LOG_KIND):
        return [row for row in gs.log if row and row[0] == kind]

    def snapshot(self, gs):
        out = {}
        for side, player in gs.players.items():
            out[side] = {
                'hq': player.hq, 'cp': player.command_points,
                'hand': [card.card_id for card in player.hand],
                'deck': [card.card_id for card in player.deck],
                'discard': [card.card_id for card in player.discard],
                'board': [(unit.card_id, unit.damage, unit.attack_delta,
                           tuple(sorted(unit.granted_keywords))) if unit is not None else None
                          for unit in list(player.frontline) + list(player.support)],
            }
        out['log'] = len(gs.log)
        return out


class PlannedAttackTests(unittest.TestCase):
    """planned_attack：choice=0 2 伤 + 计划；choice=1 抽 1 + 爆破。"""

    def setUp(self):
        self.h = Harness()

    def test_positive_choice0_damage_and_plan(self):
        gs, actions = self.h.setup({'self': {'cp': 3}, 'opp': {'support': [EVEN_UNIT]}})
        target = self.h.unit(gs, 'opp', EVEN_UNIT)
        receipt = run_planned_attack(actions, 'self', 0, target=target)
        self.assertTrue(receipt['ok'], receipt)
        self.assertEqual(receipt['damage'], 2, '造成 2 点伤害')
        self.assertEqual(target.damage, 2)
        hand = [card.card_id for card in gs.players['self'].hand]
        self.assertEqual(hand, ['plan'], '将「计划」加入手中')
        self.assertEqual(len(self.h.log_lines(gs)), 1)

    def test_positive_choice0_can_hit_hq(self):
        gs, actions = self.h.setup({'self': {'cp': 3}, 'opp': {'hq': 20}})
        receipt = run_planned_attack(actions, 'self', 0, target=True)
        self.assertTrue(receipt['ok'], receipt)
        self.assertEqual(receipt['target_kind'], 'hq')
        self.assertEqual(gs.players['opp'].hq, 18, '总部被 2 伤')

    def test_positive_choice1_draw_and_blast(self):
        gs, actions = self.h.setup({'self': {'cp': 3, 'deck': [EVEN_UNIT, EVEN_UNIT]},
                                    'opp': {}})
        receipt = run_planned_attack(actions, 'self', 1)
        self.assertTrue(receipt['ok'], receipt)
        self.assertEqual(receipt['drew'], 1, '抽 1 张牌')
        hand = [card.card_id for card in gs.players['self'].hand]
        self.assertEqual(sorted(hand), sorted([EVEN_UNIT, 'blast']), '抽出 1 张 +「爆破」')

    def test_negative_missing_target_and_invalid_choice(self):
        gs, actions = self.h.setup({'self': {'cp': 3}, 'opp': {'support': [EVEN_UNIT]}})
        before = self.h.snapshot(gs)
        receipt = run_planned_attack(actions, 'self', 0)
        self.assertFalse(receipt['ok'])
        self.assertEqual(receipt['reason'], 'target_missing')
        self.assertEqual(self.h.snapshot(gs), before, '未命中零改动')
        for bad in (None, 2, 'x'):
            with self.subTest(choice=bad):
                receipt = run_planned_attack(actions, 'self', bad)
                self.assertFalse(receipt['ok'])
                self.assertEqual(receipt['reason'], 'invalid_choice')
        self.assertEqual(self.h.log_lines(gs), [])

    def test_negative_hand_full_refused(self):
        gs, actions = self.h.setup({'self': {'cp': 3, 'deck': [EVEN_UNIT] * 2}, 'opp': {}})
        for _ in range(layer.HAND_LIMIT_VALUE):
            self.h.put(gs, 'self', EVEN_UNIT, HAND)
        before = self.h.snapshot(gs)
        receipt = run_planned_attack(actions, 'self', 1)
        self.assertFalse(receipt['ok'])
        self.assertEqual(receipt['reason'], 'hand_full')
        self.assertEqual(self.h.snapshot(gs), before, '手牌满 ⇒ 零改动（整卡拒绝）')


class RationingTests(unittest.TestCase):
    """rationing：choice=0 所有友方手牌失去协力；choice=1 总部 +4 防御力。"""

    def setUp(self):
        self.h = Harness()

    def test_positive_choice0_strips_bond(self):
        gs, actions = self.h.setup({'self': {'cp': 3}, 'opp': {}})
        card = self.h.put(gs, 'self', BOND_CARD, HAND)
        self.assertIn('bond', FACTS.effective_attributes(card), '夹具：手牌带协力')
        receipt = run_rationing(actions, 'self', 0)
        self.assertTrue(receipt['ok'], receipt)
        self.assertEqual(receipt['count'], 1)
        self.assertNotIn('bond', FACTS.effective_attributes(card), '协力被移除')
        self.assertEqual(len(self.h.log_lines(gs)), 1)

    def test_negative_choice0_no_bond_is_noop(self):
        gs, actions = self.h.setup({'self': {'cp': 3}, 'opp': {}})
        card = self.h.put(gs, 'self', EVEN_UNIT, HAND)
        before = self.h.snapshot(gs)
        receipt = run_rationing(actions, 'self', 0)
        self.assertTrue(receipt['ok'])
        self.assertEqual(receipt['affected'], [])
        self.assertEqual(receipt['skipped'], 'no_bond_in_hand')
        self.assertEqual(self.h.snapshot(gs), before, '没有协力 ⇒ 零改动')
        self.assertEqual(self.h.log_lines(gs), [], '未命中不写 log')

    def test_positive_choice1_hq_plus_four(self):
        gs, actions = self.h.setup({'self': {'cp': 3, 'hq': 20}, 'opp': {}})
        receipt = run_rationing(actions, 'self', 1)
        self.assertTrue(receipt['ok'], receipt)
        self.assertEqual(gs.players['self'].hq, 24, '友方总部 +4 防御力')
        self.assertEqual(receipt['hq_delta'], 4)

    def test_negative_invalid_choice(self):
        gs, actions = self.h.setup({'self': {'cp': 3, 'hq': 20}, 'opp': {}})
        before = self.h.snapshot(gs)
        for bad in (None, 3, 'b'):
            with self.subTest(choice=bad):
                receipt = run_rationing(actions, 'self', bad)
                self.assertFalse(receipt['ok'])
                self.assertEqual(receipt['reason'], 'invalid_choice')
        self.assertEqual(self.h.snapshot(gs), before)


class RedDawnTests(unittest.TestCase):
    """red_dawn：choice=0 目标单位与友方总部各 3 伤；choice=1 加入「来自人民」。"""

    def setUp(self):
        self.h = Harness()

    def test_positive_choice0_unit_and_own_hq(self):
        gs, actions = self.h.setup({'self': {'cp': 3, 'hq': 20},
                                    'opp': {'support': [EVEN_UNIT]}})
        target = self.h.unit(gs, 'opp', EVEN_UNIT)
        receipt = run_red_dawn(actions, 'self', 0, target=target)
        self.assertTrue(receipt['ok'], receipt)
        self.assertEqual(target.damage, 3, '目标单位 3 伤')
        self.assertEqual(gs.players['self'].hq, 17, '友方总部也受 3 伤（自伤是代价）')
        self.assertEqual(receipt['hq_damage'], 3)
        self.assertEqual(len(self.h.log_lines(gs)), 1)

    def test_positive_choice1_adds_from_the_people(self):
        gs, actions = self.h.setup({'self': {'cp': 3}, 'opp': {}})
        receipt = run_red_dawn(actions, 'self', 1)
        self.assertTrue(receipt['ok'], receipt)
        self.assertEqual([card.card_id for card in gs.players['self'].hand],
                         ['from_the_people'])
        self.assertEqual(receipt['added'], 'from_the_people')

    def test_negative_choice0_missing_or_off_board_target(self):
        gs, actions = self.h.setup({'self': {'cp': 3, 'hq': 20},
                                    'opp': {'support': [EVEN_UNIT]}})
        card = self.h.put(gs, 'self', ODD_UNIT, HAND)      # 手牌里的实例（不在场）
        before = self.h.snapshot(gs)
        self.assertFalse(run_red_dawn(actions, 'self', 0)['ok'], '缺目标 ⇒ 拒绝')
        receipt = run_red_dawn(actions, 'self', 0, target=card)
        self.assertFalse(receipt['ok'])
        self.assertEqual(receipt['reason'], 'target_not_on_board')
        self.assertEqual(self.h.snapshot(gs), before, '零改动（友方总部不掉血）')

    def test_negative_invalid_choice(self):
        gs, actions = self.h.setup({'self': {'cp': 3, 'hq': 20}, 'opp': {}})
        before = self.h.snapshot(gs)
        receipt = run_red_dawn(actions, 'self', 2)
        self.assertFalse(receipt['ok'])
        self.assertEqual(receipt['reason'], 'invalid_choice')
        self.assertEqual(self.h.snapshot(gs), before)


class RefitTests(unittest.TestCase):
    """refit：choice=0 抽 1 张喷火；choice=1 使 1 个喷火获得闪击。"""

    def setUp(self):
        self.h = Harness()

    def test_positive_choice0_draws_spitfire(self):
        gs, actions = self.h.setup({'self': {'cp': 3}, 'opp': {}})
        order = gs.new_instance('air_power', 'self', 'deck')
        gs.players['self'].deck.append(order)
        spitfire = gs.new_instance(SPITFIRE, 'self', 'deck')
        gs.players['self'].deck.append(spitfire)
        receipt = run_refit(actions, 'self', 0)
        self.assertTrue(receipt['ok'], receipt)
        self.assertEqual(receipt['card'], SPITFIRE, '抽的是喷火')
        self.assertEqual([card.card_id for card in gs.players['self'].hand], [SPITFIRE])
        self.assertEqual([card.card_id for card in gs.players['self'].deck], ['air_power'],
                         '非喷火留在卡组')
        self.assertEqual(len(self.h.log_lines(gs)), 1)

    def test_negative_choice0_no_spitfire_in_deck(self):
        gs, actions = self.h.setup({'self': {'cp': 3, 'deck': [EVEN_UNIT, EVEN_UNIT]},
                                    'opp': {}})
        before = self.h.snapshot(gs)
        receipt = run_refit(actions, 'self', 0)
        self.assertFalse(receipt['ok'])
        self.assertEqual(receipt['reason'], 'no_spitfire_in_deck')
        self.assertEqual(self.h.snapshot(gs), before, '零改动（不抽顶牌兜底）')
        self.assertEqual(self.h.log_lines(gs), [])

    def test_positive_choice1_grants_blitz(self):
        gs, actions = self.h.setup({'self': {'cp': 3, 'support': [SPITFIRE]}, 'opp': {}})
        unit = self.h.unit(gs, 'self', SPITFIRE)
        receipt = run_refit(actions, 'self', 1)
        self.assertTrue(receipt['ok'], receipt)
        self.assertEqual(receipt['unit'], unit.inst)
        self.assertIn('blitz', FACTS.effective_attributes(unit), '喷火获得闪击')
        self.assertEqual(len(self.h.log_lines(gs)), 1)

    def test_negative_choice1_target_not_spitfire_or_absent(self):
        gs, actions = self.h.setup({'self': {'cp': 3, 'support': [NON_SPITFIRE]}, 'opp': {}})
        target = self.h.unit(gs, 'self', NON_SPITFIRE)
        receipt = run_refit(actions, 'self', 1, target=target)
        self.assertFalse(receipt['ok'])
        self.assertEqual(receipt['reason'], 'target_not_spitfire')
        self.assertNotIn('blitz', target.granted_keywords)
        # 场上没有喷火 ⇒ 缺省目标缺失
        receipt = run_refit(actions, 'self', 1)
        self.assertFalse(receipt['ok'])
        self.assertEqual(receipt['reason'], 'no_spitfire_on_board')


class NavalBattleTests(unittest.TestCase):
    """naval_battle：choice=0 灭奇数花费；choice=1 灭偶数花费（双方场上）。"""

    def setUp(self):
        self.h = Harness()

    def _state(self):
        gs, actions = self.h.setup({'self': {'cp': 3, 'support': [ODD_UNIT]},
                                    'opp': {'support': [ODD_UNIT, EVEN_UNIT]}})
        return gs, actions

    def test_positive_choice0_destroys_odd_both_sides(self):
        gs, actions = self._state()
        receipt = run_naval_battle(actions, 'self', 0)
        self.assertTrue(receipt['ok'], receipt)
        self.assertEqual(receipt['parity'], 'odd')
        self.assertEqual(receipt['count'], 2, '双方各 1 个奇数花费单位被消灭')
        owners = sorted(row['owner'] for row in receipt['destroyed'])
        self.assertEqual(owners, ['opp', 'self'])
        self.assertEqual([unit for unit in gs.players['self'].support if unit], [])
        remaining = [unit.card_id for unit in gs.players['opp'].support if unit]
        self.assertEqual(remaining, [EVEN_UNIT], '偶数花费单位留下')
        self.assertEqual(len(self.h.log_lines(gs)), 1)

    def test_positive_choice1_destroys_even(self):
        gs, actions = self._state()
        receipt = run_naval_battle(actions, 'self', 1)
        self.assertTrue(receipt['ok'], receipt)
        self.assertEqual(receipt['parity'], 'even')
        self.assertEqual([row['card_id'] for row in receipt['destroyed']], [EVEN_UNIT])
        self.assertEqual([unit.card_id for unit in gs.players['opp'].support if unit],
                         [ODD_UNIT], '奇数花费单位留下')

    def test_negative_no_matching_units(self):
        gs, actions = self.h.setup({'self': {'cp': 3, 'support': [EVEN_UNIT]},
                                    'opp': {'support': [EVEN_UNIT]}})
        before = self.h.snapshot(gs)
        receipt = run_naval_battle(actions, 'self', 0)
        self.assertFalse(receipt['ok'])
        self.assertEqual(receipt['reason'], 'no_matching_units')
        self.assertEqual(receipt['parity'], 'odd')
        self.assertEqual(self.h.snapshot(gs), before, '没有奇数花费单位 ⇒ 零改动')
        self.assertEqual(self.h.log_lines(gs), [])

    def test_negative_invalid_choice(self):
        gs, actions = self._state()
        before = self.h.snapshot(gs)
        receipt = run_naval_battle(actions, 'self', 7)
        self.assertFalse(receipt['ok'])
        self.assertEqual(receipt['reason'], 'invalid_choice')
        self.assertEqual(self.h.snapshot(gs), before)


class DisciplineTests(unittest.TestCase):
    """跨界纪律：零 CardFacts、非法 side 零改动、卡名查询走缓存。"""

    def setUp(self):
        self.h = Harness()

    def test_never_constructs_cardfacts(self):
        tree = ast.parse(pathlib.Path(layer.__file__).read_text(encoding='utf-8'))
        calls = [node for node in ast.walk(tree)
                 if isinstance(node, ast.Call)
                 and isinstance(node.func, ast.Name) and node.func.id == 'CardFacts']
        self.assertEqual(calls, [], '不得构造 CardFacts（性能纪律）')
        self.assertEqual(layer.card_id_by_name(FACTS, '计划'), 'plan', '卡名→卡号（缓存）')
        self.assertEqual(layer.card_id_by_name(FACTS, '爆破'), 'blast')
        self.assertEqual(layer.card_id_by_name(FACTS, '来自人民'), 'from_the_people')
        self.assertTrue(layer._CARD_ID_CACHE, '卡名→卡号缓存已建立')
        self.assertIn('plan', layer._CARD_ID_CACHE.values())
        self.assertTrue(layer.is_spitfire_card(FACTS, SPITFIRE))
        self.assertFalse(layer.is_spitfire_card(FACTS, 'flammpanzer'), '喷火坦克不算喷火')

    def test_invalid_side_zero_change(self):
        gs, actions = self.h.setup({'self': {'cp': 3}, 'opp': {}})
        before = self.h.snapshot(gs)
        for entry, args in ((run_planned_attack, ('nobody', 1)),
                            (run_rationing, ('nobody', 1)),
                            (run_red_dawn, ('nobody', 1)),
                            (run_refit, ('nobody', 0)),
                            (run_naval_battle, ('nobody', 0))):
            with self.subTest(entry=entry.__name__):
                receipt = entry(actions, *args)
                self.assertFalse(receipt['ok'])
                self.assertEqual(receipt['reason'], 'invalid_side_or_state')
        self.assertEqual(self.h.snapshot(gs), before)
        self.assertEqual(self.h.log_lines(gs), [])

    def test_named_card_lookup_refuses_unknown_names(self):
        gs, actions = self.h.setup({'self': {'cp': 3}, 'opp': {}})
        self.assertEqual(layer.card_id_by_name(gs.facts, '不存在的卡名'), None)
        self.assertEqual(layer.printed_cost(gs.facts, '不存在的卡名'), None)


if __name__ == '__main__':
    unittest.main(verbosity=2)
