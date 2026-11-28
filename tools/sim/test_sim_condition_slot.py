"""条件槽 v1 的行为回归（第 14 轮，口径 A 第②步）。

背景：第 8～13 轮给五条执行路径加了「含未建模条件 ⇒ fail-closed」守卫（**正确但保守**）。
本轮把**纯盘面谓词**两类条件接成真执行：`若有友方<筛选词>` 与 `若(剩余)指挥点数不小于 N`；
其余形态（依赖前句结果／回合历史／`改为` 替换式／目标依赖）**继续 fail-closed**。

本文件只看**行为**（条件真/假两支必须给出不同结果），不看桶：
  ①`125th_la_spezia`「部署：若有友方空军，抽 1 张牌。」——有空军抽、无空军不抽；
  ②`m1340`「部署：若有友方步兵，获得闪击。」——有步兵给词条、无步兵不给；
  ③`104_panzergrenadier`「部署：若有友方坦克，获得 -1 行动花费。」——有坦克减费、无坦克不减；
  ④范围外仍然 fail-closed（`17_pounder`「若是坦克…」＝目标依赖型；`hummel` 从句需目标）；
  ⑤条件求值必须留下**可核验读数**（依据串写进记录）。
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions  # noqa: E402
from facts import CardFacts  # noqa: E402
from scenario import build_state  # noqa: E402
from triggers import RuleRegistry  # noqa: E402

import condition_slot  # noqa: E402

DECK = ['balloon_bombs', 'balloon_bombs', 'balloon_bombs']


class ConditionSlotTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def deploy(self, card, board=()):
        gs = build_state(self.facts, {'self': {'slots': 12, 'cp': 20, 'hand': [card],
                                               'support': list(board), 'deck': list(DECK)},
                                      'opp': {'slots': 12, 'cp': 20, 'hq': 20}})
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        inst = gs.players['self'].hand[0]
        before_hand = len(gs.players['self'].hand)
        result = actions.deploy('self', inst)
        if result.get('event'):
            actions.drain_events(result['event'])
        record = next((row for row in getattr(gs, 'deploy_triggers', []) or []
                       if row['card_id'] == card), None)
        deployed = next((unit for unit in gs.players['self'].units_on_board()
                         if unit.card_id == card), None)
        return {'ok': result.get('ok'), 'record': record, 'deployed': deployed,
                'hand_delta': len(gs.players['self'].hand) - before_hand,
                'log': list(gs.log)}

    # ── ① 抽牌型条件 ─────────────────────────────────────────────
    def test_draw_condition_true_and_false(self):
        with_air = self.deploy('125th_la_spezia', ['hurricane_mk_i'])
        without = self.deploy('125th_la_spezia', [])
        self.assertTrue(with_air['record']['condition']['verdict'])
        self.assertFalse(without['record']['condition']['verdict'])
        # 打出该牌 −1；条件成立时再抽 1 ⇒ 净 0；条件不成立 ⇒ 净 −1
        self.assertEqual(with_air['hand_delta'], 0, '有友方空军时必须抽 1 张')
        self.assertEqual(without['hand_delta'], -1, '无友方空军时不得抽牌')

    # ── ② 词条型条件 ─────────────────────────────────────────────
    def test_grant_keyword_condition_true_and_false(self):
        with_infantry = self.deploy('m1340', ['102nd_rifles'])
        without = self.deploy('m1340', [])
        self.assertIn('blitz', with_infantry['deployed'].granted_keywords,
                      '有友方步兵时 m1340 应获得闪击')
        self.assertNotIn('blitz', without['deployed'].granted_keywords,
                         '无友方步兵时不得获得闪击')

    # ── ③ 减费型条件 ─────────────────────────────────────────────
    def test_cost_delta_condition_true_and_false(self):
        with_tank = self.deploy('104_panzergrenadier', ['3_7cm_flak_37'])
        with_infantry = self.deploy('104_panzergrenadier', ['102nd_rifles'])
        self.assertEqual(with_tank['deployed'].action_cost_delta, -1)
        self.assertEqual(with_infantry['deployed'].action_cost_delta, 0,
                         '筛选词是坦克 ⇒ 只有步兵时不得减费')

    # ── ④ 范围外仍 fail-closed ───────────────────────────────────
    def test_out_of_scope_conditions_stay_fail_closed(self):
        # goal 轮 120（W-01）：`hummel` 已由 `effects_conditional_deploy_retreat` 接管
        # （条件感知模板＋`condition_modeled` 放行），不再属本槽 fail-closed 范围；
        # 只保留「目标依赖型条件」（`17_pounder`「若是坦克」指**目标**）这一条范围外证据。
        for card, board in (('17_pounder', ['3_7cm_flak_37']),):
            with self.subTest(card=card):
                out = self.deploy(card, board)
                result = out['record']['result']
                self.assertFalse(result.get('ok'), (card, result))
                self.assertIn('未建模条件', result.get('reason') or '')

    # ── ⑤ 判据与读数 ─────────────────────────────────────────────
    def test_condition_readings_are_recorded(self):
        out = self.deploy('125th_la_spezia', ['hurricane_mk_i'])
        condition = out['record']['condition']
        self.assertEqual(condition['text'], '若有友方空军')
        self.assertIn('hurricane_mk_i', condition['reading'],
                      '依据串必须能核验到底是哪个单位满足了筛选词')

    def test_unsupported_filters_are_refused(self):
        """筛选词无依据（如卡池没有海军字段）⇒ 不接（与部署观察者同口径）。"""
        self.assertIsNone(condition_slot.plan_deploy_conditional(
            '部署：若有友方海军牌，抽 1 张牌。', 'infantry'))

    def test_plan_shape_contract(self):
        plan = condition_slot.plan_deploy_conditional(
            self.facts.get('125th_la_spezia')['effect'], 'infantry')
        self.assertEqual(plan['kind'], 'only')          # 整句条件（无主句）
        self.assertEqual(plan['main'], ())
        self.assertEqual(plan['consequent'][0][0], 'draw')
        plan2 = condition_slot.plan_deploy_conditional(
            '部署：将 1 个单位转换为“溃军”。若是友方，抽 2 张牌。', 'infantry')
        self.assertIsNone(plan2, '「若是友方」属目标依赖型，v1 不得接')

    # ── ⑥ 互斥：窄规则优先，避免双重执行（第 6 轮安全网预言过的形态）──
    def test_narrow_rule_wins_and_no_double_execution(self):
        """`panzer_35t` 同时被 `DeployInfantryDiscount`（窄路）与通用执行器命中。

        第 14 轮实测：条件槽上线后两条路都跑 ⇒ 减费 **−2**（重复应用）。修法＝**窄路优先**：
        通用执行器让位，减费只应用一次（−1），并留下「由逐卡规则接管」的记录与日志。
        """
        out = self.deploy('panzer_35t', ['102nd_rifles'])
        self.assertEqual(out['deployed'].action_cost_delta, -1,
                         '减费只能应用一次（窄路与通用执行器互斥）')
        self.assertEqual(out['record'].get('dispatched_to'), 'DeployInfantryDiscount')
        self.assertIn('互斥让位', out['record']['result'].get('reason') or '')
        skipped = [row for row in out['log'] if row[0] == 'deploy_effect_skipped']
        self.assertTrue(skipped, '必须有「让位」日志，便于核验互斥确实生效')

    def test_condition_slot_still_runs_when_no_narrow_rule(self):
        """对照：没有窄规则接管时，条件槽照常执行（互斥不得把正常路径也关掉）。"""
        out = self.deploy('104_panzergrenadier', ['3_7cm_flak_37'])
        self.assertIsNone(out['record'].get('dispatched_to'))
        self.assertEqual(out['deployed'].action_cost_delta, -1)


if __name__ == '__main__':
    unittest.main(verbosity=2)
