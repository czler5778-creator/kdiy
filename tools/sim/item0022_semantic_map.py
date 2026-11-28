"""Source-bound semantic map. Compiler hits never confer semantic coverage."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path

from item0019_scope_manifest import build as inventory
from semantic_ir import access_contract, validate
from run_suites import source_hash

ROOT = Path(__file__).resolve().parents[2]
OUTPUT = ROOT / 'artifacts/sim/item0022-20261013'

# Authored from the frozen official card text; not inferred from regex matches.
PROMOTED = {
    '12th_guards_mechanised_vet': ('12th_guards_mechanised', '升为老兵时，抽 2 张牌。', 'draw', 2),
    '7th_brigade_vet': ('7th_brigade', '升为老兵时，抽 2 张牌。', 'draw', 2),
    '64_panzergrenadier_vet': ('64_panzergrenadier', '升为老兵时，获得 2 个指挥点。', 'cp', 2),
    '7_schtzen_vet': ('7_schtzen', '升为老兵时，对敌方总部造成 3 点伤害。', 'damage', 3),
}


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def definition(card_id, sentence):
    base, text, operation, number = PROMOTED[card_id]
    if sentence['text'] != text:
        raise ValueError('official text differs: ' + card_id)
    effect = {'op': operation, 'target': {'ref': 'controller', 'kind': 'player'},
              'value': {'op': 'literal', 'value': number}}
    if operation == 'cp':
        effect.update(op='modify', stat='cp', duration={'kind': 'instant'})
    elif operation == 'damage':
        effect['target'] = {'ref': 'query', 'kind': 'hq', 'side': 'enemy', 'zone': 'support'}
    contract = {'schema_version': 1, 'card_id': card_id, 'card_version': '218',
                'rules_version': 'rules-218',
                'source': {'clause': text, 'start': sentence['span'][0], 'end': sentence['span'][1]},
                'trigger': {'event': 'promoted', 'priority': 10, 'count_scope': 'unlimited',
                            'snapshot': 'event_after'}, 'effect': effect}
    # Validate against the WHOLE card text in build_map, not a truncated sentence.
    return base, contract


def build_map(manifest=None, receipt=None):
    manifest = inventory() if manifest is None else manifest
    cards = {row['card_id']: row for row in manifest['cards']}
    if len(cards) != len(manifest['cards']) or len(cards) != 1646:
        raise ValueError('official card denominator must be 1646 unique IDs')
    library = json.loads((ROOT / 'data/mechanics/library-v218.json').read_text(encoding='utf-8'))
    if manifest['game_version'] != 218 or manifest['inputs_sha256']['data/mechanics/library-v218.json'] != sha(ROOT / 'data/mechanics/library-v218.json'):
        raise ValueError('source/version mismatch')
    sentences = {row['id']: row for row in manifest['sentences']}
    if len(sentences) != len(manifest['sentences']):
        raise ValueError('duplicate sentence IDs')
    definitions = {}
    for cid in PROMOTED:
        sentence = sentences[cid + ':sentence:1']
        base, contract = definition(cid, sentence)
        if not any(r['kind'] == 'BecomesVeteran' and r['target'] == cid for r in cards[base]['relations']):
            raise ValueError('missing official promotion link: ' + cid)
        text = library['cards'][cid]['text']['zh-Hans']
        validate(contract, card_text=text, card_id=cid, card_version='218',
                 rules_version='rules-218', promotion_links={base: cid})
        definitions[sentence['id']] = contract
    rows = []
    for cid in sorted(cards):
        card = cards[cid]
        # This is a lifecycle partition, NOT an inferred effect or trigger.
        family = ('promoted_explicit' if cid in PROMOTED else
                  card['type'] if card['type'] in ('order', 'countermeasure') else 'unit_lifecycle')
        mapped = []
        for sid in card['sentence_ids']:
            sentence = sentences[sid]
            contract = definitions.get(sid)
            mapped.append({'id': sid, 'source_text': sentence['text'], 'source_span': sentence['span'],
                           'definition': contract,
                           'analysis': 'authored' if contract else 'unknown',
                           'implementation': 'existing_promoted_event_consumer' if contract else 'unaudited',
                           'validation': 'missing_current_receipt',
                           'runtime_entry': 'Promotion.promote -> Actions.drain_events -> PromotedEffectRule.apply' if contract else None,
                           'state_access': access_contract(contract) if contract else None,
                           'ordering_priority_verified': False,
                           'typed_ir_executed_by_runtime': False,
                           'candidate_fragments': sentence['fragment_ids']})
        rows.append({'card_id': cid, 'primary_family': family, 'source_raw_sha256': card['source_raw_sha256'],
                     'modes': card['modes'], 'type': card['type'], 'sentences': mapped,
                     'attributes': card['attributes'], 'relations': card['relations'],
                     'mechanism_bindings': card['mechanism_bindings'],
                     'empty_text': not card['sentence_ids'],
                     'no_additional_effect_verified': False,
                     'whole_card_verified': False,
                     'owner': 'Codex', 'continuation': 'ITEM-0022-PLAN'})
    counts = {'cards': len(rows), 'sentences': len(sentences), 'authored_definitions': len(definitions),
              'unknown_sentences': len(sentences) - len(definitions), 'whole_cards_verified': 0,
              'empty_text_cards_unverified': sum(r['empty_text'] for r in rows),
              'attributes_unverified': sum(len(r['attributes']) for r in rows),
              'relations_unverified': sum(len(r['relations']) for r in rows),
              'families': dict(sorted(Counter(r['primary_family'] for r in rows).items()))}
    result = {'schema': 1, 'item': 'ITEM-0022', 'version': 218,
            'inputs_sha256': manifest['inputs_sha256'], 'counts': counts,
            'cards': rows, 'candidate_clauses': manifest['candidate_clauses'],
            'limits': ['Lifecycle families do not prove effect families for unaudited cards.',
                       'Candidate fragments and mechanism text bindings are lexical hints only.',
                       'Typed IR describes a contract; existing event consumers execute the effect.',
                       'No whole-card or all-card acceptance is claimed.']}
    if receipt is not None:
        if receipt.get('inputs_sha256') != result['inputs_sha256'] or receipt.get('sim_source_sha256') != source_hash(ROOT):
            raise ValueError('receipt source/version mismatch')
        if receipt.get('passed') is not True or set(receipt.get('cards', [])) != set(PROMOTED):
            raise ValueError('receipt incomplete')
        for cid in PROMOTED:
            positive = [c for c in receipt['cases'] if c['card_id'] == cid and 'owner' in c]
            boundary = [c for c in receipt['cases'] if c['card_id'] == cid and c.get('kind') == 'boundary']
            if len(positive) != 2 or {c['owner'] for c in positive} != {'self', 'opp'} or len(boundary) != 1:
                raise ValueError('missing per-card cases: ' + cid)
            if any(c['source_text'] != PROMOTED[cid][1] or not c.get('replay_equal') or
                   c['negative_repeat']['ok'] is not False or c['direct_deploy']['promoted_triggers'] != []
                   for c in positive):
                raise ValueError('case expectations not met: ' + cid)
        for row in result['cards']:
            for sentence in row['sentences']:
                if sentence['definition']:
                    sentence['validation'] = 'scoped_positive_negative_boundary_replay'
                    sentence['evidence'] = 'promoted-receipt.json#' + row['card_id']
        counts['scoped_validated_sentences'] = 4
    else:
        counts['scoped_validated_sentences'] = 0
    return result


def write(output=OUTPUT, receipt=None):
    value = build_map(receipt=receipt)
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    (output / 'semantic-map.json').write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    return value


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', type=Path, default=OUTPUT)
    parser.add_argument('--receipt', type=Path)
    args = parser.parse_args()
    receipt = json.loads(args.receipt.read_text(encoding='utf-8')) if args.receipt else None
    print(json.dumps(write(args.output, receipt)['counts'], ensure_ascii=False, indent=2))
