"""Find the public card-data endpoint used by decks.kards.com and fetch the full card list.

Captures the deck-builder bundle (which must know the endpoint), extracts fetch targets,
then tries the candidate card APIs and stores whatever returns real card JSON.
"""
import hashlib, json, pathlib, re, urllib.request

OUT = pathlib.Path('artifacts/client/round3')
OUT.mkdir(parents=True, exist_ok=True)
UA = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/124.0 Safari/537.36'}

def get(url, timeout=40):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.status, r.read()

def save(name, data):
    p = OUT / name
    p.write_bytes(data)
    return p, hashlib.sha256(data).hexdigest()

def main():
    receipt = []
    # 1) the deck-builder page tells us which chunks to read
    status, html = get('https://decks.kards.com/decks/deck-builder')
    page, sha = save('deck-builder.html', html)
    receipt.append(dict(source='deck-builder.html', status=status, bytes=len(html), sha256=sha))
    chunks = sorted(set(re.findall(rb'/_next/static/chunks/[A-Za-z0-9%_\-\./]+\.js', html)))
    hits = []
    for chunk in chunks[:40]:
        url = 'https://decks.kards.com' + chunk.decode()
        try:
            st, js = get(url)
        except Exception as e:
            receipt.append(dict(source=url, status='ERR', error=str(e)[:120])); continue
        receipt.append(dict(source=url, status=st, bytes=len(js), sha256=hashlib.sha256(js).hexdigest()))
        for m in re.finditer(rb'["\'`](https?://[^"\'`]*|/[a-z0-9/_\-\.]*(?:cards?|api)[a-z0-9/_\-\.]*)["\'`]', js):
            s = m.group(1).decode('utf-8', 'replace')
            if any(k in s.lower() for k in ('card', 'api')) and s not in hits:
                hits.append(s)
    (OUT / 'endpoint-candidates.json').write_text(json.dumps(hits, ensure_ascii=False, indent=1), encoding='utf-8')
    print('candidate endpoints:', json.dumps(hits[:40], ensure_ascii=False))
    # 2) try the obvious public card APIs
    tried = []
    for base in ['https://decks.kards.com/api/cards', 'https://decks.kards.com/api/cards.json',
                 'https://decks.kards.com/api/v1/cards', 'https://api.kards.com/cards',
                 'https://decks.kards.com/cards.json']:
        try:
            st, data = get(base)
            head = data[:160].decode('utf-8', 'replace')
            tried.append(dict(url=base, status=st, bytes=len(data), head=head))
            if st == 200 and data[:1] in (b'[', b'{') and len(data) > 5000:
                p, sha = save('cards-' + hashlib.sha256(base.encode()).hexdigest()[:8] + '.json', data)
                tried[-1].update(saved=str(p), sha256=sha)
        except Exception as e:
            tried.append(dict(url=base, status='ERR', error=str(e)[:120]))
    (OUT / 'api-probe.json').write_text(json.dumps(dict(receipt=receipt, candidates=hits, tried=tried),
        ensure_ascii=False, indent=1), encoding='utf-8')
    print(json.dumps(tried, ensure_ascii=False, indent=1)[:3000])

if __name__ == '__main__':
    main()
