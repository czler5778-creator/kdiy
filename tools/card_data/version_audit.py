"""Pin the complete observed ID set to official version 218; sample 217."""
import argparse
import json
import time
from urllib.request import Request, urlopen
from database import ROOT, read, write, digest
from official_database import official_nodes

parser=argparse.ArgumentParser(); parser.add_argument('command',choices=['fetch','verify'])
args=parser.parse_args()
source=ROOT/'artifacts/item-0003/official-snapshot-2026-10-02'
_,nodes=official_nodes(source); byid={n['cardId']:n for n in nodes}
folder=ROOT/'artifacts/item-0003/version-audit'
query=(ROOT/'artifacts/item-0003/official-history-query.graphql').read_text(encoding='utf-8')
if args.command=='fetch':
    folder.mkdir(exist_ok=False)
    records=[]
    ids=sorted(byid)
    batches=[(218,ids[i:i+100]) for i in range(0,len(ids),100)]
    batches.append((217,['10_5_cm_lefh','panzer_38t','13e_dragons']))
    for i,(version,names) in enumerate(batches):
        payload={'query':query,'variables':{'gameVersionId':version,'names':names,'language':'zh'}}
        req=Request('https://herokuapi.kards.com/graphql',data=json.dumps(payload).encode(),
                    headers={'Content-Type':'application/json'})
        with urlopen(req,timeout=45) as response: raw=response.read()
        assert 'errors' not in json.loads(raw)
        name=f'version-{version}-batch-{i:02}.json'; (folder/name).write_bytes(raw)
        records.append({'file':name,'sha256':digest(raw),'request':payload})
        print(f'version audit {i+1}/{len(batches)}',flush=True); time.sleep(.5)
    write(folder/'manifest.json',{'source':'https://herokuapi.kards.com/graphql','records':records})
records=read(folder/'manifest.json')['records']; pinned={}; historical=[]
for record in records:
    raw=(folder/record['file']).read_bytes(); assert digest(raw)==record['sha256']
    nodes_out=[e['node'] for e in json.loads(raw)['data']['cardsByName']['edges']]
    assert {n['cardId'] for n in nodes_out}==set(record['request']['variables']['names'])
    if record['request']['variables']['gameVersionId']==218:
        for n in nodes_out:
            expected=byid[n['cardId']]
            assert all(n[f]==expected[f] for f in ['id','cardId','importId','json'])
            assert n['cardId'] not in pinned
            pinned[n['cardId']]=n
    else:
        for n in nodes_out:
            expected=byid[n['cardId']]
            assert n['cardId']==expected['cardId'] and n['importId']==expected['importId']
            historical.append({'card_id':n['cardId'],'import_id':n['importId'],
                               'version_217_node_id':n['id'],'version_218_node_id':expected['id']})
assert set(pinned)==set(byid)
write(ROOT/'artifacts/item-0003/version-audit.json',{'result':'PASS','pinned_version':218,
      'pinned_cards':len(pinned),'historical_samples':historical,
      'scope':'All 1646 IDs/import IDs/raw effects equal explicit version 218; three IDs match version 217. No future stability guarantee.'})
print('PASS pinned all 1646 cards to version 218; historical samples 3')
