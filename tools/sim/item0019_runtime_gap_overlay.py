"""Join the frozen 218 scope inventory to the current static execution receipt."""
import hashlib
import json
import pathlib
import sys
from collections import Counter

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from facts import CardFacts  # noqa: E402
from tools.mechanics.domain import PINS  # noqa: E402
from receipt_execution_coverage import audit  # noqa: E402

BASE = ROOT / 'artifacts/sim/item0019-scope-v218-lib769118ba'
MANIFEST = BASE / 'manifest.json'
LEDGER = BASE / 'semantic-evidence-ledger.json'
OUTPUT = BASE / 'runtime-gap-overlay.json'


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def runtime_digest():
    hash_obj = hashlib.sha256()
    for source in sorted((ROOT / 'tools/sim').glob('*.py')):
        hash_obj.update(source.name.encode('utf-8'))
        hash_obj.update(source.read_bytes())
    return hash_obj.hexdigest()


def build():
    manifest = json.loads(MANIFEST.read_text(encoding='utf-8'))
    ledger = json.loads(LEDGER.read_text(encoding='utf-8'))
    assert ledger['manifest_sha256'] == digest(MANIFEST)
    scoped = {row['card_id'] for row in ledger['verified_sentence_rows']}
    cards = {row['card_id']: row for row in manifest['cards']}
    sentences = {row['id']: row for row in manifest['sentences']}
    facts = CardFacts()
    assert set(cards) == set(facts.catalog.cards) and len(cards) == PINS['cards']
    for card_id, card in cards.items():
        manifest_text = ''.join(sentences[sid]['text'] for sid in card['sentence_ids'])
        fact_text = facts.get(card_id)['effect'] or ''
        assert ''.join(manifest_text.split()) == ''.join(fact_text.split()), card_id
    receipt = audit(facts)
    receipt_rows = {row['card_id']: row for row in receipt['rows']}
    assert len(receipt_rows) == len(receipt['rows']) == receipt['complete_cards']
    assert set(receipt_rows) <= set(cards)
    output_rows = []
    counts = Counter()
    for card_id, card in sorted(cards.items()):
        runtime_row = receipt_rows.get(card_id)
        state = runtime_row['state'] if runtime_row else None
        if state is None:
            bucket = 'no_static_receipt'
            next_action = ('Validate type and printed attributes in runnable cases' if not card['sentence_ids']
                           else 'Resolve complete printed text, implement missing effect and run cases')
        elif state in ('触发已归类但未接线', '触发未知') or state.startswith('缺接线（多触发'):
            bucket = 'missing_wiring'
            next_action = 'Implement the missing event dispatch or consumer; run positive, negative and boundary cases'
        elif state.startswith('有意拒绝'):
            bucket = 'deliberate_refusal'
            next_action = 'Resolve the named rule or implementation gap; keep fail-closed until behavior cases pass'
        else:
            bucket = 'static_wiring_candidate_only'
            next_action = 'Audit every printed clause and attribute; execute whole-card interaction cases'
        diagnostic = None
        if runtime_row and card['compile_state'] == 'unmatched':
            assert state in ('卡片规则已接线（授予）', '卡片规则已接线（逐卡）'), card_id
            diagnostic = 'specialized_raw_text_rule_outside_generic_compiler'
            next_action = ('Validate specialized raw-text rule against all printed clauses and '
                           'independent positive, negative and boundary cases')
            counts['specialized_rule_without_generic_compile'] += 1
        counts[bucket] += 1
        output_rows.append({
            'card_id': card_id, 'source_raw_sha256': card['source_raw_sha256'],
            'compile_state': card['compile_state'], 'static_receipt_state': state,
            'bucket': bucket, 'diagnostic': diagnostic,
            'scoped_sentence_case_exists': card_id in scoped,
            'whole_card_status': 'unverified', 'owner': 'ITEM-0022', 'case_owner': 'ITEM-0028',
            'next_action': next_action,
            'evidence_goal': 'source-bound expected state/events, actual replay, opposite and boundary paths',
        })
    assert sum(counts[bucket] for bucket in ('no_static_receipt', 'missing_wiring',
                                           'deliberate_refusal', 'static_wiring_candidate_only')) == len(cards)
    assert counts['missing_wiring'] == 421 and counts['deliberate_refusal'] == 25
    assert counts['specialized_rule_without_generic_compile'] == 11
    overlay = {
        'item': 'ITEM-0019', 'catalog_version': manifest['catalog_version'],
        'manifest_sha256': digest(MANIFEST), 'semantic_ledger_sha256': digest(LEDGER),
        'runtime_python_tree_sha256': runtime_digest(),
        'source_texts_matched': len(cards),
        'counts': {'cards': len(cards), 'static_receipt_cards': len(receipt_rows),
                   **dict(counts), 'scoped_sentence_case_cards': len(scoped),
                   'whole_cards_verified': 0},
        'limits': ['Static dispatch is not behavior execution or whole-card proof.',
                   'No static receipt is not necessarily a defect for a card with no printed effect.',
                   'Runtime code tree hash changes when any tools/sim Python source changes; regenerate overlay.'],
        'rows': output_rows,
    }
    OUTPUT.write_text(json.dumps(overlay, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    return overlay


if __name__ == '__main__':
    print(json.dumps(build()['counts'], ensure_ascii=False, indent=2))
