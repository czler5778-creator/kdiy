"""Rerunnable official-v218 construction and resource boundary assertions."""
import copy
import hashlib
import json
from engine import Catalog, ROOT, InputError, validate
from build import construct, construct_ai

def run():
    c=Catalog(); checks=[]; samples=[]
    def expect(name,condition):
        assert condition,name
        checks.append(name)
    def build(**extra): return construct(c,{'main':'Germany','mode':'standard',**extra})
    decks=[]
    for main in ['Germany','Britain','USA','Soviet','Japan']:
        for style in ['aggro','balanced','control']:
            r=build(main=main,style=style)
            expect(main+' '+style,r['status']=='proposed' and r['validation']['valid'])
            expect(main+' '+style+' roundtrip',c.parse(r['code'])['cards']==r['deck']['cards'])
            decks.append(r)
    r=build(ally='France',core=[{'card_id':'102_grenadier','count':4}])
    expect('core minimum',next(e['count'] for e in r['deck']['cards'] if e['card_id']=='102_grenadier')==4)
    expect('core final validated',r['validation']['valid'])
    inventory={e['card_id']:e['count'] for e in r['deck']['cards']}
    owned={'inventory_policy':'owned_only','inventory_complete':True,'inventory':inventory}
    r2=build(ally='France',constraints=owned)
    expect('owned only full deck',r2['status']=='proposed' and r2['validation']['metrics']['missing_cards']=={})
    budget={k:39 for k in c.profile['rules']['copy_limits']}
    craft={'inventory_policy':'craft','inventory_complete':True,'inventory':{},'wildcards':budget}
    r3=build(constraints=craft)
    required=r3['validation']['metrics']['wildcards_required']
    expect('craft cost 39 copies',r3['status']=='proposed' and sum(required.values())==39)
    expect('budget remaining',all(r3['validation']['metrics']['wildcards_remaining'][k]==budget[k]-required[k] for k in budget))
    expect('cost provenance',r3['cost_provenance']['sources']['wildcards'].startswith('https://support.kards.com/'))
    exact={**craft,'wildcards':required}
    r4=build(constraints=exact)
    expect('exact budget accepted',r4['status']=='proposed')
    empty={**craft,'wildcards':{k:0 for k in budget}}
    expect('zero budget no export',build(constraints=empty)['code'] is None)
    expect('empty collection no export',build(constraints={**owned,'inventory':{}})['code'] is None)
    expect('incomplete collection no export',build(constraints={'inventory_policy':'owned_only','inventory':{}})['code'] is None)
    expect('core exceeds copies',build(core=[{'card_id':'102_grenadier','count':5}])['status']=='rejected')
    expect('same nation rejected',build(ally='Germany')['status']=='rejected')
    expect('unknown card rejected',build(core=[{'card_id':'DIY','count':1}])['status']=='rejected')
    expect('negative owned rejected',build(constraints={**owned,'inventory':{'102_grenadier':-1}})['status']=='rejected')
    expect('boolean budget rejected',build(constraints={**craft,'wildcards':{'Standard':True}})['status']=='rejected')
    expect('core unavailable owned',build(core=[{'card_id':'102_grenadier','count':4}],constraints={**owned,'inventory':{}})['status']=='rejected')
    for mode in ['classic']:
        classic=build(mode=mode)
        expect('classic reserve and roundtrip',classic['status']=='proposed' and classic['validation']['metrics']['reserve_count']>0 and c.parse(classic['code'])['cards']==classic['deck']['cards'])
    modified=copy.deepcopy(c); modified.profile['rules']['wildcard_cost_by_rarity']['Standard']=None
    unknown=construct(modified,{'main':'Germany','mode':'standard','core':[{'card_id':'102_grenadier','count':1}],'constraints':craft})
    expect('unknown cost never zero',unknown['status']=='rejected' and any(i['code']=='UNKNOWN_CRAFT_COST' for i in unknown['validation']['issues']))
    for invalid in [{'style':'unknown'},{'core':[{'card_id':'102_grenadier','count':True}]},{'constraints':{'locked_cards':[]}},{'main':[]}]:
        try: build(**invalid)
        except InputError: checks.append('invalid input '+str(invalid))
        else: raise AssertionError(invalid)
    expect('deterministic',build()==build())
    expect('style changes deck',decks[0]['deck']['cards']!=decks[2]['deck']['cards'])
    request={'main':'Germany','mode':'standard','constraints':craft}
    response={'cards':r3['deck']['cards'],'plan':'受控方案按真实卡牌费用规划；非真实AI质量证据'}
    ai=construct_ai(c,request,lambda ctx:response)
    expect('AI full deck constraints',ai['status']=='proposed' and ai['validation']['valid'])
    sequence=[]
    def corrected(ctx):
        sequence.append(ctx.get('correction'))
        return {'cards':[{'card_id':'DIY','count':39}],'plan':'非法'} if len(sequence)==1 else response
    ai=construct_ai(c,request,corrected)
    expect('AI correction then success',ai['status']=='proposed' and len(ai['attempts'])==2 and sequence[1])
    requested_goal='德国步兵配合坦克抢前线，增加过牌，保留核心'
    goals=[]
    def with_goal(ctx):
        goals.append(ctx['goal'])
        return {'cards':[],'plan':'非法'} if len(goals)==1 else response
    ai=construct_ai(c,{**request,'goal':requested_goal},with_goal)
    expect('free goal reaches initial and correction calls',goals==[requested_goal,requested_goal] and ai['goal']==requested_goal and ai['status']=='proposed')
    expect('omitted goal remains compatible',construct_ai(c,request,lambda ctx:response)['goal']=='')
    for value in [None,{},'字'*2001]:
        try: build(goal=value)
        except InputError: checks.append('invalid build goal '+type(value).__name__)
        else: raise AssertionError('invalid goal accepted')
    ai=construct_ai(c,request,lambda ctx:{'cards':[],'plan':'非法'})
    expect('AI retries bounded no export',ai['status']=='retry_exhausted' and len(ai['attempts'])==3 and ai['code'] is None)
    ai=construct_ai(c,{**request,'core':[{'card_id':'102_grenadier','count':4}]},lambda ctx:{'cards':decks[2]['deck']['cards'],'plan':'丢弃核心'})
    expect('AI cannot remove core',ai['status']=='retry_exhausted')
    def offline(ctx): raise OSError('offline')
    expect('AI service error no code',construct_ai(c,request,offline)['status']=='service_error')
    samples=[r,r2,r3,r4,classic,unknown]
    out=ROOT/'artifacts/item-0010'; out.mkdir(exist_ok=True)
    files=['tools/mvp/build.py','tools/mvp/test_build.py','tools/mvp/server.py','tools/mvp/engine.py','tools/mvp/web/app.js','tools/mvp/web/index.html','tools/mvp/test_build_browser.cjs']
    report={'result':'PASS','assertions':len(checks),'checks':checks,'samples':samples,
            'files_sha256':{p:hashlib.sha256((ROOT/p).read_bytes()).hexdigest() for p in files},
            'live_ai_verified':False,'official_online_import_verified':False,'formal_gates':'not configured/not run'}
    (out/'verification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({'result':'PASS','assertions':len(checks)}))

if __name__=='__main__': run()
