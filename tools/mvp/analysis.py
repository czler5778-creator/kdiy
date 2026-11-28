"""Traceable local heuristics and fully validated owned-card alternatives."""
from collections import Counter

def facts(catalog,deck):
    early=[];unknown=[];weighted=0;total=0
    for entry in deck['cards']:
        c=catalog.cards[entry['card_id']];n=entry['count'];cost=c['cost']
        if type(cost) is int:
            weighted+=cost*n;total+=n
            if cost<=2: early.append({'card_id':c['card_id'],'name':c['name'],'cost':cost,'count':n,'type':c['type'],'effect':c['effect']})
        else: unknown.append(c['card_id'])
    return {'early_cost_max':2,'early_count':sum(e['count'] for e in early),'early_cards':early,
            'mean_cost':weighted/total if total and not unknown else None,'unknown_costs':unknown}

def diagnosis(catalog,deck,basic):
    f=facts(catalog,deck);issues=[]
    for role,label in [('draw','过牌'),('removal','解场')]:
        if basic['roles'][role]==0:
            issues.append({'code':'NO_EXPLICIT_'+role.upper(),'message':f'没有匹配到显式{label}文字，请核查是否需要补足。',
                'evidence':{'matched_copies':0,'scanned_card_ids':[e['card_id'] for e in deck['cards']]},
                'source':'本地中文正则标签启发式；零匹配不等于完全没有该能力'})
    issues.append({'code':'EARLY_CURVE_REVIEW','message':f"部署费不超过2的卡有{f['early_count']}张；结合目标检查前期可用牌数量。",
        'evidence':f,'source':'官方部署费；2费阈值为本工具启发式，不是游戏规则或最优标准'})
    return {**basic,'facts':f,'issues':issues}

def candidate_reasons(catalog,candidates,goal):
    early_goal=any(word in goal for word in ['前期','低费','早期'])
    ranked=sorted(candidates,key=lambda c:(0 if early_goal and type(c['cost']) is int and c['cost']<=2 else 1,
                                          c['cost'] if type(c['cost']) is int else 999,c['card_id']))
    return [{'card_id':c['card_id'],'name':c['name'],'reason':f"可按当前模式/国家/单张收藏约束进入候选；官方部署费为{c['cost']}，类型为{c['type']}。",
             'goal_match':'低费候选' if early_goal and type(c['cost']) is int and c['cost']<=2 else '一般合法候选',
             'effect':c['effect'],'source':'官方218属性及本地约束预筛；最终组合仍须完整校验'} for c in ranked[:20]]

def advice(catalog,deck,goal):
    f=facts(catalog,deck)
    units=[c for c in f['early_cards'] if c['type'] in ['infantry','tank','artillery','fighter','bomber']]
    ordered=sorted(units,key=lambda c:(c['cost'],c['card_id']))[:5]
    return {'goal':goal,'source':'本地部署费/类型启发式建议；未模拟对局，不保证最优起手或目标达成',
        'opening': [{'card_id':c['card_id'],'name':c['name'],'reason':f"部署费{c['cost']}，可优先考虑保留以提供前期单位。",
                     'effect':c['effect']} for c in ordered],
        'play': [{'card_id':c['card_id'],'name':c['name'],'reason':f"计划以{c['cost']}部署费使用此{c['type']}，具体行动与条件以卡牌原文及局势为准。",
                  'effect':c['effect']} for c in ordered],
        'limitations':['未计对手、先后手和换牌；无低费单位时返回空建议，不虚构卡牌作用']}

def goal_comparison(catalog,original,deck,goal):
    before=facts(catalog,original);after=facts(catalog,deck)
    return {'goal':goal,'before':before,'after':after,'early_count_delta':after['early_count']-before['early_count'],
        'mean_cost_delta':after['mean_cost']-before['mean_cost'] if before['mean_cost'] is not None and after['mean_cost'] is not None else None,
        'scope':'客观曲线变化；仅衡量低费数量及部署费，不能证明强度、胜率或完整目标满足'}

def alternatives(catalog,base,validation,goal=''):
    from validator import validate
    from deck_methods import review, compare
    shortages=validation['metrics']['missing_cards']
    if shortages is None: return {'status':'not_checked','items':[],'message':'未校验收藏，无法判断缺卡替代'}
    if not shortages:return {'status':'none_needed','items':[],'message':'已提供库存下没有缺卡'}
    constraints=base['constraints'];counts=Counter({e['card_id']:e['count'] for e in base['deck']['cards']})
    inventory=constraints.get('inventory',{});available=catalog.candidates(base['deck'],base['mode'],constraints)
    items=[]
    for missing,n in sorted(shortages.items()):
        source=catalog.cards[missing]; options=[]
        ranked=sorted(available,key=lambda c:(c['type']!=source['type'],
            abs(c['cost']-source['cost']) if type(c['cost']) is int and type(source['cost']) is int else 999,c['card_id']))
        for c in ranked:
            ident=c['card_id'];owned=inventory.get(ident)
            if ident==missing or type(owned) is not int or owned-counts[ident]<n:continue
            next_counts=counts.copy();next_counts[missing]-=n;next_counts[ident]+=n
            deck={**base['deck'],'cards':[{'card_id':k,'count':v} for k,v in sorted(next_counts.items()) if v>0]}
            check=validate({**base,'deck':deck},catalog.profile)
            if not check['valid']:continue
            method=review(catalog,deck,goal)
            options.append({'replacement':c,'count':n,'deck':deck,'code':catalog.export(deck),'validation':check,
                'construction_review':method,'method_iteration':compare(review(catalog,base['original_deck'],goal),method),
                'deck_cards':[{'count':e['count'],**catalog.cards[e['card_id']]} for e in deck['cards']],
                'advice':advice(catalog,deck,goal),'goal_comparison':goal_comparison(catalog,base['original_deck'],deck,goal),
                'reason':f"已知库存有足够{n}张剩余副本；类型{c['type']}、部署费{c['cost']}，整组经全部约束校验。",
                'scope':'库存可行替代；不保证效果等价或保持原AI目标，需审阅真实效果'})
            if len(options)==3:break
        items.append({'missing_card':source,'count':n,'options':options,
                      'status':'available' if options else 'no_valid_owned_alternative',
                      'message':'最多展示3个合法自有替代；未穷举多张组合，也不证明全局无解'})
    return {'status':'checked','items':items,'message':'逐缺卡检查自有副本并校验完整卡组；每个替代单独相对当前方案'}
