"""Official snapshot/owner plans and controlled public chains; no live AI."""
import copy,json
from engine import Catalog,ROOT,InputError,recommend
from deck_methods import review,compare,card_roles,owner_sources
from build import construct,construct_ai

def run():
    c=Catalog(); reports=[]
    samples,_=owner_sources()
    for sample in samples:
        d=c.parse(sample['code']);r=review(c,d)
        assert r['owner_plan']['description']==sample['description']
        assert r['owner_plan']['resource_plan']==sample['resource_plan']
        assert r['owner_plan']['avoid']==sample['avoid']
        assert r['metrics']['total']==39 and len(r['scenarios'])==5
        assert r['verdicts']['strategy_quality']=='未验证'
        ids={e['card_id'] for e in d['cards']}
        for a in r['axes']:
            assert a['sources'] and a['payoffs'] and a['conditions']
            assert set(a['sources']+a['payoffs'])<=ids
            assert a['deployment_range'] and a['status'].startswith('候选')
            for e in a['evidence']:
                fact=c.official_details(e['card_id'])
                assert all(e[k]==fact[k] for k in ['effect','cost','operation_cost'])
        for s in r['scenarios']:
            assert s['action'] and s['return_stage'] in range(1,6)
            assert all(set(a['sources']+a['payoffs'])<=ids for a in s['axes'])
        reports.append(r)
    assert len(reports)==11
    empty=next(r for r in reports if r['owner_plan']['name']=='美澳空手')
    assert '空手与补牌可以兼容' in empty['resource_note']
    veteran=next(r for r in reports if r['owner_plan']['name']=='德苏老兵')
    axis=next(a for a in veteran['axes'] if a['id']=='veteran')
    assert axis['operation_range'] and axis['conditions']
    from deck_methods import axis_candidates
    generated=axis_candidates(c,[c.cards[i] for i in ['production_order','b17_flying_fortress']],'高油',{'b17_flying_fortress'})
    assert any('条件生成链' in a['reason'] for a in generated['production_order'])
    assert all(a['basis'] for a in generated['production_order'])
    gr=review(c,{'main':'USA','ally':None,'cards':[{'card_id':i,'count':1} for i in ['production_order','b17_flying_fortress']]})
    assert any('条件生成链' in p['reason'] for a in gr['axes'] for p in a['relations'])
    # Losing exact copy identity must drop the owner's full-deck interpretation.
    changed=c.parse(samples[0]['code']);changed=copy.deepcopy(changed)
    changed['cards'][0]['count']-=1
    assert review(c,changed)['owner_plan'] is None
    assert 'draw' not in card_roles({'effect':'敌方抽取 2 张牌。','type':'order'})
    assert 'ramp' not in card_roles({'effect':'敌方获得 1 个指挥点槽。','type':'order'})
    assert 'pressure' not in card_roles({'cost':12,'effect':'','type':'order'})
    from test_engine import CODE,CHANGE,request
    captured=[]
    out=recommend(c,request(),lambda context:(captured.append(context) or copy.deepcopy(CHANGE)))
    assert out['status']=='proposed' and captured[0]['construction_method']['seed_review']['axes'] is not None
    assert out['construction_review']['review_id']==review(c,out['deck'],request()['goal'])['review_id']
    assert out['method_iteration']['before_review_id']!=out['method_iteration']['after_review_id']
    assert out['method_iteration']['card_changes']
    payload={'main':'Germany','ally':'Soviet','mode':'standard','goal':'老兵质量中速','style':'balanced',
             'core':[{'card_id':'102_grenadier','count':4},{'card_id':'panzer_iic','count':3}]}
    seed=construct(c,payload);captured=[]
    assert any(e['axis_links'] for e in seed['method_decisions'])
    assert all(link['conditions'] for e in seed['method_decisions'] for link in e['axis_links'])
    out=construct_ai(c,payload,lambda context:(captured.append(context) or {'cards':seed['deck']['cards'],'plan':'受控方法验证'}))
    assert out['status']=='proposed' and captured[0]['construction_method']['instructions']
    assert out['construction_review']['review_id']==review(c,out['deck'],payload['goal'],payload['style'])['review_id']
    assert out['method_decisions']==[] and out['seed_method_decisions']==seed['method_decisions']
    noaxis={**seed['deck'],'cards':[{'card_id':'102_grenadier','count':4}]}
    before=review(c,noaxis);after=review(c,seed['deck'],payload['goal'])
    assert all(i['action'] and i['return_stage'] for i in before['issues'])
    assert 'GOAL_UNDEFINED' in compare(before,after)['removed_flags']
    from deck_resources import inspect
    path={'budget':1,'hand':{'102_grenadier':1},'actions':[{'kind':'deploy','card_id':'102_grenadier'},{'kind':'operate','card_id':'102_grenadier'}]}
    blocked=inspect(c,seed['deck'],path)
    assert blocked['trace'][1]['gap']=='当前预算不足' and blocked['remaining_budget']==0
    enough=inspect(c,seed['deck'],{**path,'budget':2})
    assert enough['facts_check']=='printed_costs_checked' and enough['remaining_budget']==0
    assert all(t['unknown_conditions'] for t in enough['trace'])
    tutor=next(r for r in reports if r['owner_plan']['id']=='us-uk-defensive-ramp')
    td=c.parse(next(s['code'] for s in samples if s['id']=='us-uk-defensive-ramp'))
    tied=inspect(c,td,{'budget':0})['retrieval'][0]
    assert {a['card_id'] for a in tied['candidates']}=={'the_war_machine','usaaf'} and tied['guaranteed_target'] is None
    held=next(e['count'] for e in td['cards'] if e['card_id']=='usaaf')
    unique=inspect(c,td,{'budget':0,'hand':{'usaaf':held}})['retrieval'][0]
    assert unique['guaranteed_target']=='the_war_machine'
    try:inspect(c,td,{'budget':0,'deployed':{'usaaf':held}})
    except InputError:pass
    else:raise AssertionError('deployed order altered retrieval')
    assert all(t['return_stage']==3 for t in blocked['trace'] if t['gap'])
    for goal,style in [(None,None),('',[]),('x'*4001,None)]:
        try:review(c,seed['deck'],goal,style)
        except InputError:pass
        else:raise AssertionError('invalid input accepted')
    (ROOT/'artifacts/deck-methods/owner-reports.json').write_text(json.dumps(reports,ensure_ascii=False,indent=2),encoding='utf8')
    print('PASS 11 owner plans, axis sources/payoffs/costs/conditions, five adverse cases, empty-hand/draw compatibility')
    print('PASS exact identity loss, enemy-resource/high-cost counterexamples, public controlled AI/recommend contexts and final binding, return-stage iteration, malformed input')
    print('PASS printed deployment/action shortage, sufficient budget, tutor tie and hand subtraction; effect execution remains unknown')

if __name__=='__main__':run()
