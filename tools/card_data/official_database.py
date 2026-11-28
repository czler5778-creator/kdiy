"""Build/verify official catalog; community snapshot is comparison only."""
import argparse
import hashlib
import json
import re
import sqlite3
from collections import Counter
from pathlib import Path
from database import ROOT, read, write, load_snapshot, digest

def official_nodes(folder):
    manifest = read(folder / 'manifest.json')
    nodes = []
    for record in manifest['records']:
        raw = (folder / record['file']).read_bytes()
        assert digest(raw) == record['sha256']
        page = json.loads(raw)['data']['cards']
        assert record['request']['variables']['offset'] == len(nodes)
        assert page['pageInfo']['count'] == manifest['total']
        batch = [e['node'] for e in page['edges']]
        assert len(batch) == min(100, manifest['total'] - len(nodes))
        nodes.extend(batch)
        assert page['pageInfo']['hasNextPage'] == (len(nodes) < manifest['total'])
    assert len(nodes) == manifest['total'] == len({n['cardId'] for n in nodes})
    return manifest, nodes

def context():
    # Official Next.js server-rendered context is embedded as a JS string.
    html = (ROOT / 'artifacts/item-0003/official-builder.html').read_text(encoding='utf-8')
    for match in re.finditer(r'self\.__next_f\.push\(\[1,', html):
        text, _ = json.JSONDecoder().raw_decode(html[match.end():])
        key = text.find('"currentGameVersion"')
        if key >= 0:
            start = text.rfind('{', 0, key)
            value, _ = json.JSONDecoder().raw_decode(text[start:])
            return value
    raise ValueError('Official context missing')

def normalize(node):
    c = node['json']
    return {'card_id':node['cardId'], 'official_node_id':node['id'],
            'import_id':node.get('importId'), 'name_zh':c.get('title',{}).get('zh-Hans'),
            'name_en':c.get('title',{}).get('en-EN'), 'nation':c.get('faction'),
            'type':c.get('type'), 'rarity':c.get('rarity'), 'deployment_cost':c.get('kredits'),
            'operation_cost':c.get('operationCost'), 'attack':c.get('attack'), 'defense':c.get('defense'),
            'effect':c.get('text',{}).get('zh-Hans'), 'keywords':c.get('attributes'),
            'set':c.get('set'), 'is_reserved':node.get('reserved'),
            'mode_availability':None, 'official_verified':True,
            'source':'https://herokuapi.kards.com/graphql', 'raw':node}

def compare(nodes, community):
    _, cards = load_snapshot(community)
    official = {n['cardId']:normalize(n) for n in nodes}
    third = {c['card_id']:c for c in cards}
    mappings = {'name_zh':'name_zh','name_en':'name_en','nation':'faction','type':'type',
                'rarity':'rarity','deployment_cost':'kredits','operation_cost':'operation_cost',
                'attack':'attack','defense':'defense','effect':'description',
                'keywords':'attributes','set':'set','is_reserved':'is_reserved','import_id':'import_id'}
    differences = []
    for ident in sorted(official.keys() & third.keys()):
        for field, other in mappings.items():
            if official[ident][field] != third[ident].get(other):
                differences.append({'card_id':ident,'field':field,'official':official[ident][field],
                                    'community':third[ident].get(other)})
    return {'official_only':sorted(official.keys()-third.keys()),
            'community_only':sorted(third.keys()-official.keys()), 'differences':differences,
            'difference_counts':dict(Counter(d['field'] for d in differences))}

def run(args):
    manifest, nodes = official_nodes(args.snapshot)
    ctx = context()
    game_version = ctx['currentGameVersion']['id']
    game_label = next(e['node']['name'] for e in ctx['gameVersions']['edges'] if e['node']['id']==game_version)
    normalized = sorted([normalize(n) for n in nodes], key=lambda c:c['card_id'])
    version = digest(json.dumps({'game_version':game_version,'context':ctx,'cards':normalized},sort_keys=True,
                                ensure_ascii=False,separators=(',',':')).encode())
    dbpath = ROOT / 'data/cards' / ('official-' + version + '.sqlite3')
    reportpath = ROOT / 'artifacts/item-0003/official-verification.json'
    manifest.update(game_version_id=game_version, game_version_label=game_label, update_frequency=None,
                    context_sha256=digest((ROOT / 'artifacts/item-0003/official-builder.html').read_bytes()),
                    license_for_target_app_verified=False, schema_version=1)
    if args.command == 'build':
        if dbpath.exists():
            raise ValueError('Version already exists')
        with sqlite3.connect(dbpath) as db:
            db.execute('CREATE TABLE versions (version TEXT PRIMARY KEY, metadata_json TEXT NOT NULL)')
            db.execute('INSERT INTO versions VALUES (?,?)', (version,json.dumps(manifest)))
            fields = [f for f in normalized[0] if f != 'raw']
            numeric = {'official_node_id','deployment_cost','operation_cost','attack','defense','is_reserved','official_verified'}
            db.execute('CREATE TABLE cards (' + ','.join('"'+f+'" '+('INTEGER' if f in numeric else 'TEXT') +
                       (' PRIMARY KEY' if f=='card_id' else '') for f in fields) + ', missing_fields TEXT NOT NULL, raw_json TEXT NOT NULL)')
            for card in normalized:
                vals = [json.dumps(card[f],ensure_ascii=False) if isinstance(card[f],(dict,list)) else card[f] for f in fields]
                missing = [f for f in fields if card[f] is None]
                db.execute('INSERT INTO cards VALUES ('+','.join('?' for _ in range(len(fields)+2))+')',
                           [*vals,json.dumps(missing),json.dumps(card['raw'],ensure_ascii=False)])
            db.execute('CREATE TABLE nations (id INTEGER PRIMARY KEY, data_json TEXT NOT NULL)')
            for edge in ctx['nations']['edges']:
                node=edge['node']; db.execute('INSERT INTO nations VALUES (?,?)',(node['id'],json.dumps(node)))
            # Proven identity does not resolve target-app licensing or mode rules.
            db.execute('CREATE VIEW recommendation_cards AS SELECT * FROM cards WHERE 0')
        write(ROOT / 'data/cards/official-context.json',ctx)
        write(ROOT / 'artifacts/item-0003/source-comparison.json',compare(nodes,args.community))
    with sqlite3.connect(f'file:{dbpath.as_posix()}?mode=ro',uri=True) as db:
        db.row_factory=sqlite3.Row
        assert db.execute('PRAGMA integrity_check').fetchone()[0]=='ok'
        assert db.execute('SELECT version FROM versions').fetchone()[0]==version
        assert json.loads(db.execute('SELECT metadata_json FROM versions').fetchone()[0])==manifest
        actual={r['card_id']:dict(r) for r in db.execute('SELECT * FROM cards')}
        assert len(actual)==len(normalized)
        for expected in normalized:
            row=actual[expected['card_id']]
            assert json.loads(row['raw_json'])==expected['raw']
            for f,v in expected.items():
                if f=='raw': continue
                assert (json.loads(row[f]) if isinstance(v,(dict,list)) else row[f])==v
            assert json.loads(row['missing_fields'])==[f for f,v in expected.items() if f!='raw' and v is None]
        assert db.execute('SELECT count(*) FROM recommendation_cards').fetchone()[0]==0
        assert {r['id']:json.loads(r['data_json']) for r in db.execute('SELECT * FROM nations')}=={e['node']['id']:e['node'] for e in ctx['nations']['edges']}
    comparison=compare(nodes,args.community)
    assert comparison==read(ROOT / 'artifacts/item-0003/source-comparison.json')
    coverage={f:{'null':sum(c[f] is None for c in normalized),'empty':sum(c[f] in ('',[]) for c in normalized)} for f in normalized[0] if f!='raw'}
    report={'result':'PASS', 'version':version,'database':str(dbpath.relative_to(ROOT)),
            'official_cards':len(nodes),'game_version_id':game_version,'game_version_label':game_label,'coverage':coverage,
            'nation_context_count':len(ctx['nations']['edges']),
            'comparison':{k:v for k,v in comparison.items() if k!='differences'},
            'assertions':['official response hashes/count/pagination/unique IDs','content-addressed version',
                          'all normalized fields and raw JSON equal official source','SQLite integrity',
                          'unknowns remain NULL','official nation/HQ context','recomputed source comparison',
                          'unapproved recommendation view empty'],
            'not_verified':['target-app license','cross-release ID stability','API SLA/update frequency',
                            'per-mode legality','official API includes every client-only special card']}
    write(reportpath,report)
    print(json.dumps({k:v for k,v in report.items() if k!='coverage'},ensure_ascii=True,indent=2))

if __name__=='__main__':
    p=argparse.ArgumentParser(); p.add_argument('command',choices=['build','verify'])
    p.add_argument('--snapshot',type=Path,required=True); p.add_argument('--community',type=Path,required=True)
    run(p.parse_args())
