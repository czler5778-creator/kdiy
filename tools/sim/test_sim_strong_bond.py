"""`strong_bond`（goal 轮 59，`silent_loss` 最后一张）
「使 1 个友方陆军获得守护，且：“友方回合开始时，将 1 个花费为 3 的美国单位加入支援阵线。”」。

两块拼图：①新模板 `add_cost_faction_unit_to_support`（花费 == N ＋ 阵营，从卡池随机、同种子可复现）；
②`turn_flow.start` 的回合起始面**逐段**读印刷文本与**授予片段**（`granted_ability_text`）。
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts, SUPPORT
from scenario import build_state
from turn_flow import TurnFlow
from effect_lang import compile_effect
import grant_ability

CARD = 'strong_bond'
SOLDIER = '102nd_rifles'          # 陆军（守护可授予对象）


class StrongBondTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _setup(self, play=True):
        gs = build_state(self.facts, {'self': {'cp': 30, 'hand': [CARD],
                                               'support': [SOLDIER]},
                                      'opp': {'cp': 30, 'support': ['irish_guards']}})
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        holder = next(i for i in gs.players['self'].units_on_board() if i.card_id == SOLDIER)
        if play:
            order = next(i for i in gs.players['self'].hand if i.card_id == CARD)
            result = actions.play_order('self', order, target=holder)
            assert result['ok'], result
        return gs, actions, holder

    def test_inner_compiles_with_the_head(self):
        compiled = compile_effect('友方回合开始时，将 1 个花费为 3 的美国单位加入支援阵线。')
        self.assertIsNotNone(compiled, '内层（含触发头）必须可编译——模板自己吃触发头')
        self.assertEqual(compiled['name'], 'add_cost_faction_unit_to_support')

    def test_grant_is_planned_as_a_turn_start_unit_ability(self):
        _main, plan = grant_ability.plan_grant_tail(self.facts.get(CARD)['effect'] or '')
        self.assertEqual(plan['kind'], 'unit_ability')
        self.assertEqual(plan['trigger_head'], '友方回合开始时')

    def test_grant_lands_on_the_chosen_unit_only(self):
        gs, _actions, holder = self._setup()
        self.assertTrue(any('回合开始时' in f for f in holder.granted_ability_text),
                        '被指定的单位应拿到授予片段')
        # 对照单位（敌方）不得获得
        enemy = next(i for i in gs.players['opp'].units_on_board())
        self.assertFalse(any('回合开始时' in f for f in enemy.granted_ability_text))

    def test_turn_start_runs_the_granted_fragment(self):
        gs, actions, _holder = self._setup()
        # **按实例 id 比较**：该单位印刷的回合起始句会把它自己晋升成老兵卡（card_id 变），
        # 若按 card_id 比会把"晋升"误判成"新增单位"（本轮实测）。
        before_ids = {i.inst for i in gs.players['self'].lane(SUPPORT) if i is not None}
        result = TurnFlow(gs, actions).begin('self')
        actions.drain_events()
        after_lane = [i for i in gs.players['self'].lane(SUPPORT) if i is not None]
        new_units = [i for i in after_lane if i.inst not in before_ids]
        self.assertEqual(len(new_units), 1,
                         '「友方回合开始时，将 1 个花费为 3 的美国单位加入支援阵线」应真的生效')
        self.assertTrue(new_units, '应真的多出一个单位')
        for unit in new_units:
            row = self.facts.get(unit.card_id)
            self.assertEqual(row.get('cost'), 3, '必须是花费 3 的单位')
            self.assertEqual(row.get('faction'), 'USA', '必须是美国单位')
        # 触发面确实把它记进了回合开始回执
        self.assertTrue(result.get('turn_start_board_triggers') is not None)

    def test_enemy_turn_does_not_fire_the_friendly_head(self):
        gs, actions, _holder = self._setup()
        before = len([i for i in gs.players['self'].lane(SUPPORT) if i is not None])
        TurnFlow(gs, actions).begin('opp')
        actions.drain_events()
        self.assertEqual(len([i for i in gs.players['self'].lane(SUPPORT) if i is not None]),
                         before, '「**友方**回合开始时」不得在敌方回合触发（反例）')

    def test_without_playing_nothing_happens(self):
        gs, actions, _holder = self._setup(play=False)
        before = len([i for i in gs.players['self'].lane(SUPPORT) if i is not None])
        TurnFlow(gs, actions).begin('self')
        actions.drain_events()
        self.assertEqual(len([i for i in gs.players['self'].lane(SUPPORT) if i is not None]),
                         before, '未打出 `strong_bond` 时不得多出单位（反例）')

    def test_same_seed_replay_is_identical(self):
        snaps = []
        for _ in range(2):
            gs, actions, _holder = self._setup()
            TurnFlow(gs, actions).begin('self')
            actions.drain_events()
            snaps.append(tuple(sorted(i.card_id for i in gs.players['self'].lane(SUPPORT)
                                      if i is not None)))
        self.assertEqual(snaps[0], snaps[1], '同种子回放必须一致（随机抽取走对局 RNG）')


if __name__ == '__main__':
    unittest.main(verbosity=2)
