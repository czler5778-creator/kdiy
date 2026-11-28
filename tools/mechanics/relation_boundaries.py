"""Source-bound relation queries. References never imply unconditional acquisition.

This sidecar preserves the existing versioned library and does not execute effects.
Reviewed local clauses are guarded by exact official-v218 English text.
"""
import argparse
import hashlib
import json
from pathlib import Path
from library import ART, ROOT, load, write

REVIEWED = {
    'production_order': {
        'text': 'Choose One - add a B-24D OR a B-24J to your hand.',
        'recipient': 'self', 'destination': 'hand', 'operation': 'choose_then_add',
        'constraint': 'Choose exactly one named alternative; hand entry is not deployment.',
    },
    '108_panzergrenadier': {
        'text': 'Deployment: Convert target enemy unit with cost 4 or less into ROUTED TROOPS, then Retreat it.',
        'recipient': 'enemy_target', 'destination': 'unknown_after_retreat',
        'operation': 'convert_then_retreat',
        'constraint': 'Enemy target with cost <=4; no friendly acquisition is stated; inheritance and retreat destination remain unverified here.',
    },
    'jagdpanzer_iv': {
        'text': 'When you attack and destroy an enemy unit, Convert a random card in the enemy hand into PRODUCTION.',
        'recipient': 'enemy', 'destination': 'enemy_hand', 'operation': 'convert',
        'constraint': 'Requires attack and destruction of an enemy unit; random enemy-hand target, not friendly resource generation.',
    },
    'happy_time': {
        'text': 'Choose 1 of 3 cards in the enemy hand. Copy it, then Convert both into PLAN.',
        'recipient': 'mixed_or_unverified', 'destination': 'unknown',
        'operation': 'choose_copy_then_convert_both',
        'constraint': 'Both original and copy are converted; copy location, inherited state, and candidate sampling are not established by this clause.',
    },
    'night_raid': {
        'text': 'Copy random order from enemy deck. Add a No. 10 COMMANDO to support line.',
        'recipient': 'unverified', 'destination': 'support_line',
        'operation': 'copy_order_and_add_named_unit',
        'constraint': 'Named relationship refers to the added unit, not the copied order; add does not establish a Deployment trigger or full-area behavior.',
    },
}

def construct(library=None):
    library = load() if library is None else library
    import domain as _domain_rb
    assert library['game_version']==_domain_rb.PINS['game_version'], 'Unsupported card version'  # 219 迁移
    for card_id, fact in REVIEWED.items():
        assert library['cards'][card_id]['text']['en-EN'] == fact['text'], card_id
    rows = []
    for relation in library['relations']:
        card = library['cards'][relation['card_id']]
        fact = REVIEWED.get(card['id']) if relation['kind'] == 'can_create' else None
        rows.append(dict(relation,
            evidence_level='official_attribute' if relation['kind'] != 'can_create' else 'official_reference',
            source_text=card['text'], source_attributes=card['attributes'],
            recipient=fact['recipient'] if fact else 'unknown',
            destination=fact['destination'] if fact else 'unknown',
            local_clause=fact, semantic_verified=False,
            acquisition_guaranteed=False, deployment_guaranteed=False,
            state_inheritance='unknown',
            boundary='Versioned relationship only; VeteranOf is a reverse reference. No unconditional acquisition, controller, zone, trigger, copy-state or promotion-state contract is implied.'))
    return dict(game_version=218, library_version=library['library_version'],
        input_sha256=library['input_sha256'], module_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        complete_combat_semantics=False, relations=rows,
        counts=dict(relations=len(rows), reviewed_local_clauses=sum(r['local_clause'] is not None for r in rows),
                    semantic_verified=0, guaranteed_acquisitions=0))

def query(card_id):
    data=construct()
    if card_id not in load()['cards']:
        return dict(status='unknown', reason='UNKNOWN_CARD', game_version=218)
    return dict(status='indexed_not_interpreted', game_version=218,
                library_version=data['library_version'], complete_combat_semantics=False,
                relations=[r for r in data['relations'] if r['card_id']==card_id])

def verify():
    data=construct(); original=load()['relations']; rows=data['relations']
    assert len(rows)==len(original)==391
    assert [{k:r[k] for k in ('card_id','kind','target')} for r in rows]==original
    assert all(not r['semantic_verified'] and not r['acquisition_guaranteed'] and
               not r['deployment_guaranteed'] and r['state_inheritance']=='unknown' for r in rows)
    assert all(r['destination']=='unknown' for r in rows if r['kind']!='can_create')
    cases={}
    for cid in ('production_order','108_panzergrenadier','jagdpanzer_iv','happy_time','night_raid','102nd_rifles','no-such-card'):
        cases[cid]=query(cid)
    prod=cases['production_order']['relations']
    assert {r['target'] for r in prod}=={'b24d','b24j'}
    assert all(r['destination']=='hand' and not r['deployment_guaranteed'] for r in prod)
    assert cases['108_panzergrenadier']['relations'][0]['recipient']=='enemy_target'
    assert cases['jagdpanzer_iv']['relations'][0]['destination']=='enemy_hand'
    assert cases['happy_time']['relations'][0]['destination']=='unknown'
    assert cases['night_raid']['relations'][0]['destination']=='support_line'
    rifles=cases['102nd_rifles']['relations']
    assert any(r['target']=='the_hammer' and r['local_clause'] is None and r['recipient']=='unknown' for r in rifles)
    assert cases['no-such-card']['status']=='unknown'
    for mutation in ('text','version'):
        changed=json.loads(json.dumps(load()))
        if mutation=='text': changed['cards']['production_order']['text']['en-EN']='Add both units to frontline.'
        else: changed['game_version']=999  # 219 迁移：用不存在的版本验证拒绝（219 现在是当前版本）
        try: construct(changed)
        except AssertionError: pass
        else: raise AssertionError('Changed source/version was accepted')
    write(ART/'relation-boundaries-v218.json',data)
    write(ART/'relation-boundaries-verification.json',dict(result='PASS',counts=data['counts'],
        library_version=data['library_version'], cases=cases, case_count=len(cases),
        scope='Reference coverage and guarded local clauses only; not a battle or inheritance verification.',
        full_semantics_verified=False, source_drift_rejected=True, version_drift_rejected=True))
    print(json.dumps(dict(result='PASS',counts=data['counts'],cases=len(cases))))

if __name__=='__main__':
    parser=argparse.ArgumentParser(); parser.add_argument('command',choices=['verify','card']); parser.add_argument('key',nargs='?')
    args=parser.parse_args()
    if args.command=='verify': verify()
    else:
        result=query(args.key); print(json.dumps(result,ensure_ascii=False,indent=2))
        if result['status']=='unknown': raise SystemExit(2)
