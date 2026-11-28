"""Build/verify a new catalog version with source-derived per-card mode eligibility.

Does not alter the original catalog or unlock the recommendation view.
"""
import argparse
import hashlib
import json
import sqlite3
import subprocess
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'))


def run(command):
    # Reconstruct the complete official profile, including source hashes and ID set.
    subprocess.run([sys.executable, str(ROOT / 'tools/deck_rules/build_profile.py'), '--verify'],
                   cwd=ROOT, check=True, capture_output=True)
    report = read(ROOT / 'artifacts/item-0003/official-verification.json')
    sys.path.insert(0, str(ROOT / 'tools/provenance'))
    import layout
    profile_path = layout.profile_path()
    profile = read(profile_path)
    base = ROOT / report['database']
    assert sha(base) == profile['catalog_sha256']
    metadata = {
        'schema_version': 2, 'game_version': profile['game_version'],
        'base_version': report['version'], 'base_sha256': sha(base),
        'profile_version': profile['profile_version'], 'profile_sha256': sha(profile_path),
        'sources_manifest_sha256': profile['sources_manifest_sha256'],
        'sources': profile['sources'], 'target_app_license_verified': False,
        'semantics': 'Individual card eligibility only; classic deck requires at least one reserve card. '
                     'Nation, exile, copy counts and player constraints require deck validation. '
                     'Unknown reserve state stays null; only standard/classic are supported.',
    }
    with sqlite3.connect(f'file:{base.as_posix()}?mode=ro', uri=True) as db:
        db.row_factory = sqlite3.Row
        original = {r['card_id']: dict(r) for r in db.execute('SELECT * FROM cards')}
    assert original.keys() == profile['cards'].keys()
    expected = {}
    for ident, row in original.items():
        c = profile['cards'][ident]
        assert c['reserved'] == json.loads(row['raw_json'])['reserved']
        modes = {'standard': False, 'classic': False}
        if c['collectible']:
            modes = {'standard': None if c['reserved'] is None else not c['reserved'],
                     'classic': True}
        expected[ident] = modes
    version = hashlib.sha256(canonical({'metadata': metadata, 'modes': expected}).encode()).hexdigest()
    target = ROOT / 'data/cards' / ('official-modes-' + version + '.sqlite3')
    if command == 'build':
        if target.exists():
            raise ValueError('Version already exists; use verify')
        with sqlite3.connect(f'file:{base.as_posix()}?mode=ro', uri=True) as src, sqlite3.connect(target) as dst:
            src.backup(dst)
            dst.execute('CREATE TABLE mode_versions (version TEXT PRIMARY KEY, metadata_json TEXT NOT NULL)')
            dst.execute('INSERT INTO mode_versions VALUES (?,?)', (version, canonical(metadata)))
            for ident, modes in expected.items():
                missing = json.loads(original[ident]['missing_fields'])
                missing.remove('mode_availability')
                dst.execute('UPDATE cards SET mode_availability=?, missing_fields=? WHERE card_id=?',
                            (canonical(modes), json.dumps(missing), ident))
    with sqlite3.connect(f'file:{target.as_posix()}?mode=ro', uri=True) as db:
        db.row_factory = sqlite3.Row
        assert db.execute('PRAGMA integrity_check').fetchone()[0] == 'ok'
        assert tuple(db.execute('SELECT * FROM mode_versions').fetchone()) == (version, canonical(metadata))
        actual = {r['card_id']: dict(r) for r in db.execute('SELECT * FROM cards')}
        assert actual.keys() == original.keys()
        for ident, row in actual.items():
            assert json.loads(row['mode_availability']) == expected[ident]
            assert json.loads(row['missing_fields']) == [f for f in json.loads(original[ident]['missing_fields'])
                                                        if f != 'mode_availability']
            for field in row:
                if field not in ('mode_availability', 'missing_fields'):
                    assert row[field] == original[ident][field], (ident, field)
        assert db.execute('SELECT count(*) FROM recommendation_cards').fetchone()[0] == 0
    counts = Counter(canonical(m) for m in expected.values())
    result = {'result': 'PASS', 'database': target.relative_to(ROOT).as_posix(), 'version': version,
              'database_sha256': sha(target), 'metadata': metadata, 'cards': len(actual),
              'mode_counts': dict(counts),
              'assertions': ['official profile reconstructs from hashed sources', 'base database hash matches',
                             'exact 1646 ID set', 'all mode values recomputed', 'all other card fields unchanged',
                             'missing fields recomputed', 'SQLite integrity', 'recommendation view remains empty'],
              'not_verified': ['target application license', 'long-term ID contract', 'fixed API update frequency',
                               'live latest version', 'other modes', 'client-only entities']}
    (ROOT / 'artifacts/item-0003/mode-verification.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(result, ensure_ascii=True, indent=2))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('command', choices=['build', 'verify'])
    run(parser.parse_args().command)
