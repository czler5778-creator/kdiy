"""Offline understanding assertions, including unseen decks and novel AI axes."""
import copy
import json
from engine import ROOT, Catalog, validate, InputError
from understanding import analyze, enrich


def run():
    c=Catalog();audit=json.loads((ROOT/'artifacts/item-0015/owner-deck-audit.json').read_text(encoding='utf-8'))
    checks=[];reports=[]
    for row in audit['decks']:
        r=analyze(c,row['deck']); assert len(r['matched_plans'])==1
        assert r['axes'] and r['pairs'] and r['matched_plans'][0]['name']==row['name']
        assert all(axis['pair_count']>0 for axis in r['axes'])
        ids={e['card_id'] for e in row['deck']['cards']}
        assert all(p['left']['card_id'] in ids and p['right']['card_id'] in ids for p in r['pairs'])
        reports.append({'name':row['name'],'axes':len(r['axes']),'pairs':len(r['pairs'])})
    checks.append('11 owner decks retain exact plans and reveal mechanisms/pairs backed by in-deck IDs')
    deck=c.parse((ROOT/'artifacts/item-0001/example-code.txt').read_text(encoding='utf-8'))
    new=copy.deepcopy(deck)
    next(e for e in new['cards'] if e['card_id']=='1_infantry_regiment')['count']-=1
    new['cards'].append({'card_id':'22_infantry_regiment','count':1})
    assert validate({'game_version':c.profile['game_version'],'mode':'standard','deck':new,'constraints':{}},c.profile)['valid']  # 轮 421：按现行版本校验，不再写死 218
    local=analyze(c,new); assert not local['matched_plans']
    assert all(axis['pair_count']>0 for axis in local['axes'])
    checks.append('Previously unseen valid card-copy composition analyzed without template match')
    ids=[e['card_id'] for e in new['cards']]
    novel={'summary':'受控测试：新机制推断，非真实AI质量',
           'axes':[{'name':'全新自定义轴','card_ids':ids[:2],'description':'探索未在本地枚举中的组合','conditions':'待核查'}],
           'pairs':[],'phases':[{'name':'准备','card_ids':[ids[0]],'description':'测试阶段'}],
           'uncertainties':['测试未知机制']}
    enriched=enrich(c,local,copy.deepcopy(novel),new)
    assert enriched['ai']['axes'][0]['name']=='全新自定义轴'
    assert enriched['ai']['axes'][0]['evidence'][0]['effect']==c.cards[ids[0]]['effect']
    checks.append('Novel AI axis names accepted and actual effect text attached independently')
    def refused(value):
        try:enrich(c,local,value,new)
        except InputError:return
        raise AssertionError('Bad AI report accepted')
    invalid=copy.deepcopy(novel);invalid['axes'][0]['card_ids']=['not-in-deck'];refused(invalid)
    invalid=copy.deepcopy(novel);invalid['axes'][0]['conditions']='';refused(invalid)
    invalid=copy.deepcopy(novel);invalid['pairs']=novel['axes']*61;refused(invalid)
    refused({'changes':[]});refused([])
    checks.append('Hallucinated IDs, missing conditions, excessive rows and wrong schema rejected')
    empty=next(x for x in audit['decks'] if x['id']=='us-au-empty-hand')
    assert any('抽牌与空手兼容性' in a['conditions'] for a in analyze(c,empty['deck'])['axes'])
    checks.append('Empty-hand axis records unloading/zero timing, no blanket draw penalty')
    before=copy.deepcopy(new);analyze(c,new);assert new==before
    checks.append('Understanding never mutates original deck')
    cases={'denial':['mi5','punish'],'attack4':['panzer_ivh','case_blue'],
           'removal':['shifting_attack','iosef_stalin_ii'],'veteran':['102_grenadier','panzer_iic'],
           'transform':['victory_banners','312th_novgorod'],'operation':['panzer_ivh','3_panzergrenadier']}
    for axis,card_ids in cases.items():
        fixture={'cards':[{'card_id':i,'count':1} for i in card_ids]}
        r=analyze(c,fixture)
        assert any(a['id']==axis for a in r['axes']),axis
        one=analyze(c,{'cards':[fixture['cards'][0]]})
        assert not any(a['id']==axis for a in one['axes']),axis
        assert all(a['pair_count']>0 for a in r['axes'])
    veteran=analyze(c,{'cards':[{'card_id':'12th_guards_mechanised','count':1},{'card_id':'panzer_iic','count':1}]})
    ev=next(a for a in veteran['axes'] if a['id']=='veteran')['support'][0]
    assert '抽 2 张牌' in ev['promoted_effect'] and ev['effect']==c.cards[ev['card_id']]['effect']
    checks.append('Six owner axes appear with real component pairs, hide single components, preserve raw text and expose linked veteran effects')
    high=analyze(c,{'cards':[{'card_id':'b17_flying_fortress','count':1},{'card_id':'2nd_michigan','count':1}]})
    assert any(a['id']=='high_operation' for a in high['axes'])
    walking=analyze(c,{'cards':[{'card_id':'3_panzergrenadier','count':1},{'card_id':'lotta_svrd','count':1}]})
    assert not any(a['id']=='high_operation' for a in walking['axes'])
    checks.append('High operation requires real high-cost partner; ordinary walking association cannot prove high-oil axis')
    generated=analyze(c,{'cards':[{'card_id':'production_order','count':1},{'card_id':'b17_flying_fortress','count':1}]})
    oil=next(a for a in generated['axes'] if a['id']=='high_operation')
    production=next(e for e in oil['core'] if e['card_id']=='production_order')
    fs=production['axis_features']['high_operation']
    assert any(f['role']=='generated_component' and f['generated_card_id']=='b24d' and 'high_threshold' in f['generated_roles'] for f in fs)
    assert not any(f['role']=='high_base' for f in fs)
    assert '生成' in next(p['reason'] for p in generated['pairs'] if p['right']['card_id']=='production_order' and p['axis']==oil['name'])
    checks.append('Production order links generated B-24D payoff without inheriting aircraft operation cost')
    for axis,ids in [('smoke_loss',['night_raid','hirosaki_brigade']),('mobilize',['airdrop','155_c_modle_1917']),('attack4',['production_order','case_blue'])]:
        indirect=analyze(c,{'cards':[{'card_id':i,'count':1} for i in ids]})
        assert any(a['id']==axis for a in indirect['axes'])
        assert any('条件生成链' in p['reason'] for p in indirect['pairs'] if p['axis']==next(a['name'] for a in indirect['axes'] if a['id']==axis))
    no_deploy=analyze(c,{'cards':[{'card_id':'fiat_br_20','count':1},{'card_id':'186th_folgore','count':1}]})
    assert not any(a['id']=='alpine' for a in no_deploy['axes'])
    checks.append('Indirect smoke/mobilize/attack roles work across axes; battlefield joining does not trigger deployment-only payoff')
    art=ROOT/'artifacts/understanding';art.mkdir(parents=True,exist_ok=True)
    receipt={'result':'PASS','assertion_groups':len(checks),'checks':checks,'decks':reports,
             'scope':'Local rules and synthetic AI contracts; no real external AI call or combat'}
    (art/'backend.json').write_text(json.dumps(receipt,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(receipt,ensure_ascii=False));return receipt


if __name__=='__main__':run()
