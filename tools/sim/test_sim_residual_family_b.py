# -*- coding: utf-8 -*-
"""`residual_family_b` 的自测（共享任务 task-34）。

覆盖：5 张卡 × 1 正例 + 1 反例；另加 ≥2 条"未命中／非法目标 ⇒ 零改动"；再钉住纪律：
  · 压制＝`Instance.pin`、预报＝`weather_forecast.forecast`、情报＝`revealed_state`（既有消费点）；
  · 「动员」＝`card_word_filters.matches_word('动员')`；
  · 返回手牌＝`effect_lang._bounce`（手牌满拒绝）；同费转换＝R49 换新实例 + `effect_rng`；
  · `on_the_horizon` 的免疫＝`immunity.grant_unit(turn=…)`、限制＝`protect_flags`，
    到期由 `expire_turn_marks` 回收；
  · 代码里不得构造 `CardFacts()`（性能纪律，ast 断言）。

运行：`python -X utf8 tools/sim/test_sim_residual_family_b.py`
"""
import ast
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions  # noqa: E402
from deck import Deck  # noqa: E402
from facts import HAND, HAND_LIMIT, SUPPORT, CardFacts  # noqa: E402
from scenario import build_state  # noqa: E402
from triggers import RuleRegistry  # noqa: E402

import card_word_filters  # noqa: E402
import effects_restriction_conjunction as restrictions  # noqa: E402
import immunity  # noqa: E402
import residual_family_b as layer  # noqa: E402
import revealed_state  # noqa: E402
from residual_family_b import (expire_turn_marks, on_the_horizon_active,  # noqa: E402
                               on_unit_deployed, run_cruiser_scouts,
                               run_frappe, run_harass,
                               run_hasty_reinforcements, run_on_the_horizon)

FACTS = CardFacts()
MOBILIZE_UNIT = next(card_id for card_id, raw in FACTS.catalog.cards.items()
                     if 'mobilize' in (raw.get('attributes') or ()))
LOW_DEFENSE_UNIT = 'dingo'             # 防御力 1
HIGH_DEFENSE_UNIT = '33rd_livorno_regiment'   # 防御力 7
FRIENDLY_AIR = 'spitfire_mk_ia'
GROUND_UNIT = '1005th_rifles'
ENEMY_UNIT = '102_grenadier'
PIN_IMMUNE_UNIT = '252nd_rifles_vet'   # 「无法被压制或被抑制」


class Harness:
    def __init__(self, seed=7):
        self.seed = seed

    def setup(self, spec):
        gs = build_state(FACTS, spec)
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        actions.deck = Deck(gs, None, seed=self.seed)
        return gs, actions

    def put(self, gs, side, card_id, zone=SUPPORT):
        inst = gs.new_instance(card_id, side, zone)
        if zone == SUPPORT:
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
                'cp': player.command_points,
                'hand': [card.card_id for card in player.hand],
                'discard': [card.card_id for card in player.discard],
                'board': [(unit.card_id, unit.suppressed, unit.inhibited,
                           tuple(sorted(unit.granted_keywords)),
                           tuple(sorted(getattr(unit, 'protect_flags', set()))),
                           unit.attack_delta, unit.defense_delta)
                          if unit is not None else None
                          for unit in list(player.frontline) + list(player.support)],
            }
        out['log'] = len(gs.log)
        return out


class CruiserScoutsTests(unittest.TestCase):
    """cruiser_scouts：压制 + 预报；CP==0 ⇒ 情报 3。"""

    def setUp(self):
        self.h = Harness()

    def test_positive_pin_forecast_and_intel(self):
        gs, actions = self.h.setup({'self': {'cp': 0}, 'opp': {}})
        enemy = self.h.put(gs, 'opp', ENEMY_UNIT, SUPPORT)
        for _ in range(4):
            self.h.put(gs, 'opp', GROUND_UNIT, HAND)
        gs.players['opp'].hand = gs.players['opp'].hand[:4]
        receipt = run_cruiser_scouts(actions, 'self', enemy)
        self.assertTrue(receipt['ok'], receipt)
        self.assertTrue(enemy.suppressed, '目标被压制')
        self.assertIsNotNone(receipt['forecast'], '预报已触发')
        self.assertEqual(receipt['command_points'], 0)
        self.assertGreaterEqual(receipt['intel']['revealed_count'], 1)
        self.assertLessEqual(receipt['intel']['revealed_count'], 3, '情报 3 上限')
        revealed = [card for card in gs.players['opp'].hand
                    if revealed_state.is_revealed(gs, card)]
        self.assertEqual(len(revealed), receipt['intel']['revealed_count'],
                         '明牌账可读（既有消费点）')
        self.assertEqual(len(self.h.log_lines(gs)), 1)

    def test_positive_cp_nonzero_skips_intel(self):
        gs, actions = self.h.setup({'self': {'cp': 3}, 'opp': {}})
        enemy = self.h.put(gs, 'opp', ENEMY_UNIT, SUPPORT)
        receipt = run_cruiser_scouts(actions, 'self', enemy)
        self.assertTrue(receipt['ok'], receipt)
        self.assertEqual(receipt['intel']['skipped'], 'cp_not_zero')
        self.assertEqual(receipt['intel']['command_points'], 3)

    def test_negative_missing_or_immune_target(self):
        gs, actions = self.h.setup({'self': {'cp': 0}, 'opp': {}})
        before = self.h.snapshot(gs)
        receipt = run_cruiser_scouts(actions, 'self')
        self.assertFalse(receipt['ok'])
        self.assertEqual(receipt['reason'], 'target_missing')
        immune = self.h.put(gs, 'opp', PIN_IMMUNE_UNIT, SUPPORT)
        before = self.h.snapshot(gs)
        receipt = run_cruiser_scouts(actions, 'self', immune)
        self.assertFalse(receipt['ok'])
        self.assertEqual(receipt['reason'], 'pin_immune_or_failed')
        # 注意：`Instance.pin` 自己会写一行 `pin_immuned_by_flag`（引擎既有日志），
        # 因此这里只比较局面（去掉 log 计数）＋断言**本层**没写 log。
        after = self.h.snapshot(gs)
        self.assertEqual(after['opp'], before['opp'], '压制被免疫 ⇒ 局面零改动')
        self.assertEqual(self.h.log_lines(gs), [], '本层未命中不写 log')


class FrappeTests(unittest.TestCase):
    """frappe：有友方动员单位时，消灭防御力 ≤3 的单位。"""

    def setUp(self):
        self.h = Harness()

    def test_positive_destroys_low_defense(self):
        gs, actions = self.h.setup({'self': {'cp': 3}, 'opp': {}})
        mobilize = self.h.put(gs, 'self', MOBILIZE_UNIT, SUPPORT)
        self.assertIs(card_word_filters.matches_word(gs.facts, mobilize, '动员'), True,
                      '夹具：友方动员单位在场')
        victim = self.h.put(gs, 'opp', LOW_DEFENSE_UNIT, SUPPORT)
        receipt = run_frappe(actions, 'self', victim)
        self.assertTrue(receipt['ok'], receipt)
        self.assertTrue(receipt['destroyed'])
        self.assertFalse(on_board_like(gs, victim), '目标已离场')
        self.assertIn(LOW_DEFENSE_UNIT, [card.card_id for card in gs.players['opp'].discard])
        self.assertEqual(len(self.h.log_lines(gs)), 1)

    def test_negative_no_mobilize_or_high_defense(self):
        gs, actions = self.h.setup({'self': {'cp': 3}, 'opp': {}})
        victim = self.h.put(gs, 'opp', LOW_DEFENSE_UNIT, SUPPORT)
        before = self.h.snapshot(gs)
        receipt = run_frappe(actions, 'self', victim)
        self.assertFalse(receipt['ok'])
        self.assertEqual(receipt['reason'], 'no_friendly_mobilize_unit')
        self.assertEqual(self.h.snapshot(gs), before, '没有动员单位 ⇒ 零改动')
        self.h.put(gs, 'self', MOBILIZE_UNIT, SUPPORT)
        tough = self.h.put(gs, 'opp', HIGH_DEFENSE_UNIT, SUPPORT)
        before = self.h.snapshot(gs)
        receipt = run_frappe(actions, 'self', tough)
        self.assertFalse(receipt['ok'])
        self.assertEqual(receipt['reason'], 'target_defense_too_high')
        self.assertEqual(self.h.snapshot(gs), before, '防御 >3 ⇒ 零改动')
        self.assertEqual(self.h.log_lines(gs), [])


def on_board_like(gs, inst):
    return layer.on_board(gs, inst)


class HarassTests(unittest.TestCase):
    """harass：返回手牌；有友方空军 ⇒ 随机换同印刷花费的单位。"""

    def setUp(self):
        self.h = Harness()

    def test_positive_bounce_and_same_cost_transform(self):
        gs, actions = self.h.setup({'self': {'cp': 3, 'support': [FRIENDLY_AIR]},
                                    'opp': {}})
        victim = self.h.put(gs, 'opp', GROUND_UNIT, SUPPORT)
        receipt = run_harass(actions, 'self', victim)
        self.assertTrue(receipt['ok'], receipt)
        self.assertTrue(receipt['bounce']['ok'], '返回手牌成功')
        transform = receipt['transform']
        self.assertEqual(transform.get('cost'), FACTS.get(GROUND_UNIT)['cost'])
        self.assertIn('to', transform, '有友方空军 ⇒ 发生转换')
        self.assertNotEqual(transform['to'], GROUND_UNIT, '排除原卡号')
        self.assertEqual(FACTS.get(transform['to'])['cost'],
                         FACTS.get(GROUND_UNIT)['cost'], '同花费')
        hand = [card.card_id for card in gs.players['opp'].hand]
        self.assertEqual(hand, [transform['to']], '手牌里是新实例')
        self.assertEqual(len(self.h.log_lines(gs)), 1)

    def test_positive_without_air_only_bounces(self):
        gs, actions = self.h.setup({'self': {'cp': 3}, 'opp': {}})
        victim = self.h.put(gs, 'opp', GROUND_UNIT, SUPPORT)
        receipt = run_harass(actions, 'self', victim)
        self.assertTrue(receipt['ok'], receipt)
        self.assertEqual(receipt['transform']['skipped'], 'no_friendly_air')
        self.assertEqual([card.card_id for card in gs.players['opp'].hand], [GROUND_UNIT])

    def test_negative_not_on_board_or_hand_full(self):
        gs, actions = self.h.setup({'self': {'cp': 3}, 'opp': {}})
        hand_card = self.h.put(gs, 'opp', GROUND_UNIT, HAND)
        before = self.h.snapshot(gs)
        receipt = run_harass(actions, 'self', hand_card)
        self.assertFalse(receipt['ok'])
        self.assertEqual(receipt['reason'], 'target_not_on_board')
        self.assertEqual(self.h.snapshot(gs), before, '未命中零改动')
        victim = self.h.put(gs, 'opp', GROUND_UNIT, SUPPORT)
        for _ in range(HAND_LIMIT.value):
            self.h.put(gs, 'opp', ENEMY_UNIT, HAND)
        before = self.h.snapshot(gs)
        receipt = run_harass(actions, 'self', victim)
        self.assertFalse(receipt['ok'])
        self.assertEqual(receipt['reason'], 'bounce_failed')
        self.assertEqual(self.h.snapshot(gs), before, '手牌满 ⇒ 零改动')
        self.assertEqual(self.h.log_lines(gs), [])


class HastyReinforcementsTests(unittest.TestCase):
    """hasty_reinforcements：登记本回合标记；部署钩子三选一随机。"""

    def setUp(self):
        self.h = Harness()

    def test_positive_register_and_apply(self):
        gs, actions = self.h.setup({'self': {'cp': 3}, 'opp': {}})
        registration = run_hasty_reinforcements(actions, 'self')
        self.assertTrue(registration['ok'], registration)
        self.assertTrue(registration['registered'])
        self.assertEqual(registration['turn'], gs.turn)
        deployed = self.h.put(gs, 'self', GROUND_UNIT, SUPPORT)
        receipt = on_unit_deployed(actions, 'self', deployed)
        self.assertIsNotNone(receipt)
        self.assertTrue(receipt['ok'], receipt)
        self.assertIn(receipt['choice'], layer.HASTY_CHOICES)
        if receipt['choice'] == 'stats':
            self.assertEqual(deployed.attack_delta, 1)
            self.assertEqual(deployed.defense_delta, 1)
        elif receipt['choice'] == 'blitz':
            self.assertIn('blitz', deployed.granted_keywords)
        else:
            self.assertIn('ambush', deployed.granted_keywords)
        self.assertEqual(len(self.h.log_lines(gs)), 2, '登记 + 应用各一行')

    def test_negative_no_mark_or_enemy_or_other_turn(self):
        gs, actions = self.h.setup({'self': {'cp': 3}, 'opp': {}})
        deployed = self.h.put(gs, 'self', GROUND_UNIT, SUPPORT)
        before = self.h.snapshot(gs)
        self.assertIsNone(on_unit_deployed(actions, 'self', deployed), '没有标记 ⇒ None')
        self.assertEqual(self.h.snapshot(gs), before, '未命中零改动')
        run_hasty_reinforcements(actions, 'self')
        enemy = self.h.put(gs, 'opp', ENEMY_UNIT, SUPPORT)
        self.assertIsNone(on_unit_deployed(actions, 'self', enemy), '敌方部署不触发')
        gs.turn += 2
        self.assertIsNone(on_unit_deployed(actions, 'self', deployed), '标记只在本回合有效')


class OnTheHorizonTests(unittest.TestCase):
    """on_the_horizon：本回合友方免疫 + 无法攻击敌方总部。"""

    def setUp(self):
        self.h = Harness()

    def test_positive_immunity_and_flag(self):
        gs, actions = self.h.setup({'self': {'cp': 3, 'support': [GROUND_UNIT,
                                                                  FRIENDLY_AIR]},
                                    'opp': {}})
        receipt = run_on_the_horizon(actions, 'self')
        self.assertTrue(receipt['ok'], receipt)
        self.assertEqual(receipt['count'], 2)
        for unit in gs.players['self'].units_on_board():
            self.assertTrue(immunity.unit_immune(gs, unit), '友方单位免疫')
            self.assertTrue(restrictions.has_restriction(gs, unit, layer.HQ_ATTACK_FLAG),
                            '「无法攻击敌方总部」可被既有消费者读到')
        self.assertTrue(on_the_horizon_active(gs, 'self'))
        enemy = self.h.put(gs, 'opp', ENEMY_UNIT, SUPPORT)
        self.assertFalse(immunity.unit_immune(gs, enemy), '敌方不免疫（反例）')
        self.assertEqual(len(self.h.log_lines(gs)), 1)

    def test_positive_expire_marks(self):
        gs, actions = self.h.setup({'self': {'cp': 3, 'support': [GROUND_UNIT]}, 'opp': {}})
        unit = self.h.unit(gs, 'self', GROUND_UNIT)
        run_on_the_horizon(actions, 'self')
        self.assertTrue(restrictions.has_restriction(gs, unit, layer.HQ_ATTACK_FLAG))
        gs.turn += 1
        self.assertFalse(immunity.unit_immune(gs, unit), '免疫按 immunity_until 自动过期')
        reverted = expire_turn_marks(gs)
        self.assertEqual(len(reverted), 1)
        self.assertFalse(restrictions.has_restriction(gs, unit, layer.HQ_ATTACK_FLAG),
                         '限制标记被回收')
        self.assertFalse(on_the_horizon_active(gs, 'self'))
        self.assertEqual(expire_turn_marks(gs), [], '重复调用无过期项 ⇒ 空')

    def test_negative_invalid_side(self):
        gs, actions = self.h.setup({'self': {'cp': 3, 'support': [GROUND_UNIT]}, 'opp': {}})
        before = self.h.snapshot(gs)
        receipt = run_on_the_horizon(actions, 'nobody')
        self.assertFalse(receipt['ok'])
        self.assertEqual(receipt['reason'], 'invalid_side_or_state')
        self.assertEqual(self.h.snapshot(gs), before)


class DisciplineTests(unittest.TestCase):
    """跨界纪律：零 CardFacts、非法 side 零改动、同费池缓存。"""

    def setUp(self):
        self.h = Harness()

    def test_never_constructs_cardfacts(self):
        tree = ast.parse(pathlib.Path(layer.__file__).read_text(encoding='utf-8'))
        calls = [node for node in ast.walk(tree)
                 if isinstance(node, ast.Call)
                 and isinstance(node.func, ast.Name) and node.func.id == 'CardFacts']
        self.assertEqual(calls, [], '不得构造 CardFacts（性能纪律）')

    def test_same_cost_pool_cached(self):
        window = layer.same_cost_unit_pool(FACTS, 1)
        self.assertTrue(window, '1 费单位池非空')
        self.assertIs(window, layer.same_cost_unit_pool(FACTS, 1), '池子有模块级缓存')

    def test_invalid_side_zero_change(self):
        gs, actions = self.h.setup({'self': {'cp': 3, 'support': [GROUND_UNIT]}, 'opp': {}})
        before = self.h.snapshot(gs)
        for entry in (run_cruiser_scouts, run_frappe, run_harass,
                      run_hasty_reinforcements, run_on_the_horizon):
            with self.subTest(entry=entry.__name__):
                if entry is run_hasty_reinforcements or entry is run_on_the_horizon:
                    receipt = entry(actions, 'nobody')
                else:
                    receipt = entry(actions, 'nobody', None)
                self.assertFalse(receipt['ok'])
                self.assertEqual(receipt['reason'], 'invalid_side_or_state')
        self.assertEqual(self.h.snapshot(gs), before)
        self.assertEqual(self.h.log_lines(gs), [])


if __name__ == '__main__':
    unittest.main(verbosity=2)
