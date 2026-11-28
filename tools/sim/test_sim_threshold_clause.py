"""阈值计数器（goal 轮 74）：`iron_division`
「友方回合开始时，抽 1 张牌。**第三次后，消灭本单位。**」。

第一句由 `turn_flow.begin` 既有的"回合开始触发面"每回合执行；第二句此前**无人计数** ⇒ 永不触发。
本批新增 `tools/sim/threshold_clause.py`（`plan`／`tick`），在**每次该触发面结算成功后**给该实例计数，
到第 3 次时执行阈值正文（目标＝本单位自身）。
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
import threshold_clause

CARD = 'iron_division'


class ThresholdClauseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _setup(self):
        gs = build_state(self.facts, {'self': {'cp': 20, 'slots': 6,
                                               'deck': ['102nd_rifles'] * 8,
                                               'support': [CARD]},
                                      'opp': {'cp': 20, 'slots': 6,
                                              'deck': ['102nd_rifles'] * 8}})
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def test_planner_reads_the_threshold(self):
        self.assertEqual(threshold_clause.plan('友方回合开始时，抽 1 张牌。第三次后，消灭本单位。'),
                         {'n': 3, 'body': '消灭本单位。', 'sentence': '第三次后，消灭本单位。'})
        self.assertIsNone(threshold_clause.plan('抽 1 张牌。'))

    def _unit(self, gs):
        return next(i for i in gs.players['self'].units_on_board() if i.card_id == CARD)

    def test_first_two_turns_draw_but_do_not_destroy(self):
        gs, actions = self._setup()
        unit = self._unit(gs)
        for turn in (1, 2):
            res = TurnFlow(gs, actions).begin('self')
            actions.drain_events()
            triggers = [t for t in res['turn_start_board_triggers'] if t['card_id'] == CARD]
            self.assertTrue(triggers, '回合开始触发面应命中本卡')
            self.assertEqual(triggers[0]['template'], 'draw', '第一句：抽 1 张牌')
            self.assertEqual(triggers[0]['threshold']['count'], turn)
            self.assertFalse(triggers[0]['threshold']['fired'], '第 %d 次不得触发阈值' % turn)
            gs.turn += 1
        self.assertIn(unit, gs.players['self'].units_on_board(), '前两次后本单位仍在场')

    def test_third_turn_destroys_the_unit(self):
        gs, actions = self._setup()
        unit = self._unit(gs)
        fired = None
        for _ in range(3):
            res = TurnFlow(gs, actions).begin('self')
            actions.drain_events()
            trigger = next(t for t in res['turn_start_board_triggers'] if t['card_id'] == CARD)
            fired = trigger['threshold']
            if fired.get('fired'):
                break
            gs.turn += 1
        self.assertTrue(fired and fired.get('fired'), '第三次必须触发阈值')
        self.assertEqual(fired['count'], 3)
        self.assertEqual(fired['template'], 'destroy_self')
        self.assertNotIn(unit, gs.players['self'].units_on_board(), '「消灭本单位」应真的执行')

    def test_enemy_turn_start_does_not_count(self):
        """反例：敌方回合开始不得计入（牌文是「**友方**回合开始时」）。"""
        gs, actions = self._setup()
        unit = self._unit(gs)
        TurnFlow(gs, actions).begin('opp')
        actions.drain_events()
        ledger = getattr(gs, 'threshold_counts', None) or {}
        self.assertFalse([k for k in ledger if k.startswith(unit.inst)],
                         '敌方回合开始不得计数（反例）')

    def test_unrelated_card_has_no_threshold(self):
        self.assertIsNone(threshold_clause.plan('部署：抽 1 张牌。'))

    def test_same_seed_replay_is_identical(self):
        snaps = []
        for _ in range(2):
            gs, actions = self._setup()
            counts = []
            for _ in range(3):
                res = TurnFlow(gs, actions).begin('self')
                actions.drain_events()
                trigger = next(t for t in res['turn_start_board_triggers'] if t['card_id'] == CARD)
                counts.append(trigger['threshold']['count'])
                gs.turn += 1
            snaps.append((counts, len([i for i in gs.players['self'].units_on_board()
                                       if i.card_id == CARD])))
        self.assertEqual(snaps[0], snaps[1])


if __name__ == '__main__':
    unittest.main(verbosity=2)
