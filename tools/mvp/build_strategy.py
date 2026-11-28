"""Quantitative structure checks and conditional advice; not a battle simulator."""
from engine import ROOT, load_release
from axis_features import index_features, links, AXES
from collections import Counter

def review(catalog,deck,goal=''):
    release=load_release(ROOT/'data/provenance/releases',catalog.release_id)
    counts=Counter()
    for e in deck['cards']:counts[e['card_id']]+=e['count']
    raw={i:release['cards'][i]['json'] for i in counts}
    found=index_features({i:catalog.cards[i] for i in counts},{i:r['json'] for i,r in release['cards'].items()})
    axes=[]
    for axis in AXES:
        pairs=links(axis,{i:catalog.cards[i] for i in counts},found)
        if not pairs:continue
        sources=sorted({a for a,b,reason in pairs})
        payoffs=sorted({b for a,b,reason in pairs})
        axes.append({'id':axis,'name':AXES[axis][0],'sources':sources,'payoffs':payoffs,
                     'source_copies':sum(counts[i] for i in sources),'payoff_copies':sum(counts[i] for i in payoffs),
                     'shared_cards':sorted(set(sources)&set(payoffs)),
                     'pairs':[{'source':a,'payoff':b,'conditions':reason} for a,b,reason in pairs],
                     'conditions':AXES[axis][1],'status':'候选配合，实际目标及结算时序仍须核对'})
    opening=[]
    for i in sorted(counts,key=lambda i:(catalog.cards[i]['cost'],i)):
        card=catalog.cards[i];data=raw[i]
        if card['cost']>3 or card['type']=='order':continue
        veteran=any(f['role']=='promotion_source' for f in found[i]['veteran'])
        opening.append({'card_id':i,'name':card['name'],'count':counts[i],
                        'deployment_cost':card['cost'],'operation_cost':data.get('operationCost'),
                        'conditions':('部署不等于晋升；需满足原文的行动/攻击/存活条件，收益组件须先到场。' if veteran else '只在费用足够且需要前期场面时考虑保留；不是无条件必留。'),
                        'effect':card['effect'],'reason':'结合实际部署和行动支出安排早期动作；关键组合先后上手不确定。'})
    scenarios=[{'name':name,'status':'conditional','action':action} for name,action in [
        ('来源先到','核对来源能否独立完成前期任务；不能保证收益组件及时上手，避免提前消耗不可重复的触发。'),
        ('收益先到','核对收益组件的独立身材和部署费用；暂缺来源时保留组合或选择独立动作，不把候选配合计入已实现收益。'),
        ('关键牌晚到','重新检查已上手牌的独立取胜与资源路径；检索须计算实际剩余候选及并列，不能承诺必定抽到核心。'),
        ('重复核心','比较重复组件的独立作用与当前资源支出；不能用总副本数证明所有重复牌都可卸出或连续触发。'),
        ('轴被打断','检查现有场面、手牌和替代路线；来源或收益缺失时回看组件层，不能继续沿用完整组合的收益估计。')]]
    retrieval=[]
    # This bounded rule covers the audited printed lowest-order tutor, not all searches.
    if '2nd_west_africa' in counts:
        orders=[{'card_id':i,'count':counts[i],'cost':catalog.cards[i]['cost']} for i in counts
                if catalog.cards[i]['type']=='order']
        known=[e for e in orders if type(e['cost']) is int]
        unknown=[e['card_id'] for e in orders if type(e['cost']) is not int]
        minimum=min((e['cost'] for e in known),default=None)
        candidates=[e for e in known if e['cost']==minimum]
        retrieval.append({'source':'2nd_west_africa','minimum_cost':minimum,'candidates':candidates,
                          'unknown_costs':unknown,'guaranteed_target':candidates[0]['card_id'] if len(candidates)==1 and not unknown else None,
                          'scope':'初始牌库候选读数；尚未扣除上手、抽取、生成和减费。多个不同候选并列不能保证抽中战争机器。'})
    return {'version':'structure-v1','status':'bounded_checks','axes':axes,'opening':opening[:6],
            'scenarios':scenarios,
            'retrieval':retrieval,
            'goal':goal,'measured_win_rate':None,'card_counts':dict(counts),
            'deck_cards':[dict(e) for e in deck['cards']],
            'scope':'来源/收益数量及部署行动费用读数；配合为候选，未证明整组策略通过或实战强度'}
