"""Extract GraphQL documents from the deck-builder bundles and find the card query."""
import json, pathlib, re, urllib.request

OUT = pathlib.Path('artifacts/client/round3')
UA = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/124.0 Safari/537.36'}
CHUNK_RE = re.compile(rb'/_next/static/chunks/[A-Za-z0-9%_\-\./]+\.js')

def get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r:
        return r.read()

def main():
    html = (OUT / 'deck-builder.html').read_bytes()
    chunks = sorted(set(CHUNK_RE.findall(html)))
    docs = []
    for chunk in chunks:
        url = 'https://decks.kards.com' + chunk.decode()
        try:
            js = get(url)
        except Exception:
            continue
        for m in re.finditer(rb'(query|mutation)\s+([A-Za-z0-9_]+)\s*[\(\{][^\x00]{0,4000}', js):
            text = m.group().decode('utf-8', 'replace')
            docs.append(dict(chunk=url, kind=m.group(1).decode(), name=m.group(2).decode(), text=text[:1200]))
        # inline gql`` documents
        for m in re.finditer(rb'gql`([^`]{40,4000})`', js):
            text = m.group(1).decode('utf-8', 'replace')
            docs.append(dict(chunk=url, kind='gql-template', name='(inline)', text=text[:1200]))
    (OUT / 'gql-documents.json').write_text(json.dumps(docs, ensure_ascii=False, indent=1), encoding='utf-8')
    print('documents found:', len(docs))
    seen = set()
    for d in docs:
        key = (d['name'], d['text'][:60])
        if key in seen: continue
        seen.add(key)
        if any(k in d['text'].lower() for k in ('card', 'attack', 'kredit', 'deck')):
            print('---', d['kind'], d['name'], '|', d['chunk'].split('/')[-1])
            print(d['text'][:400].replace('\n', ' '))

if __name__ == '__main__':
    main()
