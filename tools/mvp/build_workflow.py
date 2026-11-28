"""Bind five-layer strategy claims to current official cards without claiming simulation."""
import copy
import hashlib
import json
from engine import ROOT, InputError, load_release

STAGES=['目标与思路','盟国与核心轴','骨架与时序','通用牌补缺','整组审查']
SCENARIOS=['来源先到','收益先到','关键牌晚到','重复核心','轴被打断']
SPEC=ROOT/'docs/tasks/2026-10-02-分层构筑与分析规范.md'


def context(catalog):
    release=load_release(ROOT/'data/provenance/releases',catalog.release_id)
    return {'version':'layered-build-v1','stages':STAGES,'scenarios':SCENARIOS,
            'spec_sha256':hashlib.sha256(SPEC.read_bytes()).hexdigest(),
            'facts':{i:{'attack':n['json'].get('attack'),'defense':n['json'].get('defense'),
                         'operation_cost':n['json'].get('operationCost'),
                         'veteran_forms':[a.split(':',1)[1] for a in n['json'].get('attributes',[]) if a.startswith('BecomesVeteran:')]}
                     for i,n in release['cards'].items()}}


def pending(catalog, deck):
    from understanding import analyze
    local=analyze(catalog,deck)
    return {'version':'layered-build-v1','status':'not_reviewed',
            'message':'费用与资源可行的种子；五层策略尚未形成，不代表目标满足',
            'layers':[{'stage':i+1,'name':name,'status':'not_reviewed'} for i,name in enumerate(STAGES)],
            'discovered_axes':[{'name':a['name'],'conditions':a['conditions']} for a in local['axes']],
            'spec_sha256':hashlib.sha256(SPEC.read_bytes()).hexdigest()}


def review(catalog, deck, payload, workflow):
    if not isinstance(workflow,dict):raise InputError('缺少五层构筑记录')
    value=copy.deepcopy(workflow)
    if len(json.dumps(value,ensure_ascii=False))>24000:raise InputError('分层记录过长')
    ids={e['card_id'] for e in deck['cards']};release=load_release(ROOT/'data/provenance/releases',catalog.release_id)
    def string(v):return isinstance(v,str) and 0<len(v.strip())<=2000
    def explanation(row):
        if not isinstance(row,dict) or not string(row.get('description')) or not string(row.get('conditions')):
            raise InputError('分层解释须有说明与条件')
        refs=row.get('card_ids')
        if not isinstance(refs,list) or not refs or len(refs)>39 or any(not isinstance(i,str) or i not in ids for i in refs):
            raise InputError('策略解释只能引用最终卡组ID')
        facts=row.get('facts')
        if not isinstance(facts,list) or not facts or len(facts)>20:raise InputError('策略解释缺少可核对牌效事实')
        for fact in facts:
            if not isinstance(fact,dict) or fact.get('card_id') not in refs:raise InputError('事实须绑定解释中的牌')
            i=fact['card_id'];field=fact.get('field');expected=fact.get('value');raw=release['cards'][i]['json'];card=catalog.cards[i]
            if field=='effect_contains':
                valid=string(expected) and expected in (card['effect'] or '')
            elif field in ('attack','defense','operationCost','kredits','type'):
                valid=expected is not None and type(expected) is type(raw.get(field)) and expected==raw.get(field)
            else:valid=False
            if not valid:raise InputError('策略牌效事实与官方原文不符：'+i)
        row['evidence']=[{'card_id':i,'name':catalog.cards[i]['name'],'effect':catalog.cards[i]['effect'],
                          'attack':release['cards'][i]['json'].get('attack'),
                          'operation_cost':release['cards'][i]['json'].get('operationCost')} for i in refs]
    layers=value.get('layers')
    if not isinstance(layers,list) or len(layers)!=5:raise InputError('须提供五层决策')
    for n,row in enumerate(layers):
        if not isinstance(row,dict) or type(row.get('stage')) is not int or row['stage']!=n+1:raise InputError('五层格式或顺序错误')
        explanation(row)
        for key in ('decision','rejected_alternative','uncertainty'):
            if not string(row.get(key)):raise InputError('各层须记录决策、备选取舍与未确定项')
        row['name']=STAGES[n];row['status']='事实与记录契约通过；策略为推断'
    for key in ('win_condition','resource_plan'):explanation(value.get(key))
    opening=value.get('opening')
    if not isinstance(opening,list) or not 1<=len(opening)<=5:raise InputError('须给出有条件的起手建议')
    for row in opening:explanation(row)
    scenarios=value.get('scenarios')
    if not isinstance(scenarios,list) or [x.get('name') for x in scenarios if isinstance(x,dict)]!=SCENARIOS:
        raise InputError('须覆盖五种非理想上手／干扰情形')
    for row in scenarios:explanation(row)
    if not string(value.get('strength_reason')) or not string(value.get('risks')):raise InputError('须分析强弱与风险')
    value.update(version='layered-build-v1',status='facts_checked',
                 spec_sha256=hashlib.sha256(SPEC.read_bytes()).hexdigest(),
                 scope='牌效事实与记录完整性已核对；因果、时序、强度和实战未由程序证明')
    return value
