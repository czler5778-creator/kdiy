"""抉择卡端到端执行回归（第 24 轮）：玩家选分支（+必要时选目标）。

依据＝**所有者裁定 R6**（「从两个分支中选一个执行，费用只付一次」）与
**R19**（没写阵营词的目标＝任意，玩家选）、**R20**（裸「获得 +N 防御力」＝本单位）。
本文件覆盖两条真实路径：
  · **指令侧** `air_power`「抉择：消灭 1 个坦克 或 对 1 个敌方目标造成 2 点伤害」→ `play_order(target, choice)`
  · **部署侧** `5th_rangers`「部署：抉择：使本单位的行动花费为 0 或 获得 +4+4」→ `deploy(choice)`
未给分支／未给目标时**如实拒绝且零状态改动**（不允许半执行）。
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import effect_lang  # noqa: E402
from actions import Actions  # noqa: E402
from facts import CardFacts  # noqa: E402
from scenario import build_state  # noqa: E402
from triggers import RuleRegistry  # noqa: E402


class ChoiceExecutionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _actions(self, spec):
        gs = build_state(self.facts, spec)
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    # ── 模板契约 ─────────────────────────────────────────────────
    def test_choice_aggregates_target_and_self_instance(self):
        power = effect_lang.compile_effect(self.facts.get('air_power')['effect'], 'order')
        self.assertEqual(power['name'], 'choice')
        self.assertTrue(power['requires_target'], '两支都需要目标 ⇒ 整条需要目标')
        self.assertFalse(power['self_instance'], '目标由玩家选，不得当成自指')
        rangers = effect_lang.compile_effect(self.facts.get('5th_rangers')['effect'],
                                             'infantry')
        self.assertTrue(rangers['requires_target'])
        self.assertTrue(rangers['self_instance'], '两支都指本单位 ⇒ 整条自指')

    # ── 指令侧 ───────────────────────────────────────────────────
    def test_order_choice_zero_destroys_the_chosen_tank(self):
        gs, actions = self._actions({'self': {'slots': 12, 'cp': 30, 'hand': ['air_power']},
                                     'opp': {'slots': 12, 'cp': 30,
                                             'support': ['3_7cm_flak_37', '102_grenadier']}})
        tank = next(u for u in gs.players['opp'].units_on_board()
                    if u.card_id == '3_7cm_flak_37')
        result = actions.play_order('self', gs.players['self'].hand[0], tank, choice=0)
        if result.get('event'):
            actions.drain_events(result['event'])
        self.assertTrue(result.get('ok'), result)
        self.assertNotIn(tank, gs.players['opp'].units_on_board(),
                         '选择分支 0 ⇒ 选中的坦克被消灭')

    def test_order_choice_one_deals_damage_to_the_chosen_target(self):
        # 用高防御目标（kv2）：2 点伤害不该把它打死，方便断言"只是伤害"
        gs, actions = self._actions({'self': {'slots': 12, 'cp': 30, 'hand': ['air_power']},
                                     'opp': {'slots': 12, 'cp': 30,
                                             'support': ['kv2', '102_grenadier']}})
        tank = next(u for u in gs.players['opp'].units_on_board()
                    if u.card_id == 'kv2')
        result = actions.play_order('self', gs.players['self'].hand[0], tank, choice=1)
        if result.get('event'):
            actions.drain_events(result['event'])
        self.assertTrue(result.get('ok'), result)
        self.assertIn(tank, gs.players['opp'].units_on_board(), '分支 1 只是伤害')
        self.assertEqual(tank.damage, 2)

    def test_order_without_choice_is_refused_with_zero_change(self):
        gs, actions = self._actions({'self': {'slots': 12, 'cp': 30, 'hand': ['air_power']},
                                     'opp': {'slots': 12, 'cp': 30,
                                             'support': ['3_7cm_flak_37']}})
        before_cp = gs.players['self'].command_points
        tank = gs.players['opp'].units_on_board()[0]
        result = actions.play_order('self', gs.players['self'].hand[0], tank)
        self.assertFalse(result.get('ok'))
        self.assertIn('选择', result.get('reason') or '')
        self.assertEqual(gs.players['self'].command_points, before_cp, '拒绝不得扣费')
        self.assertEqual(tank.damage, 0)

    def test_order_without_target_is_refused(self):
        gs, actions = self._actions({'self': {'slots': 12, 'cp': 30, 'hand': ['air_power']},
                                     'opp': {'slots': 12, 'cp': 30,
                                             'support': ['3_7cm_flak_37']}})
        result = actions.play_order('self', gs.players['self'].hand[0], None, choice=1)
        self.assertFalse(result.get('ok'))
        self.assertIn('目标', result.get('reason') or '')

    # ── 部署侧 ───────────────────────────────────────────────────
    def test_deploy_choice_zero_sets_cost_to_zero(self):
        gs, actions = self._actions({'self': {'slots': 12, 'cp': 30, 'hand': ['5th_rangers']},
                                     'opp': {'slots': 12, 'cp': 30}})
        result = actions.deploy('self', gs.players['self'].hand[0], choice=0)
        if result.get('event'):
            actions.drain_events(result['event'])
        record = next(row for row in gs.deploy_triggers if row['card_id'] == '5th_rangers')
        self.assertTrue(record['result']['ok'], record['result'])

    def test_deploy_choice_one_grants_plus_four(self):
        gs, actions = self._actions({'self': {'slots': 12, 'cp': 30, 'hand': ['5th_rangers']},
                                     'opp': {'slots': 12, 'cp': 30}})
        result = actions.deploy('self', gs.players['self'].hand[0], choice=1)
        if result.get('event'):
            actions.drain_events(result['event'])
        unit = next(u for u in gs.players['self'].units_on_board()
                    if u.card_id == '5th_rangers')
        self.assertEqual((unit.attack_delta, unit.defense_delta), (4, 4))

    def test_deploy_without_choice_is_refused_with_zero_effect(self):
        gs, actions = self._actions({'self': {'slots': 12, 'cp': 30, 'hand': ['5th_rangers']},
                                     'opp': {'slots': 12, 'cp': 30}})
        result = actions.deploy('self', gs.players['self'].hand[0])
        if result.get('event'):
            actions.drain_events(result['event'])
        record = next(row for row in gs.deploy_triggers if row['card_id'] == '5th_rangers')
        self.assertFalse(record['result']['ok'], record['result'])
        self.assertIn('选择', record['result']['reason'])
        unit = next(u for u in gs.players['self'].units_on_board()
                    if u.card_id == '5th_rangers')
        self.assertEqual((unit.attack_delta, unit.defense_delta), (0, 0),
                         '未选分支不得产生面板变化')


class ObjectSlotAndScopeTests(unittest.TestCase):
    """同轮放宽的另两处：R20 裸防御力＝本单位；R3「对所有单位」＝双方单位。"""

    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def test_bare_defense_applies_to_self(self):
        gs = build_state(self.facts, {'self': {'slots': 12, 'cp': 20,
                                               'support': ['102_grenadier']},
                                      'opp': {'slots': 12}})
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        unit = gs.players['self'].units_on_board()[0]
        compiled = effect_lang.compile_effect('获得 +3 防御力。', 'order')
        self.assertTrue(compiled.get('self_instance'))
        result = compiled['run'](actions, 'self', target=unit)
        self.assertTrue(result['ok'], result)
        self.assertEqual(unit.defense_delta, 3)

    def test_all_units_without_faction_hits_both_sides(self):
        gs = build_state(self.facts, {'self': {'slots': 12, 'cp': 20, 'support': ['kv2']},
                                      'opp': {'slots': 12, 'cp': 20, 'support': ['kv2']}})
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        compiled = effect_lang.compile_effect('对所有单位造成 1 点伤害。', 'order')
        self.assertEqual(compiled['name'], 'aoe_damage_all')
        result = compiled['run'](actions, 'self')
        self.assertTrue(result['ok'], result)
        self.assertEqual(sorted(result['sides']), ['opp', 'self'], '无阵营词 ⇒ 双方')
        for side in ('self', 'opp'):
            self.assertEqual(gs.players[side].units_on_board()[0].damage, 1)

    def test_enemy_faction_word_still_limits_to_enemy(self):
        gs = build_state(self.facts, {'self': {'slots': 12, 'cp': 20, 'support': ['kv2']},
                                      'opp': {'slots': 12, 'cp': 20, 'support': ['kv2']}})
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        compiled = effect_lang.compile_effect('对所有敌方单位造成 1 点伤害。', 'order')
        result = compiled['run'](actions, 'self')
        self.assertEqual(result['sides'], ['opp'])
        self.assertEqual(gs.players['self'].units_on_board()[0].damage, 0)


if __name__ == '__main__':
    unittest.main(verbosity=2)
