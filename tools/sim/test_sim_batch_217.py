"""轮 217 守卫：`kurume_regiment`「亡计：结束回合」（批次内排队／非批次立即；反例：亡计被移除）。"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state
import effect_lang
import death_rules

KURUME = 'kurume_regiment'
FILLER = '101_infantry_regiment'


class Batch217Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _setup(self, support_self=()):
        gs = build_state(self.facts, {'self': {'cp': 40, 'slots': 8, 'deck': ['102nd_rifles'] * 12,
                                               'support': list(support_self)},
                                      'opp': {'cp': 40, 'slots': 8, 'deck': ['102nd_rifles'] * 12}})
        gs.active = 'self'
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def kill(self, actions, inst, side='self'):
        return effect_lang.compile_effect('消灭 1 个单位')['run'](actions, side, inst)

    def test_batch_queues_then_consumes(self):
        gs, actions = self._setup(support_self=[KURUME, FILLER])
        kurume = next(u for u in gs.players['self'].units_on_board() if u.card_id == KURUME)
        death_rules.begin_death_batch(gs)
        self.kill(actions, kurume)
        kinds = [row[0] for row in gs.log]
        self.assertIn('deathrattle_end_turn_queued', kinds, '死亡批次内必须**排队**，不立即结束回合')
        death_rules.end_death_batch(gs)
        actions.drain_events()
        kinds = [row[0] for row in gs.log]
        self.assertIn('pending_end_turn_consumed', kinds, '批次结束后应消费排队中的结束回合')
        self.assertIn('turn_end', kinds, '消费后确实执行了结束回合')

    def test_immediate_path_outside_batch(self):
        gs, actions = self._setup(support_self=[KURUME])
        kurume = next(u for u in gs.players['self'].units_on_board() if u.card_id == KURUME)
        self.kill(actions, kurume)
        kinds = [row[0] for row in gs.log]
        self.assertIn('deathrattle_end_turn_now', kinds, '非死亡批次路径立即结束回合')
        self.assertIn('turn_end', kinds, '立即路径确实执行了结束回合')

    def test_lost_deathrattle_does_not_end_turn(self):
        gs, actions = self._setup(support_self=[KURUME])
        kurume = next(u for u in gs.players['self'].units_on_board() if u.card_id == KURUME)
        kurume.lost_deathrattle = True
        turn_before = gs.turn
        self.kill(actions, kurume)
        kinds = [row[0] for row in gs.log]
        self.assertNotIn('pending_end_turn_consumed', kinds, '反例：亡计被移除 ⇒ 不结束回合')
        self.assertNotIn('deathrattle_end_turn_now', kinds)
        self.assertEqual(gs.active, 'self')
        self.assertEqual(gs.turn, turn_before)


if __name__ == '__main__':
    unittest.main(verbosity=2)
