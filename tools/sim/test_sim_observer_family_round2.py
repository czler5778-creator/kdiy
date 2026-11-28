"""`observer_family_round2` 的正反用例（task-14，观察者／触发面第二批）。

每张卡 1 正例 + ≥1 反例；另加三条横向守卫：
  · **未命中** ⇒ 返回 `None` 且状态与 `gs.log`／`actions.mutations` 零改动；
  · **命中** ⇒ 恰写**一行** `gs.log`，且只碰该卡允许的那一个字段；
  · 全程**不 play 牌**（mutations 里绝不出现 `play_order`／`deploy`）。

跑：python -X utf8 tools/sim/test_sim_observer_family_round2.py
"""
import pathlib
import sys
import unittest

_HERE = pathlib.Path(__file__).resolve().parent
_TOOLS_SIM = _HERE if (_HERE / 'effect_lang.py').exists() else _HERE.parent / 'tools' / 'sim'
sys.path.insert(0, str(_TOOLS_SIM))

import observer_family_round2 as obs  # noqa: E402
from actions import Actions  # noqa: E402
from triggers import RuleRegistry  # noqa: E402
from facts import CardFacts  # noqa: E402
from scenario import build_state  # noqa: E402

GERMAN_UNIT = 'stuka_87g'           # 德国轰炸机，印刷费 4（验"他牌"减费）
SOVIET_UNIT = 'light_infantry'      # 苏联步兵（反例：不是德国单位）
GERMAN_ORDER = 'afrika_korps'       # 德国指令（反例：不是"单位"）
VET_UNIT = 'matilda_mk_iv_vet'      # 老兵版本（VeteranOf:matilda_mk_iv）
PLAIN_UNIT = 'light_infantry'       # 非老兵（反例）


class _Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def arena(self, spec):
        gs = build_state(self.facts, spec, hq_defense=20)
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def hand_inst(self, gs, card_id, side='self'):
        for inst in gs.players[side].hand:
            if inst.card_id == card_id:
                return inst
        raise AssertionError('手牌里没有 %s' % card_id)

    def board_inst(self, gs, card_id, side='self'):
        for inst in gs.players[side].units_on_board():
            if inst.card_id == card_id:
                return inst
        raise AssertionError('场上没有 %s' % card_id)

    def snapshot(self, gs, actions):
        """未命中守卫：状态 + 日志长度 + mutations 长度 + 关键字段快照。"""
        return (len(gs.log), len(actions.mutations),
                [inst.inst for inst in gs.players['self'].hand],
                [inst.inst for inst in gs.players['opp'].hand])


class CardAddedToHandTests(_Base):
    """27_fsiliers：德国单位加入手牌 ⇒ 该牌 -1 花费，且总费用至少为 1。"""

    def test_german_unit_gets_minus_one_cost(self):
        gs, actions = self.arena({'self': {'cp': 20, 'hand': [GERMAN_UNIT]}, 'opp': {'cp': 20}})
        inst = self.hand_inst(gs, GERMAN_UNIT)
        base = self.facts.get(GERMAN_UNIT)['cost']
        log_before = len(gs.log)
        out = obs.on_card_added_to_hand(actions, 'self', inst)
        self.assertIsNotNone(out, '德国单位加入手牌必须命中')
        self.assertTrue(out['ok'])
        self.assertTrue(out['changed'])
        self.assertEqual(inst.cost_delta, -1)
        self.assertEqual(inst.current_cost(self.facts), base - 1)
        self.assertEqual(len(gs.log), log_before + 1, '命中必须恰写一行 gs.log')
        self.assertEqual(gs.log[-1][0], 'fsiliers_cost')
        self.assertIn('cost_delta', [m.kind for m in actions.mutations])

    def test_cost_floor_of_one_is_enforced(self):
        gs, actions = self.arena({'self': {'cp': 20, 'hand': ['27_fsiliers']}, 'opp': {'cp': 20}})
        inst = self.hand_inst(gs, '27_fsiliers')
        self.assertEqual(inst.current_cost(self.facts), 2)
        first = obs.on_card_added_to_hand(actions, 'self', inst)
        self.assertTrue(first['changed'])
        self.assertEqual(inst.current_cost(self.facts), 1, '2 费 ⇒ 1 费')
        log_before = len(gs.log)
        second = obs.on_card_added_to_hand(actions, 'self', inst)
        self.assertIsNotNone(second)
        self.assertFalse(second['changed'], '已在最低费 ⇒ 不再减')
        self.assertEqual(inst.current_cost(self.facts), 1, '总费用不得低于 1')
        self.assertEqual(inst.cost_delta, -1, 'cost_delta 不得越过下限')
        self.assertEqual(len(gs.log), log_before + 1, '下限命中同样记一行')

    def test_non_german_card_is_not_hit(self):
        gs, actions = self.arena({'self': {'cp': 20, 'hand': [SOVIET_UNIT]}, 'opp': {'cp': 20}})
        inst = self.hand_inst(gs, SOVIET_UNIT)
        before = self.snapshot(gs, actions)
        self.assertIsNone(obs.on_card_added_to_hand(actions, 'self', inst))
        self.assertEqual(self.snapshot(gs, actions), before, '未命中必须零改动')
        self.assertEqual(inst.cost_delta, 0)

    def test_german_order_is_not_a_unit(self):
        gs, actions = self.arena({'self': {'cp': 20, 'hand': [GERMAN_ORDER]}, 'opp': {'cp': 20}})
        inst = self.hand_inst(gs, GERMAN_ORDER)
        before = self.snapshot(gs, actions)
        self.assertIsNone(obs.on_card_added_to_hand(actions, 'self', inst))
        self.assertEqual(self.snapshot(gs, actions), before)
        self.assertEqual(inst.cost_delta, 0)

    def test_german_unit_on_board_is_not_in_hand(self):
        gs, actions = self.arena({'self': {'cp': 20, 'support': [GERMAN_UNIT]}, 'opp': {'cp': 20}})
        inst = self.board_inst(gs, GERMAN_UNIT)
        self.assertIsNone(obs.on_card_added_to_hand(actions, 'self', inst))
        self.assertEqual(inst.cost_delta, 0)


class ActionPaidTests(_Base):
    """2nd_michigan：行动花费 ≥3 的友方单位移动/攻击 ⇒ 本方 +2 指挥点。"""

    def test_action_cost_three_or_more_grants_two_cp(self):
        gs, actions = self.arena({'self': {'cp': 5, 'support': ['2nd_michigan']}, 'opp': {'cp': 20}})
        unit = self.board_inst(gs, '2nd_michigan')
        log_before = len(gs.log)
        out = obs.on_action_paid(actions, 'self', unit, 3)
        self.assertIsNotNone(out)
        self.assertEqual(out['gained'], 2)
        self.assertEqual(gs.players['self'].command_points, 7, '5 + 2')
        self.assertEqual(len(gs.log), log_before + 1)
        self.assertEqual(gs.log[-1][0], 'michigan_cp')
        # 更高的行动花费同样 +2（不是按差值）
        out2 = obs.on_action_paid(actions, 'self', unit, 6)
        self.assertEqual(gs.players['self'].command_points, 9)

    def test_action_cost_below_three_is_not_hit(self):
        gs, actions = self.arena({'self': {'cp': 5, 'support': ['2nd_michigan']}, 'opp': {'cp': 20}})
        unit = self.board_inst(gs, '2nd_michigan')
        before = self.snapshot(gs, actions)
        self.assertIsNone(obs.on_action_paid(actions, 'self', unit, 2))
        self.assertEqual(gs.players['self'].command_points, 5)
        self.assertEqual(self.snapshot(gs, actions), before)

    def test_enemy_unit_action_does_not_hit(self):
        gs, actions = self.arena({'self': {'cp': 5},
                                  'opp': {'cp': 20, 'support': ['m10_wolverine']}})
        enemy = self.board_inst(gs, 'm10_wolverine', 'opp')
        self.assertIsNone(obs.on_action_paid(actions, 'self', enemy, 4))
        self.assertEqual(gs.players['self'].command_points, 5)


class HqFriendlyDamageTests(_Base):
    """34th_guards：在手中时，每次友方总部受到友方伤害 ⇒ -2 花费（可重复）。"""

    def test_each_event_reduces_hand_cost_by_two(self):
        gs, actions = self.arena({'self': {'cp': 20, 'hand': ['34th_guards']}, 'opp': {'cp': 20}})
        inst = self.hand_inst(gs, '34th_guards')
        base = self.facts.get('34th_guards')['cost']
        log_before = len(gs.log)
        first = obs.on_hq_friendly_damage(actions, 'self', 3)
        self.assertIsNotNone(first)
        self.assertEqual(inst.cost_delta, -2)
        self.assertEqual(inst.current_cost(self.facts), base - 2)
        self.assertEqual(len(gs.log), log_before + 1)
        self.assertEqual(gs.log[-1][0], 'guards_cost')
        second = obs.on_hq_friendly_damage(actions, 'self', 1)
        self.assertIsNotNone(second)
        self.assertEqual(inst.cost_delta, -4, '「每次」都应再减 2（可重复）')

    def test_not_in_hand_is_not_hit(self):
        gs, actions = self.arena({'self': {'cp': 20, 'support': ['34th_guards']}, 'opp': {'cp': 20}})
        onboard = self.board_inst(gs, '34th_guards')
        before = self.snapshot(gs, actions)
        self.assertIsNone(obs.on_hq_friendly_damage(actions, 'self', 3), '"若在手中"不成立')
        self.assertEqual(onboard.cost_delta, 0)
        self.assertEqual(self.snapshot(gs, actions), before)

    def test_zero_or_missing_damage_is_not_hit(self):
        gs, actions = self.arena({'self': {'cp': 20, 'hand': ['34th_guards']}, 'opp': {'cp': 20}})
        inst = self.hand_inst(gs, '34th_guards')
        self.assertIsNone(obs.on_hq_friendly_damage(actions, 'self', 0))
        self.assertIsNone(obs.on_hq_friendly_damage(actions, 'self', None))
        self.assertEqual(inst.cost_delta, 0)


class UnitPromotedTests(_Base):
    """49th_karachev：敌方单位升为老兵 ⇒ 对其造成 2 点伤害（走 damage.damage_unit）。"""

    def test_promoted_enemy_takes_two_damage(self):
        gs, actions = self.arena({'self': {'cp': 20},
                                  'opp': {'cp': 20, 'support': [VET_UNIT]}})
        vet = self.board_inst(gs, VET_UNIT, 'opp')
        log_before = len(gs.log)
        out = obs.on_unit_promoted(actions, vet)
        self.assertIsNotNone(out)
        self.assertTrue(out['ok'])
        self.assertEqual(out['damage'], 2, '统一伤害入口必须实际造成 2 点')
        self.assertEqual(vet.damage, 2)
        self.assertEqual(out['veteran_of'], 'matilda_mk_iv', 'VeteranOf 数据字段的唯一读法')
        # `damage_unit` 自己也会写 log（damage/受伤事件…）⇒ 只数**本钩子自己**那一行恰为 1
        tags = [row[0] for row in gs.log[log_before:] if isinstance(row, (list, tuple)) and row]
        self.assertEqual(tags.count('karachev_damage'), 1, '本钩子恰写一行 gs.log')
        self.assertIn('damage', [m.kind for m in actions.mutations], '伤害必须走 damage_unit')

    def test_non_veteran_unit_is_not_hit(self):
        gs, actions = self.arena({'self': {'cp': 20},
                                  'opp': {'cp': 20, 'support': [PLAIN_UNIT]}})
        plain = self.board_inst(gs, PLAIN_UNIT, 'opp')
        before = self.snapshot(gs, actions)
        self.assertIsNone(obs.on_unit_promoted(actions, plain))
        self.assertEqual(plain.damage, 0, '未命中不得造成伤害')
        self.assertEqual(self.snapshot(gs, actions), before)

    def test_veteran_in_hand_is_not_on_board(self):
        gs, actions = self.arena({'self': {'cp': 20, 'hand': [VET_UNIT]}, 'opp': {'cp': 20}})
        inst = self.hand_inst(gs, VET_UNIT)
        self.assertIsNone(obs.on_unit_promoted(actions, inst), '不在场不结算')


class ShockSpentTests(_Base):
    """511th_airborne：本单位冲击后（shock_spent）⇒ -3 行动花费。"""

    def test_shock_spent_grants_minus_three_action_cost(self):
        gs, actions = self.arena({'self': {'cp': 20, 'support': ['511th_airborne']},
                                  'opp': {'cp': 20}})
        unit = self.board_inst(gs, '511th_airborne')
        unit.shock_spent = True
        log_before = len(gs.log)
        out = obs.on_shock_gained(actions, 'self', unit)
        self.assertIsNotNone(out)
        self.assertEqual(out['delta'], -3)
        self.assertEqual(unit.action_cost_delta, -3)
        self.assertEqual(len(gs.log), log_before + 1)
        self.assertEqual(gs.log[-1][0], 'airborne_action_cost')
        # 再次收到冲击已消耗事件 ⇒ 再 -3（牌文未限一次）
        obs.on_shock_gained(actions, 'self', unit)
        self.assertEqual(unit.action_cost_delta, -6)

    def test_shock_not_spent_is_not_hit(self):
        gs, actions = self.arena({'self': {'cp': 20, 'support': ['511th_airborne']},
                                  'opp': {'cp': 20}})
        unit = self.board_inst(gs, '511th_airborne')
        self.assertFalse(unit.shock_spent)
        before = self.snapshot(gs, actions)
        self.assertIsNone(obs.on_shock_gained(actions, 'self', unit))
        self.assertEqual(unit.action_cost_delta, 0)
        self.assertEqual(self.snapshot(gs, actions), before)

    def test_enemy_shock_does_not_hit(self):
        gs, actions = self.arena({'self': {'cp': 20},
                                  'opp': {'cp': 20, 'support': ['511th_airborne']}})
        enemy = self.board_inst(gs, '511th_airborne', 'opp')
        enemy.shock_spent = True
        self.assertIsNone(obs.on_shock_gained(actions, 'self', enemy))
        self.assertEqual(enemy.action_cost_delta, 0)


class CrossGuardsTests(_Base):
    """横向守卫：不 play 牌、不越权改字段、缺上下文也不炸。"""

    def test_no_hook_plays_a_card(self):
        gs, actions = self.arena({'self': {'cp': 10, 'hand': [GERMAN_UNIT, '34th_guards'],
                                           'support': ['2nd_michigan', '511th_airborne']},
                                  'opp': {'cp': 20, 'support': [VET_UNIT]}})
        hand_before = ([i.inst for i in gs.players['self'].hand],
                       [i.inst for i in gs.players['opp'].hand])
        obs.on_card_added_to_hand(actions, 'self', self.hand_inst(gs, GERMAN_UNIT))
        obs.on_action_paid(actions, 'self', self.board_inst(gs, '2nd_michigan'), 4)
        obs.on_hq_friendly_damage(actions, 'self', 2)
        obs.on_unit_promoted(actions, self.board_inst(gs, VET_UNIT, 'opp'))
        airborne = self.board_inst(gs, '511th_airborne')
        airborne.shock_spent = True
        obs.on_shock_gained(actions, 'self', airborne)
        kinds = [m.kind for m in actions.mutations]
        self.assertNotIn('play_order', kinds)
        self.assertNotIn('deploy', kinds)
        self.assertEqual(([i.inst for i in gs.players['self'].hand],
                          [i.inst for i in gs.players['opp'].hand]), hand_before,
                         '任何钩子都不得移动手牌')

    def test_missing_context_returns_none(self):
        self.assertIsNone(obs.on_card_added_to_hand(None, 'self', None))
        self.assertIsNone(obs.on_action_paid(None, 'self', None, 3))
        self.assertIsNone(obs.on_hq_friendly_damage(None, 'self', 3))
        self.assertIsNone(obs.on_unit_promoted(None, None))
        self.assertIsNone(obs.on_shock_gained(None, 'self', None))


if __name__ == '__main__':
    unittest.main(verbosity=2)
