import json
import argparse
import hashlib
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import Request, urlopen

root = Path(__file__).resolve().parents[2]
query = (root / 'artifacts/item-0003/official-cards-query.graphql').read_text(encoding='utf-8')
payload = {'query': query.replace('first: 20', 'first: 100'),
           'variables': {'language': 'zh', 'offset': 0, 'showSpawnables': True,
                         'showExiles': True, 'showReserved': True}}
parser = argparse.ArgumentParser()
parser.add_argument('--snapshot', type=Path, default=root / 'artifacts/item-0003/official-snapshot-2026-10-02')
folder = parser.parse_args().snapshot
folder.mkdir(exist_ok=False)
records, cards, total = [], [], None
while total is None or len(cards) < total:
    payload['variables']['offset'] = len(cards)
    req = Request('https://herokuapi.kards.com/graphql',
                  data=json.dumps(payload).encode(), headers={'Content-Type': 'application/json'})
    with urlopen(req, timeout=45) as response:
        raw = response.read()
        data = json.loads(raw)
        assert 'errors' not in data, data.get('errors')
        page = data['data']['cards']
        if total is None:
            total = page['pageInfo']['count']
        assert total == page['pageInfo']['count']
        nodes = [edge['node'] for edge in page['edges']]
        assert len(nodes) == min(100, total-len(cards))
        name = f'offset-{len(cards):04}.json'
        (folder / name).write_bytes(raw)
        records.append({'file':name, 'sha256':hashlib.sha256(raw).hexdigest(),
                        'request':payload.copy() | {'variables':payload['variables'].copy()},
                        'status':response.status, 'retrieved_at':datetime.now(timezone.utc).isoformat()})
        cards.extend(nodes)
        assert page['pageInfo']['hasNextPage'] == (len(cards) < total)
        print(f'official {len(cards)}/{total}', flush=True)
    time.sleep(.5)
assert len({c['cardId'] for c in cards}) == total
payload['variables']['offset'] = 0
req = Request('https://herokuapi.kards.com/graphql', data=json.dumps(payload).encode(),
              headers={'Content-Type':'application/json'})
with urlopen(req, timeout=45) as response:
    raw = response.read()
    assert raw == (folder / 'offset-0000.json').read_bytes(), 'First page changed during collection'
    (folder / 'repeat-first.json').write_bytes(raw)
(folder / 'manifest.json').write_text(json.dumps({'source':'https://herokuapi.kards.com/graphql',
    'query_origin':'https://www.kards.com/decks/deck-builder', 'total':total, 'records':records},indent=2),encoding='utf-8')
