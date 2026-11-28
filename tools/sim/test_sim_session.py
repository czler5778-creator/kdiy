"""公开对局动作、玩家观察与选择重放，预期来自冻结牌文。"""
import json
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from match_session import SimulationSession

# 预期来自冻结官方原文及 can_create ID关系，独立于编译器构造结果。
GENERATED_CASES = {
    'advanced_imperial_rd': (('7075_aluminium', 1), ('imperial_weapon_no_2', 1)),
    'advanced_reich_rd': (('type_xxi_uboat', 1), ('uranprojekt', 1)),
    'advanced_royal_research': (('active_sonar', 1), ('bletchley_park', 1)),
    'advanced_soviet_research': (('sloped_armor', 1), ('stalins_organ', 3)),
    'advanced_us_research': (('penicillin', 1), ('manhattan_project', 2)),
    'expanded_imperial_rd': (('long_lance', 1), ('advanced_imperial_rd', 1)),
    'expanded_reich_rd': (('synthetic_oil', 1), ('advanced_reich_rd', 1)),
    'expanded_royal_research': (('synthetic_rubber', 1), ('advanced_royal_research', 1)),
    'expanded_soviet_research': (('standard_ammo', 1), ('advanced_soviet_research', 1)),
    'expanded_us_research': (('pressurized_cabin', 1), ('advanced_us_research', 1)),
    'imperial_research': (('balloon_bombs', 1), ('expanded_imperial_rd', 1)),
    'naval_task_force': (('naval_bombardment', 1), ('supply_shipment', 1)),
    'production_order': (('b24d', 1), ('b24j', 1)),
    'reich_research': (('v1_flying_bomb', 1), ('expanded_reich_rd', 1)),
    'royal_research': (('radar', 1), ('expanded_royal_research', 1)),
    'soviet_military_research': (('aerosani', 1), ('expanded_soviet_research', 1)),
    'us_military_research': (('depth_charges', 1), ('expanded_us_research', 1)),
}


class SessionTests(unittest.TestCase):
    def test_owner_action_budget_is_visible_in_legal_actions_and_replay(self):
        for card_id, can_attack in (('1_infantry_regiment', False), ('bt7', True)):
            with self.subTest(card=card_id):
                sim = SimulationSession({'self': {'cp': 20, 'slots': 12,
                                                   'support': [card_id]}})
                actor = sim.gs.players['self'].support[0]
                move = {'kind': 'move', 'inst': actor.inst,
                        'zone': 'frontline', 'index': 0}
                self.assertIn(move, sim.legal_actions('self'))
                self.assertTrue(sim.execute('self', move)['ok'])
                attack = {'kind': 'attack', 'inst': actor.inst, 'face': True}
                self.assertEqual(attack in sim.legal_actions('self'), can_attack)
                if can_attack:
                    self.assertTrue(sim.execute('self', attack)['ok'])
                    self.assertNotIn(attack, sim.legal_actions('self'))
                else:
                    self.assertFalse(sim.execute('self', attack)['ok'])
                self.assertEqual(SimulationSession.replay(sim.export_replay()).observe('self'),
                                 sim.observe('self'))

    def test_fighter_interception_filters_machine_bomber_targets(self):
        sim = SimulationSession({'self': {'cp': 20, 'slots': 12,
                                           'support': ['a26_invader']},
                                 'opp': {'support': ['1_infantry_regiment',
                                                    'f4f3_wildcat']}})
        bomber = sim.gs.players['self'].support[0]
        infantry, fighter = sim.gs.players['opp'].support[:2]
        attack_infantry = {'kind': 'attack', 'inst': bomber.inst,
                           'target': infantry.inst}
        attack_fighter = {'kind': 'attack', 'inst': bomber.inst,
                          'target': fighter.inst}
        legal = sim.legal_actions('self')
        self.assertNotIn(attack_infantry, legal)
        self.assertIn(attack_fighter, legal)
        before = sim.export_replay(), sim.observe('self')
        self.assertFalse(sim.execute('self', attack_infantry)['ok'])
        self.assertEqual((sim.export_replay(), sim.observe('self')), before)

    def test_quantity_scenario_is_canonical_and_survives_json_replay(self):
        sim = SimulationSession({'self': {'hand': [('production_order', 2)],
                                         'deck': [('call_to_the_colonies', 2)], 'cp': 4}})
        record = json.loads(json.dumps(sim.export_replay()))
        replayed = SimulationSession.replay(record)
        self.assertEqual(len(replayed.observe('self')['players']['self']['hand']), 2)
        self.assertEqual(replayed.observe('self'), sim.observe('self'))
        self.assertEqual(record['initial']['self']['hand'], ['production_order'] * 2)
        request = next(a for a in sim.legal_actions('self') if a.get('choice') == 0)
        self.assertTrue(sim.execute('self', request)['ok'])
        self.assertEqual(SimulationSession.replay(json.loads(json.dumps(sim.export_replay()))).observe('self'),
                         sim.observe('self'))

    def test_end_turn_result_hides_cards_drawn_by_the_other_player(self):
        sim = SimulationSession({'self': {'deck': ['production_order']},
                                 'opp': {'deck': ['call_to_the_colonies']}})
        first = sim.execute('self', {'kind': 'end_turn'})
        self.assertNotIn('call_to_the_colonies', json.dumps(first))
        second = sim.execute('opp', {'kind': 'end_turn'})
        self.assertNotIn('production_order', json.dumps(second))
        self.assertEqual(first['begun']['drawn_count'], 1)
        self.assertEqual(SimulationSession.replay(sim.export_replay()).observe('self'), sim.observe('self'))

    def test_all_registered_generated_branches_create_official_ids_and_counts(self):
        for cid, branches in GENERATED_CASES.items():
            for choice, (expected, count) in enumerate(branches):
                with self.subTest(card=cid, choice=choice):
                    sim = SimulationSession({'self': {'hand': [cid], 'cp': 12}})
                    inst = sim.observe('self')['players']['self']['hand'][0]['inst']
                    self.assertTrue(sim.execute('self', {'kind': 'play_order', 'inst': inst,
                                                        'choice': choice})['ok'])
                    self.assertEqual([c['card_id'] for c in sim.observe('self')['players']['self']['hand']],
                                     [expected] * count)
                    self.assertEqual(SimulationSession.replay(sim.export_replay()).observe('self'), sim.observe('self'))

    def test_board_trigger_gap_is_rejected_instead_of_silently_ignored(self):
        """仍未接线的**板面触发**单位 → 被 session 门禁拒绝且状态不变。

        轮 258 同步（附理由）：原例 `1005th_rifles` 已在其「被敌方指令指向 ⇒ 抽 1 张」接线后
        进入回合清单（`supported_turn_card=True`），不再构成缺口；改用仍未接线的
        `392nd_rifles`（部署观察者触发，仍未接线），并以 `end_turn` 的板面门禁（`unsupported_board`）为断言对象。
        """
        # 轮 350（W-01）：亡计 17 张接入后**已无未支持单位** ⇒ 板面门禁空转，正常回合可推进。
        from machine_turn_support import turn_support_report
        probe = SimulationSession({'self': {}, 'opp': {}})
        units = {'infantry', 'tank', 'artillery', 'fighter', 'bomber'}
        unsupported = [row['card_id'] for row in turn_support_report(probe.facts)
                       if not row['supported']
                       and probe.facts.get(row['card_id']).get('type') in units]
        self.assertEqual(unsupported, [])
        sim = SimulationSession({'self': {'hand': ['production_order'], 'cp': 12,
                                         'support': ['114th_infantry_regiment']}})
        result = sim.execute('self', {'kind': 'end_turn'})
        self.assertTrue(result['ok'], result)

    def test_wired_board_trigger_lets_the_order_through(self):
        """第四十五批：逐卡规则层已接线的卡（金泽联队）不再让合法指令被拒。"""
        sim = SimulationSession({'self': {'hand': ['production_order'], 'cp': 12,
                                         'support': ['kanazawa_regiment']}})
        self.assertTrue(sim.legal_actions('self'), '已接线的离场触发不应阻塞打出指令')
        inst = sim.observe('self')['players']['self']['hand'][0]['inst']
        self.assertTrue(sim.execute('self', {'kind': 'play_order', 'inst': inst, 'choice': 0})['ok'])
        self.assertEqual(SimulationSession.replay(sim.export_replay()).observe('self'),
                         sim.observe('self'))
    def test_end_turn_changes_side_refills_slots_and_draws(self):
        sim = SimulationSession({'self': {'cp': 3, 'slots': 3},
            'opp': {'cp': 0, 'slots': 2, 'deck': ['production_order']}})
        self.assertTrue(sim.execute('self', {'kind': 'end_turn'})['ok'])
        view = sim.observe('opp')
        self.assertEqual(view['active'], 'opp')
        self.assertEqual(view['turn'], 2)
        self.assertEqual(view['players']['opp']['cp'], 3)
        self.assertEqual(view['players']['opp']['slots'], 3)
        self.assertEqual(view['players']['opp']['hand'][0]['card_id'], 'production_order')
        self.assertTrue(any(a.get('choice') == 0 for a in sim.legal_actions('opp')))

    def test_fatigue_ends_game_and_stops_actions_with_replay(self):
        sim = SimulationSession({})
        for _ in range(14):
            side = sim.observe('self')['active']
            self.assertTrue(sim.execute(side, {'kind': 'end_turn'})['ok'])
            if sim.observe('self')['outcome']:
                break
        self.assertEqual(sim.observe('self')['outcome'], {'winner': 'self', 'reason': 'hq_defeated'})
        self.assertEqual(sim.legal_actions('opp'), [])
        self.assertFalse(sim.execute('opp', {'kind': 'end_turn'})['ok'])
        self.assertEqual(SimulationSession.replay(sim.export_replay()).observe('self'), sim.observe('self'))

    def test_colonies_cost_and_mutually_exclusive_outcomes(self):
        for choice in (0, 1):
            sim = SimulationSession({'self': {'hand': ['call_to_the_colonies'], 'cp': 8,
                'deck': ['production_order', 'production_order']}})
            action = next(a for a in sim.legal_actions('self') if a['choice'] == choice)
            self.assertTrue(sim.execute('self', action)['ok'])
            p = sim.observe('self')['players']['self']
            self.assertEqual(p['cp'], 4)
            self.assertEqual(p['hq'], 28 if choice == 0 else 20)
            self.assertEqual(len(p['hand']), 0 if choice == 0 else 2)
            self.assertEqual(len(p['discard']), 1)

    def test_illegal_requests_leave_state_and_history_unchanged(self):
        sim = SimulationSession({'self': {'hand': ['production_order'], 'cp': 4}})
        good = sim.legal_actions('self')[0]
        before = sim.export_replay(), sim.observe('self'), sim.observe('opp')
        for bad in (dict(good, choice=True), dict(good, choice=-1), dict(good, choice='0'),
                    dict(good, inst='unknown'), dict(good, extra=1), {}, None):
            self.assertFalse(sim.execute('self', bad)['ok'])
            self.assertEqual((sim.export_replay(), sim.observe('self'), sim.observe('opp')), before)
        self.assertFalse(sim.execute('opp', good)['ok'])
        self.assertEqual(sim.export_replay(), before[0])

    def test_insufficient_cp_and_unsupported_rule_are_not_legal(self):
        for card, cp in (('production_order', 0), ('compromise', 12)):
            sim = SimulationSession({'self': {'hand': [card], 'cp': cp}})
            self.assertEqual(sim.legal_actions('self'), [{'kind': 'end_turn'}])
            inst = sim.observe('self')['players']['self']['hand'][0]['inst']
            before = sim.export_replay(), sim.observe('self')
            self.assertFalse(sim.execute('self', {'kind': 'play_order', 'inst': inst, 'choice': 0})['ok'])
            self.assertEqual((sim.export_replay(), sim.observe('self')), before)

    def test_observation_does_not_reveal_opponent_cards_or_deck_order(self):
        sim = SimulationSession({'self': {'hand': ['production_order'], 'deck': ['b24d']},
            'opp': {'hand': ['call_to_the_colonies'], 'deck': ['b24j']}})
        view = json.dumps(sim.observe('self'))
        self.assertNotIn('call_to_the_colonies', view)
        self.assertNotIn('b24j', view)
        self.assertNotIn('b24d', view)
        self.assertIn('production_order', view)

    def test_json_replay_reproduces_state_and_selected_branches(self):
        sim = SimulationSession({'self': {'hand': ['production_order', 'call_to_the_colonies'],
            'deck': ['production_order', 'production_order'], 'cp': 12}}, seed=17)
        for card, choice in (('production_order', 1), ('call_to_the_colonies', 1)):
            inst = next(c['inst'] for c in sim.observe('self')['players']['self']['hand'] if c['card_id'] == card)
            self.assertTrue(sim.execute('self', {'kind': 'play_order', 'inst': inst, 'choice': choice})['ok'])
        record = json.loads(json.dumps(sim.export_replay()))
        rebuilt = SimulationSession.replay(record)
        self.assertEqual(rebuilt.observe('self'), sim.observe('self'))
        self.assertEqual(rebuilt.export_replay(), sim.export_replay())
        record['actions'][0]['request']['choice'] = 0
        with self.assertRaisesRegex(ValueError, '不一致'):
            SimulationSession.replay(record)

    def test_replay_rejects_version_and_schema_drift(self):
        sim = SimulationSession({})
        record = sim.export_replay()
        record['pool_hash'] = 'wrong'
        with self.assertRaisesRegex(ValueError, '快照'):
            SimulationSession.replay(record)
        record['schema'] = 9
        with self.assertRaisesRegex(ValueError, 'schema'):
            SimulationSession.replay(record)

    def test_played_card_frees_space_before_generation_and_generation_respects_hand_limit(self):
        for size in (9, 8):
            card = 'production_order' if size == 9 else 'advanced_soviet_research'
            sim = SimulationSession({'self': {'hand': [card] + ['production_order'] * (size - 1), 'cp': 12}})
            inst = sim.observe('self')['players']['self']['hand'][0]['inst']
            result = sim.execute('self', {'kind': 'play_order', 'inst': inst, 'choice': 1})
            self.assertTrue(result['ok'], result)
            self.assertEqual(len(sim.observe('self')['players']['self']['hand']), 9)
            if size == 8:
                self.assertEqual(result['not_added'], 1)
                self.assertEqual(sum(c['card_id'] == 'stalins_organ'
                    for c in sim.observe('self')['players']['self']['hand']), 2)

    def test_official_generation_link_resolves_sonar_spelling_difference(self):
        sim = SimulationSession({'self': {'hand': ['advanced_royal_research'], 'cp': 12}})
        legal = [a for a in sim.legal_actions('self') if a['kind'] == 'play_order']
        self.assertEqual(len(legal), 2)
        self.assertTrue(sim.execute('self', legal[0])['ok'])
        self.assertEqual(sim.observe('self')['players']['self']['hand'][0]['card_id'], 'active_sonar')

    def test_production_order_cost_discard_and_selected_generation(self):
        sim = SimulationSession({'self': {'hand': ['production_order'], 'cp': 10}})
        request = next(a for a in sim.legal_actions('self') if a['choice'] == 1)
        result = sim.execute('self', request)
        self.assertTrue(result['ok'], result)
        view = sim.observe('self')
        self.assertEqual([c['card_id'] for c in view['players']['self']['hand']], ['b24j'])
        self.assertEqual([c['card_id'] for c in view['players']['self']['discard']], ['production_order'])
        self.assertEqual(result['cost'], 1, '冻结官方218生产令费用')
        self.assertEqual(view['players']['self']['cp'], 9)
        self.assertEqual(sim.export_replay()['actions'][0]['request']['choice'], 1)


if __name__ == '__main__':
    unittest.main(verbosity=2)
