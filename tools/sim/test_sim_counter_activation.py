"""官方反制帮助所覆盖的状态原语；不声称触发条件和效果已接入。"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions  # noqa: E402
from facts import CardFacts  # noqa: E402
from state import GameState  # noqa: E402
from turn_flow import TurnFlow  # noqa: E402
from match_session import SimulationSession  # noqa: E402
from movement import Movement  # noqa: E402
from combat import Combat  # noqa: E402
from damage import damage_hq  # noqa: E402


class CounterActivationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def setup_counter(self, cp=20, card_id='careless_talk'):
        gs = GameState(self.facts)
        gs.active = 'self'
        player = gs.players['self']
        player.command_points = cp
        card = gs.new_instance(card_id, 'self')
        player.hand.append(card)
        return gs, Actions(gs), card

    def test_session_hq_attack_counter_menu_and_replay(self):
        for card_id, attacker_id in [('counter_strike', '1_infantry_regiment'),
                                     ('air_defense', 'f4f3_wildcat')]:
            with self.subTest(card_id=card_id):
                sim = SimulationSession({'active': 'opp',
                    'self': {'cp': 20, 'slots': 10,
                             ('frontline' if self.facts.get(attacker_id)['type'] == 'infantry' else 'support'): [attacker_id],
                             'deck': ['production_order']},
                    'opp': {'cp': 20, 'slots': 10, 'hand': [card_id],
                            'deck': ['production_order']}}, facts=self.facts)
                counter = sim.gs.players['opp'].hand[0]
                self.assertTrue(sim.execute('opp', {'kind': 'activate_counter',
                                                    'inst': counter.inst})['ok'])
                self.assertTrue(sim.execute('opp', {'kind': 'end_turn'})['ok'])
                attacks = [a for a in sim.legal_actions('self') if a['kind'] == 'attack']
                self.assertEqual(len(attacks), 1)
                hq_before = sim.gs.players['opp'].hq
                result = sim.execute('self', attacks[0])
                self.assertTrue(result['ok'], result)
                self.assertTrue(result['attack_damage_cancelled_by_counter'])
                self.assertEqual(sim.gs.players['opp'].hq, hq_before)
                self.assertIn(counter.inst,
                              [c.inst for c in sim.gs.players['opp'].discard])
                rebuilt = SimulationSession.replay(sim.export_replay(), facts=self.facts)
                self.assertEqual(rebuilt.observe('self'), sim.observe('self'))

    def test_session_attack_unknown_counter_is_rejected_without_commit(self):
        changed_facts = CardFacts()
        changed_facts._cache['friendly_fire'] = dict(
            changed_facts.get('friendly_fire'), effect='敌方单位攻击时，未接入的效果。')
        sim = SimulationSession({'active': 'opp',
            'self': {'cp': 20, 'slots': 10, 'support': ['1_infantry_regiment'],
                     'deck': ['production_order']},
            'opp': {'cp': 20, 'slots': 10, 'hand': ['friendly_fire'],
                    'deck': ['production_order']}}, facts=changed_facts)
        counter = sim.gs.players['opp'].hand[0]
        self.assertTrue(sim.execute('opp', {'kind': 'activate_counter',
                                            'inst': counter.inst})['ok'])
        self.assertTrue(sim.execute('opp', {'kind': 'end_turn'})['ok'])
        request = {'kind': 'attack', 'inst': sim.gs.players['self'].support[0].inst,
                   'face': True}
        self.assertNotIn(request, sim.legal_actions('self'))
        before = sim.export_replay(), sim.observe('self'), sim.observe('opp')
        self.assertFalse(sim.execute('self', request)['ok'])
        self.assertEqual((sim.export_replay(), sim.observe('self'), sim.observe('opp')),
                         before)

    def test_session_attack_menu_does_not_reveal_known_counter(self):
        baseline = SimulationSession({'active': 'self',
            'self': {'cp': 20, 'slots': 10, 'frontline': ['1_infantry_regiment'],
                     'deck': ['production_order']},
            'opp': {'cp': 20, 'slots': 10, 'deck': ['production_order']}}, facts=self.facts)
        expected = [a['kind'] for a in baseline.legal_actions('self')
                    if a['kind'] == 'attack']
        self.assertEqual(expected, ['attack'])
        for card_id in ('counter_strike', 'air_defense'):
            with self.subTest(card_id=card_id):
                sim = SimulationSession({'active': 'opp',
                    'self': {'cp': 20, 'slots': 10, 'frontline': ['1_infantry_regiment'],
                             'deck': ['production_order']},
                    'opp': {'cp': 20, 'slots': 10, 'hand': [card_id],
                            'deck': ['production_order']}}, facts=self.facts)
                counter = sim.gs.players['opp'].hand[0]
                self.assertTrue(sim.execute('opp', {'kind': 'activate_counter',
                                                    'inst': counter.inst})['ok'])
                self.assertTrue(sim.execute('opp', {'kind': 'end_turn'})['ok'])
                self.assertEqual([a['kind'] for a in sim.legal_actions('self')
                                  if a['kind'] == 'attack'], expected)

    def test_session_air_defense_cancels_simple_fighter_attack_on_unit(self):
        sim = SimulationSession({'active': 'opp',
            'self': {'cp': 20, 'slots': 10, 'support': ['f4f3_wildcat'],
                     'deck': ['production_order']},
            'opp': {'cp': 20, 'slots': 10, 'hand': ['air_defense'],
                    'support': ['1_infantry_regiment'],
                    'deck': ['production_order']}}, facts=self.facts)
        counter = sim.gs.players['opp'].hand[0]
        self.assertTrue(sim.execute('opp', {'kind': 'activate_counter',
                                            'inst': counter.inst})['ok'])
        self.assertTrue(sim.execute('opp', {'kind': 'end_turn'})['ok'])
        target = sim.gs.players['opp'].support[0]
        actions = [a for a in sim.legal_actions('self')
                   if a['kind'] == 'attack' and a.get('target') == target.inst]
        self.assertEqual(len(actions), 1)
        result = sim.execute('self', actions[0])
        self.assertTrue(result['attack_damage_cancelled_by_counter'])
        self.assertEqual(sim.gs.players['opp'].support[0].damage, 0)
        self.assertEqual(SimulationSession.replay(sim.export_replay(), facts=self.facts)
                         .observe('self'), sim.observe('self'))

    def test_session_counter_strike_stays_active_on_simple_unit_attack(self):
        sim = SimulationSession({'active': 'opp',
            'self': {'cp': 20, 'slots': 10, 'frontline': ['1_infantry_regiment'],
                     'deck': ['production_order']},
            'opp': {'cp': 20, 'slots': 10, 'hand': ['counter_strike'],
                    'support': ['1_infantry_regiment'],
                    'deck': ['production_order']}}, facts=self.facts)
        counter = sim.gs.players['opp'].hand[0]
        self.assertTrue(sim.execute('opp', {'kind': 'activate_counter',
                                            'inst': counter.inst})['ok'])
        self.assertTrue(sim.execute('opp', {'kind': 'end_turn'})['ok'])
        target = sim.gs.players['opp'].support[0]
        request = next(a for a in sim.legal_actions('self')
                       if a['kind'] == 'attack' and a.get('target') == target.inst)
        result = sim.execute('self', request)
        self.assertTrue(result['ok'], result)
        self.assertGreater(result['damage_dealt'], 0)
        self.assertTrue(sim.gs.players['opp'].hand[0].counter_activated)
        self.assertEqual(SimulationSession.replay(sim.export_replay(), facts=self.facts)
                         .observe('self'), sim.observe('self'))

    def test_session_attack_target_with_unreviewed_effect_rejects(self):
        sim = SimulationSession({'active': 'self',
            'self': {'cp': 20, 'slots': 10, 'support': ['1_infantry_regiment']},
            'opp': {'support': ['102nd_rifles']}}, facts=self.facts)
        request = {'kind': 'attack', 'inst': sim.gs.players['self'].support[0].inst,
                   'target': sim.gs.players['opp'].support[0].inst}
        self.assertNotIn(request, sim.legal_actions('self'))
        before = sim.export_replay(), sim.observe('self'), sim.observe('opp')
        self.assertFalse(sim.execute('self', request)['ok'])
        self.assertEqual((sim.export_replay(), sim.observe('self'), sim.observe('opp')),
                         before)

    def test_all_vanilla_infantry_and_fighters_have_replayable_hq_attack(self):
        eligible = [cid for cid in self.facts.catalog.cards
                    if self.facts.get(cid)['type'] in ('infantry', 'fighter')
                    and not self.facts.get(cid)['effect']
                    and not self.facts.get(cid)['attributes']]
        self.assertEqual(len(eligible), 19)
        for cid in eligible:
            with self.subTest(card_id=cid):
                sim = SimulationSession({'active': 'self',
                    'self': {'cp': 30, 'slots': 30,
                             ('frontline' if self.facts.get(cid)['type'] == 'infantry' else 'support'): [cid]},
                    'opp': {'cp': 30}}, facts=self.facts)
                requests = [a for a in sim.legal_actions('self')
                            if a['kind'] == 'attack' and a.get('face') is True]
                self.assertEqual(len(requests), 1)
                result = sim.execute('self', requests[0])
                self.assertTrue(result['ok'], result)
                self.assertEqual(SimulationSession.replay(sim.export_replay(), facts=self.facts)
                                 .observe('self'), sim.observe('self'))

    def test_session_entrapment_destroys_attacker_and_buffs_friendlies(self):
        sim = SimulationSession({'active': 'opp',
            'self': {'cp': 20, 'slots': 10, 'frontline': ['1_infantry_regiment'],
                     'deck': ['production_order']},
            'opp': {'cp': 20, 'slots': 10, 'hand': ['entrapment'],
                    'support': ['1_infantry_regiment'],
                    'deck': ['production_order']}}, facts=self.facts)
        counter = sim.gs.players['opp'].hand[0]
        self.assertTrue(sim.execute('opp', {'kind': 'activate_counter',
                                            'inst': counter.inst})['ok'])
        self.assertTrue(sim.execute('opp', {'kind': 'end_turn'})['ok'])
        attacker = sim.gs.players['self'].frontline[0]
        friendly = sim.gs.players['opp'].support[0]
        before_hq = sim.gs.players['opp'].hq
        request = next(a for a in sim.legal_actions('self')
                       if a['kind'] == 'attack' and a.get('face') is True)
        result = sim.execute('self', request)
        self.assertTrue(result['attack_damage_cancelled_by_counter'])
        self.assertEqual(sim.gs.players['opp'].hq, before_hq)
        self.assertIn(attacker.inst, [u.inst for u in sim.gs.players['self'].discard])
        new_friendly = sim.gs.players['opp'].support[0]
        self.assertEqual((new_friendly.attack_delta, new_friendly.defense_delta), (1, 1))
        self.assertEqual(SimulationSession.replay(sim.export_replay(), facts=self.facts)
                         .observe('self'), sim.observe('self'))

    def test_pre_damage_defense_counter_family(self):
        for card_id, expected_attack, expected_garrisons in (
                ('in_the_navy', 1, 0), ('entanglement', 0, 1)):
            with self.subTest(card_id=card_id):
                sim = SimulationSession({'active': 'opp',
                    'self': {'cp': 20, 'slots': 10, 'frontline': ['1_infantry_regiment'],
                             'deck': ['production_order']},
                    'opp': {'cp': 20, 'slots': 10, 'hand': [card_id],
                            'support': ['1_infantry_regiment'],
                            'deck': ['production_order']}}, facts=self.facts)
                counter = sim.gs.players['opp'].hand[0]
                self.assertTrue(sim.execute('opp', {'kind': 'activate_counter',
                                                    'inst': counter.inst})['ok'])
                self.assertTrue(sim.execute('opp', {'kind': 'end_turn'})['ok'])
                target = sim.gs.players['opp'].support[0]
                request = next(a for a in sim.legal_actions('self')
                               if a['kind'] == 'attack' and a.get('target') == target.inst)
                result = sim.execute('self', request)
                self.assertTrue(result['ok'], result)
                updated = next(u for u in sim.gs.players['opp'].units_on_board()
                               if u.inst == target.inst)
                self.assertEqual((updated.attack_delta, updated.defense_delta),
                                 (expected_attack, 2))
                self.assertEqual(sum(u.card_id == 'garrison'
                                     for u in sim.gs.players['opp'].units_on_board()),
                                 expected_garrisons)
                self.assertEqual(SimulationSession.replay(sim.export_replay(), facts=self.facts)
                                 .observe('self'), sim.observe('self'))

    def test_entanglement_full_support_buffs_but_does_not_join(self):
        sim = SimulationSession({'active': 'opp',
            'self': {'cp': 20, 'slots': 10, 'frontline': ['1_infantry_regiment'],
                     'deck': ['production_order']},
            'opp': {'cp': 20, 'slots': 10, 'hand': ['entanglement'],
                    'support': ['1_infantry_regiment'] * 4,
                    'deck': ['production_order']}}, facts=self.facts)
        counter = sim.gs.players['opp'].hand[0]
        self.assertTrue(sim.execute('opp', {'kind': 'activate_counter',
                                            'inst': counter.inst})['ok'])
        self.assertTrue(sim.execute('opp', {'kind': 'end_turn'})['ok'])
        target = sim.gs.players['opp'].support[0]
        request = next(a for a in sim.legal_actions('self')
                       if a['kind'] == 'attack' and a.get('target') == target.inst)
        self.assertTrue(sim.execute('self', request)['ok'])
        self.assertEqual(sim.gs.players['opp'].support[0].defense_delta, 2)
        self.assertEqual(sum(u.card_id == 'garrison'
                             for u in sim.gs.players['opp'].units_on_board()), 0)
        self.assertEqual(SimulationSession.replay(sim.export_replay(), facts=self.facts)
                         .observe('self'), sim.observe('self'))

    def test_pre_damage_defense_counters_follow_activation_order(self):
        sim = SimulationSession({'active': 'opp',
            'self': {'cp': 20, 'slots': 10, 'frontline': ['1_infantry_regiment'],
                     'deck': ['production_order']},
            'opp': {'cp': 20, 'slots': 10,
                    'hand': ['in_the_navy', 'entanglement'],
                    'support': ['1_infantry_regiment'],
                    'deck': ['production_order']}}, facts=self.facts)
        for counter in list(sim.gs.players['opp'].hand):
            self.assertTrue(sim.execute('opp', {'kind': 'activate_counter',
                                                'inst': counter.inst})['ok'])
        self.assertTrue(sim.execute('opp', {'kind': 'end_turn'})['ok'])
        target = sim.gs.players['opp'].support[0]
        request = next(a for a in sim.legal_actions('self')
                       if a['kind'] == 'attack' and a.get('target') == target.inst)
        self.assertTrue(sim.execute('self', request)['ok'])
        updated = sim.gs.players['opp'].support[0]
        self.assertEqual((updated.attack_delta, updated.defense_delta), (1, 4))
        self.assertEqual([row[3] for row in sim.gs.log if row[0] == 'counter_triggered'],
                         ['in_the_navy', 'entanglement'])
        self.assertEqual(SimulationSession.replay(sim.export_replay(), facts=self.facts)
                         .observe('self'), sim.observe('self'))

    def test_remaining_attacked_counter_family(self):
        for card_id in ('stubborn_defense',):  # 219 迁移：tactical_retreat 改指令，不再走反制族
            with self.subTest(card_id=card_id):
                sim = SimulationSession({'active': 'opp',
                    'self': {'cp': 20, 'slots': 10, 'frontline': ['1_infantry_regiment'],
                             'deck': ['production_order']},
                    'opp': {'cp': 20, 'slots': 10, 'hand': [card_id],
                            'support': ['1_infantry_regiment'],
                            'deck': ['production_order', 'production_order']}},
                    facts=self.facts)
                counter = sim.gs.players['opp'].hand[0]
                self.assertTrue(sim.execute('opp', {'kind': 'activate_counter',
                                                    'inst': counter.inst})['ok'])
                self.assertTrue(sim.execute('opp', {'kind': 'end_turn'})['ok'])
                target = sim.gs.players['opp'].support[0]
                request = next(a for a in sim.legal_actions('self')
                               if a['kind'] == 'attack' and a.get('target') == target.inst)
                result = sim.execute('self', request)
                self.assertTrue(result['ok'], result)
                self.assertIn(counter.inst,
                              [c.inst for c in sim.gs.players['opp'].discard])
                if card_id == 'stubborn_defense':
                    self.assertEqual(sim.gs.players['opp'].support[0].defense_delta, 1)
                    self.assertEqual(len(sim.gs.players['opp'].hand), 1)
                else:
                    self.assertTrue(result['target_left_before_damage'])
                    self.assertEqual(result['damage_dealt'], 0)
                    self.assertIn(target.inst,
                                  [c.inst for c in sim.gs.players['opp'].hand])
                self.assertEqual(SimulationSession.replay(sim.export_replay(), facts=self.facts)
                                 .observe('self'), sim.observe('self'))

    def test_tactical_retreat_219_does_not_restrict_attacks(self):
        """219 迁移：tactical_retreat 是指令 → 不再产生"满手牌时攻击被拒"的反制语义。"""
        sim = SimulationSession({'active': 'opp',
            'self': {'cp': 20, 'slots': 10, 'frontline': ['1_infantry_regiment'],
                     'deck': ['production_order']},
            'opp': {'cp': 20, 'slots': 10,
                    'hand': ['tactical_retreat'] + ['production_order'] * 8,
                    'support': ['1_infantry_regiment']}}, facts=self.facts)
        self.assertEqual(self.facts.get('tactical_retreat')['type'], 'order')
        self.assertTrue(sim.execute('opp', {'kind': 'end_turn'})['ok'])
        attacks = [a for a in sim.legal_actions('self') if a['kind'] == 'attack']
        self.assertTrue(attacks, '指令不再限制攻击')

    def test_tactical_retreat_is_no_longer_a_counter_under_219(self):
        """219 迁移：tactical_retreat 反制→指令，不再可激活、不再参与攻击时反制链。"""
        sim = SimulationSession({'active': 'opp',
            'self': {'cp': 20, 'slots': 10, 'frontline': ['1_infantry_regiment'],
                     'deck': ['production_order']},
            'opp': {'cp': 20, 'slots': 10,
                    'hand': ['tactical_retreat'],
                    'deck': ['production_order'],
                    'support': ['1_infantry_regiment']}}, facts=self.facts)
        card = sim.gs.players['opp'].hand[0]
        before = (sim.export_replay(), sim.observe('self'), sim.observe('opp'))
        self.assertFalse(sim.execute('opp', {'kind': 'activate_counter',
                                             'inst': card.inst})['ok'])
        self.assertEqual((sim.export_replay(), sim.observe('self'), sim.observe('opp')),
                         before, '非法激活必须零改动')
        self.assertEqual(self.facts.get('tactical_retreat')['type'], 'order')

    def test_frontline_move_counter_family(self):
        expected = {
            'enemy_spotted': 'draw', 'envelop': 'destroy',
            'hold_the_line': 'pin_damage', 'missing': 'destroy',
            'unexpected_resistance': 'pin',
        }
        for card_id, outcome in expected.items():
            with self.subTest(card_id=card_id):
                sim = SimulationSession({'active': 'opp',
                    'self': {'cp': 20, 'slots': 10, 'support': ['1_infantry_regiment'],
                             'deck': ['production_order']},
                    'opp': {'cp': 20, 'slots': 10, 'hand': [card_id],
                            'deck': ['production_order'] * 3}}, facts=self.facts)
                counter = sim.gs.players['opp'].hand[0]
                self.assertTrue(sim.execute('opp', {'kind': 'activate_counter',
                                                    'inst': counter.inst})['ok'])
                self.assertTrue(sim.execute('opp', {'kind': 'end_turn'})['ok'])
                mover = sim.gs.players['self'].support[0]
                request = next(a for a in sim.legal_actions('self')
                               if a['kind'] == 'move')
                result = sim.execute('self', request)
                self.assertTrue(result['ok'], result)
                self.assertIn(counter.inst,
                              [c.inst for c in sim.gs.players['opp'].discard])
                if outcome == 'draw':
                    self.assertEqual(len(sim.gs.players['opp'].hand), 3)
                    self.assertEqual(mover.inst,
                                     next(u for u in sim.gs.players['self'].units_on_board()).inst)
                elif outcome == 'destroy':
                    self.assertIn(mover.inst,
                                  [u.inst for u in sim.gs.players['self'].discard])
                else:
                    moved = next(u for u in sim.gs.players['self'].units_on_board()
                                 if u.inst == mover.inst)
                    self.assertTrue(moved.suppressed)
                    self.assertEqual(moved.damage, 1 if outcome == 'pin_damage' else 0)
                self.assertEqual(SimulationSession.replay(sim.export_replay(), facts=self.facts)
                                 .observe('self'), sim.observe('self'))

    def test_unexpected_resistance_destroys_blitz_mover(self):
        sim = SimulationSession({'active': 'opp',
            'self': {'cp': 20, 'slots': 10, 'support': ['4th_marines'],
                     'deck': ['production_order']},
            'opp': {'cp': 20, 'slots': 10, 'hand': ['unexpected_resistance']}},
            facts=self.facts)
        counter = sim.gs.players['opp'].hand[0]
        self.assertTrue(sim.execute('opp', {'kind': 'activate_counter',
                                            'inst': counter.inst})['ok'])
        self.assertTrue(sim.execute('opp', {'kind': 'end_turn'})['ok'])
        mover = sim.gs.players['self'].support[0]
        request = next(a for a in sim.legal_actions('self') if a['kind'] == 'move')
        self.assertTrue(sim.execute('self', request)['destroyed_by_counter'])
        self.assertIn(mover.inst, [u.inst for u in sim.gs.players['self'].discard])

    def test_frontline_counters_recheck_after_destroy(self):
        for cards, drawn in [(['missing', 'enemy_spotted'], False),
                             (['enemy_spotted', 'missing'], True)]:
            with self.subTest(cards=cards):
                sim = SimulationSession({'active': 'opp',
                    'self': {'cp': 20, 'slots': 10, 'support': ['1_infantry_regiment'],
                             'deck': ['production_order']},
                    'opp': {'cp': 20, 'slots': 10, 'hand': cards,
                            'deck': ['production_order'] * 3}}, facts=self.facts)
                for counter in list(sim.gs.players['opp'].hand):
                    self.assertTrue(sim.execute('opp', {'kind': 'activate_counter',
                                                        'inst': counter.inst})['ok'])
                self.assertTrue(sim.execute('opp', {'kind': 'end_turn'})['ok'])
                request = next(a for a in sim.legal_actions('self')
                               if a['kind'] == 'move')
                self.assertTrue(sim.execute('self', request)['destroyed_by_counter'])
                triggers = [row[3] for row in sim.gs.log
                            if row[0] == 'counter_triggered']
                self.assertEqual(triggers, cards if drawn else ['missing'])
                self.assertEqual(len(sim.gs.players['opp'].hand), 3 if drawn else 1)
                self.assertEqual(SimulationSession.replay(sim.export_replay(), facts=self.facts)
                                 .observe('self'), sim.observe('self'))

    def test_hold_the_line_hits_occupied_frontline(self):
        sim = SimulationSession({'active': 'opp',
            'self': {'cp': 20, 'slots': 10, 'support': ['1_infantry_regiment'],
                     'deck': ['production_order']},
            'opp': {'cp': 20, 'slots': 10, 'hand': ['hold_the_line']}}, facts=self.facts)
        counter = sim.gs.players['opp'].hand[0]
        self.assertTrue(sim.execute('opp', {'kind': 'activate_counter',
                                            'inst': counter.inst})['ok'])
        self.assertTrue(sim.execute('opp', {'kind': 'end_turn'})['ok'])
        request = next(a for a in sim.legal_actions('self')
                       if a['kind'] == 'move' and a['index'] == 1)
        self.assertTrue(sim.execute('self', request)['ok'])
        unit = next(u for u in sim.gs.players['self'].units_on_board()
                    if u.zone == 'frontline')
        self.assertTrue(unit.suppressed)
        self.assertEqual(unit.damage, 1)
        self.assertEqual(SimulationSession.replay(sim.export_replay(), facts=self.facts)
                         .observe('self'), sim.observe('self'))

    def test_enemy_spotted_second_frontline_entry_does_not_trigger(self):
        sim = SimulationSession({'active': 'opp',
            'self': {'cp': 20, 'slots': 10,
                     'support': ['1_infantry_regiment'],
                     'frontline': ['1_infantry_regiment'],
                     'deck': ['production_order']},
            'opp': {'cp': 20, 'slots': 10, 'hand': ['enemy_spotted'],
                    'deck': ['production_order'] * 3}}, facts=self.facts)
        counter = sim.gs.players['opp'].hand[0]
        self.assertTrue(sim.execute('opp', {'kind': 'activate_counter',
                                            'inst': counter.inst})['ok'])
        self.assertTrue(sim.execute('opp', {'kind': 'end_turn'})['ok'])
        request = {'kind': 'move', 'inst': sim.gs.players['self'].support[0].inst,
                   'zone': 'frontline', 'index': 1}
        self.assertTrue(sim.execute('self', request)['ok'])
        self.assertEqual(len(sim.gs.players['opp'].hand), 1)
        self.assertTrue(sim.gs.players['opp'].hand[0].counter_activated)
        self.assertEqual(SimulationSession.replay(sim.export_replay(), facts=self.facts)
                         .observe('opp'), sim.observe('opp'))

    def test_close_call_counters_targeted_order_and_discards_it(self):
        gs, actions, counter = self.setup_counter(card_id='close_call')
        self.assertTrue(actions.activate_counter('self', counter)['ok'])
        gs.active = 'opp'
        gs.players['opp'].command_points = 20
        target = gs.new_instance('102nd_rifles', 'self')
        gs.players['self'].place(target, 'support')
        order = gs.new_instance('precision_bombing', 'opp')
        gs.players['opp'].hand.append(order)
        before = gs.players['opp'].command_points
        result = actions.play_order('opp', order, target=target)
        self.assertTrue(result['ok'], result)
        self.assertTrue(result['countered'])
        self.assertEqual(gs.players['opp'].command_points, before - result['cost'])
        self.assertIn(order, gs.players['opp'].discard)
        self.assertIn(counter, gs.players['self'].discard)
        self.assertEqual(target.damage, 0)

    def test_targeted_order_counter_family_consumes_order(self):
        for card_id in ('interception', 'secret_operatives'):
            with self.subTest(card_id=card_id):
                gs, actions, counter = self.setup_counter(card_id=card_id)
                self.assertTrue(actions.activate_counter('self', counter)['ok'])
                gs.active = 'opp'
                gs.players['opp'].command_points = 20
                target = gs.new_instance('102nd_rifles', 'self')
                gs.players['self'].place(target, 'support')
                order = gs.new_instance('precision_bombing', 'opp')
                gs.players['opp'].hand.append(order)
                result = actions.play_order('opp', order, target=target)
                self.assertTrue(result['countered'], result)
                self.assertIn(order, gs.players['opp'].discard)
                self.assertIn(counter, gs.players['self'].discard)
                self.assertEqual(target.defense_delta,
                                 2 if card_id == 'secret_operatives' else 0)

    def test_ultra_counters_order_and_draws(self):
        gs, actions, counter = self.setup_counter(card_id='ultra')
        self.assertTrue(actions.activate_counter('self', counter)['ok'])
        drawn = gs.new_instance('102nd_rifles', 'self', 'deck')
        gs.players['self'].deck.append(drawn)
        gs.active = 'opp'
        gs.players['opp'].command_points = 20
        order = gs.new_instance('precision_bombing', 'opp')
        gs.players['opp'].hand.append(order)
        result = actions.play_order('opp', order)
        self.assertTrue(result['countered'], result)
        self.assertIn(drawn, gs.players['self'].hand)
        self.assertIn(order, gs.players['opp'].discard)

    def test_dowding_system_counters_cost_seven_order(self):
        gs, actions, counter = self.setup_counter(card_id='dowding_system')
        self.assertTrue(actions.activate_counter('self', counter)['ok'])
        gs.active = 'opp'
        gs.players['opp'].command_points = 20
        order = gs.new_instance('precision_bombing', 'opp')
        gs.players['opp'].hand.append(order)
        result = actions.play_order('opp', order)
        self.assertTrue(result['countered'], result)
        self.assertEqual(result['cost'], 7)
        self.assertIn(order, gs.players['opp'].discard)
        self.assertIn(counter, gs.players['self'].discard)

    def test_session_order_counter_family_commits_and_replays(self):
        for card_id in ('close_call', 'interception', 'secret_operatives',
                        'dowding_system', 'ultra'):
            with self.subTest(card_id=card_id):
                sim = SimulationSession({'active': 'opp',
                    'self': {'cp': 20, 'slots': 10,
                             'hand': ['blade_of_the_samurai'],
                             'deck': ['production_order']},
                    'opp': {'cp': 20, 'slots': 10, 'hand': [card_id],
                            'support': ['102nd_rifles'],
                            'deck': ['production_order']}}, facts=self.facts)
                counter = sim.gs.players['opp'].hand[0]
                self.assertTrue(sim.execute('opp', {'kind': 'activate_counter',
                                                      'inst': counter.inst})['ok'])
                self.assertTrue(sim.execute('opp', {'kind': 'end_turn'})['ok'])
                order = next(c for c in sim.gs.players['self'].hand
                             if c.card_id == 'blade_of_the_samurai')
                request = {'kind': 'play_order', 'inst': order.inst}
                if card_id in ('close_call', 'interception', 'secret_operatives'):
                    request['target'] = sim.gs.players['opp'].support[0].inst
                before_cp = sim.gs.players['self'].command_points
                result = sim.execute('self', request)
                self.assertTrue(result['ok'] and result['countered'], result)
                self.assertEqual(sim.gs.players['self'].command_points,
                                 before_cp - result['cost'])
                self.assertIn(order.inst, [c.inst for c in sim.gs.players['self'].discard])
                self.assertIn(counter.inst, [c.inst for c in sim.gs.players['opp'].discard])
                if card_id == 'secret_operatives':
                    self.assertEqual(sim.gs.players['opp'].support[0].defense_delta, 2)
                replayed = SimulationSession.replay(sim.export_replay(), facts=self.facts)
                self.assertEqual(replayed.state_signature(), sim.state_signature())

    def test_session_targeted_order_counter_rejects_missing_target_without_commit(self):
        sim = SimulationSession({'active': 'opp',
            'self': {'cp': 20, 'slots': 10, 'hand': ['blade_of_the_samurai'],
                     'deck': ['production_order']},
            'opp': {'cp': 20, 'slots': 10, 'hand': ['close_call'],
                    'deck': ['production_order']}}, facts=self.facts)
        counter = sim.gs.players['opp'].hand[0]
        self.assertTrue(sim.execute('opp', {'kind': 'activate_counter',
                                             'inst': counter.inst})['ok'])
        self.assertTrue(sim.execute('opp', {'kind': 'end_turn'})['ok'])
        order = next(c for c in sim.gs.players['self'].hand
                     if c.card_id == 'blade_of_the_samurai')
        before = sim.state_signature(), len(sim.history)
        result = sim.execute('self', {'kind': 'play_order', 'inst': order.inst,
                                      'target': 'missing#999'})
        self.assertFalse(result['ok'])
        self.assertEqual((sim.state_signature(), len(sim.history)), before)

    def test_blade_order_menu_and_outcome_under_hidden_counter(self):
        base = {'active': 'opp',
                'self': {'cp': 20, 'slots': 10, 'hand': ['blade_of_the_samurai'],
                         'deck': ['102nd_rifles']},
                'opp': {'cp': 20, 'slots': 10, 'support': ['102nd_rifles'],
                        'deck': ['102nd_rifles']}}
        plain = SimulationSession(base, facts=self.facts)
        guarded = SimulationSession({'active': 'opp', 'self': base['self'],
            'opp': dict(base['opp'], hand=['close_call'])}, facts=self.facts)
        counter = guarded.gs.players['opp'].hand[0]
        self.assertTrue(guarded.execute('opp', {'kind': 'activate_counter',
                                                  'inst': counter.inst})['ok'])
        self.assertTrue(plain.execute('opp', {'kind': 'end_turn'})['ok'])
        self.assertTrue(guarded.execute('opp', {'kind': 'end_turn'})['ok'])
        def blade_request(sim):
            return next(r for r in sim.legal_actions('self')
                        if r['kind'] == 'play_order' and 'target' in r)
        plain_request, guarded_request = blade_request(plain), blade_request(guarded)
        self.assertEqual((plain_request['kind'], plain.gs.find(plain_request['inst']).card_id,
                          plain.gs.find(plain_request['target']).card_id),
                         (guarded_request['kind'], guarded.gs.find(guarded_request['inst']).card_id,
                          guarded.gs.find(guarded_request['target']).card_id))
        self.assertTrue(plain.execute('self', plain_request)['ok'])
        self.assertEqual(len(plain.gs.players['opp'].units_on_board()), 0)
        result = guarded.execute('self', guarded_request)
        self.assertTrue(result['ok'] and result['countered'], result)
        self.assertEqual(len(guarded.gs.players['opp'].units_on_board()), 1)
        self.assertEqual(SimulationSession.replay(guarded.export_replay(), facts=self.facts)
                         .state_signature(), guarded.state_signature())

    def test_lure_counters_second_order_only_with_stable_menu(self):
        sim = SimulationSession({'active': 'opp',
            'self': {'cp': 20, 'slots': 10,
                     'hand': ['production_order', 'blade_of_the_samurai'],
                     'deck': ['102nd_rifles']},
            'opp': {'cp': 20, 'slots': 10, 'hand': ['lure'],
                    'support': ['102nd_rifles'], 'deck': ['102nd_rifles']}},
            facts=self.facts)
        counter = sim.gs.players['opp'].hand[0]
        self.assertTrue(sim.execute('opp', {'kind': 'activate_counter',
                                             'inst': counter.inst})['ok'])
        self.assertTrue(sim.execute('opp', {'kind': 'end_turn'})['ok'])
        menu = sim.legal_actions('self')
        first = next(r for r in menu if r['kind'] == 'play_order' and 'choice' in r)
        second = next(r for r in menu if r['kind'] == 'play_order' and 'target' in r)
        first_result = sim.execute('self', first)
        self.assertTrue(first_result['ok'], first_result)
        self.assertFalse(first_result.get('countered', False))
        self.assertIn(counter.inst, [c.inst for c in sim.gs.players['opp'].hand])
        second_result = sim.execute('self', second)
        self.assertTrue(second_result['ok'] and second_result['countered'], second_result)
        self.assertIn(counter.inst, [c.inst for c in sim.gs.players['opp'].discard])
        self.assertEqual(len(sim.gs.players['opp'].units_on_board()), 1)
        self.assertEqual(SimulationSession.replay(sim.export_replay(), facts=self.facts)
                         .state_signature(), sim.state_signature())

    def test_hms_sceptre_counters_order_and_returns_fresh_plan(self):
        sim = SimulationSession({'active': 'opp',
            'self': {'cp': 20, 'slots': 10, 'hand': ['production_order'],
                     'deck': ['1_infantry_regiment']},
            'opp': {'cp': 20, 'slots': 10, 'hand': ['hms_sceptre']}},
            facts=self.facts)
        counter = sim.gs.players['opp'].hand[0]
        self.assertTrue(sim.execute('opp', {'kind': 'activate_counter',
                                            'inst': counter.inst})['ok'])
        self.assertTrue(sim.execute('opp', {'kind': 'end_turn'})['ok'])
        order = sim.gs.players['self'].hand[0]
        cost = order.current_cost(self.facts)
        before_cp = sim.gs.players['self'].command_points
        before_hand = len(sim.gs.players['self'].hand)
        request = {'kind': 'play_order', 'inst': order.inst, 'choice': 0}
        result = sim.execute('self', request)
        self.assertTrue(result['ok'] and result['countered'], result)
        self.assertEqual(sim.gs.players['self'].command_points, before_cp - cost)
        self.assertEqual(len(sim.gs.players['self'].hand), before_hand)
        transformed = sim.gs.players['self'].hand[-1]
        self.assertEqual(transformed.card_id, 'plan')
        self.assertNotEqual(transformed.inst, order.inst)
        self.assertNotIn(order, sim.gs.players['self'].discard)
        self.assertIn(counter.inst, [c.inst for c in sim.gs.players['opp'].discard])
        self.assertEqual(SimulationSession.replay(sim.export_replay(), facts=self.facts)
                         .state_signature(), sim.state_signature())

    def test_lure_order_count_resets_on_next_turn(self):
        sim = SimulationSession({'active': 'opp',
            'self': {'cp': 20, 'slots': 10,
                     'hand': ['production_order', 'production_order'],
                     'deck': ['102nd_rifles', '102nd_rifles']},
            'opp': {'cp': 20, 'slots': 10, 'hand': ['lure'],
                    'deck': ['102nd_rifles', '102nd_rifles']}}, facts=self.facts)
        lure = sim.gs.players['opp'].hand[0]
        self.assertTrue(sim.execute('opp', {'kind': 'activate_counter',
                                             'inst': lure.inst})['ok'])
        self.assertTrue(sim.execute('opp', {'kind': 'end_turn'})['ok'])
        first = next(r for r in sim.legal_actions('self')
                     if r['kind'] == 'play_order' and r.get('choice') == 0)
        self.assertTrue(sim.execute('self', first)['ok'])
        self.assertTrue(sim.execute('self', {'kind': 'end_turn'})['ok'])
        self.assertFalse(sim.gs.find(lure.inst).counter_activated)
        self.assertTrue(sim.execute('opp', {'kind': 'activate_counter',
                                             'inst': lure.inst})['ok'])
        self.assertTrue(sim.execute('opp', {'kind': 'end_turn'})['ok'])
        second = next(r for r in sim.legal_actions('self')
                      if r['kind'] == 'play_order' and r.get('choice') == 0)
        result = sim.execute('self', second)
        self.assertTrue(result['ok'], result)
        self.assertFalse(result.get('countered', False))
        self.assertTrue(sim.gs.find(lure.inst).counter_activated)
        self.assertEqual(SimulationSession.replay(sim.export_replay(), facts=self.facts)
                         .state_signature(), sim.state_signature())

    def test_unknown_move_counter_rejects_before_cost_or_position_change(self):
        gs, actions, counter = self.setup_counter(card_id='cold_trap')
        self.assertTrue(actions.activate_counter('self', counter)['ok'])
        gs.active = 'opp'
        gs.players['opp'].command_points = 20
        unit = gs.new_instance('101_infantry_regiment', 'opp', 'support')
        gs.players['opp'].place(unit, 'support')
        before = (gs.players['opp'].command_points, unit.action_used,
                  list(gs.players['opp'].support), list(gs.players['opp'].frontline))
        result = Movement(actions).move('opp', unit, 'frontline', 0)
        self.assertFalse(result['ok'])
        self.assertEqual((gs.players['opp'].command_points, unit.action_used,
                          gs.players['opp'].support, gs.players['opp'].frontline), before)

    def test_known_order_counter_does_not_block_move(self):
        gs, actions, counter = self.setup_counter(card_id='ultra')
        self.assertTrue(actions.activate_counter('self', counter)['ok'])
        gs.active = 'opp'
        gs.players['opp'].command_points = 20
        unit = gs.new_instance('101_infantry_regiment', 'opp', 'support')
        gs.players['opp'].place(unit, 'support')
        result = Movement(actions).move('opp', unit, 'frontline', 0)
        self.assertTrue(result['ok'], result)
        self.assertTrue(counter.counter_activated)

    def test_known_hidden_counter_does_not_change_choice_order_menu(self):
        base = {'active': 'opp',
                'self': {'cp': 20, 'slots': 10, 'hand': ['production_order'],
                         'deck': ['call_to_the_colonies']},
                'opp': {'cp': 20, 'slots': 10,
                        'deck': ['call_to_the_colonies']}}
        plain = SimulationSession(base, facts=self.facts)
        self.assertTrue(plain.execute('opp', {'kind': 'end_turn'})['ok'])
        def choices(sim):
            return sorted(r['choice'] for r in sim.legal_actions('self')
                          if r['kind'] == 'play_order')
        self.assertTrue(choices(plain))
        for card_id in ('ultra', 'dowding_system', 'close_call',
                        'interception', 'secret_operatives'):
            with self.subTest(card_id=card_id):
                guarded_spec = {'active': 'opp', 'self': base['self'],
                                'opp': dict(base['opp'], hand=[card_id])}
                guarded = SimulationSession(guarded_spec, facts=self.facts)
                counter = guarded.gs.players['opp'].hand[0]
                self.assertTrue(guarded.execute('opp', {'kind': 'activate_counter',
                                                          'inst': counter.inst})['ok'])
                self.assertTrue(guarded.execute('opp', {'kind': 'end_turn'})['ok'])
                self.assertEqual(choices(guarded), choices(plain))

    def test_radar_alert_uses_nearest_cost_and_full_support_discards_creation(self):
        gs, actions, counter = self.setup_counter(card_id='radar_alert')
        self.assertTrue(actions.activate_counter('self', counter)['ok'])
        gs.active = 'opp'
        gs.players['opp'].command_points = 20
        unit = gs.new_instance('panzer_35t', 'opp')
        gs.players['opp'].hand.append(unit)
        result = actions.deploy('opp', unit)
        self.assertTrue(result['ok'], result)
        actions.drain_events(result['event'])
        made = [i for i in gs.players['self'].support if i is not None]
        self.assertEqual(len(made), 1)
        cost = self.facts.get(unit.card_id)['cost']
        pool = [self.facts.get(cid)['cost'] for cid, raw in self.facts.catalog.cards.items()
                if raw.get('collectible') and raw.get('faction') == 'Britain'
                and raw.get('type') in ('fighter', 'bomber')]
        self.assertEqual(abs(self.facts.get(made[0].card_id)['cost'] - cost),
                         min(abs(v - cost) for v in pool))
        self.assertIn(counter, gs.players['self'].discard)

        gs2, actions2, counter2 = self.setup_counter(card_id='radar_alert')
        self.assertTrue(actions2.activate_counter('self', counter2)['ok'])
        for _ in range(4):
            occupied = gs2.new_instance('102nd_rifles', 'self')
            gs2.players['self'].place(occupied, 'support')
        gs2.active = 'opp'
        gs2.players['opp'].command_points = 20
        incoming = gs2.new_instance('panzer_35t', 'opp')
        gs2.players['opp'].hand.append(incoming)
        deployed = actions2.deploy('opp', incoming)
        self.assertTrue(deployed['ok'], deployed)
        actions2.drain_events(deployed['event'])
        self.assertEqual(len(gs2.players['self'].units_on_board()), 4)
        self.assertIn(counter2, gs2.players['self'].discard)
        self.assertIsNone([row for row in gs2.log if row[0] == 'counter_random_add'][-1][-1])

    def test_close_call_cancels_only_targeted_deploy_effect(self):
        gs, actions, counter = self.setup_counter(card_id='close_call')
        self.assertTrue(actions.activate_counter('self', counter)['ok'])
        target = gs.new_instance('102nd_rifles', 'self')
        gs.players['self'].place(target, 'support')
        gs.active = 'opp'
        gs.players['opp'].command_points = 20
        unit = gs.new_instance('kyoto_regiment', 'opp')
        gs.players['opp'].hand.append(unit)
        result = actions.deploy('opp', unit, target=target)
        self.assertTrue(result['ok'], result)
        actions.drain_events(result['event'])
        self.assertIn(unit, gs.players['opp'].units_on_board())
        self.assertIn(target, gs.players['self'].units_on_board())
        self.assertIn(counter, gs.players['self'].discard)

    def test_post_deploy_inhibit_family_and_support_full(self):
        for card_id, expected_sissi in (('hit_the_drop_point', 0),
                                        ('ski_troops', 1)):
            with self.subTest(card_id=card_id):
                gs, actions, counter = self.setup_counter(card_id=card_id)
                self.assertTrue(actions.activate_counter('self', counter)['ok'])
                gs.active = 'opp'
                gs.players['opp'].command_points = 20
                unit = gs.new_instance('1_infantry_regiment', 'opp')
                gs.players['opp'].hand.append(unit)
                result = actions.deploy('opp', unit)
                self.assertTrue(result['ok'], result)
                actions.drain_events(result['event'])
                self.assertTrue(unit.inhibited)
                self.assertEqual([u.card_id for u in gs.players['self'].units_on_board()],
                                 ['sissi'] * expected_sissi)
                self.assertIn(counter, gs.players['self'].discard)
                self.assertEqual(len([r for r in gs.log if r[0] == 'counter_inhibit']), 1)

        gs, actions, counter = self.setup_counter(card_id='ski_troops')
        self.assertTrue(actions.activate_counter('self', counter)['ok'])
        for _ in range(4):
            gs.players['self'].place(gs.new_instance('1_infantry_regiment', 'self'),
                                     'support')
        gs.active = 'opp'
        gs.players['opp'].command_points = 20
        unit = gs.new_instance('1_infantry_regiment', 'opp')
        gs.players['opp'].hand.append(unit)
        result = actions.deploy('opp', unit)
        self.assertTrue(result['ok'], result)
        actions.drain_events(result['event'])
        self.assertTrue(unit.inhibited)
        self.assertEqual(len(gs.players['self'].units_on_board()), 4)
        self.assertIsNone([r for r in gs.log if r[0] == 'counter_add_unit'][-1][-1])

    def test_hit_the_drop_point_inhibits_covert_unit(self):
        gs, actions, counter = self.setup_counter(card_id='hit_the_drop_point')
        self.assertTrue(actions.activate_counter('self', counter)['ok'])
        gs.active = 'opp'
        gs.players['opp'].command_points = 20
        unit = gs.new_instance('shoge_detachment', 'opp')
        gs.players['opp'].hand.append(unit)
        self.assertIn('covert', self.facts.effective_attributes(unit))
        result = actions.deploy('opp', unit)
        self.assertTrue(result['ok'], result)
        actions.drain_events(result['event'])
        self.assertTrue(unit.inhibited)
        self.assertNotIn('covert', self.facts.effective_attributes(unit))
        self.assertTrue([r for r in gs.log if r[0] == 'counter_inhibit'][-1][-1])

    def test_km_prinz_eugen_converts_deployed_unit_to_fresh_deck_top(self):
        gs, actions, counter = self.setup_counter(card_id='km_prinz_eugen')
        self.assertTrue(actions.activate_counter('self', counter)['ok'])
        gs.active = 'opp'
        gs.players['opp'].command_points = 20
        unit = gs.new_instance('1_infantry_regiment', 'opp')
        unit.attack_delta = 2
        gs.players['opp'].hand.append(unit)
        result = actions.deploy('opp', unit)
        self.assertTrue(result['ok'], result)
        actions.drain_events(result['event'])
        self.assertEqual(gs.players['opp'].units_on_board(), [])
        top = gs.players['opp'].deck[0]
        self.assertEqual((top.card_id, top.zone), ('production', 'deck'))
        self.assertNotEqual(top.inst, unit.inst)
        self.assertEqual(top.attack_delta, 0)
        self.assertEqual(unit.zone, 'removed')
        self.assertIn(counter, gs.players['self'].discard)
        self.assertTrue(any(r[0] == 'event' and r[1] == 'leave_board' and
                            r[3] == unit.inst for r in gs.log))

    def test_deploy_counter_chain_rechecks_after_conversion(self):
        gs = GameState(self.facts)
        gs.active = 'self'
        gs.players['self'].command_points = 20
        for card_id in ('km_prinz_eugen', 'hit_the_drop_point'):
            card = gs.new_instance(card_id, 'self')
            gs.players['self'].hand.append(card)
            self.assertTrue(Actions(gs).activate_counter('self', card)['ok'])
        gs.active = 'opp'
        gs.players['opp'].command_points = 20
        unit = gs.new_instance('1_infantry_regiment', 'opp')
        gs.players['opp'].hand.append(unit)
        actions = Actions(gs)
        result = actions.deploy('opp', unit)
        self.assertTrue(result['ok'], result)
        actions.drain_events(result['event'])
        self.assertEqual(gs.players['opp'].deck[0].card_id, 'production')
        self.assertEqual([c.card_id for c in gs.players['self'].discard],
                         ['km_prinz_eugen'])
        self.assertTrue(gs.players['self'].hand[0].counter_activated)

    def test_session_post_deploy_counter_family_replays(self):
        for card_id in ('hit_the_drop_point', 'km_prinz_eugen'):
            with self.subTest(card_id=card_id):
                sim = SimulationSession({'active': 'opp',
                    'self': {'cp': 20, 'slots': 10, 'hand': ['1_infantry_regiment']},
                    'opp': {'cp': 20, 'slots': 10, 'hand': [card_id]}},
                    facts=self.facts)
                counter = sim.gs.players['opp'].hand[0]
                self.assertTrue(sim.execute('opp', {'kind': 'activate_counter',
                                                    'inst': counter.inst})['ok'])
                self.assertTrue(sim.execute('opp', {'kind': 'end_turn'})['ok'])
                unit = sim.gs.players['self'].hand[0]
                request = {'kind': 'deploy', 'inst': unit.inst, 'zone': 'support',
                           'index': 0}
                played = sim.execute('self', request)
                self.assertTrue(played['ok'], played)
                if card_id == 'hit_the_drop_point':
                    self.assertTrue(sim.gs.players['self'].support[0].inhibited)
                else:
                    self.assertIsNone(sim.gs.players['self'].support[0])
                    self.assertEqual(sim.gs.players['self'].deck[0].card_id,
                                     'production')
                self.assertEqual(SimulationSession.replay(sim.export_replay(), facts=self.facts)
                                 .state_signature(), sim.state_signature())

    def test_session_ski_troops_sissi_combat_and_replay(self):
        sim = SimulationSession({'active': 'opp',
            'self': {'cp': 20, 'slots': 10, 'hand': ['1_infantry_regiment'],
                     'frontline': ['1_infantry_regiment']},
            'opp': {'cp': 20, 'slots': 10, 'hand': ['ski_troops']}},
            facts=self.facts)
        counter = sim.gs.players['opp'].hand[0]
        self.assertTrue(sim.execute('opp', {'kind': 'activate_counter',
                                            'inst': counter.inst})['ok'])
        self.assertTrue(sim.execute('opp', {'kind': 'end_turn'})['ok'])
        request = {'kind': 'deploy', 'inst': sim.gs.players['self'].hand[0].inst,
                   'zone': 'support', 'index': 0}
        result = sim.execute('self', request)
        self.assertTrue(result['ok'], result)
        sissi = next(unit for unit in sim.gs.players['opp'].units_on_board()
                     if unit.card_id == 'sissi')
        self.assertTrue(sim.execute('self', {'kind': 'end_turn'})['ok'])
        target = sim.gs.players['self'].frontline[0]
        attack = {'kind': 'attack', 'inst': sissi.inst, 'target': target.inst}
        self.assertTrue(sim.execute('opp', attack)['ok'])
        self.assertEqual(sim.gs.find(target.inst).zone, 'discard')
        self.assertEqual(SimulationSession.replay(sim.export_replay(), facts=self.facts)
                         .state_signature(), sim.state_signature())

    def test_activate_stays_in_hand_and_manual_deactivate_refunds_paid_cost(self):
        gs, actions, card = self.setup_counter()
        player = gs.players['self']
        result = actions.activate_counter('self', card)
        self.assertTrue(result['ok'], result)
        self.assertTrue(card.counter_activated)
        self.assertEqual(card.counter_paid, result['cost'])
        self.assertIn(card, player.hand)
        self.assertEqual(player.command_points, 20 - result['cost'])
        self.assertEqual(player.units_on_board(), [])
        undone = actions.deactivate_counter('self', card)
        self.assertEqual(undone['refund'], result['cost'])
        self.assertEqual(player.command_points, 20)
        self.assertFalse(card.counter_activated)
        self.assertEqual(card.counter_paid, 0)

    def test_invalid_and_insufficient_activation_have_no_effect(self):
        gs, actions, card = self.setup_counter(cp=0)
        before = (gs.players['self'].command_points, list(gs.players['self'].hand),
                  list(gs.log), gs.action_index)
        self.assertFalse(actions.activate_counter('self', card)['ok'])
        self.assertEqual((gs.players['self'].command_points, gs.players['self'].hand,
                          gs.log, gs.action_index), before)
        gs.players['self'].command_points = 20
        self.assertTrue(actions.activate_counter('self', card)['ok'])
        after = (gs.players['self'].command_points, list(gs.log), gs.action_index)
        self.assertFalse(actions.activate_counter('self', card)['ok'])
        self.assertEqual((gs.players['self'].command_points, gs.log, gs.action_index), after)
        gs.active = 'opp'
        self.assertFalse(actions.deactivate_counter('self', card)['ok'])
        self.assertEqual((gs.players['self'].command_points, gs.log, gs.action_index), after)

    def test_unit_cannot_activate_as_counter(self):
        gs, actions, card = self.setup_counter(card_id='102nd_rifles')
        self.assertFalse(actions.activate_counter('self', card)['ok'])
        self.assertFalse(card.counter_activated)
        self.assertEqual(gs.players['self'].command_points, 20)

    def test_untriggered_counter_expires_after_enemy_turn_without_refund(self):
        gs, actions, card = self.setup_counter()
        cost = actions.activate_counter('self', card)['cost']
        gs.active = 'opp'
        flow = TurnFlow(gs, actions)
        result = flow.end('opp')
        self.assertEqual(result['counter_expired'], [card.inst])
        self.assertFalse(card.counter_activated)
        self.assertEqual(card.counter_paid, 0)
        self.assertIn(card, gs.players['self'].hand)
        self.assertEqual(gs.players['self'].command_points, 20 - cost)
        self.assertFalse(actions.deactivate_counter('self', card)['ok'])

    def test_evasive_action_cancels_own_deploy_effect_but_unit_enters(self):
        gs = GameState(self.facts)
        gs.active = 'opp'
        gs.players['opp'].command_points = 20
        counter = gs.new_instance('evasive_action', 'opp')
        gs.players['opp'].hand.append(counter)
        actions = Actions(gs)
        self.assertTrue(actions.activate_counter('opp', counter)['ok'])
        gs.active = 'self'
        gs.players['self'].command_points = 20
        infantry = gs.new_instance('102nd_rifles', 'self')
        gs.players['self'].place(infantry, 'support')
        unit = gs.new_instance('panzer_35t', 'self')
        gs.players['self'].hand.append(unit)
        result = actions.deploy('self', unit)
        self.assertTrue(result['ok'], result)
        actions.drain_events(result['event'])
        self.assertIn(unit, gs.players['self'].units_on_board())
        self.assertEqual(unit.action_cost_delta, 0)
        self.assertIn(counter, gs.players['opp'].discard)
        self.assertNotIn(counter, gs.players['opp'].hand)
        self.assertTrue(any(row[0] == 'counter_triggered' for row in gs.log))

    def test_unknown_active_counter_rejects_deploy_without_mutation(self):
        gs, actions, counter = self.setup_counter(card_id='cold_trap')
        self.assertTrue(actions.activate_counter('self', counter)['ok'])
        gs.active = 'opp'
        gs.players['opp'].command_points = 20
        unit = gs.new_instance('panzer_35t', 'opp')
        gs.players['opp'].hand.append(unit)
        before = (gs.players['opp'].command_points, list(gs.players['opp'].hand),
                  list(gs.players['opp'].support), list(gs.log))
        result = actions.deploy('opp', unit)
        self.assertFalse(result['ok'])
        self.assertEqual((gs.players['opp'].command_points, gs.players['opp'].hand,
                          gs.players['opp'].support, gs.log), before)

    def test_mixed_deploy_counters_cancel_effect_then_damage(self):
        gs = GameState(self.facts)
        gs.active = 'opp'
        gs.players['opp'].command_points = 20
        cancel = gs.new_instance('evasive_action', 'opp')
        damage = gs.new_instance('careless_talk', 'opp')
        gs.players['opp'].hand.extend((cancel, damage))
        actions = Actions(gs)
        self.assertTrue(actions.activate_counter('opp', cancel)['ok'])
        self.assertTrue(actions.activate_counter('opp', damage)['ok'])
        gs.active = 'self'
        gs.players['self'].command_points = 20
        unit = gs.new_instance('panzer_35t', 'self')
        gs.players['self'].hand.append(unit)
        result = actions.deploy('self', unit)
        self.assertTrue(result['ok'], result)
        actions.drain_events(result['event'])
        self.assertEqual(unit.action_cost_delta, 0)
        self.assertEqual(unit.damage, 3)
        self.assertIn(cancel, gs.players['opp'].discard)
        self.assertIn(damage, gs.players['opp'].discard)
        triggers = [row for row in gs.log if row[0] == 'counter_triggered']
        self.assertEqual([row[2] for row in triggers], [cancel.inst, damage.inst])

    def test_airstrike_after_deploy_returns_then_discards_reproducibly(self):
        def run():
            gs = GameState(self.facts)
            gs.active = 'opp'
            gs.players['opp'].command_points = 20
            counter = gs.new_instance('airstrike', 'opp')
            gs.players['opp'].hand.append(counter)
            actions = Actions(gs)
            self.assertTrue(actions.activate_counter('opp', counter)['ok'])
            gs.active = 'self'
            gs.players['self'].command_points = 20
            infantry = gs.new_instance('102nd_rifles', 'self')
            gs.players['self'].place(infantry, 'support')
            unit = gs.new_instance('panzer_35t', 'self')
            extra = gs.new_instance('production_order', 'self')
            gs.players['self'].hand.extend((unit, extra))
            result = actions.deploy('self', unit)
            self.assertTrue(result['ok'], result)
            actions.drain_events(result['event'])
            self.assertIn(counter, gs.players['opp'].discard)
            self.assertEqual(unit.action_cost_delta, -1)  # deployment effect first
            self.assertEqual(unit.zone in ('hand', 'discard'), True)
            self.assertEqual(len(gs.players['self'].hand), 1)
            self.assertTrue(any(row[0] == 'counter_random_discard' for row in gs.log))
            return [(row[0], row[1:]) for row in gs.log]
        self.assertEqual(run(), run())

    def test_counter_damage_resolves_deathwish_before_rechecking_next_counter(self):
        gs = GameState(self.facts)
        gs.active = 'opp'
        gs.players['opp'].command_points = 20
        first = gs.new_instance('careless_talk', 'opp')
        second = gs.new_instance('airstrike', 'opp')
        gs.players['opp'].hand.extend((first, second))
        actions = Actions(gs)
        self.assertTrue(actions.activate_counter('opp', first)['ok'])
        self.assertTrue(actions.activate_counter('opp', second)['ok'])
        gs.active = 'self'
        gs.players['self'].command_points = 20
        unit = gs.new_instance('mito_regiment', 'self')
        gs.players['self'].hand.append(unit)
        result = actions.deploy('self', unit)
        self.assertTrue(result['ok'], result)
        actions.drain_events(result['event'])
        self.assertIn(unit, gs.players['self'].discard)
        self.assertIn(first, gs.players['opp'].discard)
        self.assertIn(second, gs.players['opp'].hand)
        self.assertTrue(second.counter_activated)
        kinds = [row[0] for row in gs.log]
        self.assertLess(kinds.index('counter_triggered'), kinds.index('death_payoff'))
        self.assertEqual(kinds.count('counter_triggered'), 1)

    def test_airstrike_full_hand_rejects_without_committing_deploy(self):
        initial = {'active': 'opp',
                   'self': {'cp': 20, 'slots': 10,
                            'hand': ['1271st_rifles'] + ['production_order'] * 8,
                            'deck': ['production_order']},
                   'opp': {'cp': 20, 'slots': 10, 'hand': ['airstrike'],
                           'deck': ['production_order']}}
        sim = SimulationSession(initial, facts=self.facts, seed=7)
        counter = sim.gs.players['opp'].hand[0]
        self.assertTrue(sim.execute('opp', {'kind': 'activate_counter',
                                            'inst': counter.inst})['ok'])
        self.assertTrue(sim.execute('opp', {'kind': 'end_turn'})['ok'])
        unit = next(card for card in sim.gs.players['self'].hand
                    if card.card_id == '1271st_rifles')
        before = sim.state_signature()
        result = sim.execute('self', {'kind': 'deploy', 'inst': unit.inst,
                                      'zone': 'support'})
        self.assertFalse(result['ok'])
        self.assertIn('空袭目标所有者手牌已满', result['reason'])
        self.assertEqual(sim.state_signature(), before)

    def test_airstrike_return_makes_later_damage_counter_ineligible(self):
        gs = GameState(self.facts)
        gs.active = 'opp'
        gs.players['opp'].command_points = 20
        bounce = gs.new_instance('airstrike', 'opp')
        damage = gs.new_instance('careless_talk', 'opp')
        gs.players['opp'].hand.extend((bounce, damage))
        actions = Actions(gs)
        self.assertTrue(actions.activate_counter('opp', bounce)['ok'])
        self.assertTrue(actions.activate_counter('opp', damage)['ok'])
        gs.active = 'self'
        gs.players['self'].command_points = 20
        unit = gs.new_instance('panzer_35t', 'self')
        gs.players['self'].hand.append(unit)
        result = actions.deploy('self', unit)
        self.assertTrue(result['ok'], result)
        actions.drain_events(result['event'])
        self.assertIn(bounce, gs.players['opp'].discard)
        self.assertIn(damage, gs.players['opp'].hand)
        self.assertTrue(damage.counter_activated)
        self.assertNotIn(unit, gs.players['self'].support)
        self.assertEqual(len([row for row in gs.log
                              if row[0] == 'counter_triggered']), 1)

    def test_from_the_deep_destroy_runs_deathwish_before_later_counter(self):
        gs = GameState(self.facts)
        gs.active = 'opp'
        gs.players['opp'].command_points = 20
        destroy = gs.new_instance('from_the_deep', 'opp')
        damage = gs.new_instance('careless_talk', 'opp')
        gs.players['opp'].hand.extend((destroy, damage))
        actions = Actions(gs)
        self.assertTrue(actions.activate_counter('opp', destroy)['ok'])
        self.assertTrue(actions.activate_counter('opp', damage)['ok'])
        gs.active = 'self'
        gs.players['self'].command_points = 20
        unit = gs.new_instance('mito_regiment', 'self')
        gs.players['self'].hand.append(unit)
        result = actions.deploy('self', unit)
        self.assertTrue(result['ok'], result)
        actions.drain_events(result['event'])
        self.assertIn(unit, gs.players['self'].discard)
        self.assertIn(destroy, gs.players['opp'].discard)
        self.assertTrue(damage.counter_activated)
        kinds = [row[0] for row in gs.log]
        self.assertLess(kinds.index('counter_triggered'), kinds.index('death_payoff'))
        self.assertEqual(kinds.count('counter_triggered'), 1)

    def test_aerial_reconnaissance_discounts_owner_hand_orders_to_floor_one(self):
        gs = GameState(self.facts)
        gs.active = 'opp'
        gs.players['opp'].command_points = 20
        first = gs.new_instance('aerial_reconnaissance', 'opp')
        second = gs.new_instance('aerial_reconnaissance', 'opp')
        hammer = gs.new_instance('the_hammer', 'opp')
        production = gs.new_instance('production_order', 'opp')
        infantry = gs.new_instance('102nd_rifles', 'opp')
        gs.players['opp'].hand.extend((first, second, hammer, production, infantry))
        actions = Actions(gs)
        self.assertTrue(actions.activate_counter('opp', first)['ok'])
        self.assertTrue(actions.activate_counter('opp', second)['ok'])
        gs.active = 'self'
        gs.players['self'].command_points = 20
        unit = gs.new_instance('panzer_35t', 'self')
        gs.players['self'].hand.append(unit)
        result = actions.deploy('self', unit)
        self.assertTrue(result['ok'], result)
        actions.drain_events(result['event'])
        self.assertEqual(hammer.current_cost(self.facts), 1)
        self.assertEqual(production.current_cost(self.facts), 1)
        self.assertEqual(infantry.cost_delta, 0)
        self.assertEqual([row[2] for row in gs.log
                          if row[0] == 'counter_triggered'],
                         [first.inst, second.inst])

    def test_stranglehold_removes_remaining_cp_after_deploy_cost(self):
        gs, actions, counter = self.setup_counter(card_id='stranglehold')
        self.assertTrue(actions.activate_counter('self', counter)['ok'])
        gs.active = 'opp'
        gs.players['opp'].command_points = 10
        unit = gs.new_instance('panzer_35t', 'opp')
        gs.players['opp'].hand.append(unit)
        result = actions.deploy('opp', unit)
        self.assertTrue(result['ok'], result)
        self.assertGreater(gs.players['opp'].command_points, 0)
        actions.drain_events(result['event'])
        self.assertEqual(gs.players['opp'].command_points, 0)
        self.assertIn(counter, gs.players['self'].discard)
        self.assertTrue(any(row[0] == 'counter_cp_lost' and row[3] > 0
                            for row in gs.log))

    def test_night_hunters_destroy_then_draw_before_deathwish(self):
        gs, actions, counter = self.setup_counter(card_id='night_hunters')
        gs.players['self'].deck.append(
            gs.new_instance('production_order', 'self', 'deck'))
        self.assertTrue(actions.activate_counter('self', counter)['ok'])
        gs.active = 'opp'
        gs.players['opp'].command_points = 20
        unit = gs.new_instance('mito_regiment', 'opp')
        gs.players['opp'].hand.append(unit)
        result = actions.deploy('opp', unit)
        self.assertTrue(result['ok'], result)
        actions.drain_events(result['event'])
        self.assertIn(unit, gs.players['opp'].discard)
        self.assertTrue(any(card.card_id == 'production_order'
                            for card in gs.players['self'].hand))
        kinds = [row[0] for row in gs.log]
        self.assertLess(kinds.index('counter_draw'), kinds.index('death_payoff'))

    def test_lost_convoy_attack_floor_zero_with_stacked_debuffs(self):
        gs = GameState(self.facts)
        gs.active = 'opp'
        gs.players['opp'].command_points = 20
        counters = [gs.new_instance('lost_convoy', 'opp') for _ in range(2)]
        gs.players['opp'].hand.extend(counters)
        actions = Actions(gs)
        for counter in counters:
            self.assertTrue(actions.activate_counter('opp', counter)['ok'])
        gs.active = 'self'
        gs.players['self'].command_points = 20
        unit = gs.new_instance('102nd_rifles', 'self')
        gs.players['self'].hand.append(unit)
        result = actions.deploy('self', unit)
        self.assertTrue(result['ok'], result)
        actions.drain_events(result['event'])
        self.assertEqual(unit.attack_delta, -4)
        self.assertEqual(unit.current_stats(self.facts, gs)['attack'], 0)
        self.assertEqual(len([row for row in gs.log
                              if row[0] == 'counter_attack_down']), 2)

    def test_two_evasive_actions_use_activation_order_and_recheck(self):
        gs = GameState(self.facts)
        gs.active = 'opp'
        gs.players['opp'].command_points = 20
        first_in_hand = gs.new_instance('evasive_action', 'opp')
        second_in_hand = gs.new_instance('evasive_action', 'opp')
        gs.players['opp'].hand.extend((first_in_hand, second_in_hand))
        actions = Actions(gs)
        self.assertTrue(actions.activate_counter('opp', second_in_hand)['ok'])
        self.assertTrue(actions.activate_counter('opp', first_in_hand)['ok'])
        gs.active = 'self'
        gs.players['self'].command_points = 20
        unit = gs.new_instance('panzer_35t', 'self')
        gs.players['self'].hand.append(unit)
        result = actions.deploy('self', unit)
        self.assertTrue(result['ok'], result)
        actions.drain_events(result['event'])
        self.assertIn(second_in_hand, gs.players['opp'].discard)
        self.assertIn(first_in_hand, gs.players['opp'].hand)
        self.assertTrue(first_in_hand.counter_activated)
        self.assertEqual(unit.action_cost_delta, 0)

    def test_session_exposes_activation_but_hides_opponent_counter(self):
        sim = SimulationSession({'self': {'cp': 20, 'hand': ['evasive_action'],
                                         'deck': ['production_order']},
                                 'opp': {'cp': 20, 'deck': ['production_order']}},
                                facts=self.facts)
        request = next(r for r in sim.legal_actions('self')
                       if r['kind'] == 'activate_counter')
        self.assertTrue(sim.execute('self', request)['ok'])
        self.assertTrue(sim.observe('self')['players']['self']['hand'][0]['counter_activated'])
        self.assertEqual(sim.observe('opp')['players']['self']['hand'], {'count': 1})
        undo = next(r for r in sim.legal_actions('self')
                    if r['kind'] == 'deactivate_counter')
        self.assertTrue(sim.execute('self', undo)['ok'])
        self.assertFalse(sim.observe('self')['players']['self']['hand'][0]['counter_activated'])

    def test_activation_cost_is_hidden_from_opponent_observation(self):
        sim = SimulationSession({'self': {'cp': 20, 'hand': ['careless_talk'],
                                         'deck': ['production_order']},
                                 'opp': {'cp': 20, 'deck': ['production_order']}},
                                facts=self.facts)
        before_enemy_view = sim.observe('opp')['players']['self']['cp']
        card = sim.gs.players['self'].hand[0]
        result = sim.execute('self', {'kind': 'activate_counter', 'inst': card.inst})
        self.assertTrue(result['ok'], result)
        self.assertLess(sim.observe('self')['players']['self']['cp'], before_enemy_view)
        self.assertEqual(sim.observe('opp')['players']['self']['cp'], before_enemy_view)
        self.assertTrue(sim.execute('self', {'kind': 'deactivate_counter',
                                              'inst': card.inst})['ok'])
        self.assertEqual(sim.observe('opp')['players']['self']['cp'], before_enemy_view)

    def test_session_does_not_play_order_through_unmodeled_counter(self):
        sim = SimulationSession({'active': 'opp',
                                 'self': {'cp': 20, 'hand': ['balloon_bombs'],
                                          'deck': ['production_order']},
                                 'opp': {'cp': 20, 'hand': ['careless_talk'],
                                         'deck': ['production_order']}}, facts=self.facts)
        counter = sim.gs.players['opp'].hand[0]
        self.assertTrue(sim.execute('opp', {'kind': 'activate_counter',
                                            'inst': counter.inst})['ok'])
        self.assertTrue(sim.execute('opp', {'kind': 'end_turn'})['ok'])
        order = next(card for card in sim.gs.players['self'].hand
                     if card.card_id == 'balloon_bombs')
        before = sim.state_signature()
        result = sim.execute('self', {'kind': 'play_order', 'inst': order.inst,
                                      'choice': 0})
        self.assertFalse(result['ok'])
        self.assertIn('反制', result['reason'])
        self.assertEqual(sim.state_signature(), before)

    def test_session_evasive_action_deploy_and_replay(self):
        scenario = {'active': 'opp',
                    'self': {'cp': 20, 'slots': 10, 'hand': ['panzer_35t'],
                             'support': ['102nd_rifles'], 'deck': ['production_order']},
                    'opp': {'cp': 20, 'slots': 10, 'hand': ['evasive_action'],
                            'deck': ['production_order']}}
        sim = SimulationSession(scenario, facts=self.facts)
        counter = sim.gs.players['opp'].hand[0]
        self.assertTrue(sim.execute('opp', {'kind': 'activate_counter',
                                            'inst': counter.inst})['ok'])
        self.assertTrue(sim.execute('opp', {'kind': 'end_turn'})['ok'])
        unit = next(c for c in sim.gs.players['self'].hand if c.card_id == 'panzer_35t')
        result = sim.execute('self', {'kind': 'deploy', 'inst': unit.inst,
                                      'zone': 'support'})
        self.assertTrue(result['ok'], result)
        self.assertTrue(result['event']['data']['cancel_deploy_effect'])
        self.assertEqual(sim.gs.find(unit.inst).action_cost_delta, 0)
        self.assertEqual([c.card_id for c in sim.gs.players['opp'].discard],
                         ['evasive_action'])
        replayed = SimulationSession.replay(sim.export_replay(), facts=self.facts)
        self.assertEqual(replayed.state_signature(), sim.state_signature())

    def test_turn_end_counter_fires_before_board_end_and_replays(self):
        sim = SimulationSession({'active': 'opp',
                                 'self': {'cp': 20, 'slots': 10, 'hand': ['first_responders'],
                                          'deck': ['production_order']},
                                 'opp': {'cp': 20, 'deck': ['production_order']}},
                                facts=self.facts)
        self.assertTrue(sim.execute('opp', {'kind': 'end_turn'})['ok'])
        counter = next(c for c in sim.gs.players['self'].hand
                       if c.card_id == 'first_responders')
        self.assertTrue(sim.execute('self', {'kind': 'activate_counter',
                                             'inst': counter.inst})['ok'])
        self.assertTrue(sim.execute('self', {'kind': 'end_turn'})['ok'])
        result = sim.execute('opp', {'kind': 'end_turn'})
        self.assertTrue(result['ok'], result)
        self.assertEqual(len(result['ended']['counter_fired']), 1)
        brigade = next(c for c in sim.gs.players['self'].support
                       if c is not None and c.card_id == '5th_brigade')
        self.assertEqual((brigade.attack_delta, brigade.defense_delta), (0, 0))
        self.assertIn(counter.inst, [c.inst for c in sim.gs.players['self'].discard])
        self.assertLess(next(i for i, row in enumerate(sim.gs.log)
                             if row[0] == 'counter_triggered' and row[2] == counter.inst),
                        max(i for i, row in enumerate(sim.gs.log)
                            if row[0] == 'event' and row[1] == 'turn_end'))
        replayed = SimulationSession.replay(sim.export_replay(), facts=self.facts)
        self.assertEqual(replayed.state_signature(), sim.state_signature())

    def test_turn_end_counter_family_scene_and_full_support(self):
        gs, actions, first = self.setup_counter(card_id='first_responders')
        self.assertTrue(actions.activate_counter('self', first)['ok'])
        for _ in range(3):
            unit = gs.new_instance('1_infantry_regiment', 'opp')
            gs.players['opp'].place(unit, 'support')
        gs.active = 'opp'
        result = TurnFlow(gs, actions).end('opp')
        self.assertEqual(result['counter_fired'], [first.inst])
        brigade = next(c for c in gs.players['self'].support if c is not None)
        self.assertEqual((brigade.attack_delta, brigade.defense_delta), (3, 3))

        gs, actions, first = self.setup_counter(card_id='first_responders')
        self.assertTrue(actions.activate_counter('self', first)['ok'])
        for _ in range(4):
            unit = gs.new_instance('1_infantry_regiment', 'self')
            gs.players['self'].place(unit, 'support')
        gs.active = 'opp'
        TurnFlow(gs, actions).end('opp')
        self.assertEqual(len(gs.players['self'].units_on_board()), 4)
        self.assertIn(first, gs.players['self'].discard)

    def test_turn_end_only_counter_does_not_block_unrelated_actions(self):
        gs, actions, counter = self.setup_counter(card_id='first_responders')
        self.assertTrue(actions.activate_counter('self', counter)['ok'])
        gs.active = 'opp'
        gs.players['opp'].command_points = 20
        unit = gs.new_instance('1_infantry_regiment', 'opp')
        gs.players['opp'].hand.append(unit)
        self.assertTrue(actions.deploy('opp', unit)['ok'])
        order = gs.new_instance('the_war_machine', 'opp')
        gs.players['opp'].hand.append(order)
        self.assertTrue(actions.play_order('opp', order)['ok'])
        self.assertIn(counter, gs.players['self'].hand)
        self.assertTrue(counter.counter_activated)

    def test_two_turn_end_counters_recheck_support_capacity(self):
        gs = GameState(self.facts)
        gs.active = 'self'
        gs.players['self'].command_points = 20
        for _ in range(3):
            unit = gs.new_instance('1_infantry_regiment', 'self')
            gs.players['self'].place(unit, 'support')
        counters = [gs.new_instance('first_responders', 'self') for _ in range(2)]
        gs.players['self'].hand.extend(counters)
        actions = Actions(gs)
        for counter in counters:
            self.assertTrue(actions.activate_counter('self', counter)['ok'])
        gs.active = 'opp'
        ended = TurnFlow(gs, actions).end('opp')
        self.assertEqual(ended['counter_fired'], [c.inst for c in counters])
        self.assertEqual([c.card_id for c in gs.players['self'].support if c is not None]
                         .count('5th_brigade'), 1)
        self.assertEqual([row[2] for row in gs.log
                          if row[0] == 'counter_add_unit'], ['5th_brigade'] * 2)
        self.assertEqual([row[3] for row in gs.log
                          if row[0] == 'counter_add_unit'][1], None)

    def test_hms_talbot_only_on_imminent_lethal_hq_damage(self):
        gs, actions, counter = self.setup_counter(card_id='hms_talbot')
        self.assertTrue(actions.activate_counter('self', counter)['ok'])
        gs.players['self'].hq = 5
        self.assertEqual(damage_hq(actions, 'self', 4), 4)
        self.assertEqual(gs.players['self'].hq, 1)
        self.assertTrue(counter.counter_activated)
        self.assertEqual(damage_hq(actions, 'self', 1), 1)
        self.assertEqual(gs.players['self'].hq, 6)
        self.assertIn(counter, gs.players['self'].discard)
        self.assertEqual([row[3] for row in gs.log
                          if row[0] == 'counter_triggered'], ['hms_talbot'])

    def test_retaliation_uses_actual_hq_damage_and_two_sides_terminate(self):
        gs = GameState(self.facts)
        gs.active = 'self'
        gs.players['self'].command_points = 20
        gs.players['opp'].command_points = 20
        counters = {}
        for side in ('self', 'opp'):
            card = gs.new_instance('retaliation', side)
            gs.players[side].hand.append(card)
            gs.active = side
            self.assertTrue(Actions(gs).activate_counter(side, card)['ok'])
            counters[side] = card
        actions = Actions(gs)
        self.assertEqual(damage_hq(actions, 'self', 3), 3)
        self.assertEqual(gs.players['self'].hq, 14)
        self.assertEqual(gs.players['opp'].hq, 17)
        for side, card in counters.items():
            self.assertIn(card, gs.players[side].discard)
        self.assertEqual([row[3] for row in gs.log
                          if row[0] == 'counter_triggered'],
                         ['retaliation', 'retaliation'])

    def test_sisu_redirects_hq_damage_and_rechecks_talbot_activation_order(self):
        for sisu_first in (True, False):
            with self.subTest(sisu_first=sisu_first):
                gs = GameState(self.facts)
                gs.active = 'self'
                gs.players['self'].command_points = 20
                gs.players['self'].hq = 3
                cards = {cid: gs.new_instance(cid, 'self')
                         for cid in ('sisu', 'hms_talbot')}
                gs.players['self'].hand.extend(cards.values())
                actions = Actions(gs)
                for cid in (('sisu', 'hms_talbot') if sisu_first else
                            ('hms_talbot', 'sisu')):
                    self.assertTrue(actions.activate_counter('self', cards[cid])['ok'])
                self.assertEqual(damage_hq(actions, 'self', 3), 0)
                self.assertEqual(gs.players['opp'].hq, 17)
                self.assertEqual(gs.players['self'].hq, 3 if sisu_first else 9)
                self.assertEqual(cards['hms_talbot'].counter_activated, sisu_first)

    def test_two_sisu_counters_redirect_once_each(self):
        gs = GameState(self.facts)
        actions = Actions(gs)
        for side in ('self', 'opp'):
            gs.active = side
            gs.players[side].command_points = 20
            card = gs.new_instance('sisu', side)
            gs.players[side].hand.append(card)
            self.assertTrue(actions.activate_counter(side, card)['ok'])
        self.assertEqual(damage_hq(actions, 'self', 3), 3)
        self.assertEqual(gs.players['self'].hq, 17)
        self.assertEqual(gs.players['opp'].hq, 20)
        self.assertEqual([row[3] for row in gs.log if row[0] == 'counter_triggered'],
                         ['sisu', 'sisu'])

    def test_hms_talbot_prevents_lethal_combat_hq_hit(self):
        gs, actions, counter = self.setup_counter(card_id='hms_talbot')
        self.assertTrue(actions.activate_counter('self', counter)['ok'])
        gs.active = 'opp'
        gs.players['opp'].command_points = 20
        attacker = gs.new_instance('1_infantry_regiment', 'opp')
        gs.players['opp'].place(attacker, 'frontline')
        gs.players['self'].hq = attacker.current_stats(self.facts, gs)['attack']
        result = Combat(actions).attack('opp', attacker, face=True)
        self.assertTrue(result['ok'], result)
        self.assertEqual(gs.players['self'].hq, 6)
        self.assertIn(counter, gs.players['self'].discard)

    def test_merchant_navy_retreat_cancels_original_attack(self):
        gs, actions, counter = self.setup_counter(card_id='the_merchant_navy')
        self.assertTrue(actions.activate_counter('self', counter)['ok'])
        gs.active = 'opp'
        gs.players['opp'].command_points = 20
        attacker = gs.new_instance('1_infantry_regiment', 'opp')
        gs.players['opp'].place(attacker, 'frontline')
        before = gs.players['self'].hq
        result = Combat(actions).attack('opp', attacker, face=True)
        self.assertTrue(result['ok'], result)
        self.assertTrue(result['attack_damage_cancelled_by_counter'])
        self.assertEqual(gs.players['self'].hq, before)
        self.assertIs(gs.players['opp'].support[0], attacker)

    def test_sniped_resets_stats_and_wounds_before_attack(self):
        gs, actions, counter = self.setup_counter(card_id='sniped')
        self.assertTrue(actions.activate_counter('self', counter)['ok'])
        gs.active = 'opp'
        gs.players['opp'].command_points = 20
        attacker = gs.new_instance('1_infantry_regiment', 'opp')
        gs.players['opp'].place(attacker, 'frontline')
        attacker.attack_delta = 5
        attacker.defense_delta = 4
        attacker.temporary_buffs.append((gs.turn, 5, 4))
        attacker.damage = 2
        attacker.granted_keywords.add('shock')
        before_hq = gs.players['self'].hq
        result = Combat(actions).attack('opp', attacker, face=True)
        self.assertTrue(result['ok'], result)
        self.assertEqual(attacker.current_stats(self.facts, gs)['attack'], 2)
        self.assertEqual(attacker.current_stats(self.facts, gs)['defense'], 2)
        self.assertEqual(attacker.damage, 0)
        self.assertIn('shock', attacker.granted_keywords)
        self.assertFalse(attacker.temporary_buffs)
        attacker.expire_temporary_buffs(gs.turn)
        self.assertEqual(attacker.current_stats(self.facts, gs)['attack'], 2)
        self.assertEqual(gs.players['self'].hq, before_hq - 2)
        self.assertIn(counter, gs.players['self'].discard)

    def test_decisive_defense_inserts_next_to_hq_and_redirects_or_falls_through(self):
        for full in (False, True):
            with self.subTest(full=full):
                gs, actions, counter = self.setup_counter(card_id='decisive_defense')
                self.assertTrue(actions.activate_counter('self', counter)['ok'])
                old_right = gs.new_instance('1_infantry_regiment', 'self')
                gs.players['self'].place(old_right, 'support', 0)
                if full:
                    for index in range(1, 4):
                        gs.players['self'].place(
                            gs.new_instance('1_infantry_regiment', 'self'),
                            'support', index)
                gs.active = 'opp'
                gs.players['opp'].command_points = 20
                attacker = gs.new_instance('1_infantry_regiment', 'opp')
                gs.players['opp'].place(attacker, 'frontline')
                before = gs.players['self'].hq
                result = Combat(actions).attack('opp', attacker, face=True)
                self.assertTrue(result['ok'], result)
                if full:
                    self.assertEqual(result['target'], 'HQ')
                    self.assertLess(gs.players['self'].hq, before)
                    self.assertIs(gs.players['self'].support[0], old_right)
                else:
                    self.assertEqual(gs.players['self'].hq, before)
                    self.assertEqual(gs.players['self'].support[0].card_id,
                                     '6th_alpini_regiment')
                    self.assertIs(gs.players['self'].support[1], old_right)

    def test_attack_redirect_counters_recheck_current_target_in_activation_order(self):
        for first in ('cold_trap', 'decisive_defense'):
            with self.subTest(first=first):
                gs = GameState(self.facts)
                gs.active = 'self'
                gs.players['self'].command_points = 20
                cards = [gs.new_instance(cid, 'self') for cid in
                         (first, 'decisive_defense' if first == 'cold_trap'
                          else 'cold_trap')]
                gs.players['self'].hand.extend(cards)
                actions = Actions(gs)
                for card in cards:
                    self.assertTrue(actions.activate_counter('self', card)['ok'])
                gs.active = 'opp'
                gs.players['opp'].command_points = 20
                attacker = gs.new_instance('1_infantry_regiment', 'opp')
                gs.players['opp'].place(attacker, 'frontline')
                result = Combat(actions).attack('opp', attacker, face=True)
                self.assertTrue(result['ok'], result)
                triggered = [row[3] for row in gs.log
                             if row[0] == 'counter_triggered' and
                             row[3] in ('cold_trap', 'decisive_defense')]
                self.assertEqual(triggered,
                                 ['cold_trap'] if first == 'cold_trap' else
                                 ['decisive_defense', 'cold_trap'])

    def test_friendly_fire_redirects_to_attacker_hq_original_defender_counters(self):
        gs, actions, counter = self.setup_counter(card_id='friendly_fire')
        self.assertTrue(actions.activate_counter('self', counter)['ok'])
        gs.active = 'opp'
        gs.players['opp'].command_points = 20
        attacker = gs.new_instance('1_infantry_regiment', 'opp')
        defender = gs.new_instance('1_infantry_regiment', 'self')
        gs.players['opp'].place(attacker, 'frontline')
        gs.players['self'].place(defender, 'support')
        opp_hq = gs.players['opp'].hq
        result = Combat(actions).attack('opp', attacker, target=defender)
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['redirected_to'], 'opp:HQ')
        self.assertEqual(gs.players['opp'].hq, opp_hq - 1)
        self.assertEqual(defender.damage, 0)
        self.assertGreater(result.get('counter', 0), 0)
        self.assertIn(counter, gs.players['self'].discard)

    def test_friendly_fire_can_redirect_to_other_attacker_unit(self):
        gs, actions, counter = self.setup_counter(card_id='friendly_fire')
        self.assertTrue(actions.activate_counter('self', counter)['ok'])
        gs.active = 'opp'
        gs.players['opp'].command_points = 20
        attacker = gs.new_instance('1_infantry_regiment', 'opp')
        other = gs.new_instance('1_infantry_regiment', 'opp')
        defender = gs.new_instance('1_infantry_regiment', 'self')
        gs.players['opp'].place(attacker, 'frontline')
        gs.players['opp'].place(other, 'support')
        gs.players['self'].place(defender, 'support')
        result = Combat(actions).attack('opp', attacker, target=defender)
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['redirected_to'], other.inst)
        self.assertEqual(other.damage, 1)
        self.assertEqual(defender.damage, 0)
        self.assertGreater(result.get('counter', 0), 0)

    def test_session_friendly_fire_redirect_replays(self):
        sim = SimulationSession({'active': 'self',
            'self': {'cp': 20, 'slots': 10, 'hand': ['friendly_fire'],
                     'support': ['1_infantry_regiment'], 'deck': ['production_order']},
            'opp': {'cp': 20, 'slots': 10,
                    'frontline': ['1_infantry_regiment'],
                    'deck': ['production_order']}}, facts=self.facts)
        counter = sim.gs.players['self'].hand[0]
        self.assertTrue(sim.execute('self', {'kind': 'activate_counter',
                                             'inst': counter.inst})['ok'])
        self.assertTrue(sim.execute('self', {'kind': 'end_turn'})['ok'])
        attacker = sim.gs.players['opp'].frontline[0]
        defender = sim.gs.players['self'].support[0]
        request = {'kind': 'attack', 'inst': attacker.inst, 'target': defender.inst}
        self.assertTrue(sim.execute('opp', request)['ok'])
        self.assertEqual(defender.damage, 0)
        self.assertEqual(SimulationSession.replay(sim.export_replay(), facts=self.facts)
                         .state_signature(), sim.state_signature())

    def test_cold_trap_redirects_or_preserves_original_target_when_full(self):
        for full in (False, True):
            with self.subTest(full=full):
                gs, actions, counter = self.setup_counter(card_id='cold_trap')
                self.assertTrue(actions.activate_counter('self', counter)['ok'])
                gs.active = 'opp'
                gs.players['opp'].command_points = 20
                attacker = gs.new_instance('1_infantry_regiment', 'opp')
                gs.players['opp'].place(attacker, 'frontline')
                if full:
                    for _ in range(4):
                        friend = gs.new_instance('1_infantry_regiment', 'self')
                        gs.players['self'].place(friend, 'support')
                hq_before = gs.players['self'].hq
                result = Combat(actions).attack('opp', attacker, face=True)
                self.assertTrue(result['ok'], result)
                self.assertEqual(gs.players['self'].hq == hq_before, not full)
                self.assertEqual(result['target'] == 'HQ', full)
                self.assertIn(counter, gs.players['self'].discard)

    def test_session_cold_trap_surviving_sissi_replays(self):
        sim = SimulationSession({'active': 'self',
            'self': {'cp': 20, 'slots': 10,
                     'hand': ['scatter_tactics', 'cold_trap'],
                     'deck': ['production_order']},
            'opp': {'cp': 20, 'slots': 10,
                    'frontline': ['1_infantry_regiment'],
                    'deck': ['production_order']}}, facts=self.facts)
        for counter in list(sim.gs.players['self'].hand):
            self.assertTrue(sim.execute('self', {'kind': 'activate_counter',
                                                 'inst': counter.inst})['ok'])
        self.assertTrue(sim.execute('self', {'kind': 'end_turn'})['ok'])
        attack = next(a for a in sim.legal_actions('opp')
                      if a['kind'] == 'attack' and a.get('face'))
        self.assertTrue(sim.execute('opp', attack)['ok'])
        self.assertEqual([u.card_id for u in sim.gs.players['self'].units_on_board()],
                         ['sissi'])
        self.assertEqual(SimulationSession.replay(sim.export_replay(), facts=self.facts)
                         .state_signature(), sim.state_signature())

    def test_u002_non_shock_ambush_kill_cancels_attack_damage(self):
        gs = GameState(self.facts)
        gs.active = 'self'
        gs.players['self'].command_points = 20
        attacker = gs.new_instance('1_infantry_regiment', 'self')
        target = gs.new_instance('3rd_guards_regiment', 'opp')
        gs.players['self'].place(attacker, 'frontline')
        gs.players['opp'].place(target, 'support')
        result = Combat(Actions(gs)).attack('self', attacker, target=target)
        self.assertTrue(result['ok'], result)
        self.assertTrue(result.get('ambush'))
        self.assertTrue(result.get('attack_damage_cancelled_by_ambush'))
        self.assertEqual(attacker.zone, 'discard')
        self.assertEqual(target.damage, 0)

    def test_u002_non_shock_ambush_survivor_does_not_counter_twice(self):
        gs = GameState(self.facts)
        gs.active = 'self'
        gs.players['self'].command_points = 20
        attacker = gs.new_instance('30th_regiment', 'self')
        target = gs.new_instance('tks', 'opp')
        gs.players['self'].place(attacker, 'frontline')
        gs.players['opp'].place(target, 'support')
        result = Combat(Actions(gs)).attack('self', attacker, target=target)
        self.assertTrue(result['ok'], result)
        self.assertTrue(result.get('ambush'))
        self.assertEqual(target.zone, 'discard')
        self.assertEqual(attacker.damage, 1)

    def test_u002_regranted_shock_prevents_combat_counter_again(self):
        gs = GameState(self.facts)
        gs.active = 'self'
        gs.players['self'].command_points = 20
        attacker = gs.new_instance('1_infantry_regiment', 'self')
        target = gs.new_instance('1_infantry_regiment', 'opp')
        gs.players['self'].place(attacker, 'frontline')
        gs.players['opp'].place(target, 'support')
        attacker.granted_keywords.update({'shock', 'fury'})
        actions = Actions(gs)
        first = Combat(actions).attack('self', attacker, target=target)
        self.assertTrue(first['ok'], first)
        self.assertEqual(first['counter'], 0)
        self.assertTrue(attacker.shock_spent)
        # Fury supplies the second legal attack; regranting shock supplies a
        # fresh combat-damage exemption, not an extra attack quota.
        attacker.granted_keywords.add('shock')
        attacker.shock_spent = False
        second = Combat(actions).attack('self', attacker, target=target)
        self.assertTrue(second['ok'], second)
        self.assertEqual(second['counter'], 0)
        self.assertEqual(attacker.damage, 0)

    def test_u007_move_legality_probe_preserves_original_support_slot(self):
        gs = GameState(self.facts)
        unit = gs.new_instance('1_infantry_regiment', 'self')
        gs.players['self'].place(unit, 'support', 2)
        before = list(gs.players['self'].support), list(gs.log)
        allowed, _ = Movement(Actions(gs)).can_move_to(
            'self', unit, 'frontline', 0)
        self.assertTrue(allowed)
        self.assertEqual((gs.players['self'].support, gs.log), before)
        enemy = gs.new_instance('1_infantry_regiment', 'opp')
        gs.players['opp'].place(enemy, 'frontline', 0)
        allowed, _ = Movement(Actions(gs)).can_move_to(
            'self', unit, 'frontline', 1)
        self.assertFalse(allowed)
        self.assertEqual((gs.players['self'].support, gs.log), before)

    def test_against_the_odds_draws_after_attacker_dies_in_combat(self):
        gs, actions, counter = self.setup_counter(card_id='against_the_odds')
        self.assertTrue(actions.activate_counter('self', counter)['ok'])
        drawn = gs.new_instance('production_order', 'self', 'deck')
        gs.players['self'].deck.append(drawn)
        gs.active = 'opp'
        gs.players['opp'].command_points = 20
        attacker = gs.new_instance('1_infantry_regiment', 'opp')
        gs.players['opp'].place(attacker, 'frontline')
        defender = gs.new_instance('1st_taipei_regiment', 'self')
        gs.players['self'].place(defender, 'support')
        result = Combat(actions).attack('opp', attacker, target=defender)
        self.assertTrue(result['ok'], result)
        self.assertEqual(attacker.zone, 'discard')
        self.assertIn(drawn, gs.players['self'].hand)
        self.assertIn(counter, gs.players['self'].discard)

    def test_against_the_odds_pins_surviving_attacker_and_replays(self):
        sim = SimulationSession({'active': 'self',
            'self': {'cp': 20, 'slots': 10, 'hand': ['against_the_odds'],
                     'deck': ['production_order']},
            'opp': {'cp': 20, 'slots': 10, 'frontline': ['1_infantry_regiment'],
                    'deck': ['production_order']}}, facts=self.facts)
        counter = sim.gs.players['self'].hand[0]
        self.assertTrue(sim.execute('self', {'kind': 'activate_counter',
                                             'inst': counter.inst})['ok'])
        self.assertTrue(sim.execute('self', {'kind': 'end_turn'})['ok'])
        attack = next(a for a in sim.legal_actions('opp')
                      if a['kind'] == 'attack' and a.get('face'))
        result = sim.execute('opp', attack)
        self.assertTrue(result['ok'], result)
        attacker = sim.gs.find(attack['inst'])
        self.assertTrue(attacker.suppressed)
        self.assertIn(counter.inst, [c.inst for c in sim.gs.players['self'].discard])
        self.assertEqual(SimulationSession.replay(sim.export_replay(), facts=self.facts)
                         .state_signature(), sim.state_signature())

    def test_rescue_mission_copies_dead_unit_only_into_free_hand_slots(self):
        for fillers, expected in ((0, 2), (8, 1), (9, 0)):
            with self.subTest(fillers=fillers):
                gs, actions, counter = self.setup_counter(card_id='rescue_mission')
                self.assertTrue(actions.activate_counter('self', counter)['ok'])
                for _ in range(fillers):
                    gs.players['self'].hand.append(
                        gs.new_instance('production_order', 'self'))
                fallen = gs.new_instance('1_infantry_regiment', 'self')
                gs.players['self'].place(fallen, 'support')
                from damage import destroy_unit
                self.assertTrue(destroy_unit(actions, fallen))
                copies = [c for c in gs.players['self'].hand
                          if c.card_id == fallen.card_id]
                self.assertEqual(len(copies), expected)
                self.assertIn(counter, gs.players['self'].discard)

    def test_heartland_defense_scales_with_actual_hq_damage(self):
        for full in (False, True):
            with self.subTest(full=full):
                gs, actions, counter = self.setup_counter(card_id='heartland_defense')
                self.assertTrue(actions.activate_counter('self', counter)['ok'])
                if full:
                    for _ in range(4):
                        gs.players['self'].place(
                            gs.new_instance('1_infantry_regiment', 'self'), 'support')
                self.assertEqual(damage_hq(actions, 'self', 3), 3)
                made = [c for c in gs.players['self'].units_on_board()
                        if c.card_id == 'sissi']
                self.assertEqual(len(made), 0 if full else 1)
                if made:
                    stats = made[0].current_stats(self.facts, gs)
                    self.assertEqual((stats['attack'], stats['defense']), (3, 3))
                self.assertIn(counter, gs.players['self'].discard)

    def test_national_fire_service_protects_first_and_later_damage_this_turn(self):
        gs, actions, counter = self.setup_counter(card_id='national_fire_service')
        self.assertTrue(actions.activate_counter('self', counter)['ok'])
        flow = TurnFlow(gs, actions)
        flow.begin('opp', draw=False)
        self.assertIn(counter, gs.players['self'].discard)
        before = gs.players['self'].hq
        self.assertEqual(damage_hq(actions, 'self', 4), 1)
        self.assertEqual(damage_hq(actions, 'self', 3), 1)
        self.assertEqual(gs.players['self'].hq, before - 2)
        actions.deck.draw('self', 1, actions)
        actions.deck.draw('self', 1, actions)
        self.assertEqual(gs.players['self'].hq, before - 4)
        flow.end('opp')
        self.assertEqual(damage_hq(actions, 'self', 3), 3)

    def test_session_national_fire_service_caps_first_attack_and_replays(self):
        sim = SimulationSession({'active': 'self',
            'self': {'cp': 20, 'slots': 10, 'hand': ['national_fire_service'],
                     'deck': ['production_order']},
            'opp': {'cp': 20, 'slots': 10, 'frontline': ['30th_regiment'],
                    'deck': ['production_order']}}, facts=self.facts)
        counter = sim.gs.players['self'].hand[0]
        self.assertTrue(sim.execute('self', {'kind': 'activate_counter',
                                             'inst': counter.inst})['ok'])
        self.assertTrue(sim.execute('self', {'kind': 'end_turn'})['ok'])
        before = sim.gs.players['self'].hq
        attack = next(a for a in sim.legal_actions('opp')
                      if a['kind'] == 'attack' and a.get('face'))
        self.assertTrue(sim.execute('opp', attack)['ok'])
        self.assertEqual(sim.gs.players['self'].hq, before - 1)
        self.assertEqual(SimulationSession.replay(sim.export_replay(), facts=self.facts)
                         .state_signature(), sim.state_signature())

    def test_lightning_strike_extra_draw_including_overflow_not_normal_or_empty(self):
        for kind in ('normal', 'extra', 'overflow', 'empty'):
            with self.subTest(kind=kind):
                gs, actions, counter = self.setup_counter(card_id='lightning_strike')
                self.assertTrue(actions.activate_counter('self', counter)['ok'])
                if kind != 'empty':
                    gs.players['opp'].deck.append(
                        gs.new_instance('production_order', 'opp', 'deck'))
                if kind == 'overflow':
                    for _ in range(9):
                        gs.players['opp'].hand.append(
                            gs.new_instance('production_order', 'opp'))
                before = gs.players['opp'].hq
                actions.deck.draw('opp', 1, actions,
                                  normal_turn_draw=(kind == 'normal'))
                expected = 4 if kind in ('extra', 'overflow') else 0
                self.assertEqual(gs.players['opp'].hq, before - expected -
                                 (1 if kind == 'empty' else 0))
                self.assertEqual(counter in gs.players['self'].discard,
                                 bool(expected))

    def test_friendly_death_counter_then_deathrattle_then_observer(self):
        gs = GameState(self.facts)
        gs.active = 'self'
        gs.players['self'].command_points = 20
        swift = gs.new_instance('swift_response', 'self')
        fresh = gs.new_instance('fresh_recruits', 'self')
        gs.players['self'].hand.extend((swift, fresh))
        actions = Actions(gs)
        self.assertTrue(actions.activate_counter('self', swift)['ok'])
        self.assertTrue(actions.activate_counter('self', fresh)['ok'])
        fallen = gs.new_instance('1st_taipei_regiment', 'self')
        watcher = gs.new_instance('1st_signal_regiment', 'self')
        gs.players['self'].place(fallen, 'support')
        gs.players['self'].place(watcher, 'support')
        from damage import destroy_unit
        self.assertTrue(destroy_unit(actions, fallen))
        self.assertEqual((watcher.attack_delta, watcher.defense_delta), (3, 4))
        self.assertIn('shock', watcher.granted_keywords)
        triggers = [row[2] for row in gs.log if row[0] == 'counter_triggered'
                    and row[3] in ('swift_response', 'fresh_recruits')]
        self.assertEqual(triggers, [swift.inst, fresh.inst])
        positions = [i for i, row in enumerate(gs.log) if row[0] == 'hq_damage']
        self.assertEqual(len(positions), 2)
        self.assertLess(max(i for i, row in enumerate(gs.log)
                            if row[0] == 'counter_triggered'), positions[0])
        self.assertLess(positions[0], positions[1])
        self.assertLess(next(i for i, row in enumerate(gs.log)
                             if row[0] == 'death_payoff'), positions[1])

    def test_retribution_settles_nested_death_before_original_deathrattle(self):
        gs, actions, counter = self.setup_counter(card_id='retribution_l')
        self.assertTrue(actions.activate_counter('self', counter)['ok'])
        friendly = gs.new_instance('1st_taipei_regiment', 'self')
        enemy = gs.new_instance('1st_taipei_regiment', 'opp')
        gs.players['self'].place(friendly, 'support')
        gs.players['opp'].place(enemy, 'support')
        from damage import destroy_unit
        self.assertTrue(destroy_unit(actions, friendly))
        self.assertEqual(enemy.zone, 'discard')
        payoffs = [row[1] for row in gs.log if row[0] == 'death_payoff']
        self.assertEqual(payoffs[:2], [enemy.inst, friendly.inst])
        self.assertIn(counter, gs.players['self'].discard)

    def test_session_hms_talbot_nonlethal_attack_replays(self):
        sim = SimulationSession({'active': 'self',
            'self': {'cp': 20, 'slots': 10, 'hand': ['hms_talbot'],
                     'deck': ['production_order']},
            'opp': {'cp': 20, 'slots': 10, 'frontline': ['1_infantry_regiment'],
                    'deck': ['production_order']}}, facts=self.facts)
        counter = sim.gs.players['self'].hand[0]
        self.assertTrue(sim.execute('self', {'kind': 'activate_counter',
                                             'inst': counter.inst})['ok'])
        self.assertTrue(sim.execute('self', {'kind': 'end_turn'})['ok'])
        request = next(a for a in sim.legal_actions('opp')
                       if a['kind'] == 'attack' and a.get('face'))
        result = sim.execute('opp', request)
        self.assertTrue(result['ok'], result)
        self.assertIn(counter.inst, [c.inst for c in sim.gs.players['self'].hand])
        self.assertTrue(next(c for c in sim.gs.players['self'].hand
                             if c.inst == counter.inst).counter_activated)
        self.assertEqual(SimulationSession.replay(sim.export_replay(), facts=self.facts)
                         .state_signature(), sim.state_signature())

    def test_bridge_frontline_exclusive_and_fallback(self):
        for occupied_by_enemy, friendly_present in ((False, False), (False, True), (True, False)):
            with self.subTest(occupied_by_enemy=occupied_by_enemy,
                              friendly_present=friendly_present):
                gs, actions, counter = self.setup_counter(card_id='a_bridge_too_far')
                self.assertTrue(actions.activate_counter('self', counter)['ok'])
                if friendly_present:
                    friendly = gs.new_instance('1_infantry_regiment', 'self')
                    gs.players['self'].place(friendly, 'frontline')
                if occupied_by_enemy:
                    enemy = gs.new_instance('1_infantry_regiment', 'opp')
                    gs.players['opp'].place(enemy, 'frontline')
                gs.active = 'opp'
                TurnFlow(gs, actions).end('opp')
                own = [c for c in gs.players['self'].frontline if c is not None]
                self.assertEqual([c.card_id for c in own],
                                 [] if occupied_by_enemy else
                                 (['1_infantry_regiment', 'panzer_iiij'] if friendly_present
                                  else ['panzer_iiij']))
                if occupied_by_enemy:
                    self.assertEqual(gs.players['opp'].units_on_board(), [])

        gs, actions, counter = self.setup_counter(card_id='a_bridge_too_far')
        self.assertTrue(actions.activate_counter('self', counter)['ok'])
        for _ in range(5):
            unit = gs.new_instance('1_infantry_regiment', 'self')
            gs.players['self'].place(unit, 'frontline')
        gs.active = 'opp'
        TurnFlow(gs, actions).end('opp')
        self.assertEqual(gs.players['self'].units_on_board(), [])

    def test_enemy_frontline_occupancy_blocks_other_empty_cells(self):
        gs = GameState(self.facts)
        enemy = gs.new_instance('1_infantry_regiment', 'opp')
        gs.players['opp'].place(enemy, 'frontline', index=0)
        allowed, reason = gs.claim_frontline('self', 1)
        self.assertFalse(allowed)
        self.assertIn('已被对方占据', reason)

    def test_foiled_plans_damage_precedes_order_and_zero_hq_does_not_cut_effect(self):
        gs, actions, counter = self.setup_counter(card_id='foiled_plans')
        self.assertTrue(actions.activate_counter('self', counter)['ok'])
        gs.active = 'opp'
        gs.players['opp'].command_points = 20
        gs.players['opp'].hq = 2
        order = gs.new_instance('the_war_machine', 'opp')
        gs.players['opp'].hand.append(order)
        result = actions.play_order('opp', order)
        self.assertTrue(result['ok'], result)
        self.assertEqual(gs.players['opp'].hq, 0)
        self.assertEqual(gs.players['opp'].slots, 1)
        self.assertEqual(gs.players['opp'].command_points, 18)
        self.assertIn(counter, gs.players['self'].discard)
        self.assertLess(next(i for i, row in enumerate(gs.log)
                             if row[0] == 'hq_damage' and row[3] == '反制:轻虑浅谋'),
                        next(i for i, row in enumerate(gs.log)
                             if row[0] == 'play_order' and row[2] == order.inst))

    def test_u002_terminal_waits_for_order_chain_to_heal_hq(self):
        # PLAYER-073: the counter first takes HQ below zero, then the order
        # restores it. A subeffect-boundary terminal check would choose the
        # wrong winner and prevent the remaining order branch.
        gs, actions, counter = self.setup_counter(card_id='foiled_plans')
        self.assertTrue(actions.activate_counter('self', counter)['ok'])
        gs.active = 'opp'
        gs.players['opp'].command_points = 20
        gs.players['opp'].hq = 2
        order = gs.new_instance('call_to_the_colonies', 'opp')
        gs.players['opp'].hand.append(order)
        result = actions.play_order('opp', order, choice=0)
        self.assertTrue(result['ok'], result)
        self.assertEqual(gs.players['opp'].hq, 6)
        sim = SimulationSession({'active': 'opp'})
        sim.gs = gs
        self.assertIsNone(sim.outcome())
        self.assertIn(order, gs.players['opp'].discard)

    def test_foiled_plans_and_order_cancel_follow_activation_order(self):
        for foil_first in (True, False):
            with self.subTest(foil_first=foil_first):
                gs = GameState(self.facts)
                gs.active = 'self'
                gs.players['self'].command_points = 20
                foil = gs.new_instance('foiled_plans', 'self')
                cancel = gs.new_instance('ultra', 'self')
                gs.players['self'].hand.extend((foil, cancel))
                actions = Actions(gs)
                for card in ((foil, cancel) if foil_first else (cancel, foil)):
                    self.assertTrue(actions.activate_counter('self', card)['ok'])
                gs.active = 'opp'
                gs.players['opp'].command_points = 20
                order = gs.new_instance('the_war_machine', 'opp')
                gs.players['opp'].hand.append(order)
                result = actions.play_order('opp', order)
                self.assertTrue(result['countered'], result)
                self.assertEqual(gs.players['opp'].hq, 18 if foil_first else 20)
                self.assertEqual(foil in gs.players['self'].discard, foil_first)

    def test_session_foiled_plans_replay(self):
        sim = SimulationSession({'active': 'self',
            'self': {'cp': 20, 'slots': 10, 'hand': ['foiled_plans'],
                     'support': ['1_infantry_regiment'],
                     'deck': ['production_order']},
            'opp': {'cp': 20, 'slots': 10, 'hand': ['blade_of_the_samurai'],
                    'deck': ['production_order']}}, facts=self.facts)
        counter = sim.gs.players['self'].hand[0]
        self.assertTrue(sim.execute('self', {'kind': 'activate_counter',
                                             'inst': counter.inst})['ok'])
        self.assertTrue(sim.execute('self', {'kind': 'end_turn'})['ok'])
        order = next(c for c in sim.gs.players['opp'].hand
                     if c.card_id == 'blade_of_the_samurai')
        target = next(c for c in sim.gs.players['self'].support if c is not None)
        before = sim.gs.players['opp'].hq
        result = sim.execute('opp', {'kind': 'play_order', 'inst': order.inst,
                                     'target': target.inst})
        self.assertTrue(result['ok'], result)
        self.assertEqual(sim.gs.players['opp'].hq, before - result['cost'])
        self.assertEqual(SimulationSession.replay(sim.export_replay(), facts=self.facts)
                         .state_signature(), sim.state_signature())

    def test_scatter_tactics_debuffs_all_attackers_until_turn_end(self):
        gs, actions, counter = self.setup_counter(card_id='scatter_tactics')
        self.assertTrue(actions.activate_counter('self', counter)['ok'])
        gs.active = 'opp'
        gs.players['opp'].command_points = 20
        attacker = gs.new_instance('1_infantry_regiment', 'opp')
        ally = gs.new_instance('1_infantry_regiment', 'opp')
        gs.players['opp'].place(attacker, 'frontline')
        gs.players['opp'].place(ally, 'support')
        before_attack = attacker.current_stats(self.facts, gs)['attack']
        hq_before = gs.players['self'].hq
        result = Combat(actions).attack('opp', attacker, face=True)
        self.assertTrue(result['ok'], result)
        self.assertEqual(attacker.current_stats(self.facts, gs)['attack'],
                         max(0, before_attack - 2))
        self.assertEqual(ally.attack_delta, -2)
        self.assertEqual(gs.players['self'].hq, hq_before - max(0, before_attack - 2))
        TurnFlow(gs, actions).end('opp')
        self.assertEqual((attacker.attack_delta, ally.attack_delta), (0, 0))

    def test_session_scatter_tactics_replays(self):
        sim = SimulationSession({'active': 'self',
            'self': {'cp': 20, 'slots': 10, 'hand': ['scatter_tactics'],
                     'deck': ['production_order']},
            'opp': {'cp': 20, 'slots': 10, 'frontline': ['1_infantry_regiment'],
                    'deck': ['production_order']}}, facts=self.facts)
        counter = sim.gs.players['self'].hand[0]
        self.assertTrue(sim.execute('self', {'kind': 'activate_counter',
                                             'inst': counter.inst})['ok'])
        self.assertTrue(sim.execute('self', {'kind': 'end_turn'})['ok'])
        attack = next(a for a in sim.legal_actions('opp') if a['kind'] == 'attack'
                      and a.get('face'))
        hq_before = sim.gs.players['self'].hq
        result = sim.execute('opp', attack)
        self.assertTrue(result['ok'], result)
        self.assertEqual(sim.gs.players['self'].hq, hq_before - result['damage'])
        self.assertEqual(SimulationSession.replay(sim.export_replay(), facts=self.facts)
                         .state_signature(), sim.state_signature())


if __name__ == '__main__':
    unittest.main()
