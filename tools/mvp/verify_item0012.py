"""Offline independent feasibility oracle and ITEM-0012-only evidence recorder."""
import argparse
import copy
import hashlib
import itertools
import json
import random
import subprocess
import sys
from engine import Catalog, ROOT, validate
from build import construct
from build_feasibility import solve


def run(record=False):
    out=ROOT/'artifacts/item-0012'
    out.mkdir(exist_ok=True)
    c=Catalog(); checks=[]; rng=random.Random(12)
    # Independent exhaustive enumeration of small resource problems, including
    # non-unit craft costs, core costs, ally slots and mandatory reserve cards.
    for case in range(120):
        toy=copy.deepcopy(c)
        rules=toy.profile['rules']
        rules.update(non_hq_count=6, ally_max=2, copy_limits={'Standard':2,'Limited':2},
                     wildcard_cost_by_rarity={'Standard':2,'Limited':1})
        pool=[]
        for i in range(6):
            pool.append({'card_id':str(i),'rarity':rng.choice(['Standard','Limited']),
                         'faction':rng.choice(['Germany','France']), 'exile':None,
                         'reserved':rng.choice([True,False])})
        toy.cards={e['card_id']:e for e in pool}
        mode=rng.choice(['standard','classic'])
        pool=[e for e in pool if mode=='classic' or not e['reserved']]
        inventory={str(i):rng.randrange(3) for i in range(6)}
        policy=rng.choice(['ignore','owned_only','craft'])
        budget={'Standard':rng.randrange(9),'Limited':rng.randrange(5)}
        constraints={'inventory_policy':policy,'inventory':inventory,
                     'inventory_complete':True,'wildcards':budget}
        core={pool[0]['card_id']:1} if pool and case%3==0 else {}
        deck={'main':'Germany','ally':'France','cards':[{'card_id':k,'count':n} for k,n in core.items()]}
        feasible=False
        for counts in itertools.product(range(3),repeat=len(pool)):
            if sum(counts)!=6: continue
            if any(n<core.get(e['card_id'],0) for e,n in zip(pool,counts)): continue
            if sum(n for e,n in zip(pool,counts) if e['faction']=='France')>2: continue
            if mode=='classic' and not any(n and e['reserved'] for e,n in zip(pool,counts)): continue
            if policy=='owned_only' and any(n>inventory[e['card_id']] for e,n in zip(pool,counts)): continue
            if policy=='craft' and any(sum(max(0,n-inventory[e['card_id']])*rules['wildcard_cost_by_rarity'][r]
                for e,n in zip(pool,counts) if e['rarity']==r)>budget[r] for r in budget): continue
            feasible=True; break
        # Initial conflicting cores are normally rejected before solve().
        if policy=='owned_only' and any(n>inventory[k] for k,n in core.items()): continue
        if policy=='craft' and any(sum(max(0,n-inventory[k])*rules['wildcard_cost_by_rarity'][r]
            for k,n in core.items() if toy.cards[k]['rarity']==r)>budget[r] for r in budget): continue
        actual=solve(toy,deck,mode,constraints,pool)
        assert (actual['status']=='feasible')==feasible, (case,actual)
        checks.append('exhaustive oracle case '+str(case))
    samples=[]
    for main in ['Germany','Britain','USA','Soviet','Japan']:
        request={'main':main,'mode':'standard'}
        seed=construct(c,request)
        inv={e['card_id']:e['count'] for e in seed['deck']['cards']}
        request['constraints']={'inventory_policy':'owned_only','inventory_complete':True,'inventory':inv}
        result=solve(c,seed['deck'] | {'cards':[]},'standard',request['constraints'],
                     c.candidates(seed['deck'],'standard',request['constraints']))
        assert result['status']=='feasible'
        assert validate({'game_version':c.profile['game_version'],'mode':'standard','deck':result['deck'],
                         'constraints':request['constraints']},c.profile)['valid']
        assert c.parse(c.export(result['deck']))['cards']==result['deck']['cards']
        checks.append(main+' exact witness independently validated and code roundtrip')
        samples.append(result)
    empty=construct(c,{'main':'Germany','mode':'standard','constraints':{
        'inventory_policy':'owned_only','inventory_complete':True,'inventory':{}}})
    assert empty['status']=='infeasible' and empty['code'] is None
    assert empty['feasibility']['maximum_compatible_additions']==0
    checks.append('empty collection proven conflict no export'); samples.append(empty)
    unknown=construct(c,{'main':'Germany','mode':'standard','constraints':{
        'inventory_policy':'owned_only','inventory':{}}})
    assert unknown['status']=='search_exhausted' and unknown['feasibility']['status']=='indeterminate'
    checks.append('partial unknown inventory never proves infeasible'); samples.append(unknown)
    subprocess.run([sys.executable,str(ROOT/'tools/mvp/test_build.py')],check=True,cwd=ROOT)
    node='C:/Users/pc/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/bin/node.exe'
    subprocess.run([node,str(ROOT/'tools/mvp/test_build_browser.cjs')],check=True,cwd=ROOT)
    unit=json.loads((ROOT/'artifacts/item-0010/verification.json').read_text(encoding='utf-8'))
    browser=json.loads((ROOT/'artifacts/item-0010/browser-tests.json').read_text(encoding='utf-8'))
    assert unit['result']==browser['result']=='PASS'
    report={'result':'PASS','checks':checks,'assertions':len(checks),'samples':samples,
            'build_assertions':unit['assertions'],'browser':browser,
            'acceptance':[True,True,False], 'live_ai_verified':False,
            'strategy_quality_verified':False,'formal_gates':'not configured/not run',
            'files_sha256':{p:hashlib.sha256((ROOT/p).read_bytes()).hexdigest() for p in [
                'tools/mvp/build.py','tools/mvp/build_feasibility.py','tools/mvp/verify_item0012.py']}}
    (out/'verification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    if record:
        sys.path.insert(0,str(ROOT/'collab-system/platform'))
        import core as platform_core
        backup=out/'register-before.json'
        if not backup.exists():
            backup.write_text(json.dumps(next(i for i in platform_core.registry() if i['id']=='ITEM-0012'),ensure_ascii=False,indent=2),encoding='utf-8')
        platform_core.update_item({'id':'ITEM-0012','owner_role':'Codex','origin_session':'codex-item0012',
            'evidence':'docs/tasks/2026-10-02-ITEM-0012-从零构筑专项.md；重跑tools/mvp/verify_item0012.py --record；artifacts/item-0012/verification.json；'+str(len(checks))+'专项断言、64构筑断言、13实际Edge断言；精确资源可行性与独立穷举对照；真实AI/路线质量/本轮在线官方导入未验；bot可验证；正式门禁未配置未执行'})
        platform_core.record_verdict({'id':'ITEM-0012','status':'待验证','origin_session':'codex-item0012',
            'results':[{'index':1,'result':'pass','note':'国家、风格、目标、核心、收藏和预算输入经重跑'},
                       {'index':2,'result':'pass','note':'完整规则校验、精确搜索见证独立校验、代码往返及剪贴板断言通过'},
                       {'index':3,'result':'fail','note':'资源冲突精确证明、起手及合法自有替代已有证据；模型取胜路线语义与质量尚未验证'}],
            'note':'2/3，资源可行性不等于策略目标可行性；仅更新0012，不改前置/总项'})
    print(json.dumps({'result':'PASS','assertions':len(checks),'acceptance':'2/3'}))


if __name__=='__main__':
    parser=argparse.ArgumentParser(); parser.add_argument('--record',action='store_true')
    run(parser.parse_args().record)
