"""Reproducible PLAYER-031/033/034/041/047 post-deployment counter receipt."""
import json
from pathlib import Path

from facts import CardFacts
from match_session import SimulationSession

ROOT = Path(__file__).resolve().parents[2]
OUTPUT = ROOT / 'artifacts/sim/item0020-counter-post-deploy-20261011.json'


def scenario(counter_ids, unit_id, support=(), extra_hand=(),
             opp_extra_hand=(), seed=7):
    facts = CardFacts()
    initial = {
        'active': 'opp',
        'self': {'cp': 20, 'slots': 10, 'hand': [unit_id, *extra_hand],
                 'support': list(support), 'deck': ['production_order']},
        'opp': {'cp': 20, 'slots': 10, 'hand': [*counter_ids, *opp_extra_hand],
                'deck': ['production_order']},
    }
    sim = SimulationSession(initial, facts=facts, seed=seed)
    requests = []
    results = []
    for card in list(sim.gs.players['opp'].hand)[:len(counter_ids)]:
        request = {'kind': 'activate_counter', 'inst': card.inst}
        requests.append(request)
        results.append(sim.execute('opp', request))
    requests.append({'kind': 'end_turn'})
    results.append(sim.execute('opp', requests[-1]))
    unit = next(card for card in sim.gs.players['self'].hand
                if card.card_id == unit_id)
    requests.append({'kind': 'deploy', 'inst': unit.inst, 'zone': 'support'})
    results.append(sim.execute('self', requests[-1]))
    unit = sim.gs.find(unit.inst)
    replay = SimulationSession.replay(sim.export_replay(), facts=facts)
    return {
        'initial': initial, 'requests': requests, 'results': results,
        'event_log': sim.gs.log, 'unit_zone': unit.zone,
        'unit_damage': unit.damage, 'unit_action_cost_delta': unit.action_cost_delta,
        'unit_attack': unit.current_stats(facts, sim.gs)['attack'],
        'unit_attack_delta': unit.attack_delta,
        'opp_discard': [card.card_id for card in sim.gs.players['opp'].discard],
        'opp_active_hand': [card.card_id for card in sim.gs.players['opp'].hand
                            if card.counter_activated],
        'opp_hand_costs': [(card.card_id, card.current_cost(facts))
                           for card in sim.gs.players['opp'].hand],
        'self_hand': [card.card_id for card in sim.gs.players['self'].hand],
        'self_discard': [card.card_id for card in sim.gs.players['self'].discard],
        'self_cp': sim.gs.players['self'].command_points,
        'opp_hq': sim.gs.players['opp'].hq,
        'replay_matches': replay.state_signature() == sim.state_signature(),
    }


def run():
    mixed = scenario(['evasive_action', 'careless_talk'], 'panzer_35t',
                     support=['102nd_rifles'])
    airstrike = scenario(['airstrike'], 'panzer_35t',
                         support=['102nd_rifles'], extra_hand=['production_order'])
    death = scenario(['careless_talk', 'airstrike'], 'mito_regiment')
    direct_death = scenario(['from_the_deep', 'careless_talk'], 'mito_regiment')
    aerial = scenario(['aerial_reconnaissance', 'aerial_reconnaissance'],
                      'panzer_35t', opp_extra_hand=['the_hammer',
                                                   'production_order',
                                                   '102nd_rifles'])
    stranglehold = scenario(['stranglehold'], 'panzer_35t')
    night = scenario(['night_hunters', 'careless_talk'], 'mito_regiment')
    lost = scenario(['lost_convoy', 'lost_convoy'], '102nd_rifles')
    mixed_triggers = [row for row in mixed['event_log'] if row[0] == 'counter_triggered']
    death_kinds = [row[0] for row in death['event_log']]
    direct_death_kinds = [row[0] for row in direct_death['event_log']]
    night_kinds = [row[0] for row in night['event_log']]
    checks = {
        'actions_succeeded': all(result['ok'] for case in
                                  (mixed, airstrike, death, direct_death, aerial,
                                   stranglehold, night, lost)
                                  for result in case['results']),
        'cancel_then_damage': (mixed['unit_action_cost_delta'] == 0 and
                               mixed['unit_damage'] == 3 and
                               [row[3] for row in mixed_triggers] ==
                               ['cancel_deploy_effect', 'careless_talk']),
        'airstrike_after_deploy_effect': (
            airstrike['unit_action_cost_delta'] == -1 and
            airstrike['unit_zone'] in ('hand', 'discard') and
            'airstrike' in airstrike['opp_discard'] and
            any(row[0] == 'counter_random_discard' for row in airstrike['event_log'])),
        'deathwish_before_next_counter_recheck': (
            'death_payoff' in death_kinds and
            death_kinds.index('counter_triggered') < death_kinds.index('death_payoff') and
            death_kinds.count('counter_triggered') == 1 and
            death['opp_active_hand'] == ['airstrike'] and
            'mito_regiment' in death['self_discard']),
        'direct_destroy_deathwish_before_next_counter': (
            'death_payoff' in direct_death_kinds and
            direct_death_kinds.index('counter_triggered') < direct_death_kinds.index('death_payoff') and
            direct_death_kinds.count('counter_triggered') == 1 and
            direct_death['opp_active_hand'] == ['careless_talk'] and
            'mito_regiment' in direct_death['self_discard']),
        'aerial_order_discount_floor_one': (
            ('the_hammer', 1) in aerial['opp_hand_costs'] and
            ('production_order', 1) in aerial['opp_hand_costs'] and
            len([row for row in aerial['event_log']
                 if row[0] == 'counter_hand_cost_delta']) == 2),
        'stranglehold_zeroes_remaining_cp': (
            stranglehold['self_cp'] == 0 and
            any(row[0] == 'counter_cp_lost' and row[3] > 0
                for row in stranglehold['event_log'])),
        'night_hunters_draw_before_deathwish': (
            'counter_draw' in night_kinds and
            'death_payoff' in night_kinds and
            night_kinds.index('counter_draw') < night_kinds.index('death_payoff') and
            night['opp_active_hand'] == ['careless_talk']),
        'lost_convoy_attack_floor_zero': (
            lost['unit_attack_delta'] == -4 and lost['unit_attack'] == 0 and
            len([row for row in lost['event_log']
                 if row[0] == 'counter_attack_down']) == 2),
        'replay_matches': all(case['replay_matches']
                              for case in (mixed, airstrike, death, direct_death, aerial,
                                           stranglehold, night, lost)),
    }
    receipt = {'item': 'ITEM-0020',
               'sources': ['PLAYER-031', 'PLAYER-033', 'PLAYER-034',
                           'PLAYER-041', 'PLAYER-047'],
               'scope': 'eight exact official counter cards in deployment events',
               'scenarios': {'cancel_then_damage': mixed,
                             'airstrike': airstrike,
                             'counter_damage_deathwish': death,
                             'counter_destroy_deathwish': direct_death,
                             'aerial_order_discount': aerial,
                             'stranglehold': stranglehold,
                             'night_hunters': night,
                             'lost_convoy': lost},
               'checks': checks,
               'result': 'PASS' if all(checks.values()) else 'FAIL'}
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps(receipt, ensure_ascii=False, indent=2, default=str) + '\n',
                      encoding='utf-8')
    print(json.dumps({'result': receipt['result'], 'checks': checks,
                      'path': str(OUTPUT.relative_to(ROOT))}, ensure_ascii=False))
    return 0 if receipt['result'] == 'PASS' else 1


if __name__ == '__main__':
    raise SystemExit(run())
