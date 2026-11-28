"""Verify current receipts and optionally record partial MVP acceptance."""
import argparse
import hashlib
import json
import sys
from collections import Counter
from engine import Catalog, ROOT, validate
from verify_official_import import compare

ART=ROOT/'artifacts/item-0001'
def read(name):return json.loads((ART/name).read_text(encoding='utf-8'))
def write(name,value):(ART/name).write_text(json.dumps(value,ensure_ascii=False,indent=2),encoding='utf-8')
def verify_base():
    c=Catalog(); engine=read('engine-tests.json');models=read('model-tests.json');browser=read('browser-tests.json')
    assert all(r['result']=='PASS' for r in [engine,models,browser])
    assert engine['test_groups']==12 and models['test_groups']==4 and len(browser['checks'])==19
    assert browser['model_calls']==11 and not browser['page_errors']
    official=read('official-builder-probe.json')
    assert official['result']=='PASS' and len(official['cases'])==3
    for sample in official['cases']:
        assert sample['result']=='PASS' and '40/40' in sample['body']
        deck=c.parse(sample['code'])
        capture=next(r for r in sample['requests'] if r['response'].get('data',{}).get('getCardsByImportCode'))
        compare(c,deck,capture['response'])
        assert Counter(capture['request']['variables']['codes'])==Counter({c.cards[e['card_id']]['import_id']:e['count'] for e in deck['cards']})
    owner=read('owner-confirmed-request.json');proposal=read('owner-confirmed-fixture-result.json')
    assert owner['constraints']=={'max_replacements':3,'locked_cards':['102_grenadier']}
    assert proposal['validation']['valid'] and proposal['status']=='proposed'
    check=validate({'game_version':218,'mode':owner['mode'],'deck':proposal['deck'],
        'original_deck':proposal['original'],'constraints':owner['constraints']},c.profile)
    assert check['valid'] and check['metrics']['replacements']==1
    comparison=proposal['goal_comparison'];assert comparison['early_count_delta']==1 and comparison['mean_cost_delta']<0
    results={}  # Top-level verdict is computed by verify_epic from current child receipts.
    files=[p for p in (ROOT/'tools/mvp').rglob('*') if p.is_file() and '__pycache__' not in str(p)]
    summary={'result':'PARTIAL','delivery_type':'bot可验证','game_version':218,
        'engine_groups':12,'model_groups':4,'browser_assertions':19,'controlled_model_http_calls':11,
        'official_browser_imports':3,'official_browser_verified':True,'game_client_verified':False,
        'live_ai_verified':False,'owner_example_confirmed':True,'acceptance':{'1':'fail','2':'fail'},
        'owner_example_metrics':{'replacements':1,'core_copies':4,'early_copies_before':16,'early_copies_after':17,
            'mean_cost_before':comparison['before']['mean_cost'],'mean_cost_after':comparison['after']['mean_cost']},
        'formal_gates':'not configured/not run','child_results':results,
        'current_file_hashes':{p.relative_to(ROOT).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in files},
        'evidence_hashes':{name:hashlib.sha256((ART/name).read_bytes()).hexdigest() for name in ['engine-tests.json','model-tests.json','browser-tests.json','official-builder-probe.json','owner-confirmed-request.json','owner-confirmed-fixture-result.json']}}
    return summary

def run(record=False):
    from verify_epic import run as verify_epic
    return verify_epic(record=record)

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--record',action='store_true');args=parser.parse_args();run(args.record)
