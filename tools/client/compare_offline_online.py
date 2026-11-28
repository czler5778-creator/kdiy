"""Compare the offline v218 snapshot (ITEM-0003) with the official online card pool."""
import json, pathlib, sqlite3

ROOT = pathlib.Path('.')
ONLINE = ROOT / 'artifacts/client/online-cards'
DB = next((ROOT / 'data/cards').glob('official-*.sqlite3')).resolve()
FIELDS = ('attack', 'defense', 'kredits', 'operationCost', 'rarity', 'set', 'type')

def online_cards():
    sha = (ONLINE / 'LATEST').read_text().strip()
    data = json.loads((ONLINE / f'online-cards-{sha}.json').read_text(encoding='utf-8'))
    by_key = {}
    for c in data:
        card = c.get('json') if isinstance(c.get('json'), dict) else c
        key = card.get('id') or c.get('cardId') or str(c.get('id'))
        by_key[str(key)] = card
    return sha, by_key, len(data)

def offline_cards():
    conn = sqlite3.connect(f'{DB.as_uri()}?mode=ro', uri=True)
    out = {}
    for cid, raw in conn.execute('select card_id, raw_json from cards'):
        card = json.loads(raw)['json']
        card['_card_id'] = cid
        out[str(card.get('id') or cid)] = card
    conn.close()
    return out

def main():
    sha, online, online_n = online_cards()
    offline = offline_cards()
    only_online = sorted(set(online) - set(offline))
    only_offline = sorted(set(offline) - set(online))
    diffs = {k: [] for k in ('title_en', 'text_en', 'attributes') + FIELDS}
    for key in sorted(set(online) & set(offline)):
        o, f = online[key], offline[key]
        if (o.get('title') or {}).get('en-EN') != (f.get('title') or {}).get('en-EN'):
            diffs['title_en'].append(key)
        if (o.get('text') or {}).get('en-EN') != (f.get('text') or {}).get('en-EN'):
            diffs['text_en'].append(key)
        if sorted(o.get('attributes') or []) != sorted(f.get('attributes') or []):
            diffs['attributes'].append(key)
        for field in FIELDS:
            if o.get(field) != f.get(field):
                diffs[field].append(key)
    identical = not only_online and not only_offline and not any(diffs.values())
    report = dict(online_sha=sha, online_cards=online_n, offline_cards=len(offline),
        matched=len(set(online) & set(offline)),
        only_online_count=len(only_online), only_offline_count=len(only_offline),
        only_online=only_online[:30], only_offline=only_offline[:30],
        diff_counts={k: len(v) for k, v in diffs.items()},
        diff_samples={k: v[:10] for k, v in diffs.items() if v},
        verdict='IDENTICAL' if identical else 'DIFFERENCES_FOUND',
        scope='Field-level comparison on import_id; the online pool is the live official API (decks.kards.com backend).')
    out = ROOT / 'artifacts/client/offline-vs-online.json'
    out.write_text(json.dumps(report, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    print(json.dumps(report, ensure_ascii=False, indent=1)[:3000])

if __name__ == '__main__':
    main()
