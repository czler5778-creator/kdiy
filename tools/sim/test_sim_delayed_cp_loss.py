"""延迟指挥点损失（goal 轮 66）：`extended_barrage`
「对 1 个单位造成 6 点伤害。**下个友方回合开始时，失去 2 个指挥点。**」与 `99th_kholm`
「**部署：**下个友方回合开始时，失去 1 个指挥点。」（`kv85` 同为部署牌，形状相同）。

此前：该从句单独编译成 `lose_cp`，但**延迟语义**没人负责（"下个友方回合开始"是未来的时机）。
本批把它接入轮 65 的延迟账本（新 kind `lose_cp_next_friendly_turn_start`），在 `TurnFlow.begin` 结算。
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state
from turn_flow import TurnFlow
import delayed_destroy

ORDER = 'extended_barrage'
DEPLOY = '99th_kholm'


class DelayedCpLossTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _setup(self, hand):
        gs = build_state(self.facts, {'self': {'cp': 20, 'slots': 6, 'deck': ['102nd_rifles'],
                                               'hand': list(hand),
                                               'support': ['102nd_rifles']},
                                      'opp': {'cp': 20, 'slots': 6,
                                              'support': ['101_infantry_regiment']}})
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def test_planner_reads_both_forms(self):
        self.assertEqual(delayed_destroy.plan_cp_loss('对 1 个单位造成 6 点伤害。下个友方回合开始时，失去 2 个指挥点。'),
                         {'kind': 'lose_cp_next_friendly_turn_start', 'amount': 2})
        self.assertEqual(delayed_destroy.plan_cp_loss('部署：下个友方回合开始时，失去 1 个指挥点。'),
                         {'kind': 'lose_cp_next_friendly_turn_start', 'amount': 1})
        self.assertIsNone(delayed_destroy.plan_cp_loss('将 2 个“T-70”加入支援阵线。下个友方回合结束时，将其消灭。'))

    def test_order_schedules_and_fires_at_the_next_friendly_turn_start(self):
        gs, actions = self._setup([ORDER])
        order = next(i for i in gs.players['self'].hand if i.card_id == ORDER)
        victim = next(i for i in gs.players['opp'].units_on_board())
        result = actions.play_order('self', order, target=victim)
        self.assertTrue(result['ok'], result)
        self.assertEqual((result.get('delayed_cp_loss') or {}).get('amount'), 2)
        actions.drain_events()
        # 打出该指令本身要花 2 点 ⇒ 先从"打出后的读数"起算；登记当回合不得**额外**再扣
        after_play = gs.players['self'].command_points
        self.assertEqual(after_play, 20 - (self.facts.get(ORDER)['cost'] or 0))
        gs.turn += 1
        TurnFlow(gs, actions).begin('self')
        # begin 会先把指挥点补满到槽数（6），随后结算延迟损失 2 ⇒ 6-2＝4
        self.assertEqual(gs.players['self'].command_points,
                         gs.players['self'].slots - 2,
                         '「下个友方回合开始时，失去 2 个指挥点」应真的生效')

    def test_deploy_card_schedules_too(self):
        gs, actions = self._setup([DEPLOY])
        unit = next(i for i in gs.players['self'].hand if i.card_id == DEPLOY)
        res = actions.deploy('self', unit)
        if res.get('event'):
            actions.drain_events(res['event'])
        actions.drain_events()
        record = (getattr(gs, 'deploy_triggers', None) or [{}])[-1]
        self.assertEqual((record.get('delayed_cp_loss') or {}).get('amount'), 1,
                         '部署牌的延迟扣点应登记')
        gs.turn += 1
        TurnFlow(gs, actions).begin('self')
        self.assertEqual(gs.players['self'].command_points, gs.players['self'].slots - 1)

    def test_enemy_turn_start_does_not_fire(self):
        gs, actions = self._setup([ORDER])
        order = next(i for i in gs.players['self'].hand if i.card_id == ORDER)
        victim = next(i for i in gs.players['opp'].units_on_board())
        actions.play_order('self', order, target=victim)
        actions.drain_events()
        after_play = gs.players['self'].command_points
        gs.turn += 1
        TurnFlow(gs, actions).begin('opp')
        self.assertEqual(gs.players['self'].command_points, after_play,
                         '「**友方**回合开始时」不得在敌方回合开始触发（反例）')

    def test_without_playing_nothing_pending(self):
        gs, _actions = self._setup([])
        self.assertFalse(getattr(gs, 'delayed_effects', None), '未打出时账本为空（反例）')

    def test_same_seed_replay_is_identical(self):
        snaps = []
        for _ in range(2):
            gs, actions = self._setup([ORDER])
            order = next(i for i in gs.players['self'].hand if i.card_id == ORDER)
            victim = next(i for i in gs.players['opp'].units_on_board())
            actions.play_order('self', order, target=victim)
            actions.drain_events()
            gs.turn += 1
            TurnFlow(gs, actions).begin('self')
            snaps.append((gs.players['self'].command_points,
                          len(getattr(gs, 'delayed_effects', None) or [])))
        self.assertEqual(snaps[0], snaps[1])


if __name__ == '__main__':
    unittest.main(verbosity=2)
