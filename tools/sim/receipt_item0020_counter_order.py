"""ITEM-0020: exact-text order counters through the machine session."""
import json
from pathlib import Path

from facts import CardFacts
from match_session import SimulationSession


ROOT = Path(__file__).resolve().parents[2]
OUTPUT = ROOT / 'artifacts/sim/item0020-counter-order-20261011.json'
TARGETED = {'close_call', 'interception', 'secret_operatives'}
CARDS = ('close_call', 'interception', 'secret_operatives',
         'dowding_system', 'ultra')


def run():
    facts = CardFacts()
    rows = []
    for card_id in CARDS:
        scenario = {'active': 'opp',
                    'self': {'cp': 20, 'slots': 10, 'hand': ['blade_of_the_samurai'],
                             'deck': ['production_order']},
                    'opp': {'cp': 20, 'slots': 10, 'hand': [card_id],
                            'support': ['102nd_rifles'], 'deck': ['production_order']}}
        sim = SimulationSession(scenario, facts=facts, seed=17)
        counter_id = sim.gs.players['opp'].hand[0].inst
        activation = sim.execute('opp', {'kind': 'activate_counter', 'inst': counter_id})
        turn = sim.execute('opp', {'kind': 'end_turn'})
        order = next(c for c in sim.gs.players['self'].hand
                     if c.card_id == 'blade_of_the_samurai')
        request = {'kind': 'play_order', 'inst': order.inst}
        if card_id in TARGETED:
            request['target'] = sim.gs.players['opp'].support[0].inst
        cp_before = sim.gs.players['self'].command_points
        target_defense_before = sim.gs.players['opp'].support[0].defense_delta
        result = sim.execute('self', request)
        replayed = SimulationSession.replay(sim.export_replay(), facts=facts)
        checks = {
            'activation': activation['ok'], 'turn_advanced': turn['ok'],
            'order_countered': result.get('ok') and result.get('countered'),
            'cost_paid': sim.gs.players['self'].command_points == cp_before - result.get('cost', -1),
            'order_discarded': order.inst in [c.inst for c in sim.gs.players['self'].discard],
            'counter_discarded': counter_id in [c.inst for c in sim.gs.players['opp'].discard],
            'defense_buff': sim.gs.players['opp'].support[0].defense_delta ==
                            target_defense_before + (2 if card_id == 'secret_operatives' else 0),
            'replay_matches': replayed.state_signature() == sim.state_signature(),
        }
        rows.append({'card_id': card_id, 'official_text': facts.get(card_id)['effect'],
                     'request': request, 'result': result, 'checks': checks,
                     'events': [list(row) for row in sim.gs.log
                                if row[0] in ('counter_triggered', 'play_order', 'counter_draw')]})
    sim = SimulationSession({'active': 'opp',
        'self': {'cp': 20, 'slots': 10,
                 'hand': ['production_order', 'blade_of_the_samurai'],
                 'deck': ['102nd_rifles']},
        'opp': {'cp': 20, 'slots': 10, 'hand': ['lure'],
                'support': ['102nd_rifles'], 'deck': ['102nd_rifles']}},
        facts=facts, seed=17)
    lure = sim.gs.players['opp'].hand[0]
    activation = sim.execute('opp', {'kind': 'activate_counter', 'inst': lure.inst})
    turn = sim.execute('opp', {'kind': 'end_turn'})
    menu = sim.legal_actions('self')
    first = next(r for r in menu if r['kind'] == 'play_order' and 'choice' in r)
    second = next(r for r in menu if r['kind'] == 'play_order' and 'target' in r)
    first_result = sim.execute('self', first)
    still_active = any(c.inst == lure.inst and c.counter_activated
                       for c in sim.gs.players['opp'].hand)
    second_result = sim.execute('self', second)
    replayed = SimulationSession.replay(sim.export_replay(), facts=facts)
    checks = {'activation': activation['ok'], 'turn_advanced': turn['ok'],
              'first_order_resolved': first_result.get('ok') and not first_result.get('countered'),
              'counter_waited': still_active,
              'second_order_countered': second_result.get('ok') and second_result.get('countered'),
              'counter_discarded': lure.inst in [c.inst for c in sim.gs.players['opp'].discard],
              'target_survived': len(sim.gs.players['opp'].units_on_board()) == 1,
              'replay_matches': replayed.state_signature() == sim.state_signature()}
    rows.append({'card_id': 'lure', 'official_text': facts.get('lure')['effect'],
                 'request': [first, second], 'result': [first_result, second_result],
                 'checks': checks,
                 'events': [list(row) for row in sim.gs.log
                            if row[0] in ('counter_triggered', 'play_order', 'counter_draw')]})
    payload = {'item': 'ITEM-0020', 'scenario': 'explicit machine-session order requests',
               'result': 'PASS' if all(all(row['checks'].values()) for row in rows) else 'FAIL',
               'cards': rows,
               'limit': 'legal_actions enumeration, HQ target, and board order-chain ordering remain open'}
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({'result': payload['result'], 'cards': len(rows),
                      'checks': sum(len(row['checks']) for row in rows),
                      'path': str(OUTPUT.relative_to(ROOT))}, ensure_ascii=False))
    return 0 if payload['result'] == 'PASS' else 1


if __name__ == '__main__':
    raise SystemExit(run())
