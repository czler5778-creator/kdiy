"""轮 245 守卫：部署观察者正文「使其移至前线。」——真实卡 `dornier_do_18g`。

牌文：「其他友方单位部署时，使其移至前线。」（R41：被动触发不选靶，由被部署单位当目标）
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import event_program
from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts, FRONTLINE
from scenario import build_state

OBSERVER = 'dornier_do_18g'
DEPLOYER = '102nd_rifles'


class Batch245Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def deploy(self, observer_side, deploy_side):
        spec = {'self': {'slots': 12, 'cp': 30, 'hand': [DEPLOYER]},
                'opp': {'slots': 12, 'cp': 30, 'hand': [DEPLOYER]}}
        spec[observer_side]['support'] = [OBSERVER]
        gs = build_state(self.facts, spec)
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        result = actions.deploy(deploy_side, gs.players[deploy_side].hand[0])
        if result.get('event'):
            actions.drain_events(result['event'])
        event = result.get('event')
        deployed = getattr(event, 'inst', None)
        return gs, deployed

    def test_friendly_deploy_moves_to_frontline(self):
        gs, deployed = self.deploy('self', 'self')
        self.assertIsNotNone(deployed)
        self.assertEqual(deployed.zone, FRONTLINE, '其他友方部署 ⇒ 被部署单位移至前线')
        records = getattr(gs, 'deploy_observer_triggers', None) or []
        self.assertTrue(any(r.get('template') == 'move_target_to_frontline' for r in records))

    def test_enemy_deploy_does_not_move(self):
        gs, deployed = self.deploy('self', 'opp')
        self.assertIsNotNone(deployed)
        self.assertEqual(deployed.zone, 'support', '反例：敌方部署不触发（其他友方）')

    def test_plan_shape(self):
        plan = event_program.plan_deploy('其他友方单位部署时，使其移至前线。')
        self.assertIsNotNone(plan)
        self.assertEqual(plan.steps[0].template, 'move_target_to_frontline')
        self.assertEqual(plan.steps[0].target, 'actor')
        self.assertIsNone(event_program.plan_deploy('友方单位部署时，使其移至前线并入支援阵线。'),
                          '反例：多子句必须整条拒绝')


if __name__ == '__main__':
    unittest.main(verbosity=2)
