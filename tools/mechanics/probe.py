"""Small documented predicates, not a battle simulator.
These answer only the named condition, never full action legality or resolution.
"""
from library import query
def evaluate(name,state):
    required={'guard_bypass':{'attacker_type'},'armor_reduction':{'damage_source','armor','ignores_armor'},
        'bond_condition':{'played_from_hand','card_nation','nations_at_turn_start'},
        'smoke_target_block':{'source','has_smokescreen'},
        'combat_keyword_count':{'keywords'},'first_time_consumed':{'condition_previously_met'}}
    if name not in required: return dict(status='unknown',reason='UNSUPPORTED_PREDICATE')
    missing=required[name]-state.keys()
    if missing:return dict(status='unknown',reason='MISSING_STATE',fields=sorted(missing))
    if name=='guard_bypass':
        if state['attacker_type'] not in ['infantry','tank','fighter','bomber','artillery']:return dict(status='unknown',reason='UNKNOWN_UNIT_TYPE')
        value=state['attacker_type'] in ['bomber','artillery']; mid='guard'
    elif name=='armor_reduction':
        if state['damage_source'] not in ['unit','order'] or type(state['armor']) is not int or state['armor']<0 or type(state['ignores_armor']) is not bool:
            return dict(status='unknown',reason='UNSUPPORTED_DAMAGE_STATE')
        value=state['armor'] if state['damage_source']=='unit' and not state['ignores_armor'] else 0;mid='heavyArmor'
    elif name=='bond_condition':
        if type(state['played_from_hand']) is not bool or not isinstance(state['nations_at_turn_start'],list) or not isinstance(state['card_nation'],str):
            return dict(status='unknown',reason='INVALID_SNAPSHOT')
        value=state['played_from_hand'] and state['card_nation'] not in state['nations_at_turn_start'];mid='bond'
    elif name=='smoke_target_block':
        if state['source'] not in ['unit','order'] or type(state['has_smokescreen']) is not bool:return dict(status='unknown',reason='UNSUPPORTED_SOURCE')
        value=state['source']=='unit' and state['has_smokescreen'];mid='smokescreen'
    elif name=='first_time_consumed':
        if type(state['condition_previously_met']) is not bool:return dict(status='unknown',reason='INVALID_HISTORY')
        value=state['condition_previously_met'];mid='first_time'
    else:
        if not isinstance(state['keywords'],list) or any(not isinstance(x,str) for x in state['keywords']):return dict(status='unknown',reason='INVALID_KEYWORDS')
        import re
        canonical={re.sub(r'\d+$','',x) for x in state['keywords']}
        from library import load
        if canonical-set(load()['mechanisms']):return dict(status='unknown',reason='UNKNOWN_KEYWORD')
        value=len(canonical & {'ambush','blitz','fury','guard','heavyArmor','shock','smokescreen'});mid='combat_keywords'
    return dict(status='documented_predicate',value=value,mechanism=mid,evidence=query('mechanism',mid)['evidence'],
        scope='仅该条件；不能据此确认完整行动合法性或结算结果')
