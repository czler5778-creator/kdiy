"""带时限的限制（goal 轮 68）：`km_admiral_hipper`
「将 1 个单位返回手牌。**下个敌方回合开始时，敌方无法增加指挥点槽或抽牌。**」。

此前：主句（`bounce_to_hand`）能结算，附带的**时限限制**从句无人负责（它是"未来一个回合内"的约束）。
本批新增 `tools/sim/timed_restriction.py`：`plan`／`add`／`active`／`resolve_turn_end`，
执行侧在 `draw` 与 `grant_cp_slot` 两个模板拦截，登记挂 `play_order`、到期挂 `TurnFlow.end`。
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
from effect_lang import compile_effect
import timed_restriction

CARD = 'km_admiral_hipper'


class TimedRestrictionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _setup(self):
        gs = build_state(self.facts, {'self': {'cp': 20, 'slots': 6, 'deck': ['102nd_rifles'] * 3,
                                               'hand': [CARD]},
                                      'opp': {'cp': 20, 'slots': 6,
                                              'support': ['irish_guards'],
                                              'deck': ['102nd_rifles'] * 3}})
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def test_planner_reads_both_flags(self):
        flags = timed_restriction.plan('将 1 个单位返回手牌。下个敌方回合开始时，敌方无法增加指挥点槽或抽牌。')
        self.assertEqual(flags, {'no_slot_gain': True, 'no_draw': True})
        self.assertEqual(timed_restriction.plan('移至前线时，下个敌方回合开始时，敌方无法抽牌。'),
                         {'no_slot_gain': False, 'no_draw': True})
        self.assertIsNone(timed_restriction.plan('抽 1 张牌。下个友方回合结束时，将其弃掉。'))

    def test_play_registers_the_restriction(self):
        gs, actions = self._setup()
        order = next(i for i in gs.players['self'].hand if i.card_id == CARD)
        target = next(i for i in gs.players['opp'].units_on_board())
        result = actions.play_order('self', order, target=target)
        self.assertTrue(result['ok'], result)
        entry = result.get('timed_restriction') or {}
        self.assertEqual(entry.get('target_side'), 'opp')
        self.assertTrue(entry.get('no_slot_gain') and entry.get('no_draw'))
        actions.drain_events()
        self.assertFalse(timed_restriction.active(gs, 'opp', 'no_draw'),
                         '登记当回合不得立刻生效（"下个"敌方回合开始才生效）')

    def test_enemy_is_blocked_in_their_next_turn(self):
        gs, actions = self._setup()
        order = next(i for i in gs.players['self'].hand if i.card_id == CARD)
        target = next(i for i in gs.players['opp'].units_on_board())
        actions.play_order('self', order, target=target)
        actions.drain_events()
        gs.turn += 1
        TurnFlow(gs, actions).begin('opp')
        self.assertTrue(timed_restriction.active(gs, 'opp', 'no_draw'))
        draw = compile_effect('抽 1 张牌。')
        before_hand = len(gs.players['opp'].hand)
        out = draw['run'](actions, 'opp')
        self.assertFalse(out['ok'], '被限方在其下个回合不得抽牌')
        self.assertEqual(out.get('blocked'), 'no_draw')
        self.assertEqual(len(gs.players['opp'].hand), before_hand, '手牌不应变化')
        slot = compile_effect('额外获得 1 个指挥点槽。', 'order')
        slots_before = gs.players['opp'].slots
        slot_out = slot['run'](actions, 'opp')
        granted = slot_out.get('granted') or slot_out          # 形状：{'ok','scope','granted': {side: {...}}}
        self.assertIn('opp', granted)
        self.assertFalse(granted['opp']['ok'], '被限方不得增加指挥点槽')
        self.assertEqual(gs.players['opp'].slots, slots_before)

    def test_restriction_expires_at_that_turn_end(self):
        gs, actions = self._setup()
        order = next(i for i in gs.players['self'].hand if i.card_id == CARD)
        target = next(i for i in gs.players['opp'].units_on_board())
        actions.play_order('self', order, target=target)
        actions.drain_events()
        gs.turn += 1
        TurnFlow(gs, actions).begin('opp')
        TurnFlow(gs, actions).end('opp')
        actions.drain_events()
        self.assertFalse(timed_restriction.active(gs, 'opp', 'no_draw'), '目标方回合结束即到期')
        out = compile_effect('抽 1 张牌。')['run'](actions, 'opp')
        self.assertTrue(out['ok'], '到期后应恢复可抽牌')

    def test_caster_is_not_restricted(self):
        gs, actions = self._setup()
        order = next(i for i in gs.players['self'].hand if i.card_id == CARD)
        target = next(i for i in gs.players['opp'].units_on_board())
        actions.play_order('self', order, target=target)
        actions.drain_events()
        gs.turn += 1
        TurnFlow(gs, actions).begin('self')
        self.assertFalse(timed_restriction.active(gs, 'self', 'no_draw'), '限制只作用于对手（反例）')
        out = compile_effect('抽 1 张牌。')['run'](actions, 'self')
        self.assertTrue(out['ok'])

    def test_same_seed_replay_is_identical(self):
        snaps = []
        for _ in range(2):
            gs, actions = self._setup()
            order = next(i for i in gs.players['self'].hand if i.card_id == CARD)
            target = next(i for i in gs.players['opp'].units_on_board())
            actions.play_order('self', order, target=target)
            actions.drain_events()
            gs.turn += 1
            TurnFlow(gs, actions).begin('opp')
            snaps.append((timed_restriction.active(gs, 'opp', 'no_draw'),
                          timed_restriction.active(gs, 'opp', 'no_slot_gain')))
        self.assertEqual(snaps[0], snaps[1])


if __name__ == '__main__':
    unittest.main(verbosity=2)
