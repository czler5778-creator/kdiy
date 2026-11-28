"""Read public official rules and constructible list; no account operations."""
import hashlib
import json
import re
import time
from pathlib import Path
from urllib.request import Request, urlopen

ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/'artifacts/item-0005/sources'
OUT.mkdir(parents=True,exist_ok=True)
sources={
 'nations':'https://support.kards.com/hc/en-us/articles/360026461872-Nations',
 'cards':'https://support.kards.com/hc/en-us/articles/360026768151-Cards',
 'modes':'https://support.kards.com/hc/en-us/articles/27800508740249-Game-Modes',
 'reserve':'https://support.kards.com/hc/en-us/articles/27801161099545-Reserve-Pool',
 'wildcards':'https://support.kards.com/hc/en-us/articles/27799746557337-Wildcards-and-Creating-Cards',
 'builder':'https://www.kards.com/decks/deck-builder'}
records=[]
for key,url in sources.items():
    file=key+'.html'
    if (OUT/file).exists(): raw=(OUT/file).read_bytes()
    else:
        with urlopen(url,timeout=40) as response: raw=response.read()
        (OUT/file).write_bytes(raw)
    records.append({'url':url,'file':file,'sha256':hashlib.sha256(raw).hexdigest()})
query=(ROOT/'artifacts/item-0003/official-cards-query.graphql').read_text(encoding='utf-8').replace('first: 20','first: 100')
cards=[]; total=None
while total is None or len(cards)<total:
    payload={'query':query,'variables':{'language':'zh','offset':len(cards),
            'showSpawnables':False,'showExiles':True,'showReserved':True}}
    req=Request('https://herokuapi.kards.com/graphql',data=json.dumps(payload).encode(),
                headers={'Content-Type':'application/json'})
    with urlopen(req,timeout=40) as response: raw=response.read()
    data=json.loads(raw); assert 'errors' not in data,data.get('errors')
    page=data['data']['cards']; total=total if total is not None else page['pageInfo']['count']
    assert page['pageInfo']['count']==total
    batch=[e['node'] for e in page['edges']]
    assert len(batch)==min(100,total-len(cards))
    file=f'constructible-{len(cards):04}.json'; (OUT/file).write_bytes(raw)
    records.append({'url':'https://herokuapi.kards.com/graphql','file':file,'request':payload,
                    'sha256':hashlib.sha256(raw).hexdigest()})
    cards.extend(batch); assert page['pageInfo']['hasNextPage']==(len(cards)<total)
    print(f'constructible {len(cards)}/{total}',flush=True); time.sleep(.3)
assert len(cards)==len({c['cardId'] for c in cards})
(OUT/'manifest.json').write_text(json.dumps({'sources':sources,'records':records,'count':total},indent=2),encoding='utf-8')
