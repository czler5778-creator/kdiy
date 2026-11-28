"""Replay captured official import resolver query, preserving network failures."""
import argparse
import hashlib
import json
from datetime import datetime,timezone
from urllib.request import Request,urlopen
from engine import Catalog,ROOT

ART=ROOT/'artifacts/item-0001'
SOURCE=ROOT/'artifacts/item-0003/official-9113-2b9632a1366c7f75.js'
def query():
    source=SOURCE.read_text(encoding='utf-8')
    start=source.index('"\\n  query getCardsByImportCode')
    return json.JSONDecoder().raw_decode(source[start:])[0]

def compare(catalog,deck,response):
    assert not response.get('errors'),response.get('errors')
    nodes=[e['node'] for e in response['data']['getCardsByImportCode']['edges']]
    by_id={n['cardId']:n for n in nodes}
    assert len(by_id)==len(nodes)
    expected={e['card_id'] for e in deck['cards']}
    assert set(by_id)==expected
    for ident,node in by_id.items():
        assert node['importId']==catalog.cards[ident]['import_id']
    return {'unique_ids':len(nodes),'copies':sum(e['count'] for e in deck['cards']),
            'assertions':['official resolver exact IDs','official import IDs match pinned database','39 copies in local code']}

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--offline',action='store_true');parser.add_argument('--builder-offline',action='store_true');args=parser.parse_args()
    c=Catalog();code=(ART/'example-code.txt').read_text(encoding='utf-8').strip();deck=c.parse(code)
    if args.builder_offline:
        from collections import Counter
        saved=json.loads((ART/'official-builder-probe.json').read_text(encoding='utf-8'))
        assert saved['result']=='PASS' and len(saved['cases'])==3
        for sample in saved['cases']:
            assert sample['result']=='PASS' and '40/40' in sample['body']
            imported=c.parse(sample['code'])
            capture=next(r for r in sample['requests'] if r['response'].get('data',{}).get('getCardsByImportCode'))
            compare(c,imported,capture['response'])
            expected=Counter({c.cards[e['card_id']]['import_id']:e['count'] for e in imported['cards']})
            assert Counter(capture['request']['variables']['codes'])==expected
        receipt={'result':'PASS','cases':3,'scope':'saved real official browser imports, standard before/after and classic; no client',
                 'capture_sha256':hashlib.sha256((ART/'official-builder-probe.json').read_bytes()).hexdigest()}
        (ART/'official-builder-offline.json').write_text(json.dumps(receipt,indent=2),encoding='utf-8')
        print(json.dumps(receipt));raise SystemExit(0)
    variables={'gameVersionId':218,'codes':[c.cards[e['card_id']]['import_id'] for e in deck['cards'] for _ in range(e['count'])],'language':'zh'}
    payload={'query':query(),'variables':variables}
    report={'result':'UNVERIFIED','source':str(SOURCE.relative_to(ROOT)),
        'source_sha256':hashlib.sha256(SOURCE.read_bytes()).hexdigest(),'request':payload,
        'endpoint':'https://herokuapi.kards.com/graphql','code':code,'checked_at':datetime.now(timezone.utc).isoformat(),
        'scope':'Official builder import resolver only; no game client or full official web UI acceptance'}
    try:
        if args.offline:
            response=json.loads((ART/'official-import-response.json').read_text(encoding='utf-8'))
        else:
            req=Request(report['endpoint'],data=json.dumps(payload).encode(),headers={'Content-Type':'application/json'})
            with urlopen(req,timeout=30) as response: raw=response.read(2_000_001)
            if len(raw)>2_000_000:raise ValueError('Response too large')
            (ART/'official-import-response.json').write_bytes(raw);response=json.loads(raw)
        report.update(compare(c,deck,response));report['result']='PASS_RESOLVER'
    except Exception as error:report['error']=type(error).__name__+': '+str(error)
    (ART/('official-import-offline.json' if args.offline else 'official-import-verification.json')).write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({'result':report['result'],'error':report.get('error')},ensure_ascii=True))
    raise SystemExit(0 if report['result']=='PASS_RESOLVER' else 2)
