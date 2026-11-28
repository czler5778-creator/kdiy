"""Fetch the complete official online card pool from the public KARDS GraphQL API."""
import hashlib, json, pathlib, time, urllib.request

URL = 'https://herokuapi.kards.com/graphql'
OUT = pathlib.Path('artifacts/client/online-cards')
UA = {'Content-Type': 'application/json', 'Accept': 'application/json',
      'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/124.0 Safari/537.36',
      'Origin': 'https://decks.kards.com', 'Referer': 'https://decks.kards.com/'}

QUERY = '''query getCards($language: String, $offset: Int) {
  cards(language: $language, first: 100, offset: $offset, showSpawnables: true, showExiles: true, showReserved: true) {
    pageInfo { count hasNextPage }
    edges { node { id cardId json } }
  }
}'''

def gql(query, variables):
    body = json.dumps({'query': query, 'variables': variables}).encode()
    req = urllib.request.Request(URL, data=body, headers=UA)
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.loads(r.read().decode('utf-8', 'replace'))

def main():
    OUT.mkdir(parents=True, exist_ok=True)
    nodes, offset, total, pages = [], 0, None, 0
    while True:
        payload = gql(QUERY, {'language': 'en', 'offset': offset})
        if 'errors' in payload:
            raise SystemExit('errors: ' + json.dumps(payload['errors'], ensure_ascii=False)[:300])
        conn = payload['data']['cards']; info = conn['pageInfo']; edges = conn['edges']
        total = info['count']; nodes.extend(e['node'] for e in edges); pages += 1
        print(f'page {pages}: +{len(edges)} total {len(nodes)}/{total}', flush=True)
        if not info['hasNextPage'] or not edges: break
        offset += len(edges)
        time.sleep(0.15)
    parsed = [n for n in nodes if isinstance(n.get('json'), dict)]
    raw = json.dumps(parsed, ensure_ascii=False, sort_keys=True).encode()
    sha = hashlib.sha256(raw).hexdigest()
    path = OUT / f'online-cards-{sha[:12]}.json'
    path.write_bytes(raw)

    def tally(key):
        t = {}
        for n in parsed:
            v = n['json'].get(key)
            if isinstance(v, list): v = ','.join(map(str, v))
            t[str(v)] = t.get(str(v), 0) + 1
        return dict(sorted(t.items(), key=lambda kv: -kv[1]))

    langs = set()
    for n in parsed: langs.update((n['json'].get('text') or {}).keys())
    summary = dict(fetched_at=time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()), endpoint=URL,
        query='cards(first:100, offset, showSpawnables, showExiles, showReserved)', language='en',
        cards=len(parsed), server_count=total, pages=pages, content_sha256=sha, file=str(path),
        nations=tally('nation'), types=tally('type'), sets=tally('set'), rarities=tally('rarity'),
        text_languages=sorted(langs),
        sample_card=parsed[0]['json'] if parsed else None)
    (OUT / f'summary-{sha[:12]}.json').write_text(json.dumps(summary, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    (OUT / 'LATEST').write_text(sha[:12] + '\n', encoding='utf-8')
    print(json.dumps({k: v for k, v in summary.items() if k != 'sample_card'}, ensure_ascii=False, indent=1)[:2500])

if __name__ == '__main__':
    main()
