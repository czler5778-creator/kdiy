"""Read-only independent review of owner-attributed v218 reference provenance."""
import argparse
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CLAIM = ROOT / 'artifacts/item-0013/owner-reference-version-claim-20261127.json'
AUDIT = ROOT / 'artifacts/item-0015/owner-deck-audit.json'
RELEASE = ROOT / 'data/provenance/releases/4cfe9913c6ee529ed0afac28966252f34b6e3033a89c21b4f8978a0af860110b.json'
REPORT = ROOT / 'artifacts/item-0013/reference-v218-review-20261127.json'


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def review():
    claim, audit, release = read(CLAIM), read(AUDIT), read(RELEASE)
    refs = {}
    for ident in claim['reference_ids']:
        path = ROOT / 'data/provenance/references' / (ident + '.json')
        refs[ident] = {'path': path, 'record': read(path)}
    consumer = read(ROOT / 'data/provenance/consumer.json')
    checks = {
        'owner_claim_218_from_219': claim['current_game_version'] == consumer['game_version'] == 219
            and claim['claimed_historical_game_version'] == 218
            and claim['verification_level'] == 'owner_declared_not_independently_verified',
        'v218_release_content_addressed': release['game_version'] == 218 and digest(RELEASE) == RELEASE.stem,
        'eleven_unique_references': len(refs) == len(claim['reference_ids']) == len(audit['decks']) == 11,
        'old_audit_used_v218': audit['tested_game_version'] == 218,
    }
    rows = []
    for original in audit['decks']:
        source = (ROOT / original['source_path']).resolve()
        source.relative_to(ROOT)
        source_sha = digest(source)
        matching = [(ident, item) for ident, item in refs.items()
                    if item['record']['deck'] == original['deck']]
        ident, item = matching[0] if len(matching) == 1 else (None, None)
        record = item['record'] if item else {}
        deck_ids = {entry['card_id'] for entry in record.get('deck', {}).get('cards', [])}
        row_checks = {
            'original_source_hash': source_sha == original['source_sha256'],
            'one_reference_for_original_deck': len(matching) == 1,
            'reference_content_hash': bool(ident and digest(item['path']) == ident),
            'reference_names_source_hash': bool(ident and source_sha in (record.get('source') or '')),
            'cards_exist_in_v218_release': bool(deck_ids and deck_ids <= release['cards'].keys()),
            'prior_v218_decode_recorded': original.get('parse_status') == 'pass',
        }
        rows.append({'reference_id': ident, 'original_source': original['source_path'],
                     'source_sha256': source_sha, 'checks': row_checks, 'ok': all(row_checks.values())})
    checks['all_11_references_reviewed'] = len(rows) == 11 and all(row['ok'] for row in rows)
    return {'schema': 'kdiy.item0013.reference_v218_review/1', 'item': 'ITEM-0013',
            'acceptance_point': 1, 'claim': CLAIM.relative_to(ROOT).as_posix(),
            'v218_release': RELEASE.relative_to(ROOT).as_posix(),
            'v218_release_sha256': digest(RELEASE), 'checks': checks, 'references': rows,
            'result': 'PASS' if all(checks.values()) else 'FAIL',
            'scope': ('Owner statement establishes the historical game version. This review verifies '
                      'source-to-reference hashes and v218 card IDs; it does not independently prove '
                      'the original creation date, game mode, or match performance.')}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--write', action='store_true')
    args = parser.parse_args()
    result = review()
    if args.write:
        REPORT.parent.mkdir(parents=True, exist_ok=True)
        REPORT.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({'result': result['result'], 'checks': result['checks'],
                      'references': len(result['references']), 'report': str(REPORT) if args.write else None},
                     ensure_ascii=False))
    return 0 if result['result'] == 'PASS' else 1


if __name__ == '__main__':
    raise SystemExit(main())
