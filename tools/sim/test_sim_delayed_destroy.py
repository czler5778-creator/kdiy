"""延迟消灭（goal 轮 65）：`mobile_defense`
「将 2 个“T-70”加入支援阵线。**下个友方回合结束时，将其消灭。**」。

此前：第二句单独编译成 `destroy_target`（**要求指定目标**）⇒ 无法独立执行、被静默丢弃。
本批新增 `tools/sim/delayed_destroy.py`（登记 → `TurnFlow.end` 结算）并在 `play_order` 里登记
主句创建的实例。到期口径＝**登记回合之后的第一个友方回合结束**（登记当回合不触发）。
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
import delayed_destroy

CARD = 'mobile_defense'
NAMED = 'T-70'


class DelayedDestroyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _setup(self):
        gs = build_state(self.facts, {'self': {'cp': 30, 'slots': 6, 'deck': ['102nd_rifles'],
                                               'hand': [CARD]},
                                      'opp': {'cp': 30, 'slots': 6,
                                              'support': ['irish_guards']}})
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def _play(self):
        gs, actions = self._setup()
        order = next(i for i in gs.players['self'].hand if i.card_id == CARD)
        result = actions.play_order('self', order)
        assert result['ok'], result
        return gs, actions, result

    def _t70(self, gs):
        return [i for i in gs.players['self'].lane(SUPPORT)
                if i is not None and (self.facts.get(i.card_id)['name'] or '').startswith(NAMED)]

    def test_planner_only_accepts_this_clause(self):
        self.assertIsNotNone(delayed_destroy.plan(
            '将 2 个“T-70”加入支援阵线。下个友方回合结束时，将其消灭。'))
        self.assertIsNone(delayed_destroy.plan('对 1 个单位造成 1 点伤害。抽 1 张牌。'))

    def test_play_schedules_the_instances(self):
        gs, _actions, result = self._play()
        entry = result.get('delayed_destroy') or {}
        self.assertEqual(entry.get('kind'), 'destroy_next_friendly_turn_end')
        self.assertEqual(len(self._t70(gs)), 2, '主句：2 个 T-70 进支援阵线')
        self.assertEqual(sorted(entry['instances']),
                         sorted(i.inst for i in self._t70(gs)),
                         '登记的必须是**主句刚创建的那两个实例**')

    def test_not_destroyed_at_the_scheduling_turn_end(self):
        gs, actions, _r = self._play()
        TurnFlow(gs, actions).end('self')
        actions.drain_events()
        self.assertEqual(len(self._t70(gs)), 2, '登记当回合结束**不得**消灭（"下个"回合才到期）')

    def test_destroyed_at_the_next_friendly_turn_end(self):
        gs, actions, _r = self._play()
        TurnFlow(gs, actions).end('self')          # 登记当回合
        actions.drain_events()
        gs.turn += 1                                # 推进到下个友方回合
        TurnFlow(gs, actions).end('self')
        actions.drain_events()
        self.assertEqual(self._t70(gs), [], '下个友方回合结束时必须真的消灭这两个 T-70')

    def test_enemy_turn_end_does_not_fire(self):
        gs, actions, _r = self._play()
        gs.turn += 1
        TurnFlow(gs, actions).end('opp')
        actions.drain_events()
        self.assertEqual(len(self._t70(gs)), 2, '敌方回合结束不得触发"友方回合结束"（反例）')

    def test_without_playing_nothing_is_scheduled(self):
        gs, _actions = self._setup()
        self.assertFalse(getattr(gs, 'delayed_effects', None), '未打出时账本必须为空（反例）')

    def test_same_seed_replay_is_identical(self):
        snaps = []
        for _ in range(2):
            gs, actions, _r = self._play()
            TurnFlow(gs, actions).end('self')
            gs.turn += 1
            TurnFlow(gs, actions).end('self')
            actions.drain_events()
            snaps.append((len(self._t70(gs)), len(getattr(gs, 'delayed_effects', None) or [])))
        self.assertEqual(snaps[0], snaps[1])


if __name__ == '__main__':
    unittest.main(verbosity=2)
