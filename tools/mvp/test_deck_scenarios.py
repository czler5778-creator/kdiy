"""Five explicit bad-hand inputs and adjusted printed-cost plans, not match execution."""
import json
from engine import Catalog,ROOT,recommend
from deck_methods import owner_sources,review,pool_pairs,card_roles
from deck_resources import inspect

def run():
    c=Catalog();samples,_=owner_sources();s=next(x for x in samples if x['name']=='德苏老兵');d=c.parse(s['code'])
    source='102_grenadier';payoff='panzer_iic'
    other=next(e['card_id'] for e in d['cards'] if e['card_id'] not in {source,payoff} and c.cards[e['card_id']]['type'] in {'infantry','tank'})
    def action(kind,i):return {'kind':kind,'card_id':i}
    cases=[
        ('来源先到',2,{source:1},[action('deploy',payoff)],[action('deploy',source)],'指定牌尚未上手'),
        ('收益先到',2,{payoff:1},[action('deploy',source)],[action('deploy',payoff)],'指定牌尚未上手'),
        ('关键牌晚到',c.cards[other]['cost'],{other:1},[action('deploy',source)],[action('deploy',other)],'指定牌尚未上手'),
        ('重复核心',1,{source:2},[action('deploy',source),action('deploy',source)],[action('deploy',source)],'当前预算不足'),
        ('轴被打断',1,{source:1},[action('operate',source)],[action('deploy',source)],'没有对应已部署单位')]
    report=review(c,d);results=[]
    counts={e['card_id']:e['count'] for e in d['cards']}
    pool=c.candidates(d,'standard',{})
    pairs=pool_pairs(c,tuple(sorted(a['card_id'] for a in pool)))
    goals={'来源先到':{right for left,right,name,*rest in pairs if left==source and '老兵' in name},
           '收益先到':{left for left,right,name,*rest in pairs if right==payoff and '老兵' in name}}
    for name,budget,hand,initial,adjusted,gap in cases:
        before=inspect(c,d,{'budget':budget,'hand':hand,'actions':initial})
        after=inspect(c,d,{'budget':budget,'hand':hand,'actions':adjusted})
        assert before['trace'][-1]['gap']==gap
        assert after['facts_check']=='printed_costs_checked'
        scenario=next(a for a in report['scenarios'] if a['name']==name)
        eligible=[a for a in pool if counts.get(a['card_id'],0)<c.profile['rules']['copy_limits'][a['rarity']]]
        if name in goals:eligible=[a for a in eligible if a['card_id'] in goals[name]]
        elif name in {'关键牌晚到','轴被打断'}:eligible=[a for a in eligible if 'draw' in card_roles(c.official_details(a['card_id']))]
        else:eligible=[a for a in eligible if a['type']=='infantry' and a['cost']<=2]
        target=min(eligible,key=lambda a:(a['cost'],a['card_id']))['card_id']
        locks=[payoff] if name=='重复核心' else [source,payoff]
        remove=source if name=='重复核心' else max((i for i in counts if i not in set(locks)|{target}),key=lambda i:(c.cards[i]['cost'],i))
        inventory={**counts,target:counts.get(target,0)+1}
        constraints={'inventory_policy':'owned_only','inventory_complete':True,'inventory':inventory,
                     'locked_cards':locks,'max_replacements':1}
        change={'changes':[{'remove_id':remove,'add_id':target,'count':1,
                           'reason':name+'的组件调整假设；加入牌原文：'+(c.cards[target]['effect'] or '')+'；未证明实际结算或战略提升'}]}
        adjusted_deck=recommend(c,{'code':s['code'],'mode':'standard','goal':name+'：'+scenario['action'],
                                  'constraints':constraints},lambda context:change)
        assert adjusted_deck['status']=='proposed' and adjusted_deck['validation']['valid']
        assert adjusted_deck['method_iteration']['card_changes']
        new_counts={e['card_id']:e['count'] for e in adjusted_deck['deck']['cards']}
        assert new_counts[target]==counts.get(target,0)+1 and new_counts.get(remove,0)==counts[remove]-1
        assert all(new_counts.get(i,0)>=counts[i] for i in locks)
        results.append({'scenario':name,'return_stage':scenario['return_stage'],'before':before,'after':after,
                        'adjustment':'改变给定上手下的动作方案，未自动假定下一抽或已触发收益',
                        'deck_component_adjustment':{'input_constraints':constraints,'controlled_response':change,
                            'result':adjusted_deck,'quality':'仅证明组件假设的真实副本变化和完整约束保全；策略质量与效果轨迹仍未知'}})
    (ROOT/'artifacts/deck-methods/scenario-checks.json').write_text(json.dumps({'result':'PASS','checks':results,
        'full_trajectory_verified':False,'scope':'五种给定状态的静态正反费用/副本核算及动作回退；非完整坏上手结算或策略验证'},ensure_ascii=False,indent=2),encoding='utf8')
    print('PASS five explicit bad-hand states, adjusted printed-cost plans and component swaps with locked core/inventory/limit validation; effect and strategic trajectory remain unverified')

if __name__=='__main__':run()
