"""Rebuild the ITEM-0019 versioned inventory without claiming semantic completion."""
import argparse
import hashlib
import json
import pathlib
import re
import sqlite3
import sys
from collections import Counter, defaultdict
from contextlib import closing

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'tools' / 'sim'))
import effect_lang  # noqa: E402

PROFILE = ROOT / 'data/rules/kards-v218.json'
LIBRARY = ROOT / 'data/mechanics/library-v218.json'
OUTPUT = ROOT / 'artifacts/sim/item0019-scope-v218'
ARCHIVED_V218_DATABASE = (ROOT / 'artifacts/archive/2026-11-25-kdiy-data-retire'
                          / 'data/cards/official-e3a425ebbb36040880c038f7378d09d7819eb72d1b6f2c6d85558663947397ed.sqlite3')
CLIENT_CANCELLED_TOPIC = 'U013'
CLIENT_CANCELLED_BASIS = 'docs/tasks/2026-10-07-撤销客户端验收与用户官方报告口径.md'


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load(path):
    return json.loads(path.read_text(encoding='utf-8'))


def text_spans(text, start=0, delimiters='。；'):
    """Return non-empty source spans, excluding separators inside quoted text."""
    pairs = {'「': '」', '“': '”', '（': '）', '(': ')'}
    stack, spans, left = [], [], start
    for pos in range(start, len(text)):
        char = text[pos]
        if char in pairs:
            stack.append(pairs[char])
        elif stack and char == stack[-1]:
            stack.pop()
        elif not stack and char in delimiters:
            spans.append((left, pos + 1))
            left = pos + 1
    if left < len(text):
        spans.append((left, len(text)))
    out = []
    for left, right in spans:
        part = text[left:right]
        if part.strip():
            leading = len(part) - len(part.lstrip())
            trailing = len(part) - len(part.rstrip())
            out.append((left + leading, right - trailing))
    return out


def assert_partition(text, spans, left=0, right=None):
    right = len(text) if right is None else right
    seen = [0] * (right - left)
    for start, end in spans:
        assert left <= start < end <= right
        for index in range(start, end):
            seen[index - left] += 1
    assert all(count == 1 for char, count in zip(text[left:right], seen) if not char.isspace())
    assert all(count <= 1 for count in seen)


def build(profile_path=PROFILE, library_path=LIBRARY):
    profile_path = profile_path.resolve()
    library_path = library_path.resolve()
    profile = load(profile_path)
    library = load(library_path)
    assert profile['game_version'] == library['game_version']
    assert library['profile_sha256'] == digest(profile_path)
    catalog_path = ROOT / library['input_database']
    if not catalog_path.exists() and profile['game_version'] == 218:
        # Historical v218 evidence was retired from the active data root. The
        # original bytes remain in the archive and are still checked below.
        catalog_path = ARCHIVED_V218_DATABASE
    assert library['input_sha256'] == profile['catalog_sha256'] == digest(catalog_path)
    ids = sorted(profile['cards'])
    assert set(ids) == set(library['cards'])
    if profile['game_version'] == 218:
        assert len(ids) == 1646
    with closing(sqlite3.connect(f'file:{catalog_path.as_posix()}?mode=ro', uri=True)) as database:
        source_rows = {card_id: json.loads(raw_json)['json']
                       for card_id, raw_json in database.execute('SELECT card_id, raw_json FROM cards')}
    assert set(source_rows) == set(ids)
    for card_id in ids:
        assert library['cards'][card_id]['raw'] == source_rows[card_id], card_id
    relations = defaultdict(list)
    for relation in library['relations']:
        assert relation['card_id'] in ids
        assert relation['target'] in ids, relation
        relations[relation['card_id']].append(relation)
    bindings = defaultdict(list)
    for binding in library['bindings']:
        assert binding['card_id'] in ids
        bindings[binding['card_id']].append(binding)
    cards, clauses, fragments = [], [], []
    modes = Counter()
    compile_states = Counter()
    fragment_templates = Counter()
    for card_id in ids:
        raw = library['cards'][card_id]
        p = profile['cards'][card_id]
        text = raw['text'].get('zh-Hans') or ''
        source = raw['raw']
        assert p['reserved'] == source.get('reserved'), card_id
        expected_relations = []
        for token in source.get('attributes') or []:
            for kind in ('BecomesVeteran', 'VeteranOf'):
                if token.startswith(kind + ':'):
                    expected_relations.append((kind, token.split(':', 1)[1]))
        expected_relations.extend(('can_create', target) for target in source.get('can_create') or [])
        actual_relations = [(r['kind'], r['target']) for r in relations[card_id]]
        assert sorted(actual_relations) == sorted(expected_relations), card_id
        fact = {'name': raw['name'].get('zh-Hans'), 'type': raw['type'],
                'faction': raw['nation'], 'cost': source.get('kredits'),
                'attack': source.get('attack'), 'defense': source.get('defense'),
                'operation_cost': source.get('operationCost')}
        is_collectible = p['collectible']
        assert type(is_collectible) is bool, card_id
        availability = {
            'standard': (None if is_collectible and p['reserved'] is None
                         else bool(is_collectible and p['reserved'] is False)),
            'classic': bool(is_collectible),
            'derived': not is_collectible,
        }
        modes.update(k for k, v in availability.items() if v)
        not_applicable = ['attack', 'defense', 'operation_cost'] if raw['type'] in ('order', 'countermeasure') else []
        optional_empty = ['effect_text'] if not text else []
        missing = []
        for field in ('name', 'type', 'faction', 'cost', 'attack', 'defense', 'operation_cost'):
            if fact[field] is None and field not in not_applicable:
                missing.append(field)
        if availability['standard'] is None:
            missing.append('standard_mode_eligibility')
        attrs = list(raw['attributes'] or [])
        rows, fragments_for_card = [], []
        sentence_spans = text_spans(text)
        assert_partition(text, sentence_spans)
        for index, (left, right) in enumerate(sentence_spans, 1):
            sentence = text[left:right]
            clause_id = f'{card_id}:sentence:{index}'
            rows.append(clause_id)
            fragment_ids = []
            part_spans = []
            for part_index, (part_left, part_right) in enumerate(text_spans(text, left, '，,'), 1):
                if part_left >= right:
                    break
                if part_right > right:
                    part_right = right
                if part_left >= part_right:
                    continue
                part_spans.append((part_left, part_right))
                fragment_id = f'{card_id}:sentence:{index}:part:{part_index}'
                fragment_ids.append(fragment_id)
                fragments_for_card.append(fragment_id)
                part_text = text[part_left:part_right]
                templates = sorted({compiled['name'] for compiled in effect_lang.compile_all(part_text)
                                    if compiled['name'] != 'choice'})
                fragment_templates['matched' if templates else 'unmatched'] += 1
                fragments.append({'id': fragment_id, 'sentence_id': clause_id, 'card_id': card_id,
                                  'text': part_text, 'span': [part_left, part_right],
                                  'boundary': 'comma_lexical_candidate_only',
                                  'template_candidates': templates,
                                  'template_evidence': 'isolated_fragment_pattern_match_only',
                                  'semantic_status': 'unverified', 'owner': 'ITEM-0022',
                                  'next_action': 'review condition, trigger, action, scope and ordering against source',
                                  'case_owner': 'ITEM-0028',
                                  'evidence_goal': 'typed semantic node and independent positive/negative/boundary case'})
            assert_partition(text, part_spans, left, right)
            clauses.append({
                'id': clause_id, 'card_id': card_id, 'text': sentence,
                'span': [left, right], 'fragment_ids': fragment_ids,
                'boundary': 'lexical_sentence_only; semantic_subclauses_unverified',
                'semantic_status': 'unverified', 'implementation_status': 'unverified',
                'semantic_owner': 'ITEM-0022', 'case_owner': 'ITEM-0028',
                'next_action': 'resolve all candidate fragments and any cross-fragment dependencies',
                'evidence_goal': 'complete sentence semantics and executable cases',
                'source': 'data/mechanics/library-v218.json:cards.text.zh-Hans',
            })
        if not text:
            compile_state = 'no_effect_text'
        else:
            compiled = effect_lang.compile_all(text)
            if not compiled or all(c['name'] == 'choice' and not c.get('branches') for c in compiled):
                compile_state = 'unmatched'
            elif effect_lang.semantics_complete(text, fact['type']):
                compile_state = 'compiled_candidate'
            else:
                compile_state = 'partial_trigger_unknown'
        compile_states[compile_state] += 1
        gaps = []
        if compile_state in ('unmatched', 'partial_trigger_unknown'):
            gaps.append({'kind': 'effect_compilation', 'state': compile_state,
                         'owner': 'ITEM-0022', 'next_action': 'derive every semantic subclause and implement its effect',
                         'case_owner': 'ITEM-0028',
                         'evidence_goal': 'source-bound clause contract plus positive, negative and boundary execution cases'})
        gaps.append({'kind': 'whole_card_semantics_and_cases', 'state': 'unverified',
                     'owner': 'ITEM-0022',
                     'next_action': 'review source text, printed attributes, card type and combined timing',
                     'case_owner': 'ITEM-0028',
                     'evidence_goal': 'per-card complete behavior and replay cases on the same version'})
        cards.append({
            'card_id': card_id, 'name': fact['name'], 'type': fact['type'],
            'source_raw_sha256': hashlib.sha256(json.dumps(source, ensure_ascii=False, sort_keys=True,
                                                          separators=(',', ':')).encode('utf-8')).hexdigest(),
            'modes': availability, 'missing_fields': missing,
            'not_applicable_fields': not_applicable, 'optional_empty_fields': optional_empty,
            'attributes': [{'token': a, 'semantic_status': 'unverified',
                            'owner': 'ITEM-0022', 'case_owner': 'ITEM-0028',
                            'next_action': 'bind printed attribute to rule semantics and runtime consumer',
                            'evidence_goal': 'source-bound behavior and boundary case'} for a in attrs],
            'relations': [{**r, 'semantic_status': 'unverified',
                           'owner': 'ITEM-0022', 'case_owner': 'ITEM-0028',
                           'next_action': 'verify generation or veteran lifecycle and exact source-to-target effect',
                           'evidence_goal': 'source-bound relation plus executable lifecycle case'} for r in relations[card_id]],
            'mechanism_bindings': [{'mechanism': b['mechanism'], 'kind': b['kind'],
                                    'semantic_verified': b['semantic_verified'],
                                    'owner': 'ITEM-0020', 'case_owner': 'ITEM-0028',
                                    'next_action': 'resolve rule basis and binding applicability',
                                    'evidence_goal': 'rule citation and executable mechanism case'} for b in bindings[card_id]],
            'sentence_ids': rows, 'candidate_clause_ids': fragments_for_card,
            'compile_state': compile_state, 'gaps': gaps,
            'whole_card_semantics': 'unverified', 'whole_card_case': 'missing',
        })
    assert sum(compile_states.values()) == len(ids)
    assert len(library['relations']) == sum(len(c['relations']) for c in cards)
    inputs = {str(path.relative_to(ROOT)).replace('\\', '/'): digest(path)
              for path in (profile_path, library_path, catalog_path, ROOT / 'tools/sim/effect_lang.py')}
    return {
        'schema_version': 4, 'item': 'ITEM-0019', 'game_version': profile['game_version'],
        'game_version_label': profile['game_version_label'],
        'catalog_version': profile['catalog_version'],
        'modes': ['standard', 'classic'], 'inputs_sha256': inputs,
        'cards': cards, 'sentences': clauses, 'candidate_clauses': fragments,
        'common_rules': [{'id': key, 'semantic_status': 'unverified', 'owner': 'ITEM-0020',
                          'case_owner': 'ITEM-0028',
                          'next_action': 'resolve complete rule and interaction semantics',
                          'evidence_goal': 'source-bound rule contract and positive/negative/boundary cases'}
                         for key in sorted(library['mechanisms'])],
        'unresolved': [{'id': row.get('id'), 'topic': row.get('topic'),
                        'open_items': list(row.get('open_items') or []),
                        'source_ids': list(row.get('evidence') or []),
                        'scope_status': ('historical_client_requirement_cancelled'
                                         if row.get('id') == CLIENT_CANCELLED_TOPIC else 'current_open'),
                        'scope_basis': (CLIENT_CANCELLED_BASIS if row.get('id') == CLIENT_CANCELLED_TOPIC
                                        else 'docs/工作项登记册.md:ITEM-0020'),
                        'owner': ('Codex' if row.get('id') == CLIENT_CANCELLED_TOPIC else 'ITEM-0020'),
                        'next_action': ('retain historical source without requiring client execution'
                                        if row.get('id') == CLIENT_CANCELLED_TOPIC else
                                        'resolve against frozen official rules and owner official reports'),
                        'case_owner': ('Codex' if row.get('id') == CLIENT_CANCELLED_TOPIC else 'ITEM-0028'),
                        'evidence_goal': ('scope cancellation record' if row.get('id') == CLIENT_CANCELLED_TOPIC else
                                          'source quotation, input state, action, expected events and executable case')}
                       for row in library['unresolved']],
        'counts': {'cards': len(cards), 'sentences': len(clauses),
                   'source_database_rows_verified': len(source_rows),
                   'candidate_clauses': len(fragments),
                   'candidate_fragments_by_template_match': dict(fragment_templates),
                   'attributes': sum(len(c['attributes']) for c in cards),
                   'relations': len(library['relations']), 'bindings': len(library['bindings']),
                   'common_rules': len(library['mechanisms']), 'unresolved': len(library['unresolved']),
                   'unresolved_open_questions': sum(len(r.get('open_items') or []) for r in library['unresolved']),
                   'unresolved_current': sum(r.get('id') != CLIENT_CANCELLED_TOPIC for r in library['unresolved']),
                   'unresolved_current_open_questions': sum(len(r.get('open_items') or [])
                                                            for r in library['unresolved']
                                                            if r.get('id') != CLIENT_CANCELLED_TOPIC),
                   'compile_gaps_routed': sum(any(g['kind'] == 'effect_compilation' for g in c['gaps']) for c in cards),
                   'whole_card_gaps_routed': sum(any(g['kind'] == 'whole_card_semantics_and_cases' for g in c['gaps']) for c in cards),
                   'modes': dict(modes), 'compile_states': dict(compile_states)},
        'limits': ['Sentence and comma fragment boundaries are lexical; every semantic subclause remains unverified.',
                   'Isolated-fragment template matches can misread conditions and quoted abilities; they are review hints only.',
                   'Compilation is only a candidate and does not prove execution or case coverage.',
                   'Mode eligibility follows the specified frozen profile; every version needs a separate manifest.'],
    }


def compare(previous, current):
    """Compare two frozen inventories; never silently carry coverage across versions."""
    old = {row['card_id']: row for row in previous['cards']}
    new = {row['card_id']: row for row in current['cards']}
    changed = []
    keys = ('name', 'type', 'modes', 'compile_state')
    old_sentences = {row['id']: row['text'] for row in previous['sentences']}
    new_sentences = {row['id']: row['text'] for row in current['sentences']}
    for card_id in sorted(old.keys() & new.keys()):
        fields = [key for key in keys if old[card_id].get(key) != new[card_id].get(key)]
        if [x['token'] for x in old[card_id]['attributes']] != [x['token'] for x in new[card_id]['attributes']]:
            fields.append('attribute_tokens')
        if [(x['kind'], x['target']) for x in old[card_id]['relations']] != [
                (x['kind'], x['target']) for x in new[card_id]['relations']]:
            fields.append('relation_targets')
        if [(x['mechanism'], x['kind']) for x in old[card_id]['mechanism_bindings']] != [
                (x['mechanism'], x['kind']) for x in new[card_id]['mechanism_bindings']]:
            fields.append('mechanism_bindings')
        old_text = ''.join(old_sentences.get(x, '') for x in old[card_id]['sentence_ids'])
        new_text = ''.join(new_sentences.get(x, '') for x in new[card_id]['sentence_ids'])
        if re.sub(r'\s+', '', old_text) != re.sub(r'\s+', '', new_text):
            fields.append('effect_text')
        if (old[card_id].get('source_raw_sha256') is not None
                and new[card_id].get('source_raw_sha256') is not None
                and old[card_id]['source_raw_sha256'] != new[card_id]['source_raw_sha256']):
            fields.append('source_raw')
        if fields:
            changed.append({'card_id': card_id, 'fields': fields})
    input_paths = sorted(set(previous['inputs_sha256']) | set(current['inputs_sha256']))
    changed_inputs = [path for path in input_paths
                      if previous['inputs_sha256'].get(path) != current['inputs_sha256'].get(path)]
    global_changes = [key for key in ('schema_version', 'game_version', 'game_version_label', 'modes')
                      if previous.get(key) != current.get(key)]
    if [r['id'] for r in previous['common_rules']] != [r['id'] for r in current['common_rules']]:
        global_changes.append('common_rule_ids')
    if [r['id'] for r in previous['unresolved']] != [r['id'] for r in current['unresolved']]:
        global_changes.append('unresolved_ids')
    return {'previous_version': previous['catalog_version'],
            'current_version': current['catalog_version'],
            'previous_inputs_sha256': previous['inputs_sha256'],
            'current_inputs_sha256': current['inputs_sha256'],
            'added': sorted(new.keys() - old.keys()),
            'removed': sorted(old.keys() - new.keys()), 'changed': changed,
            'unchanged_count': len(old.keys() & new.keys()) - len(changed),
            'changed_inputs': changed_inputs, 'global_changes': global_changes,
            'evidence_reuse_allowed': not (changed_inputs or global_changes or changed
                                           or old.keys() != new.keys()),
            'evidence_rule': 'Any changed input or card requires new semantic and case evidence; old proof is not inherited.'}


def review_queue(manifest):
    """Order source-bound lexical spans for semantic review without assigning semantics."""
    fragments = {row['id']: row for row in manifest['candidate_clauses']}
    rows = []
    for sentence in manifest['sentences']:
        parts = [fragments[ident] for ident in sentence['fragment_ids']]
        markers = [name for name, token in (
            ('conditional', '若'), ('alternative', '否则'), ('choice', '选择'),
            ('replacement', '改为'), ('duration', '直到'), ('repeat', '每当'))
            if token in sentence['text']]
        rank = (len(parts) - 1) * 10 + 5 * len(markers)
        rows.append({'sentence_id': sentence['id'], 'card_id': sentence['card_id'],
                     'text': sentence['text'], 'span': sentence['span'],
                     'candidate_fragment_ids': sentence['fragment_ids'],
                     'candidate_fragment_count': len(parts), 'lexical_markers': markers,
                     'review_rank': rank, 'semantic_status': 'unverified',
                     'next_action': 'Determine trigger, condition, action, ordering and cross-fragment dependencies from source',
                     'owner': 'ITEM-0022', 'case_owner': 'ITEM-0028'})
    rows.sort(key=lambda row: (-row['review_rank'], row['card_id'], row['sentence_id']))
    assert len(rows) == manifest['counts']['sentences']
    return {'item': 'ITEM-0019', 'game_version': manifest['game_version'],
            'inputs_sha256': manifest['inputs_sha256'],
            'status': 'lexical_review_queue_only',
            'counts': {'sentences': len(rows),
                       'multi_fragment': sum(row['candidate_fragment_count'] > 1 for row in rows),
                       'three_or_more_fragments': sum(row['candidate_fragment_count'] >= 3 for row in rows),
                       'with_markers': sum(bool(row['lexical_markers']) for row in rows)},
            'rows': rows}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--profile', type=pathlib.Path, default=PROFILE)
    parser.add_argument('--library', type=pathlib.Path, default=LIBRARY)
    parser.add_argument('--output', type=pathlib.Path, default=OUTPUT)
    parser.add_argument('--compare', type=pathlib.Path,
                        help='Previous manifest.json to compare against the rebuilt current inventory')
    args = parser.parse_args()
    args.output = args.output.resolve()
    old = load(args.compare) if args.compare else None
    if old is not None and (old['item'] != 'ITEM-0019' or old['schema_version'] not in (1, 2, 3, 4)):
        raise ValueError('Incompatible previous manifest')
    payload = build(args.profile, args.library)
    args.output.mkdir(parents=True, exist_ok=True)
    target = args.output / 'manifest.json'
    if target.exists():
        existing = load(target)
        if existing['catalog_version'] != payload['catalog_version'] or existing['inputs_sha256'] != payload['inputs_sha256']:
            raise ValueError('Output already contains a different frozen input; choose a new output directory')
    target.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    (args.output / 'review-queue.json').write_text(
        json.dumps(review_queue(payload), ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    verification = {'result': 'PASS', 'manifest': str(target.relative_to(ROOT)).replace('\\', '/'),
                    'manifest_sha256': digest(target), 'inputs_sha256': payload['inputs_sha256'],
                    'generator_sha256': digest(pathlib.Path(__file__)),
                    'counts': payload['counts'], 'limits': payload['limits']}
    (args.output / 'verification.json').write_text(json.dumps(verification, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    if old is not None:
        diff = compare(old, payload)
        (args.output / 'difference.json').write_text(json.dumps(diff, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        verification['difference'] = {'added': len(diff['added']), 'removed': len(diff['removed']),
                                      'changed': len(diff['changed']), 'unchanged': diff['unchanged_count'],
                                      'changed_inputs': diff['changed_inputs'],
                                      'global_changes': diff['global_changes'],
                                      'evidence_reuse_allowed': diff['evidence_reuse_allowed']}
        (args.output / 'verification.json').write_text(json.dumps(verification, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(verification, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
