"""Full official snapshot atlas: roles, keyword inventory and effect similarity."""
import hashlib,json,re
from collections import Counter
from engine import Catalog,ROOT,load_release
from axis_features import AXES,VERSION,index_features,links

def run():
    c=Catalog();release=load_release(ROOT/'data/provenance/releases',c.release_id)
    indexed=index_features(c.cards,{i:r['json'] for i,r in release['cards'].items()})
    def has(i,a,r):return any(x['role']==r for x in indexed[i][a])
    assert has('b17_flying_fortress','high_operation','high_base')
    assert not has('blue_legion','high_operation','high_base') and has('blue_legion','high_operation','spent_payoff')
    assert has('13th_engineers_battalion','high_operation','high_threshold')
    assert has('2nd_michigan','high_operation','high_threshold')
    assert has('lotta_svrd','high_operation','oil_modifier')
    assert has('3_panzergrenadier','high_operation','movement_related') and not has('3_panzergrenadier','high_operation','high_threshold')
    assert has('hirosaki_brigade','smoke_loss','keyword_payoff')
    assert has('186th_folgore','alpine','keyword_payoff')
    assert has('155_c_modle_1917','mobilize','keyword_payoff')
    assert has('5_panzergrenadier','pincer','keyword_carrier')
    assert not has('173rd_guard_rifles','wounded','wound_payoff') and has('173rd_guard_rifles','wounded','hq_damage_payoff')
    subset={i:c.cards[i] for i in ['b17_flying_fortress','2nd_michigan','13th_engineers_battalion','blue_legion','3_panzergrenadier','lotta_svrd']}
    oil=links('high_operation',subset,indexed)
    assert any(a=='b17_flying_fortress' and b=='2nd_michigan' for a,b,_ in oil)
    assert not links('high_operation',{'3_panzergrenadier':c.cards['3_panzergrenadier'],'lotta_svrd':c.cards['lotta_svrd']},indexed)
    signatures={};records=[]
    rules=json.loads((ROOT/'data/quality/understanding-rules-v1.json').read_text(encoding='utf8'))
    slot=next(rule for rule in rules['axes'] if rule['id']=='slot_loss')
    assert not re.search(slot['payoff'],c.cards['hirosaki_brigade']['effect'])
    for i,card in c.cards.items():
        raw=release['cards'][i]['json'];text=card['effect'] or ''
        sig={a+':'+f['role'] for a,fs in indexed[i].items() for f in fs if f['role'] not in ['operating_unit','deployment_reuse','movement_related','order_source']}
        matches={}
        for rule in rules['axes']:
            roles=[role for role in ['enabler','payoff'] if re.search(rule[role],text)]
            if roles:
                matches[rule['id']]=roles
                # Legacy broad text rules remain an inventory, not similarity evidence.
        signatures[i]=sig
        records.append({'card_id':i,'name':card['name'],'faction':card['faction'],'type':card['type'],
                        'collectible':card['collectible'],'reserved':card['reserved'],'attributes':raw.get('attributes',[]),
                        'operation_cost':raw.get('operationCost'),'deployment_cost':card['cost'],
                        'attack':raw.get('attack'),'defense':raw.get('defense'),'effect':text,'features':indexed[i],
                        'text_rule_candidates':matches})
    # Directional source/payoff pairings and symmetric similarity are different outputs.
    similar={}
    for i,sig in signatures.items():
        if not sig:continue
        candidates=[]
        for j,other in signatures.items():
            if i==j or not other:continue
            shared=sig&other
            if not shared:continue
            score=len(shared)/len(sig|other)
            payoff_overlap=sum(x.endswith(('payoff','high_threshold')) for x in shared)
            if payoff_overlap or score>=0.5:candidates.append({'card_id':j,'name':c.cards[j]['name'],'shared_roles':sorted(shared),'role_similarity':round(score,4),'shared_payoff_roles':payoff_overlap,
                                           'same_type':c.cards[i]['type']==c.cards[j]['type'],'same_faction':c.cards[i]['faction']==c.cards[j]['faction']})
        similar[i]=sorted(candidates,key=lambda x:(-x['shared_payoff_roles'],-x['role_similarity'],not x['same_type'],x['card_id']))[:6]
    summary={a:{'name':name,'conditions':condition,'cards':sum(bool(x[a]) for x in indexed.values()),
                'roles':dict(Counter(f['role'] for x in indexed.values() for f in x[a]))} for a,(name,condition) in AXES.items()}
    for rule in rules['axes']:
        if rule['id'] in summary:continue
        matching=[row for row in records if rule['id'] in row['text_rule_candidates']]
        summary[rule['id']]={'name':rule['name'],'conditions':rule['condition'],'cards':len(matching),
                             'roles':dict(Counter(role for row in matching for role in row['text_rule_candidates'][rule['id']])),
                             'basis':'旧文本规则候选，未做全量目标与时序语义核验'}
    result={'result':'PASS','pool_size':len(c.cards),'release':c.release_id,'feature_version':VERSION,
            'assertions':14,'axes':summary,'cards':records,'similarity':similar,
            'keyword_inventory':dict(Counter(attr for row in records for attr in row['attributes'] if ':' not in attr)),
            'source_sha256':hashlib.sha256((ROOT/'tools/mvp/axis_features.py').read_bytes()).hexdigest(),
            'scope':'全官方快照含衍生及预备；相似度为角色集合Jaccard，共同收益角色优先列出，未匹配具体时点/对象。不是强度、可替换性或已验证协同。海军所属不能仅凭扩展包名推断。'}
    art=ROOT/'artifacts/understanding';art.mkdir(exist_ok=True)
    (art/'pool-axis-atlas.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
    lines=['# 官方卡池轴与效果相似度图谱',f'快照 {c.release_id}，{len(c.cards)} 条。',result['scope'],'','| 轴 | 有特征牌数 | 条件 |','|---|---:|---|']
    lines += [f'| {row["name"]} | {row["cards"]} | {row["conditions"]} |' for row in summary.values()]
    lines+=['','## 高油细分','基础高油、阈值收益、实际支出收益、调整与走路关联分别标注；部署费用不用于判定高油。','']
    for row in records:
        fs=[f for f in row['features']['high_operation'] if f['role']!='movement_related']
        if fs:lines.append(f'- {row["name"]}（{row["card_id"]}，行动费 {row["operation_cost"]}）：'+ '；'.join(f['label'] for f in fs)+'。'+row['effect'])
    lines+=['','## 相似效果示例','相似牌可能分属不同国家/类型/模式，不能直接互换；完整每牌前6候选见JSON。','']
    for i in ['blue_legion','2nd_michigan','13th_engineers_battalion','hirosaki_brigade','155_c_modle_1917','5_panzergrenadier']:
        lines.append('- '+c.cards[i]['name']+'：'+'；'.join(x['name']+'（'+str(x['role_similarity'])+'，'+','.join(x['shared_roles'])+'）' for x in similar.get(i,[])))
    (art/'pool-axis-atlas.md').write_text('\n'.join(lines)+'\n',encoding='utf8')
    print(json.dumps({'result':'PASS','pool_size':len(c.cards),'axes':{a:r['cards'] for a,r in summary.items()},'assertions':14},ensure_ascii=False))
    return result
if __name__=='__main__':run()
