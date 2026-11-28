"""轮 204 守卫：限时效果指令（embargo 延迟扣 CP／km_tirpitz 伤害＋禁止部署）。"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state
import delayed_destroy
import timed_restriction

EMBARGO = 'embargo'
TIRPITZ = 'km_tirpitz'
FILLER = '101_infantry_regiment'


class Batch204Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _setup(self, hand=(), cp=40):
        gs = build_state(self.facts, {'self': {'cp': cp, 'slots': 6, 'deck': ['102nd_rifles'] * 12,
                                               'hand': list(hand)},
                                      'opp': {'cp': cp, 'slots': 6, 'deck': ['102nd_rifles'] * 12}})
        gs.active = 'self'
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def _play(self, actions, gs, index=0):
        inst = gs.players['self'].hand[index]
        result = actions.play_order('self', inst)
        actions.drain_events(result.get('event'))
        return inst, result

    def test_embargo_schedules_enemy_cp_loss_next_turn(self):
        gs, actions = self._setup(hand=[EMBARGO])
        _inst, result = self._play(actions, gs)
        self.assertTrue(result.get('ok'), result)
        store = getattr(gs, 'delayed_effects', None) or []
        entries = [e for e in store if e['kind'] == 'lose_cp_next_friendly_turn_start']
        self.assertEqual(len(entries), 1, '打出 embargo ⇒ 登记敌方延迟扣 CP')
        self.assertEqual(entries[0]['side'], 'opp')
        self.assertEqual(entries[0]['amount'], 2)
        # 敌方下个回合开始：补满后扣 2
        gs.turn += 1
        gs.players['opp'].command_points = 5
        fired = delayed_destroy.resolve_turn_start(actions, 'opp')
        self.assertTrue(fired, fired)
        self.assertEqual(gs.players['opp'].command_points, 3, '下个回合开始失去 2 个指挥点')

    def test_embargo_not_scheduled_without_play(self):
        gs, _actions = self._setup(hand=[])
        self.assertFalse([e for e in (getattr(gs, 'delayed_effects', None) or [])
                          if e['kind'] == 'lose_cp_next_friendly_turn_start'],
                         '反例：未打出则不登记')

    def test_tirpitz_deals_damage_and_blocks_deploy(self):
        gs, actions = self._setup(hand=[TIRPITZ])
        hq_before = gs.players['opp'].hq
        _inst, result = self._play(actions, gs)
        self.assertTrue(result.get('ok'), result)
        self.assertEqual(gs.players['opp'].hq, hq_before - 4, '立即 4 点总部伤害')
        gs.turn += 1
        self.assertTrue(timed_restriction.active(gs, 'opp', 'no_deploy'),
                        '下个敌方回合 ⇒ 无法部署单位')
        # 敌方部署被守卫拦下
        opp_inst = gs.new_instance(FILLER, 'opp', 'hand')
        gs.players['opp'].hand.append(opp_inst)
        blocked = actions.deploy('opp', opp_inst)
        self.assertFalse(blocked.get('ok'), blocked)
        self.assertIn('timed_restriction.no_deploy', str(blocked.get('reason')))

    def test_deploy_allowed_without_tirpitz(self):
        gs, actions = self._setup(hand=[])
        inst = gs.new_instance(FILLER, 'self', 'hand')
        gs.players['self'].hand.append(inst)
        result = actions.deploy('self', inst)
        self.assertTrue(result.get('ok'), result)


if __name__ == '__main__':
    unittest.main(verbosity=2)
