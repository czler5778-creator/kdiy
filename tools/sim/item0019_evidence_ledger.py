"""Validate scoped sentence evidence and rebuild the ITEM-0019 overlay ledger."""
import hashlib
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from semantic_ir import validate  # noqa: E402

BASE = ROOT / 'artifacts/sim/item0019-scope-v218-lib769118ba'
MANIFEST = BASE / 'manifest.json'
CASE102 = BASE / 'case-102-grenadier.json'
PROMOTED = BASE / 'promoted-test/promotion-traces.json'
OUTPUT = BASE / 'semantic-evidence-ledger.json'


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def run():
    manifest = read(MANIFEST)
    sentences = {row['id']: row for row in manifest['sentences']}
    cards = {row['card_id']: row for row in manifest['cards']}
    case = read(CASE102)
    assert case['manifest_sha256'] == digest(MANIFEST)
    assert case['source_text'] == sentences[case['sentence_id']]['text']
    assert case['actual']['typed_contract_valid']
    assert case['actual']['first_move_ok'] and case['actual']['promotion_count'] == 1
    assert case['actual']['replay_both_views_equal'] and case['actual']['rejected_requests_zero_commit']
    assert case['actual']['second_move_ok'] is False and case['actual']['zero_cp_move_ok'] is False

    vet = '12th_guards_mechanised_vet'
    base = '12th_guards_mechanised'
    sentence_id = vet + ':sentence:1'
    sentence = sentences[sentence_id]
    assert sentence['text'] == '升为老兵时，抽 2 张牌。'
    assert any(row['kind'] == 'BecomesVeteran' and row['target'] == vet
               for row in cards[base]['relations'])
    contract = {'schema_version': 1, 'card_id': vet, 'card_version': '218',
                'rules_version': 'rules-218',
                'source': {'clause': sentence['text'], 'start': sentence['span'][0],
                           'end': sentence['span'][1]},
                'trigger': {'event': 'promoted', 'priority': 10,
                            'count_scope': 'unlimited', 'snapshot': 'event_after'},
                'effect': {'op': 'draw', 'target': {'ref': 'controller', 'kind': 'player'},
                           'value': {'op': 'literal', 'value': 2}}}
    assert validate(contract, card_text=sentence['text'], card_id=vet,
                    card_version='218', rules_version='rules-218',
                    promotion_links={base: vet}) == contract
    trace = read(PROMOTED)
    both = [row for row in trace['cases'] if row['base_card_id'] == base
            and row.get('expected_template') == 'draw']
    assert {row['owner'] for row in both} == {'self', 'opp'} and len(both) == 2
    for row in both:
        owner = row['owner']
        assert row['promotion_result']['ok']
        assert row['effect_result']['ok']
        assert len(row['effect_result']['drawn']) == 2
        assert len(row['observed_after'][owner]['hand']) == 2
        assert len(row['observed_after'][owner]['deck']) == 4
    boundary = [row for row in trace['cases'] if row['base_card_id'] == base
                and row.get('decision', '').startswith('one draw succeeded')]
    assert len(boundary) == 1
    assert len(boundary[0]['effect_result']['drawn']) == 1
    assert len(boundary[0]['observed_after']['self']['hand']) == 9
    assert len(boundary[0]['observed_after']['self']['discard']) == 1

    rows = [
        {'sentence_id': case['sentence_id'], 'card_id': case['card_id'],
         'scope': 'action-completed promotion; positive, zero-CP, repeat and two-view replay',
         'case_file': CASE102.relative_to(ROOT).as_posix(), 'case_sha256': digest(CASE102),
         'typed_contract': case['semantic_contract'],
         'runtime_contract': 'existing simulator action path; typed IR validated separately'},
        {'sentence_id': sentence_id, 'card_id': vet,
         'scope': 'promoted draw-two; both owners and hand-limit boundary',
         'case_file': PROMOTED.relative_to(ROOT).as_posix(), 'case_sha256': digest(PROMOTED),
         'typed_contract': contract,
         'runtime_contract': 'existing promoted effect path; typed IR validated separately'},
    ]
    extra_cases = (
        ('64_panzergrenadier', '64_panzergrenadier_vet',
         '升为老兵时，获得 2 个指挥点。', 'grant_cp',
         {'op': 'modify', 'target': {'ref': 'controller', 'kind': 'player'},
          'stat': 'cp', 'value': {'op': 'literal', 'value': 2},
          'duration': {'kind': 'instant'}}),
        ('7_schtzen', '7_schtzen_vet',
         '升为老兵时，对敌方总部造成 3 点伤害。', 'damage_hq',
         {'op': 'damage', 'target': {'ref': 'query', 'kind': 'hq',
                                     'side': 'enemy', 'zone': 'support'},
          'value': {'op': 'literal', 'value': 3}}),
        ('7th_brigade', '7th_brigade_vet',
         '升为老兵时，抽 2 张牌。', 'draw',
         {'op': 'draw', 'target': {'ref': 'controller', 'kind': 'player'},
          'value': {'op': 'literal', 'value': 2}}),
    )
    for base_card, veteran_card, source_text, template, effect in extra_cases:
        source_sentence_id = veteran_card + ':sentence:1'
        source_sentence = sentences[source_sentence_id]
        assert source_sentence['text'] == source_text
        assert any(rel['kind'] == 'BecomesVeteran' and rel['target'] == veteran_card
                   for rel in cards[base_card]['relations'])
        definition = {'schema_version': 1, 'card_id': veteran_card, 'card_version': '218',
                      'rules_version': 'rules-218',
                      'source': {'clause': source_text, 'start': source_sentence['span'][0],
                                 'end': source_sentence['span'][1]},
                      'trigger': {'event': 'promoted', 'priority': 10,
                                  'count_scope': 'unlimited', 'snapshot': 'event_after'},
                      'effect': effect}
        assert validate(definition, card_text=source_text, card_id=veteran_card,
                        card_version='218', rules_version='rules-218',
                        promotion_links={base_card: veteran_card}) == definition
        actual_cases = [row for row in trace['cases'] if row['base_card_id'] == base_card
                        and row.get('expected_template') == template]
        assert len(actual_cases) == 2 and {row['owner'] for row in actual_cases} == {'self', 'opp'}
        for actual_case in actual_cases:
            owner = actual_case['owner']
            enemy = 'opp' if owner == 'self' else 'self'
            assert actual_case['promotion_result']['ok'] and actual_case['effect_result']['ok']
            if template == 'grant_cp':
                assert actual_case['initial'][owner]['cp'] == 3
                assert actual_case['observed_after'][owner]['cp'] == 5
                assert actual_case['observed_after'][enemy]['cp'] == 3
            elif template == 'draw':
                assert len(actual_case['effect_result']['drawn']) == 2
                assert len(actual_case['observed_after'][owner]['hand']) == 2
                assert len(actual_case['observed_after'][owner]['deck']) == 4
            else:
                assert actual_case['initial'][enemy]['hq'] == 20
                assert actual_case['observed_after'][enemy]['hq'] == 17
                assert actual_case['observed_after'][owner]['hq'] == 20
        scope = {'grant_cp': 'promoted +2 controller CP; both owners',
                 'damage_hq': 'promoted 3 damage to enemy HQ; both owners',
                 'draw': 'promoted draw-two; both owners'}[template]
        rows.append({'sentence_id': source_sentence_id, 'card_id': veteran_card,
                     'scope': scope,
                     'case_file': PROMOTED.relative_to(ROOT).as_posix(),
                     'case_sha256': digest(PROMOTED), 'typed_contract': definition,
                     'runtime_contract': 'existing promoted effect path; typed IR validated separately'})
    assert len({row['sentence_id'] for row in rows}) == len(rows)
    assert all(row['sentence_id'] in sentences for row in rows)
    ledger = {'item': 'ITEM-0019', 'game_version': 218,
              'manifest_sha256': digest(MANIFEST), 'input_sha256': manifest['inputs_sha256'],
              'counts': {'source_sentences': len(sentences),
                         'scoped_simulator_evidence_sentences': len(rows),
                         'other_sentences_not_yet_audited': len(sentences) - len(rows),
                         'whole_cards_complete': 0},
              'verified_sentence_rows': rows,
              'limits': ['These are scoped simulator cases, not official client calibration.',
                         'Typed IR documents are independently validated; runtime does not consume them.',
                         'Whole-card attributes, interactions and remaining sentences are open.']}
    OUTPUT.write_text(json.dumps(ledger, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    return ledger


if __name__ == '__main__':
    print(json.dumps(run()['counts'], ensure_ascii=False, indent=2))
