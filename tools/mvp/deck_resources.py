"""Explicit hand/deck and printed-cost arithmetic. No combat/effect interpreter."""
from collections import Counter
from engine import InputError

def inspect(catalog,deck,state):
    if not isinstance(state,dict) or set(state)-{'budget','hand','deployed','actions'}:
        raise InputError('资源场景仅接受budget、hand、deployed、actions')
    budget=state.get('budget')
    if type(budget) is not int or not 0<=budget<=100:raise InputError('budget须为0至100整数')
    pool=Counter({e['card_id']:e['count'] for e in deck['cards']})
    def copies(key):
        value=state.get(key,{})
        if not isinstance(value,dict) or any(i not in pool or type(n) is not int or n<0 for i,n in value.items()):
            raise InputError(key+'须为本组卡ID及非负副本数')
        return Counter(value)
    hand=copies('hand');field=copies('deployed')
    if any(n and catalog.cards[i]['type'] not in {'infantry','tank','artillery','fighter','bomber'} for i,n in field.items()):
        raise InputError('deployed只能包含已部署单位，不能把指令或反制当场上单位')
    if any(hand[i]+field[i]>pool[i] for i in pool):raise InputError('上手与已部署副本不能超过本组副本')
    remaining=pool-hand-field;actions=state.get('actions',[])
    if not isinstance(actions,list) or len(actions)>80:raise InputError('actions须为最多80个动作')
    trace=[];oil=budget
    for n,action in enumerate(actions):
        if not isinstance(action,dict) or set(action)!={'kind','card_id'} or action['kind'] not in {'deploy','operate'} or action['card_id'] not in pool:
            raise InputError('动作须包含本组card_id和deploy/operate kind')
        ident=action['card_id'];c=catalog.official_details(ident);kind=action['kind']
        cost=c['cost'] if kind=='deploy' else c['operation_cost']
        unit=c['type'] in {'infantry','tank','artillery','fighter','bomber'}
        gap=None
        if kind=='deploy' and not hand[ident]:gap='指定牌尚未上手'
        elif kind=='operate' and (not unit or not field[ident]):gap='没有对应已部署单位'
        elif type(cost) is not int:gap='行动费用不适用或未知'
        elif cost>oil:gap='当前预算不足'
        before=oil
        if gap is None:
            oil-=cost
            if kind=='deploy':
                hand[ident]-=1
                if unit:field[ident]+=1
        trace.append({'step':n+1,'kind':kind,'card_id':ident,'name':c['name'],'printed_cost':cost,
                      'before_budget':before,'after_budget':oil,'gap':gap,'return_stage':3 if gap else None,
                      'effect':c['effect'],'status':'未执行' if gap else '仅通过副本与面板费用核算',
                      'unknown_conditions':'场位、可行动次数、召唤状态、晋升、动态减费及效果结算未模拟'})
        if gap:break
    tutors=[]
    if pool['2nd_west_africa']:
        orders=[{'card_id':i,'remaining':n,'cost':catalog.cards[i]['cost']} for i,n in remaining.items() if n>0 and catalog.cards[i]['type']=='order']
        minimum=min((o['cost'] for o in orders),default=None)
        candidates=[o for o in orders if o['cost']==minimum]
        tutors.append({'source':'2nd_west_africa','candidates':candidates,'minimum_cost':minimum,
                       'guaranteed_target':candidates[0]['card_id'] if len(candidates)==1 else None,
                       'scope':'扣除输入上手/已部署副本后的初始牌库；未计已用牌、动态费用与其他效果；未执行检索'})
    return {'initial_state':state,'trace':trace,'remaining_budget':oil,'remaining_initial_deck':dict(remaining),
            'retrieval':tutors,'facts_check':'blocked' if any(t['gap'] for t in trace) else 'printed_costs_checked',
            'strategy_quality':'未验证','scope':'给定副本/预算的静态核算，不是完整可执行动作或对局轨迹'}
