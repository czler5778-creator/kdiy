"""Public construction contract: an unsupported victory explanation cannot pass review."""
import copy
import json
from engine import Catalog, ROOT
from build import construct, construct_ai

def run():
    c=Catalog();p={'main':'Germany','mode':'standard','workflow':True,'goal':'行动成长'}
    result=construct(c,p)
    assert result['workflow']['status']=='not_reviewed'
    seed=result['deck'];bad={'cards':seed['cards'],'plan':'保证胜率，任意单位都能抽牌'}
    failed=construct_ai(c,p,lambda ctx:copy.deepcopy(bad))
    assert failed['status']=='retry_exhausted' and failed['code'] is None
    p['core']=[{'card_id':'102_grenadier','count':4}]
    seed=construct(c,p)['deck']
    def row(description):return {'description':description,'conditions':'受控契约样例，不证明真实策略质量',
                                'card_ids':['102_grenadier'],'facts':[{'card_id':'102_grenadier','field':'effect_contains','value':'行动后，升为老兵。'}]}
    w={'layers':[{**row('受控五层样例'),'stage':i,'decision':'保留核心','rejected_alternative':'未评估其他方案','uncertainty':'时序未模拟'} for i in range(1,6)],
       'win_condition':row('受控策略推断'),'resource_plan':row('资源仍需审查'),
       'opening':[row('考虑保留第102掷弹兵团')],
       'scenarios':[{**row('按局势调整，不假设确定上手'),'name':name} for name in ['来源先到','收益先到','关键牌晚到','重复核心','轴被打断']],
       'strength_reason':'受控接口样例，不提供环境强度结论','risks':'未验证完整语义'}
    response={'cards':seed['cards'],'plan':'受控策略推断','workflow':w}
    valid=construct_ai(c,p,lambda ctx:copy.deepcopy(response))
    assert valid['status']=='proposed' and valid['workflow']['status']=='facts_checked'
    assert c.parse(valid['code'])['cards']==valid['deck']['cards']
    invalid=[]
    false_fact=copy.deepcopy(response);false_fact['workflow']['win_condition']['facts'][0]['value']='行动后，抽 2 张牌';invalid.append(false_fact)
    fake_id=copy.deepcopy(response);fake_id['workflow']['opening'][0]['card_ids']=['DIY'];invalid.append(fake_id)
    missing_scenario=copy.deepcopy(response);missing_scenario['workflow']['scenarios'].pop();invalid.append(missing_scenario)
    missing_layer=copy.deepcopy(response);missing_layer['workflow']['layers'].pop();invalid.append(missing_layer)
    malformed_layer=copy.deepcopy(response);malformed_layer['workflow']['layers'][0]=None;invalid.append(malformed_layer)
    for wrong in [True,None,'1']:
        numeric=copy.deepcopy(response);numeric['workflow']['win_condition']['facts']=[{'card_id':'102_grenadier','field':'kredits','value':wrong}];invalid.append(numeric)
    for value in invalid:
        r=construct_ai(c,p,lambda ctx:copy.deepcopy(value));assert r['status']=='retry_exhausted' and r['code'] is None
    corrected=iter([false_fact,response]);r=construct_ai(c,p,lambda ctx:copy.deepcopy(next(corrected)))
    assert r['status']=='proposed' and '牌效事实' in r['attempts'][0]['issues'][0]['message']
    art=ROOT/'artifacts/item-0012';art.mkdir(exist_ok=True)
    (art/'layered-fixture.json').write_text(json.dumps(response,ensure_ascii=False),encoding='utf-8')
    (art/'layered-tests.json').write_text(json.dumps({'result':'PASS','groups':8,'scope':'Public construct/construct_ai and actual code roundtrip; controlled model, not semantic quality'},ensure_ascii=False),encoding='utf-8')
    print('PASS 8 layered public contract groups')

if __name__=='__main__':run()
