"""Derive immutable versioned rule/card eligibility profile from official evidence."""
import hashlib
import argparse
import json
import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
parser=argparse.ArgumentParser(); parser.add_argument('--verify',action='store_true'); args=parser.parse_args()
def read(path): return json.loads(path.read_text(encoding='utf-8'))
def sha(path): return hashlib.sha256(path.read_bytes()).hexdigest()
sources=ROOT/'artifacts/item-0005/sources'
manifest=read(sources/'manifest.json')
for r in manifest['records']: assert sha(sources/r['file'])==r['sha256']
context=None
html=(sources/'builder.html').read_text(encoding='utf-8')
for m in re.finditer(r'self\.__next_f\.push\(\[1,',html):
    text,_=json.JSONDecoder().raw_decode(html[m.end():]); i=text.find('"currentGameVersion"')
    if i>=0:
        context,_=json.JSONDecoder().raw_decode(text[text.rfind('{',0,i):]); break
assert context['currentGameVersion']['id']==218, 'Current official version changed; refresh dataset first'
report=read(ROOT/'artifacts/item-0003/official-verification.json')
database=ROOT/report['database']
with sqlite3.connect(f'file:{database.as_posix()}?mode=ro',uri=True) as db:
    assert db.execute('SELECT version FROM versions').fetchone()[0]==report['version']
    all_nodes={c['cardId']:c for c in (json.loads(r[0]) for r in db.execute('SELECT raw_json FROM cards'))}
collectible={}
offset=0
for r in manifest['records']:
    if not r['file'].startswith('constructible-'): continue
    assert r['request']['variables']['offset']==offset
    page=read(sources/r['file'])['data']['cards']
    assert page['pageInfo']['count']==manifest['count']
    nodes=[e['node'] for e in page['edges']]; offset+=len(nodes)
    assert page['pageInfo']['hasNextPage']==(offset<manifest['count'])
    for node in nodes:
        assert node==all_nodes[node['cardId']], 'Constructible list differs from pinned official catalog'
        assert node['cardId'] not in collectible
        collectible[node['cardId']]=True
assert len(collectible)==manifest['count']
nations={e['node']['shortName']:{'id':e['node']['id'],'ally_only':e['node']['allyOnly'],
          'hq':e['node']['hq']} for e in context['nations']['edges']}
cards={}
for ident,node in sorted(all_nodes.items()):
    c=node['json']
    cards[ident]={'collectible':ident in collectible,'faction':c.get('faction'),
                  'exile':c.get('exile'),'reserved':node['reserved'],'rarity':c.get('rarity'),
                  'can_create':c.get('can_create'), 'name':c.get('title',{}).get('zh-Hans')}
profile={'schema_version':1,'game_version':218,'game_version_label':report['game_version_label'],
         'catalog_version':report['version'],'catalog_sha256':sha(database),
         'verified_at':read(ROOT/'data/rules/kards-v218.json')['verified_at'] if args.verify else datetime.now(timezone.utc).isoformat(),
         'sources_manifest_sha256':sha(sources/'manifest.json'),
         'rules':{'non_hq_count':39,'ally_max':12,'copy_limits':{'Standard':4,'Limited':3,'Special':2,'Elite':1},
                  'ally_elite_allowed':False,'classic_requires_reserve':True,
                  'wildcard_cost_by_rarity':{'Standard':1,'Limited':1,'Special':1,'Elite':1}},
         'nations':nations,'cards':cards,
         'sources':manifest['sources'],
         'implementation_evidence':{'constructible':'showSpawnables=false; exact IDs, compare entire node to official pinned catalog',
          'exile_and_ally_elite':'artifacts/item-0003/official-3653-8778751a5604d231.js and official-4487-7d5b3ae71c1ba450.js'},
         'scope':'Local validation at captured version; no account/client acceptance or license approval'}
canonical=json.dumps(profile,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()
profile['profile_version']=hashlib.sha256(canonical).hexdigest()
target=ROOT/'data/rules/kards-v218.json'
if args.verify:
    assert profile==read(target), 'Profile does not reproduce from captured official sources'
    evidence={'result':'PASS','game_version':218,'profile_version':profile['profile_version'],
              'collectible':len(collectible),'excluded':len(cards)-len(collectible),
              'source_records':len(manifest['records']),
              'assertions':['all source hashes','official current version218','paged unique collectible IDs',
                            'entire collectible nodes equal pinned catalog','exact reconstructed profile'],
              'scope':'offline evidence verification; current version means captured official page, not a live query'}
    (ROOT/'artifacts/item-0005/profile-verification.json').write_text(json.dumps(evidence,indent=2)+'\n',encoding='utf-8')
elif target.exists(): raise ValueError('Profile already exists; choose a new version path')
else: target.write_text(json.dumps(profile,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'version':profile['profile_version'],'collectible':len(collectible),
                  'excluded':len(cards)-len(collectible)}))
