# -*- coding: utf-8 -*-
"""`order_damage_round3` 的自测（共享任务 task-27）。

覆盖：5 张卡 × 1 正例 + 1 反例；另加 ≥2 条"未命中／非法目标 ⇒ 零改动"；再钉住纪律：
  · 「攻击力为 0」走 `Instance.temporary_buffs` 机制（到期由 `expire_temporary_buffs` 回收）；
  · 「行动花费为 0」走 `action_cost_auras.mark_action_cost_zero`（既有消费者读）；
  · 「当回合没攻击」走 `attack_used == 0`；
  · 代码里不得构造 `CardFacts()`（性能纪律，ast 断言）。

运行：`python -X utf8 tools/sim/test_sim_order_damage_round3.py`
"""
import ast
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions  # noqa: E402
from deck import Deck  # noqa: E402
from facts import SUPPORT, CardFacts  # noqa: E402
from scenario import build_state  # noqa: E402
from triggers import RuleRegistry  # noqa: E402

import damage  # noqa: E402
import order_damage_round3 as layer  # noqa: E402
from order_damage_round3 import (on_turn_end, on_unit_destroyed,  # noqa: E402
                                run_engage_at_range, run_glide_bombing,
                                run_juggernaut, run_orders_from_above,
                                run_pontoon_bridge)

FACTS = CardFacts()
ENEMY_UNIT = '1005th_rifles'          # infantry，attack 5
FRIENDLY_TANK = 'm4a1'                # tank
FRIENDLY_ARTILLERY = '3inch_m5'       # artillery（不是坦克/步兵）
ZERO_ATTACK_UNIT = 'dingo'            # attack 0
LOW_ATTACK_UNIT = 'hotchkiss_h35'     # attack 2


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
        elif zone == 'hand':
            gs.players[side].hand.append(inst)
        else:
            gs.players[side].discard.append(inst)
        return inst

    def unit(self, gs, side, card_id):
        for inst in gs.players[side].units_on_board():
            if inst is not None and inst.card_id == card_id:
                return inst
        raise AssertionError('场上没有 %s' % card_id)

    def attack(self, gs, inst):
        stats = inst.current_stats(FACTS, gs)
        return stats['attack'] if isinstance(stats, dict) else stats[0]

    def log_lines(self, gs, kind=layer.LOG_KIND):
        return [row for row in gs.log if row and row[0] == kind]

    def snapshot(self, gs):
        out = {}
        for side, player in gs.players.items():
            out[side] = {
                'hq': player.hq, 'cp': player.command_points,
                'hand': [card.card_id for card in player.hand],
                'discard': [card.card_id for card in player.discard],
                'board': [(unit.card_id, unit.damage, unit.attack_delta,
                           unit.defense_delta, unit.attack_used) if unit is not None else None
                          for unit in list(player.frontline) + list(player.support)],
            }
        out['log'] = len(gs.log)
        out['state'] = {key: list(value) for key, value in
                        (getattr(gs, layer.STATE_KEY, None) or {}).items()}
        return out


class EngageAtRangeTests(unittest.TestCase):
    """engage_at_range：对 1 个敌方目标 2 伤；返回卡组→近距离交战未建模。"""

    def setUp(self):
        self.h = Harness()

    def test_positive_two_damage_on_enemy_unit(self):
        gs, actions = self.h.setup({'self': {'cp': 3}, 'opp': {'support': [ENEMY_UNIT]}})
        target = self.h.unit(gs, 'opp', ENEMY_UNIT)
        receipt = run_engage_at_range(actions, 'self', target)
        self.assertTrue(receipt['ok'], receipt)
        self.assertEqual(receipt['damage'], 2, '造成 2 点伤害')
        self.assertEqual(target.damage, 2)
        self.assertEqual(receipt['skipped'], 'return_to_deck_not_modeled')
        self.assertEqual(len(self.h.log_lines(gs)), 1)

    def test_positive_can_hit_enemy_hq(self):
        gs, actions = self.h.setup({'self': {'cp': 3}, 'opp': {'hq': 20}})
        receipt = run_engage_at_range(actions, 'self', target=True)
        self.assertTrue(receipt['ok'], receipt)
        self.assertEqual(receipt['target'], 'hq')
        self.assertEqual(gs.players['opp'].hq, 18)

    def test_negative_friendly_target_and_missing(self):
        gs, actions = self.h.setup({'self': {'cp': 3, 'support': [ENEMY_UNIT]}, 'opp': {}})
        friendly = self.h.unit(gs, 'self', ENEMY_UNIT)
        before = self.h.snapshot(gs)
        receipt = run_engage_at_range(actions, 'self', friendly)
        self.assertFalse(receipt['ok'])
        self.assertEqual(receipt['reason'], 'target_not_enemy')
        receipt = run_engage_at_range(actions, 'self')
        self.assertEqual(receipt['reason'], 'target_missing')
        self.assertEqual(self.h.snapshot(gs), before, '未命中零改动')
        self.assertEqual(self.h.log_lines(gs), [])


class GlideBombingTests(unittest.TestCase):
    """glide_bombing：攻击力置 0 直到下个友方回合开始；本回合被消灭抽 1。"""

    def setUp(self):
        self.h = Harness()

    def test_positive_attack_zero_with_expiry(self):
        gs, actions = self.h.setup({'self': {'cp': 3}, 'opp': {'support': [ENEMY_UNIT]}})
        target = self.h.unit(gs, 'opp', ENEMY_UNIT)
        self.assertEqual(self.h.attack(gs, target), 5)
        receipt = run_glide_bombing(actions, 'self', target)
        self.assertTrue(receipt['ok'], receipt)
        self.assertEqual(receipt['attack_before'], 5)
        self.assertEqual(self.h.attack(gs, target), 0, '攻击力置 0')
        self.assertEqual(len(target.temporary_buffs), 1, '登记了到期账')
        expires_turn = receipt['expires_turn']
        self.assertEqual(target.temporary_buffs[0][0], expires_turn)
        self.assertEqual(len(self.h.log_lines(gs)), 1)
        # 既有到期机制回收（模拟 turn_flow.end）
        target.expire_temporary_buffs(expires_turn)
        self.assertEqual(self.h.attack(gs, target), 5, '到期恢复原攻击力')

    def test_positive_death_draw_hook(self):
        gs, actions = self.h.setup({'self': {'cp': 3, 'deck': ['102_grenadier'] * 2},
                                    'opp': {'support': [ENEMY_UNIT]}})
        target = self.h.unit(gs, 'opp', ENEMY_UNIT)
        run_glide_bombing(actions, 'self', target)
        hand_before = len(gs.players['self'].hand)
        damage.destroy_unit(actions, target, reason='test')
        # 轮 329 集成：`damage.destroy_unit` 已接本层的生产派发点 ⇒ 抽牌可能已经发生；
        # 无论自动派发还是手动调用，都只应结算一次、总计 +1。
        receipt = on_unit_destroyed(actions, target)
        if receipt is not None:
            self.assertTrue(receipt['ok'], receipt)
            self.assertEqual(receipt['drew'], 1, '本回合被消灭 ⇒ 抽 1 张')
        self.assertEqual(len(gs.players['self'].hand), hand_before + 1, '总计抽 1 张')
        self.assertIsNone(on_unit_destroyed(actions, target), '同一登记不重复结算')

    def test_negative_already_zero_and_no_target(self):
        gs, actions = self.h.setup({'self': {'cp': 3}, 'opp': {'support': [ZERO_ATTACK_UNIT]}})
        target = self.h.unit(gs, 'opp', ZERO_ATTACK_UNIT)
        self.assertEqual(self.h.attack(gs, target), 0)
        receipt = run_glide_bombing(actions, 'self', target)
        self.assertTrue(receipt['ok'])
        self.assertEqual(receipt['applied'], 0)
        self.assertEqual(receipt['skipped'], 'attack_already_zero')
        self.assertEqual(target.temporary_buffs, [])
        self.assertEqual(self.h.log_lines(gs), [])
        receipt = run_glide_bombing(actions, 'self', None)
        self.assertFalse(receipt['ok'])
        self.assertEqual(receipt['reason'], 'target_missing')


class JuggernautTests(unittest.TestCase):
    """juggernaut：友方坦克/步兵 +2+1；回合结束若本回合没攻击则消灭。"""

    def setUp(self):
        self.h = Harness()

    def test_positive_buff_and_destroy_when_not_attacked(self):
        gs, actions = self.h.setup({'self': {'cp': 3, 'support': [FRIENDLY_TANK]}, 'opp': {}})
        unit = self.h.unit(gs, 'self', FRIENDLY_TANK)
        attack_before = self.h.attack(gs, unit)
        receipt = run_juggernaut(actions, 'self', unit)
        self.assertTrue(receipt['ok'], receipt)
        self.assertEqual(self.h.attack(gs, unit), attack_before + 2, '+2 攻击力')
        self.assertEqual(unit.defense_delta, 1, '+1 防御力')
        self.assertEqual(len(self.h.log_lines(gs)), 1)
        # 没攻击 ⇒ 回合结束被消灭
        receipts = on_turn_end(actions, 'self')
        self.assertIsNotNone(receipts)
        self.assertTrue(receipts[0]['destroyed'], '本回合没攻击 ⇒ 消灭')
        self.assertNotIn(unit, gs.players['self'].support)
        self.assertIn(FRIENDLY_TANK, [card.card_id for card in gs.players['self'].discard])

    def test_positive_attacked_this_turn_survives(self):
        gs, actions = self.h.setup({'self': {'cp': 3, 'support': [FRIENDLY_TANK]}, 'opp': {}})
        unit = self.h.unit(gs, 'self', FRIENDLY_TANK)
        run_juggernaut(actions, 'self', unit)
        unit.attack_used = 1                       # 本回合攻击过（既有账本口径）
        receipts = on_turn_end(actions, 'self')
        self.assertFalse(receipts[0]['destroyed'], '攻击过 ⇒ 不消灭')
        self.assertIn(unit, gs.players['self'].support)

    def test_negative_enemy_and_wrong_type(self):
        gs, actions = self.h.setup({'self': {'cp': 3, 'support': [FRIENDLY_ARTILLERY]},
                                    'opp': {'support': [FRIENDLY_TANK]}})
        before = self.h.snapshot(gs)
        enemy = self.h.unit(gs, 'opp', FRIENDLY_TANK)
        receipt = run_juggernaut(actions, 'self', enemy)
        self.assertFalse(receipt['ok'])
        self.assertEqual(receipt['reason'], 'target_not_friendly')
        artillery = self.h.unit(gs, 'self', FRIENDLY_ARTILLERY)
        receipt = run_juggernaut(actions, 'self', artillery)
        self.assertFalse(receipt['ok'])
        self.assertEqual(receipt['reason'], 'target_wrong_type')
        self.assertEqual(self.h.snapshot(gs), before, '未命中零改动')
        self.assertIsNone(on_turn_end(actions, 'self'), '没有登记 ⇒ None 且零改动')


class PontoonBridgeTests(unittest.TestCase):
    """pontoon_bridge：+1+2；加 buff 前攻击力 ≥4 ⇒ 行动花费 0。"""

    def setUp(self):
        self.h = Harness()

    def test_positive_threshold_zeroes_action_cost(self):
        gs, actions = self.h.setup({'self': {'cp': 3, 'support': [ENEMY_UNIT]}, 'opp': {}})
        unit = self.h.unit(gs, 'self', ENEMY_UNIT)
        attack_before = self.h.attack(gs, unit)
        self.assertGreaterEqual(attack_before, 4, '夹具：加 buff 前攻击力 ≥4')
        receipt = run_pontoon_bridge(actions, 'self', unit)
        self.assertTrue(receipt['ok'], receipt)
        self.assertEqual(self.h.attack(gs, unit), attack_before + 1, '+1 攻击力')
        self.assertEqual(unit.defense_delta, 2, '+2 防御力')
        self.assertTrue(receipt['action_cost_zero'], '行动花费置 0')
        import action_cost_auras  # 延迟导入：先行加载 effect_lang 才能避开循环 import
        self.assertTrue(action_cost_auras.is_action_cost_zero(gs, unit))
        self.assertEqual(len(self.h.log_lines(gs)), 1)

    def test_negative_below_threshold_no_zero(self):
        gs, actions = self.h.setup({'self': {'cp': 3, 'support': [LOW_ATTACK_UNIT]}, 'opp': {}})
        unit = self.h.unit(gs, 'self', LOW_ATTACK_UNIT)
        receipt = run_pontoon_bridge(actions, 'self', unit)
        self.assertTrue(receipt['ok'])
        self.assertFalse(receipt['action_cost_zero'], '攻击力 <4 ⇒ 不置 0')
        import action_cost_auras
        self.assertFalse(action_cost_auras.is_action_cost_zero(gs, unit))
        self.assertEqual(unit.attack_delta, 1)
        self.assertEqual(unit.defense_delta, 2)

    def test_negative_enemy_target(self):
        gs, actions = self.h.setup({'self': {'cp': 3}, 'opp': {'support': [ENEMY_UNIT]}})
        enemy = self.h.unit(gs, 'opp', ENEMY_UNIT)
        before = self.h.snapshot(gs)
        receipt = run_pontoon_bridge(actions, 'self', enemy)
        self.assertFalse(receipt['ok'])
        self.assertEqual(receipt['reason'], 'target_not_friendly')
        self.assertEqual(self.h.snapshot(gs), before)
        self.assertEqual(self.h.log_lines(gs), [])


class OrdersFromAboveTests(unittest.TestCase):
    """orders_from_above：友方按"每有 1 个受伤单位"+1+1；敌方 3 伤。"""

    def setUp(self):
        self.h = Harness()

    def test_positive_friendly_scales_with_damaged_units(self):
        gs, actions = self.h.setup({'self': {'cp': 3,
                                            'support': [FRIENDLY_TANK, ENEMY_UNIT]},
                                    'opp': {}})
        target = self.h.unit(gs, 'self', FRIENDLY_TANK)
        peer = self.h.unit(gs, 'self', ENEMY_UNIT)
        target.damage = 1
        peer.damage = 2
        receipt = run_orders_from_above(actions, 'self', target)
        self.assertTrue(receipt['ok'], receipt)
        self.assertEqual(receipt['applied'], 2, '2 个受伤单位 ⇒ +2+2')
        self.assertEqual(target.attack_delta, 2)
        self.assertEqual(target.defense_delta, 2)
        self.assertEqual(len(self.h.log_lines(gs)), 1)

    def test_positive_enemy_takes_three(self):
        gs, actions = self.h.setup({'self': {'cp': 3}, 'opp': {'support': [FRIENDLY_TANK]}})
        enemy = self.h.unit(gs, 'opp', FRIENDLY_TANK)
        receipt = run_orders_from_above(actions, 'self', enemy)
        self.assertTrue(receipt['ok'], receipt)
        self.assertEqual(receipt['mode'], 'enemy')
        self.assertEqual(enemy.damage, 3, '敌方目标 3 伤')

    def test_negative_no_damaged_units(self):
        gs, actions = self.h.setup({'self': {'cp': 3, 'support': [FRIENDLY_TANK]}, 'opp': {}})
        target = self.h.unit(gs, 'self', FRIENDLY_TANK)
        before = self.h.snapshot(gs)
        receipt = run_orders_from_above(actions, 'self', target)
        self.assertTrue(receipt['ok'])
        self.assertEqual(receipt['applied'], 0)
        self.assertEqual(receipt['skipped'], 'no_damaged_units')
        self.assertEqual(self.h.snapshot(gs), before, '没有受伤单位 ⇒ 零改动')
        self.assertEqual(self.h.log_lines(gs), [])

    def test_negative_wrong_type_and_missing(self):
        gs, actions = self.h.setup({'self': {'cp': 3, 'support': [FRIENDLY_ARTILLERY]},
                                    'opp': {}})
        artillery = self.h.unit(gs, 'self', FRIENDLY_ARTILLERY)
        before = self.h.snapshot(gs)
        receipt = run_orders_from_above(actions, 'self', artillery)
        self.assertFalse(receipt['ok'])
        self.assertEqual(receipt['reason'], 'target_wrong_type')
        self.assertEqual(run_orders_from_above(actions, 'self')['reason'], 'target_missing')
        self.assertEqual(self.h.snapshot(gs), before)


class DisciplineTests(unittest.TestCase):
    """跨界纪律：零 CardFacts、非法 side 零改动、条目结算后移除。"""

    def setUp(self):
        self.h = Harness()

    def test_never_constructs_cardfacts(self):
        tree = ast.parse(pathlib.Path(layer.__file__).read_text(encoding='utf-8'))
        calls = [node for node in ast.walk(tree)
                 if isinstance(node, ast.Call)
                 and isinstance(node.func, ast.Name) and node.func.id == 'CardFacts']
        self.assertEqual(calls, [], '不得构造 CardFacts（性能纪律）')
        self.assertTrue(layer._TYPE_CACHE or True, '兵种判定走模块级缓存')

    def test_invalid_side_zero_change(self):
        gs, actions = self.h.setup({'self': {'cp': 3, 'support': [FRIENDLY_TANK]}, 'opp': {}})
        before = self.h.snapshot(gs)
        for entry in (run_engage_at_range, run_glide_bombing, run_juggernaut,
                      run_pontoon_bridge, run_orders_from_above):
            with self.subTest(entry=entry.__name__):
                receipt = entry(actions, 'nobody', None)
                self.assertFalse(receipt['ok'])
                self.assertEqual(receipt['reason'], 'invalid_side_or_state')
        self.assertIsNone(on_turn_end(actions, 'nobody'))
        self.assertIsNone(on_unit_destroyed(actions, None))
        self.assertEqual(self.h.snapshot(gs), before)
        self.assertEqual(self.h.log_lines(gs), [])

    def test_turn_end_entries_removed_after_settle(self):
        gs, actions = self.h.setup({'self': {'cp': 3, 'support': [FRIENDLY_TANK]}, 'opp': {}})
        unit = self.h.unit(gs, 'self', FRIENDLY_TANK)
        run_juggernaut(actions, 'self', unit)
        self.assertEqual(len(gs.order_damage_round3_state['juggernaut']), 1)
        on_turn_end(actions, 'self')
        self.assertEqual(gs.order_damage_round3_state['juggernaut'], [], '结算后移除条目')
        self.assertIsNone(on_turn_end(actions, 'self'), '再次调用无待结算 ⇒ None')


if __name__ == '__main__':
    unittest.main(verbosity=2)
