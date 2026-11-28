"""Public KARDS Decker snapshot -> versioned, quarantined SQLite catalog.

No recursive/local asset import. Network reads are limited to documented public
card endpoints and metadata. Run fetch explicitly; build/verify are offline.
"""
import argparse
import hashlib
import json
import math
import sqlite3
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[2]
BASE = 'https://1939.kardsdecker.com'
FIELDS = {'name_zh': 'name_zh', 'name_en': 'name_en', 'nation': 'faction',
          'type': 'type', 'rarity': 'rarity', 'deployment_cost': 'kredits',
          'operation_cost': 'operation_cost', 'attack': 'attack', 'defense': 'defense',
          'effect': 'description', 'keywords': 'attributes', 'set': 'set',
          'pool': 'pool', 'is_reserved': 'is_reserved', 'is_derived': 'is_derived',
          'import_id': 'import_id', 'host_factions': 'host_factions'}

def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))

def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')

def digest(raw):
    return hashlib.sha256(raw).hexdigest()

def request(url):
    with urlopen(Request(url, headers={'Accept': 'application/json',
                 'User-Agent': 'KARDS-catalog-research/0.1'}), timeout=40) as response:
        raw = response.read()
        return raw, {'url': url, 'status': response.status,
                     'content_type': response.headers.get('Content-Type'),
                     'etag': response.headers.get('ETag'),
                     'last_modified': response.headers.get('Last-Modified'),
                     'sha256': digest(raw),
                     'retrieved_at': datetime.now(timezone.utc).isoformat()}

def fetch(folder):
    if folder.exists():
        raise ValueError('Snapshot exists; use a new directory to preserve history')
    folder.mkdir(parents=True)
    records = []
    raw, info = request(BASE + '/KARDS_Database/metadata.json')
    (folder / 'metadata.json').write_bytes(raw)
    records.append(dict(info, file='metadata.json'))
    page, pages, total = 1, 1, None
    while page <= pages:
        raw, info = request(BASE + f'/api/v1/cards?limit=50&page={page}')
        payload = json.loads(raw)
        meta = payload['meta']
        assert meta['page'] == page and meta['limit'] == 50
        if total is None:
            total, pages = meta['total'], meta['total_pages']
            assert pages == math.ceil(total / 50)
        assert meta['total'] == total and meta['total_pages'] == pages
        assert len(payload['data']) == min(50, total - (page - 1) * 50)
        name = f'page-{page:03}.json'
        (folder / name).write_bytes(raw)
        records.append(dict(info, file=name))
        print(f'page {page}/{pages}', flush=True)
        page += 1
        time.sleep(0.3)
    # Repeat first page and metadata: detect observed changes during pagination.
    for name, url in [('page-001.json', BASE + '/api/v1/cards?limit=50&page=1'),
                      ('metadata.json', BASE + '/KARDS_Database/metadata.json')]:
        again, info = request(url)
        assert again == (folder / name).read_bytes(), 'Source changed during fetch'
        records.append(dict(info, file=name, repeated=True))
    cards = [c for p in sorted(folder.glob('page-*.json')) for c in read(p)['data']]
    assert len(cards) == total and len({c['card_id'] for c in cards}) == total
    write(folder / 'manifest.json', {'source': BASE, 'api_version': 'v1',
          'total': total, 'total_pages': pages, 'records': records,
          'source_metadata': read(folder / 'metadata.json'),
          'official_identity_verified': False, 'license_for_target_app_verified': False,
          'update_frequency': None, 'game_version': None,
          'status': 'quarantined-community-source'})

def load_snapshot(folder):
    manifest = read(folder / 'manifest.json')
    for record in manifest['records']:
        assert digest((folder / record['file']).read_bytes()) == record['sha256']
    pages = [read(folder / f'page-{i:03}.json') for i in range(1, manifest['total_pages'] + 1)]
    for i, p in enumerate(pages, 1):
        assert p['meta'] == {'page': i, 'limit': 50, 'total': manifest['total'],
                            'total_pages': manifest['total_pages']}
        assert len(p['data']) == min(50, manifest['total'] - (i - 1) * 50)
    cards = [c for p in pages for c in p['data']]
    assert len(cards) == manifest['total']
    assert len({c['card_id'] for c in cards}) == len(cards)
    return manifest, cards

def build(folder, out):
    manifest, cards = load_snapshot(folder)
    canonical = json.dumps(sorted(cards, key=lambda c: c['card_id']), sort_keys=True,
                           ensure_ascii=False, separators=(',', ':')).encode()
    version = digest(canonical)
    out.mkdir(parents=True, exist_ok=True)
    target = out / (version + '.sqlite3')
    if target.exists():
        raise ValueError('Database version already exists; verify it instead')
    coverage = {field: {'absent': sum(src not in c for c in cards),
                        'null': sum(c.get(src) is None for c in cards),
                        'empty': sum(c.get(src) in ('', []) for c in cards)}
                for field, src in FIELDS.items()}
    # Keep this catalog quarantined; source claims and asset paths do not prove
    # every record belongs to the official game or that reuse is licensed.
    with sqlite3.connect(target) as db:
        db.execute('CREATE TABLE versions (version TEXT PRIMARY KEY, manifest_json TEXT NOT NULL)')
        db.execute('INSERT INTO versions VALUES (?,?)', (version, json.dumps(manifest)))
        definitions = ', '.join('"' + f + '"' + (' INTEGER' if f in
            ('deployment_cost', 'operation_cost', 'attack', 'defense', 'is_reserved', 'is_derived') else ' TEXT')
            for f in FIELDS)
        db.execute(f'CREATE TABLE cards (card_id TEXT PRIMARY KEY, {definitions}, '
                   'mode_availability TEXT, official_verified INTEGER NOT NULL CHECK(official_verified=0), '
                   'missing_fields TEXT NOT NULL, source_url TEXT NOT NULL, raw_json TEXT NOT NULL)')
        for card in cards:
            values = [json.dumps(card.get(src), ensure_ascii=False) if isinstance(card.get(src), (list, dict))
                      else card.get(src) for src in FIELDS.values()]
            missing = [field for field, src in FIELDS.items() if card.get(src) is None]
            missing.append('mode_availability')
            db.execute('INSERT INTO cards VALUES (' + ','.join('?' for _ in range(len(values)+6)) + ')',
                       [card['card_id'], *values, None, 0, json.dumps(missing),
                        BASE + '/api/v1/cards/' + card['card_id'], json.dumps(card, ensure_ascii=False)])
        # MVP must opt in after provenance/licensing verification, never silently
        # treat reserve/active flags as complete game mode legality.
        db.execute('CREATE VIEW recommendation_cards AS SELECT * FROM cards WHERE official_verified=1')
    report = {'version': version, 'database': str(target.relative_to(ROOT)),
              'count': len(cards), 'coverage': coverage,
              'pool_counts': dict(Counter(c.get('pool') for c in cards)),
              'nation_counts': dict(Counter(c.get('faction') for c in cards)),
              'type_counts': dict(Counter(c.get('type') for c in cards)),
              'non_official_image_urls': [c['card_id'] for c in cards if not
                  (c.get('image_url') or '').startswith('https://www.kards.com/images/card/')],
              'mode_availability_unknown': len(cards), 'official_verified': 0,
              'recommendation_eligible': 0, 'source_last_sync': manifest['source_metadata'].get('lastSync'),
              'game_version': None, 'update_frequency': None,
              'result': 'partial; quarantined, not production approved'}
    write(out / (version + '.report.json'), report)
    print(json.dumps(report, ensure_ascii=True, indent=2))

def verify(folder, database):
    manifest, cards = load_snapshot(folder)
    canonical = json.dumps(sorted(cards, key=lambda c: c['card_id']), sort_keys=True,
                           ensure_ascii=False, separators=(',', ':')).encode()
    version = digest(canonical)
    with sqlite3.connect(f'file:{database.as_posix()}?mode=ro', uri=True) as db:
        db.row_factory = sqlite3.Row
        assert db.execute('PRAGMA integrity_check').fetchone()[0] == 'ok'
        assert db.execute('SELECT version FROM versions').fetchone()[0] == version
        stored_manifest = json.loads(db.execute('SELECT manifest_json FROM versions').fetchone()[0])
        assert stored_manifest == manifest
        rows = {r['card_id']: dict(r) for r in db.execute('SELECT * FROM cards')}
        assert len(rows) == len(cards)
        for card in cards:
            row = rows[card['card_id']]
            assert json.loads(row['raw_json']) == card
            for field, src in FIELDS.items():
                expected = card.get(src)
                if isinstance(expected, (list, dict)):
                    assert json.loads(row[field]) == expected
                else:
                    assert row[field] == expected
            assert row['mode_availability'] is None and row['official_verified'] == 0
            assert json.loads(row['missing_fields']) == [f for f,s in FIELDS.items() if card.get(s) is None] + ['mode_availability']
            assert row['source_url'] == BASE + '/api/v1/cards/' + card['card_id']
        assert db.execute('SELECT count(*) FROM recommendation_cards').fetchone()[0] == 0
    result = {'result': 'PASS', 'count': len(cards), 'version': version,
              'assertions': ['raw hashes', 'pagination/count/unique ids', 'content version',
              'SQLite integrity', 'all mapped fields equal raw source', 'explicit null modes',
              'missing-field list', 'source per card', 'quarantine excludes all recommendations'],
              'not_verified': ['official catalog completeness/identity', 'target-app license',
                               'cross-release ID stability', 'update schedule', 'mode legality']}
    print(json.dumps(result, ensure_ascii=True, indent=2))
    return result

if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('command', choices=['fetch', 'build', 'verify'])
    parser.add_argument('--snapshot', type=Path, required=True)
    parser.add_argument('--output', type=Path, default=ROOT / 'data/cards')
    parser.add_argument('--database', type=Path)
    parser.add_argument('--report', type=Path)
    args = parser.parse_args()
    if args.command == 'fetch':
        fetch(args.snapshot)
    elif args.command == 'build':
        build(args.snapshot, args.output)
    else:
        result = verify(args.snapshot, args.database)
        if args.report:
            write(args.report, result)
