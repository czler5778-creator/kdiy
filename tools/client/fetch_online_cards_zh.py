"""Fetch the official Chinese (zh-Hans) card pool for wording cross-checks."""
import hashlib, json, pathlib, time, urllib.request

URL = 'https://herokuapi.kards.com/graphql'
OUT = pathlib.Path('artifacts/client/online-cards')
H = {'Content-Type': 'application/json', 'Accept': 'application/json', 'User-Agent': 'Mozilla/5.0',
     'Origin': 'https://decks.kards.com', 'Referer': 'https://decks.kards.com/'}
QUERY = ('query getCards($language: String, $offset: Int) { cards(language: $language, first: 100, '
         'offset: $offset, showSpawnables: true, showExiles: true, showReserved: true) '
         '{ pageInfo { count hasNextPage } edges { node { id cardId json } } } }')

def gql(variables):
    body = json.dumps({'query': QUERY, 'variables': variables}).encode()
    with urllib.request.urlopen(urllib.request.Request(URL, data=body, headers=H), timeout=120) as r:
        return json.loads(r.read().decode('utf-8', 'replace'))

def main():
    OUT.mkdir(parents=True, exist_ok=True)
    out, offset = [], 0
    while True:
        payload = gql({'language': 'zh-Hans', 'offset': offset})
        if 'errors' in payload:
            raise SystemExit('errors: ' + json.dumps(payload['errors'], ensure_ascii=False)[:300])
        conn = payload['data']['cards']; edges = conn['edges']; offset += len(edges)
        out.extend(e['node']['json'] for e in edges)
        print(f'fetched {len(out)}/{conn["pageInfo"]["count"]}', flush=True)
        if not conn['pageInfo']['hasNextPage']:
            break
        time.sleep(0.15)
    raw = json.dumps(out, ensure_ascii=False, sort_keys=True).encode()
    sha = hashlib.sha256(raw).hexdigest()
    (OUT / f'online-cards-zh-{sha[:12]}.json').write_bytes(raw)
    with_zh = [c for c in out if (c.get('text') or {}).get('zh-Hans')]
    summary = dict(fetched_at=time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()), language='zh-Hans',
        cards=len(out), with_chinese_effect=len(with_zh), content_sha256=sha,
        file=str(OUT / f'online-cards-zh-{sha[:12]}.json'))
    (OUT / f'summary-zh-{sha[:12]}.json').write_text(json.dumps(summary, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    (OUT / 'LATEST-ZH').write_text(sha[:12] + '\n', encoding='utf-8')
    sample = next((c for c in out if (c.get('text') or {}).get('zh-Hans')), None)
    print(json.dumps(summary, ensure_ascii=False, indent=1))
    if sample:
        print('sample:', json.dumps({k: sample.get(k) for k in ('id', 'title', 'text', 'attack', 'defense', 'kredits')},
                                    ensure_ascii=False)[:500])

if __name__ == '__main__':
    main()
