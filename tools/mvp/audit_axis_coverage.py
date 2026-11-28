"""Inventory every official card's direct, conditional and contextual axis routes."""
import json,re,hashlib
from collections import Counter
from engine import Catalog,ROOT,load_release
from axis_features import AXES,index_features,VERSION

KINDS={'tutor':r'抽取|检索|将卡组.{0,20}加入手|从卡组.{0,20}加入手',
       'copy':r'复制|同名','transform':r'转换|转化','research':r'研发','develop':r'开发',
       'return':r'返回|洗入','join':r'加入','promotion':r'升为老兵'}

def run():
    c=Catalog();release=load_release(ROOT/'data/provenance/releases',c.release_id)
    raw={i:v['json'] for i,v in release['cards'].items()};indexed=index_features(c.cards,raw)
    rules=json.loads((ROOT/'data/quality/understanding-rules-v1.json').read_text(encoding='utf8'))['axes']
    rows=[];unresolved=[];edges=[]
    for i,card in c.cards.items():
        text=card['effect'] or '';kinds=[k for k,p in KINDS.items() if re.search(p,text)]
        direct={a:[f['role'] for f in fs if f['role'] not in ['generated_component','operating_unit','deployment_reuse','order_source']] for a,fs in indexed[i].items()}
        direct={a:roles for a,roles in direct.items() if roles}
        for rule in rules:
            if rule['id'] not in AXES:
                roles=[role for role in ['enabler','payoff'] if re.search(rule[role],text)]
                if roles:direct[rule['id']]=roles
        routes={}
        for fs in indexed[i].values():
            for f in fs:
                if f['role']!='generated_component':continue
                target=f['generated_card_id']
                route=routes.setdefault(target,{'target':target,'name':raw[target].get('title',{}).get('zh-Hans'),
                    'kind':f['relation_kind'],'usable':f['usable_friendly_component'],'zone':f['acquisition_zone'],
                    'condition':f['acquisition_condition'],'axes':{}})
                axis=next(a for a,values in indexed[i].items() if f in values)
                route['axes'][axis]=f['generated_roles']
                target_text=raw[target].get('text',{}).get('zh-Hans','')
                for rule in rules:
                    if rule['id'] in AXES:continue
                    roles=[r for r in ['enabler','payoff'] if re.search(rule[r],target_text)]
                    if roles:route['axes'][rule['id']]=roles
        for route in routes.values():
            edges.append({'provider':i,'provider_name':card['name'],**route})
            if not route['usable']:unresolved.append({'provider':i,'target':route['target'],'reason':'can_create仅表可能关联；未证明具名己方获得/当前阶段，不能自动计入轴收益'})
        if kinds and not routes:
            unresolved.append({'provider':i,'target':None,'reason':'上下文相关的'+','.join(kinds)+'；需当前卡组/目标/复制继承或动态候选池，不猜固定生成牌'})
        rows.append({'card_id':i,'name':card['name'],'effect':text,'direct_axes':direct,'context_routes':kinds,'indirect_components':list(routes.values())})
    report={'result':'PASS','cards_scanned':len(rows),'feature_version':VERSION,'release':c.release_id,
            'axis_families':len(set(AXES)|{r['id'] for r in rules}),
            'conditional_edges':len(edges),'usable_edges':sum(e['usable'] for e in edges),
            'contextual_or_unproved_relations':len(unresolved),'route_counts':dict(Counter(k for row in rows for k in row['context_routes'])),
            'edges':edges,'review_queue':unresolved,'cards':rows,
            'scope':'全池遗漏检查；具名获得和晋升可作条件组件。动态检索/复制、敌方产物及阶段未明关系保留审查队列，不声称已验证协同。',
            'source_sha256':hashlib.sha256((ROOT/'tools/mvp/axis_features.py').read_bytes()).hexdigest()}
    art=ROOT/'artifacts/understanding';(art/'axis-coverage-audit.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
    lines=['# 所有轴间接组件遗漏审计',report['scope'],f'扫描 {len(rows)} 条，{report["axis_families"]} 类；{len(edges)} 条条件关联，其中 {report["usable_edges"]} 条具名获得/晋升候选。','', '| 提供者 | 条件组件 | 轴角色 | 状态 |','|---|---|---|---|']
    for e in edges:
        lines.append(f'| {e["provider_name"]} | {e["name"]} | '+ '; '.join(a+':'+','.join(roles) for a,roles in e['axes'].items())+f' | {"条件获得" if e["usable"] else "待核对区域/阶段"} |')
    lines+=['','检索、复制等逐牌条件与尚未证明的关联见JSON的review_queue；不是遗漏卡牌的静默忽略。']
    (art/'axis-coverage-audit.md').write_text('\n'.join(lines)+'\n',encoding='utf8')
    print(json.dumps({k:v for k,v in report.items() if k not in ['edges','cards','review_queue']},ensure_ascii=False));return report
if __name__=='__main__':run()
