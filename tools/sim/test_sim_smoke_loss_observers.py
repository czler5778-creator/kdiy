import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from combat import Combat
from facts import CardFacts, FRONTLINE
from movement import Movement
from scenario import build_state
from turn_flow import TurnFlow


class SmokeLossObserverTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def arena(self):
        gs = build_state(self.facts, {'self': {
            'cp': 20, 'support': ['hirosaki_brigade', 'p1y1_model_11', 'hirosaki_brigade']
        }, 'opp': {'cp': 20, 'support': ['hirosaki_brigade']}})
        return gs, Actions(gs, {})

    def test_move_loss_stacks_two_observers_once(self):
        gs, actions = self.arena()
        actor = gs.players['self'].support[0]
        out = Movement(actions).move('self', actor, FRONTLINE, 0)
        self.assertTrue(out['ok'], out)
        self.assertTrue(out['lost_smokescreen'])
        self.assertEqual((actor.attack_delta, actor.defense_delta, actor.action_cost_delta),
                         (4, 4, -2))
        self.assertEqual(len([row for row in gs.log if row[0] == 'smokescreen_lost_buff']), 3)
        self.assertEqual(len([row for row in gs.log if row[:2] == ('event', 'smokescreen_lost')]), 1)

    def test_attack_loss_then_repeat_has_no_second_observer(self):
        gs, actions = self.arena()
        actor = gs.players['self'].support[0]
        foe = gs.players['opp'].support[0]
        foe.lost_smokescreen = True
        gs.players['self'].remove_from_board(actor)
        gs.players['self'].place(actor, FRONTLINE, 0)
        out = Combat(actions).attack('self', actor, target=foe)
        self.assertTrue(out['ok'], out)
        self.assertEqual(out['damage_dealt'], 6)  # 所有者：失烟加攻计入本次攻击
        self.assertEqual((actor.attack_delta, actor.defense_delta, actor.action_cost_delta),
                         (4, 4, -2))
        self.assertEqual(len([row for row in gs.log if row[0] == 'smokescreen_lost_buff']), 3)

    def test_inhibited_observer_does_not_trigger(self):
        gs, actions = self.arena()
        actor = gs.players['self'].support[0]
        gs.players['self'].support[1].inhibit()
        out = Movement(actions).move('self', actor, FRONTLINE, 0)
        self.assertTrue(out['ok'])
        self.assertEqual((actor.attack_delta, actor.defense_delta, actor.action_cost_delta),
                         (2, 2, -2))

    def test_order_applies_this_turn_and_expires(self):
        gs, actions = self.arena()
        order = gs.new_instance('shock_attack', 'self', 'hand')
        gs.players['self'].hand.append(order)
        played = actions.play_order('self', order)
        self.assertTrue(played['ok'], played)
        self.assertIn(order, gs.players['self'].discard)
        first = gs.players['self'].support[0]
        self.assertTrue(Movement(actions).move('self', first, FRONTLINE, 0)['ok'])
        self.assertEqual((first.attack_delta, first.defense_delta), (6, 6))
        TurnFlow(gs, Actions(gs, {})).end('self')  # 会话按请求重建规则实例
        self.assertEqual(gs.smoke_loss_orders['self'], [])
        second = next(unit for unit in gs.players['self'].support
                      if unit is not None and unit.card_id == 'hirosaki_brigade')
        self.assertTrue(Movement(actions).move('self', second, FRONTLINE, 1)['ok'])
        self.assertEqual((second.attack_delta, second.defense_delta), (4, 4))

    def test_diversion_grants_smoke_and_draws_one(self):
        gs = build_state(self.facts, {'self': {'cp': 20, 'support': ['panzer_35t']},
                                      'opp': {'cp': 20}})
        actions = Actions(gs, {})
        target = gs.players['self'].support[0]
        order = gs.new_instance('diversion', 'self', 'hand')
        drawn = gs.new_instance('hirosaki_brigade', 'self', 'deck')
        gs.players['self'].hand.append(order)
        gs.players['self'].deck.append(drawn)
        result = actions.play_order('self', order, target=target)
        self.assertTrue(result['ok'], result)
        self.assertIn('smokescreen', target.granted_keywords)
        self.assertIn(drawn, gs.players['self'].hand)
        self.assertIn(order, gs.players['self'].discard)

    def test_diversion_guard_target_rejects_before_payment(self):
        gs = build_state(self.facts, {'self': {'cp': 20, 'support': ['panzer_35t']},
                                      'opp': {'cp': 20}})
        actions = Actions(gs, {})
        target = gs.players['self'].support[0]
        target.granted_keywords.add('guard')
        order = gs.new_instance('diversion', 'self', 'hand')
        gs.players['self'].hand.append(order)
        cp = gs.players['self'].command_points
        result = actions.play_order('self', order, target=target)
        self.assertFalse(result['ok'])
        self.assertEqual(gs.players['self'].command_points, cp)
        self.assertIn(order, gs.players['self'].hand)
        self.assertNotIn('smokescreen', target.granted_keywords)

    def test_shadow_strike_grants_shock_then_smoke_at_end(self):
        gs = build_state(self.facts, {'self': {'cp': 20, 'support': ['panzer_35t']},
                                      'opp': {'cp': 20}})
        actions = Actions(gs, {})
        target = gs.players['self'].support[0]
        order = gs.new_instance('shadow_strike', 'self', 'hand')
        gs.players['self'].hand.append(order)
        played = actions.play_order('self', order, target=target)
        self.assertTrue(played['ok'], played)
        self.assertIn('shock', target.granted_keywords)
        self.assertNotIn('smokescreen', target.granted_keywords)
        TurnFlow(gs, Actions(gs, {})).end('self')
        self.assertIn('smokescreen', target.granted_keywords)
        self.assertEqual(gs.shadow_strike_pending['self'], [])

    def test_shadow_strike_frontline_target_skips_delayed_smoke(self):
        gs = build_state(self.facts, {'self': {'cp': 20, 'frontline': ['panzer_35t']},
                                      'opp': {'cp': 20}})
        actions = Actions(gs, {})
        target = gs.players['self'].frontline[0]
        order = gs.new_instance('shadow_strike', 'self', 'hand')
        gs.players['self'].hand.append(order)
        self.assertTrue(actions.play_order('self', order, target=target)['ok'])
        TurnFlow(gs, actions).end('self')
        self.assertIn('shock', target.granted_keywords)
        self.assertNotIn('smokescreen', target.granted_keywords)

    def test_supply_drop_guard_and_smoke_loss_trigger(self):
        gs = build_state(self.facts, {'self': {'cp': 20, 'support': ['hirosaki_brigade']},
                                      'opp': {'cp': 20}})
        actions = Actions(gs, {})
        target = gs.players['self'].support[0]
        order = gs.new_instance('supply_drop', 'self', 'hand')
        gs.players['self'].hand.append(order)
        result = actions.play_order('self', order, target=target)
        self.assertTrue(result['ok'], result)
        self.assertTrue(result['lost_smokescreen'])
        self.assertIn('guard', target.granted_keywords)
        self.assertTrue(target.lost_smokescreen)
        self.assertEqual((target.attack_delta, target.defense_delta), (1, 5))
        self.assertEqual(len([row for row in gs.log if row[0] == 'smokescreen_lost_buff']), 1)

    def test_outmaneuver_zero_cost_expires_but_smoke_bonus_remains(self):
        gs = build_state(self.facts, {'self': {'cp': 20, 'support': ['hirosaki_brigade']},
                                      'opp': {'cp': 20}})
        actions = Actions(gs, {})
        target = gs.players['self'].support[0]
        order = gs.new_instance('outmaneuver', 'self', 'hand')
        gs.players['self'].hand.append(order)
        base = self.facts.get(target.card_id)['operation_cost']
        out = actions.play_order('self', order, target=target)
        self.assertTrue(out['ok'], out)
        self.assertEqual(max(0, base + target.action_cost_delta), 0)
        self.assertEqual((target.attack_delta, target.defense_delta), (2, 2))
        TurnFlow(gs, Actions(gs, {})).end('self')
        self.assertEqual(max(0, base + target.action_cost_delta), base)
        self.assertEqual((target.attack_delta, target.defense_delta), (2, 2))

    def test_outmaneuver_lost_smoke_gets_no_bonus(self):
        gs = build_state(self.facts, {'self': {'cp': 20, 'support': ['hirosaki_brigade']},
                                      'opp': {'cp': 20}})
        actions = Actions(gs, {})
        target = gs.players['self'].support[0]
        target.lost_smokescreen = True
        order = gs.new_instance('outmaneuver', 'self', 'hand')
        gs.players['self'].hand.append(order)
        out = actions.play_order('self', order, target=target)
        self.assertTrue(out['ok'], out)
        self.assertFalse(out['smokescreen_bonus'])
        self.assertEqual((target.attack_delta, target.defense_delta), (0, 0))

    def test_magic_repair_or_strip_keywords(self):
        gs = build_state(self.facts, {'self': {'cp': 20, 'support': ['hirosaki_brigade']},
                                      'opp': {'cp': 20}})
        actions = Actions(gs, {})
        target = gs.players['self'].support[0]
        target.damage = 2
        repair = gs.new_instance('magic', 'self', 'hand')
        gs.players['self'].hand.append(repair)
        result = actions.play_order('self', repair, target=target, choice=0)
        self.assertTrue(result['ok'], result)
        self.assertEqual(target.damage, 0)
        target.granted_keywords.update(('guard', 'ambush'))
        strip = gs.new_instance('magic', 'self', 'hand')
        gs.players['self'].hand.append(strip)
        result = actions.play_order('self', strip, target=target, choice=1)
        self.assertTrue(result['ok'], result)
        self.assertFalse({'guard', 'ambush', 'smokescreen'} &
                         gs.facts.effective_attributes(target))
        self.assertEqual((target.attack_delta, target.defense_delta), (1, 1))

    def test_patrol_strips_deathrattle_before_lethal_damage(self):
        gs = build_state(self.facts, {'self': {'cp': 20},
                                      'opp': {'cp': 20, 'support': ['hirosaki_brigade']}})
        actions = Actions(gs, {})
        target = gs.players['opp'].support[0]
        gs.granted_deathrattles = {target.inst: [
            {'template': 'draw', 'inner': '抽 1 张牌'}]
        }
        target.granted_keywords.add('guard')
        target.lost_smokescreen = True
        target.defense_delta = 2 - target.current_stats(gs.facts)['defense']
        order = gs.new_instance('patrol', 'self', 'hand')
        gs.players['self'].hand.append(order)
        result = actions.play_order('self', order, target=target)
        self.assertTrue(result['ok'], result)
        self.assertIn(target, gs.players['opp'].discard)
        self.assertTrue(target.lost_deathrattle)
        self.assertNotIn('guard', gs.facts.effective_attributes(target))
        self.assertFalse(any(row[0] == 'granted_deathrattle' and row[1] == target.inst
                             for row in gs.log))

    def test_patrol_wrong_target_rejects_before_payment(self):
        gs = build_state(self.facts, {'self': {'cp': 20, 'support': ['hirosaki_brigade']},
                                      'opp': {'cp': 20}})
        actions = Actions(gs, {})
        target = gs.players['self'].support[0]
        order = gs.new_instance('patrol', 'self', 'hand')
        gs.players['self'].hand.append(order)
        cp = gs.players['self'].command_points
        self.assertFalse(actions.play_order('self', order, target=target)['ok'])
        self.assertEqual(gs.players['self'].command_points, cp)
        self.assertIn(order, gs.players['self'].hand)


if __name__ == '__main__':
    unittest.main()
