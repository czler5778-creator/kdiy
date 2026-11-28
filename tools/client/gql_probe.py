"""Introspect the public KARDS GraphQL API and look for a card query."""
import json, pathlib, urllib.request

URL = 'https://herokuapi.kards.com/graphql'
OUT = pathlib.Path('artifacts/client/round3')
OUT.mkdir(parents=True, exist_ok=True)

def gql(query, variables=None):
    body = json.dumps({'query': query, 'variables': variables or {}}).encode()
    req = urllib.request.Request(URL, data=body, headers={
        'Content-Type': 'application/json',
        'Accept': 'application/json',
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/124.0 Safari/537.36',
        'Origin': 'https://decks.kards.com',
        'Referer': 'https://decks.kards.com/',
    })
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.status, json.loads(r.read().decode('utf-8', 'replace'))

def main():
    out = {}
    try:
        st, data = gql('{ __schema { queryType { name } types { name kind } } }')
        out['introspection'] = dict(status=st, ok=True)
        names = [t['name'] for t in data['data']['__schema']['types']]
        out['type_count'] = len(names)
        out['card_types'] = [n for n in names if 'card' in n.lower() or 'deck' in n.lower()]
        (OUT / 'gql-introspection.json').write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding='utf-8')
        print('introspection ok; card-ish types:', out['card_types'][:40])
        # try to fetch the full type list for the card type
        for tname in out['card_types'][:3]:
            try:
                st2, d2 = gql('{ __type(name: "%s") { name fields { name type { name kind ofType { name } } } } }' % tname)
                (OUT / f'gql-type-{tname}.json').write_text(json.dumps(d2, ensure_ascii=False, indent=1), encoding='utf-8')
                fields = [f['name'] for f in (d2.get('data', {}).get('__type', {}) or {}).get('fields', [])]
                print(f'  {tname}: {fields[:25]}')
            except Exception as e:
                print('  type fetch failed', tname, str(e)[:100])
    except Exception as e:
        out['introspection'] = dict(ok=False, error=str(e)[:200])
        print('introspection failed:', str(e)[:200])
    (OUT / 'gql-probe.json').write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding='utf-8')

if __name__ == '__main__':
    main()
