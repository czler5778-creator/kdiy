"""Re-runnable collection boundary and missing-cost assertions."""
import copy,json,sys,hashlib
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT/'tools/mvp'))
from collection import normalize,report
from engine import Catalog
catalog=Catalog();p=catalog.profile
fixture=json.loads((ROOT/'artifacts/item-0001/fixture-proposal.json').read_text(encoding='utf-8'));deck=fixture['original'];ident=deck['cards'][0]['card_id'];rarity=p['cards'][ident]['rarity']
c={'schema_version':1,'game_version':p['game_version'],'inventory_policy':'craft','inventory':{e['card_id']:e['count'] for e in deck['cards']},'inventory_complete':True,'wildcards':{r:10 for r in p['rules']['copy_limits']}}
c['inventory'][ident]-=1
checks=[]
r=report(c,deck,p);assert r['missing_cards']=={ident:1} and r['wildcards_required']=={rarity:1};checks.append('exact deficit and one matching wildcard')
fault=copy.deepcopy(p);fault['rules']['wildcard_cost_by_rarity'][rarity]=None
r=report(c,deck,fault);assert r['unknown_costs']==[ident] and r['wildcards_required'] is None and not r['known_wildcards_required'];checks.append('injected unknown cost never becomes zero or confirmed total')
partial=copy.deepcopy(c);partial['inventory']={ident:c['inventory'][ident]};partial['inventory_complete']=False
r=report(partial,deck,p);assert r['unknown_owned'] and r['missing_cards']=={ident:1} and r['wildcards_required'] is None;checks.append('partial inventory retains known deficits and unknown quantities')
no_budget=copy.deepcopy(c);no_budget['wildcards']={};assert report(no_budget,deck,p)['unknown_budget']==[rarity];checks.append('missing budget explicitly unknown')
for bad in [True,-1,1.5,'1']:
 invalid=copy.deepcopy(c);invalid['inventory'][ident]=bad
 try: normalize(invalid,p)
 except ValueError: pass
 else: raise AssertionError(bad)
checks.append('noninteger and negative quantities rejected')
assert normalize(json.loads(json.dumps(c)),p)==c;checks.append('file schema roundtrip')
out=ROOT/'artifacts/item-0011';out.mkdir(exist_ok=True)
result={'result':'PASS','checks':checks,'game_version':p['game_version'],'profile_version':p['profile_version']}
(out/'unit.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8');print(json.dumps({'result':'PASS','checks':len(checks)}))
