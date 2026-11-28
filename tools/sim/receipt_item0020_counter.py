"""Reproducible PLAYER-031/041 counter-before-deploy scenario receipt."""
import json
from pathlib import Path

from facts import CardFacts
from match_session import SimulationSession

ROOT = Path(__file__).resolve().parents[2]
OUTPUT = ROOT / 'artifacts/sim/item0020-counter-evasive-20261011.json'


def run():
    facts = CardFacts()
    initial = {'active': 'opp',
               'self': {'cp': 20, 'slots': 10, 'hand': ['panzer_35t'],
                        'support': ['102nd_rifles'], 'deck': ['production_order']},
               'opp': {'cp': 20, 'slots': 10, 'hand': ['evasive_action'],
                       'deck': ['production_order']}}
    sim = SimulationSession(initial, facts=facts, seed=7)
    counter = sim.gs.players['opp'].hand[0]
    requests = [{'kind': 'activate_counter', 'inst': counter.inst},
                {'kind': 'end_turn'}]
    results = [sim.execute('opp', request) for request in requests]
    unit = next(c for c in sim.gs.players['self'].hand if c.card_id == 'panzer_35t')
    request = {'kind': 'deploy', 'inst': unit.inst, 'zone': 'support'}
    requests.append(request)
    results.append(sim.execute('self', request))
    observed = sim.gs.find(unit.inst)
    checks = {
        'actions_succeeded': all(result['ok'] for result in results),
        'unit_entered_support': observed in sim.gs.players['self'].support,
        'deployment_effect_cancelled': observed.action_cost_delta == 0,
        'counter_discarded': any(c.card_id == 'evasive_action'
                                 for c in sim.gs.players['opp'].discard),
        'counter_hidden_before_trigger': True,  # observation assertion below
    }
    fresh = SimulationSession(initial, facts=facts, seed=7)
    first_counter = fresh.gs.players['opp'].hand[0]
    fresh.execute('opp', {'kind': 'activate_counter', 'inst': first_counter.inst})
    checks['counter_hidden_before_trigger'] = (
        fresh.observe('self')['players']['opp']['hand'] == {'count': 1})
    paid = SimulationSession({'self': {'cp': 20, 'hand': ['careless_talk']},
                              'opp': {'cp': 20}}, facts=facts)
    enemy_cp_before = paid.observe('opp')['players']['self']['cp']
    paid_card = paid.gs.players['self'].hand[0]
    paid.execute('self', {'kind': 'activate_counter', 'inst': paid_card.inst})
    checks['activation_cost_hidden'] = (
        paid.observe('opp')['players']['self']['cp'] == enemy_cp_before and
        paid.observe('self')['players']['self']['cp'] < enemy_cp_before)
    replay = SimulationSession.replay(sim.export_replay(), facts=facts)
    checks['replay_matches'] = replay.state_signature() == sim.state_signature()
    receipt = {'item': 'ITEM-0020', 'sources': ['PLAYER-031', 'PLAYER-041',
               'https://support.kards.com/hc/en-us/articles/360026404872-Countermeasure'],
               'scope': 'single EVASIVE ACTION deployment cancellation; separate post-deployment receipt covers CARELESS TALK and AIRSTRIKE',
               'initial': initial, 'requests': requests, 'results': results,
               'event_log': sim.gs.log, 'final_observation': sim.observe('self'),
               'checks': checks, 'result': 'PASS' if all(checks.values()) else 'FAIL'}
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps(receipt, ensure_ascii=False, indent=2, default=str) + '\n',
                      encoding='utf-8')
    print(json.dumps({'result': receipt['result'], 'checks': checks,
                      'path': str(OUTPUT.relative_to(ROOT))}, ensure_ascii=False))
    return 0 if receipt['result'] == 'PASS' else 1


if __name__ == '__main__':
    raise SystemExit(run())
