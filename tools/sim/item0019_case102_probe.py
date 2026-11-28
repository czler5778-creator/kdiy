"""Source-bound ITEM-0019 behavior probe for one action/promotion sentence."""
import hashlib
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from facts import CardFacts  # noqa: E402
from interface import Simulator  # noqa: E402
from match_session import SimulationSession  # noqa: E402
from semantic_ir import validate  # noqa: E402

CARD = '102_grenadier'
VETERAN = '102_grenadier_vet'
TEXT = '行动后，升为老兵。'
MANIFEST = ROOT / 'artifacts/sim/item0019-scope-v218-lib769118ba/manifest.json'
OUTPUT = ROOT / 'artifacts/sim/item0019-scope-v218-lib769118ba/case-102-grenadier.json'


def run():
    manifest_bytes = MANIFEST.read_bytes()
    manifest = json.loads(manifest_bytes)
    assert manifest['schema_version'] == 4 and manifest['game_version'] == 218
    card = next(row for row in manifest['cards'] if row['card_id'] == CARD)
    sentence = next(row for row in manifest['sentences'] if row['id'] == CARD + ':sentence:1')
    assert sentence['text'] == TEXT and sentence['span'] == [0, len(TEXT)]
    assert any(row['kind'] == 'BecomesVeteran' and row['target'] == VETERAN
               for row in card['relations'])
    facts = CardFacts()
    assert facts.get(CARD)['effect'] == TEXT
    semantic_contract = {
        'schema_version': 1, 'card_id': CARD, 'card_version': '218',
        'rules_version': 'rules-218',
        'source': {'clause': TEXT, 'start': 0, 'end': len(TEXT)},
        'trigger': {'event': 'action_completed', 'priority': 10,
                    'count_scope': 'unlimited', 'snapshot': 'event_after'},
        'effect': {'op': 'promote', 'target': {'ref': 'source', 'kind': 'unit'},
                   'veteran_card_id': VETERAN},
    }
    assert validate(semantic_contract, card_text=TEXT, card_id=CARD,
                    card_version='218', rules_version='rules-218',
                    promotion_links={CARD: VETERAN}) == semantic_contract

    specification = {'active': 'self', 'self': {'support': [CARD], 'cp': 5,
                                               'deck': ['production_order'] * 3},
                     'opp': {'cp': 5, 'deck': ['production_order'] * 3}}
    sim = Simulator(facts).session(specification, seed=11)
    instance = sim.gs.players['self'].support[0].inst
    move = {'kind': 'move', 'inst': instance, 'zone': 'frontline', 'index': 0}
    assert move in sim.legal_actions('self')
    before = sim.observe('self')
    result = sim.execute('self', move)
    assert result['ok'], result
    assert sim.gs.players['self'].frontline[0].card_id == VETERAN
    assert sum(row[0] == 'promote' for row in sim.gs.log) == 1
    after = sim.observe('self')
    assert after != before
    replay_data = json.loads(json.dumps(sim.export_replay(), ensure_ascii=False))
    replay = SimulationSession.replay(replay_data, facts=facts)
    assert all(replay.observe(view) == sim.observe(view) for view in ('self', 'opp'))
    assert replay.history == sim.history

    stable = sim.observe('self')
    history_count = len(sim.history)
    repeated = sim.execute('self', move)
    assert not repeated['ok'] and sim.observe('self') == stable
    assert len(sim.history) == history_count

    no_cp_spec = json.loads(json.dumps(specification))
    no_cp_spec['self']['cp'] = 0
    no_cp = Simulator(facts).session(no_cp_spec, seed=11)
    no_cp_before = no_cp.observe('self')
    no_cp_instance = no_cp.gs.players['self'].support[0].inst
    no_cp_move = {**move, 'inst': no_cp_instance}
    assert no_cp_move not in no_cp.legal_actions('self')
    insufficient = no_cp.execute('self', no_cp_move)
    assert not insufficient['ok'] and no_cp.observe('self') == no_cp_before
    assert no_cp.history == []

    evidence = {
        'item': 'ITEM-0019', 'card_id': CARD, 'sentence_id': sentence['id'],
        'scope': 'one source-bound sentence and veteran relation; whole-card coverage remains open',
        'manifest_sha256': hashlib.sha256(manifest_bytes).hexdigest(),
        'inputs_sha256': manifest['inputs_sha256'],
        'source_text': TEXT, 'source_span': sentence['span'],
        'semantic_contract': semantic_contract,
        'initial_scenario': specification, 'request': move,
        'expected': {'trigger': 'action_completed', 'result_card_id': VETERAN,
                     'promotion_count': 1, 'second_move': 'reject_zero_commit',
                     'zero_cp_move': 'reject_zero_commit'},
        'actual': {'first_move_ok': result['ok'], 'result_card_id': VETERAN,
                   'promotion_count': 1, 'typed_contract_valid': True,
                   'replay_both_views_equal': True,
                   'second_move_ok': repeated['ok'], 'zero_cp_move_ok': insufficient['ok'],
                   'rejected_requests_zero_commit': True,
                   'first_result': result, 'repeat_result': repeated,
                   'zero_cp_result': insufficient,
                   'self_observation_before': before, 'self_observation_after': after,
                   'zero_cp_observation': no_cp_before,
                   'replay': replay_data},
        'status': 'simulator_behavior_verified_on_frozen_218; not_official_client_calibration',
    }
    OUTPUT.write_text(json.dumps(evidence, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    return evidence


if __name__ == '__main__':
    print(json.dumps(run(), ensure_ascii=False, indent=2))
