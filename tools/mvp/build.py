"""Deterministic local construction reusing MVP candidates and final validator."""
from collections import Counter
from engine import InputError, validate
from analysis import advice, alternatives
from store import context as provenance_context

STYLES = {'aggro':2, 'balanced':4, 'control':6}

def construct_ai(catalog, payload, call):
    """Use a valid local seed, then validate bounded full-deck AI revisions."""
    seed=construct(catalog,payload)
    seed['provenance'] = provenance_context(catalog.release_id, payload.get('mode'))
    if seed['status']!='proposed': return seed
    context={'task':'build','goal':seed['goal'],'style':seed['style'],'core':seed['core'],'mode':payload['mode'],
             'constraints':payload.get('constraints',{}),'seed':seed['deck'],
             'candidates':catalog.candidates(seed['deck'],payload['mode'],payload.get('constraints',{}))}
    context['provenance'] = seed['provenance']
    from deck_methods import candidate_context, review as method_review, compare as compare_methods
    context['construction_method']=candidate_context(catalog,seed['deck'],seed['goal'],seed['style'],seed['construction_review'])
    context['learning_memory']=seed['learning_memory']
    from value_system import context as value_context,report as value_report
    context['value_framework']=value_context(catalog,seed['deck'],payload['mode'],seed['goal'],method=seed['construction_review'],memory=seed['learning_memory'],candidates=context['candidates'])
    from engine import construction_plan
    context['deck_plan']=construction_plan(catalog,seed['deck'],seed['construction_review'],seed['learning_memory'],seed['goal'])
    if payload.get('workflow'):
        from build_workflow import context as workflow_context
        context['workflow']=workflow_context(catalog)
        # Only send attributes of eligible candidates; official pool stays bound locally.
        context['workflow']['facts']={c['card_id']:context['workflow']['facts'][c['card_id']] for c in context['candidates']}
    attempts=[]
    for attempt in range(3):
        try: proposed=call(context)
        except Exception:
            return {'status':'service_error','message':'从零AI服务调用失败；可使用本地构筑入口','code':None,'attempts':attempts}
        try:
            expected={'cards','plan','workflow'} if payload.get('workflow') else {'cards','plan'}
            if not isinstance(proposed,dict) or set(proposed)!=expected or not isinstance(proposed['plan'],str) or not proposed['plan'].strip() or len(proposed['plan'])>4000:
                raise InputError('模型必须返回 cards 数组和1至4000字符 plan')
            deck={**seed['deck'],'cards':proposed['cards']}
            validation=validate({'game_version':catalog.profile['game_version'],'mode':payload['mode'],'deck':deck,'constraints':payload.get('constraints',{})},catalog.profile)
            if not validation['valid']:
                attempts.append(validation);context['correction']={'issues':validation['issues'],'previous':proposed};continue
            counts=Counter()
            for e in deck['cards']: counts[e['card_id']]+=e['count']
            core_counts=Counter()
            for e in seed['core']: core_counts[e['card_id']]+=e['count']
            if any(counts[k]<n for k,n in core_counts.items()): raise InputError('模型减少核心最低副本')
            allowed={c['card_id'] for c in context['candidates']}
            if set(counts)-allowed: raise InputError('模型包含不适用候选')
            strategy={}
            if payload.get('strategy_review'):
                from build_strategy import review as review_strategy
                strategy['strategy_review']=review_strategy(catalog,deck,payload.get('goal',''))
            if payload.get('workflow'):
                from build_workflow import review
                strategy['workflow']=review(catalog,deck,payload,proposed['workflow'])
            alt_base={'game_version':catalog.profile['game_version'],'mode':payload['mode'],'deck':deck,'original_deck':deck,
                      'constraints':{**payload.get('constraints',{}),'locked_cards':list(core_counts)}}
            method=method_review(catalog,deck,payload.get('goal',''),seed['style'])
            # 反样板：量化"模型提案 vs 程序种子"的差异，供人核对模型是不是在照抄种子/样板。
            # 限制（如实标注）：`learning_memory.cases` 只带思路摘要、不带牌表，所以"与参考案例的重合度"
            # 在构筑层算不出来，只有在案例里补存牌表后才能做——此处不做无法验证的声称。
            warnings=[]
            seed_counts=Counter({e['card_id']:e['count'] for e in seed['deck']['cards']})
            proposed_counts=Counter({e['card_id']:e['count'] for e in deck['cards']})
            changed_ids=[i for i in set(seed_counts)|set(proposed_counts)
                         if seed_counts[i]!=proposed_counts[i]]
            if len(changed_ids)<=2:
                warnings.append('模型方案与程序种子的卡位差异只有 %d 个（%s）：请核对 plan 是否真的按目标重新评估过，'
                                '而不是原样采纳种子' % (len(changed_ids),'、'.join(sorted(changed_ids)[:4]) or '无'))
            return {**seed,**strategy,'construction_review':method,
                    'construction_warnings':warnings,
                    'value_report':value_report(catalog,deck,payload['mode'],seed['goal'],before=seed['deck'],method=method,memory=seed['learning_memory']),
                    'method_decisions':[], 'seed_method_decisions':seed['method_decisions'],
                    'method_iteration':compare_methods(seed['construction_review'],method),
                    'deck':deck,'code':catalog.export(deck),'validation':validation,
                    'deck_cards':[{'count':e['count'],**catalog.cards[e['card_id']]} for e in deck['cards']],
                    'plan':proposed['plan'],'plan_source':'模型取胜路线解释；语义与实战质量未验证',
                    'diagnosis':catalog.diagnose(deck),'advice':advice(catalog,deck,proposed['plan']),
                    'alternatives':alternatives(catalog,alt_base,validation,proposed['plan']),
                    'attempts':attempts+[validation],'message':'AI完整卡组已通过规则、核心与收藏预算校验',
                    'scope':'程序仅证明合法性与资源约束；不证明取胜路线正确或胜率'}
        except (InputError,TypeError,KeyError) as error:
            issue={'code':'MODEL_CONTRACT','message':str(error) if isinstance(error,InputError) else '模型输出契约、候选或核心副本未通过'}
            attempts.append({'issues':[issue]});context['correction']={'issues':[issue],'previous':proposed}
    return {'status':'retry_exhausted','message':'三次从零AI方案未通过校验，无可导出方案','code':None,'attempts':attempts}

def construct(catalog, payload):
    result = _construct(catalog, payload)
    if result['status']=='proposed':
        from deck_methods import review
        result['construction_review']=review(catalog,result['deck'],payload.get('goal',''),result['style'])
        from learning import memory_context
        result['learning_memory']=memory_context(catalog,result['deck'],payload.get('mode'),payload.get('goal',''))
        from value_system import report as value_report
        result['value_report']=value_report(catalog,result['deck'],payload.get('mode'),payload.get('goal',''),method=result['construction_review'],memory=result['learning_memory'])
        result['value_report']['radar']['label']='生成卡组'
    if result['status']=='proposed' and payload.get('strategy_review'):
        from build_strategy import review
        result['strategy_review']=review(catalog,result['deck'],payload.get('goal',''))
    result['provenance'] = provenance_context(catalog.release_id, payload.get('mode'))
    if result['status']=='proposed' and payload.get('workflow'):
        from build_workflow import pending
        result['workflow']=pending(catalog,result['deck'])
    return result

def _construct(catalog, payload):
    if set(payload)-{'main','ally','mode','style','goal','core','constraints','workflow','strategy_review'}:
        raise InputError('从零构筑存在未支持字段')
    if type(payload.get('workflow',False)) is not bool:raise InputError('workflow须为布尔值')
    if type(payload.get('strategy_review',False)) is not bool:raise InputError('strategy_review须为布尔值')
    main=payload.get('main'); ally=payload.get('ally'); mode=payload.get('mode')
    style=payload.get('style','balanced'); core=payload.get('core',[])
    requested_goal=payload.get('goal','')
    if not isinstance(requested_goal,str) or len(requested_goal)>2000:
        raise InputError('构筑目标必须为最多2000字符的文字')
    constraints=payload.get('constraints',{})
    if not isinstance(main,str) or (ally is not None and not isinstance(ally,str)):
        raise InputError('国家必须为名称字符串，盟国可为 null')
    if style not in STYLES: raise InputError('风格为 aggro / balanced / control')
    if not isinstance(constraints,dict): raise InputError('收藏条件必须是对象')
    if any(k in constraints for k in ['locked_cards','max_replacements']):
        raise InputError('从零构筑请用 core 指定最低副本；不适用换卡上限和原组锁定')
    if not isinstance(core,list) or len(core)>39: raise InputError('core 必须是最多39条的 card_id/count 数组')
    deck={'main':main,'ally':ally,'hq':catalog.profile['nations'].get(main,{}).get('hq'),'cards':core}
    base={'game_version':catalog.profile['game_version'],'mode':mode,'constraints':constraints}
    def check(d): return validate({**base,'deck':d},catalog.profile)
    def blocking(report): return [i for i in report['issues'] if i['code'] not in {'DECK_SIZE','CLASSIC_QUEUE_UNAVAILABLE'}]
    initial=check(deck)
    counts=Counter()
    for e in core:
        if not isinstance(e,dict) or set(e)!={'card_id','count'} or not isinstance(e['card_id'],str) or type(e['count']) is not int or e['count']<1:
            raise InputError('核心卡必须包含稳定ID和正整数副本数')
        counts[e['card_id']]+=e['count']
    if blocking(initial) or sum(counts.values())>39:
        return {'status':'rejected','message':'国家、核心或收藏输入存在冲突/未知信息','validation':initial,'code':None}
    pool=catalog.candidates(deck,mode,constraints)
    seed_deck=deck
    def recover():
        from build_feasibility import solve
        result=solve(catalog,seed_deck,mode,constraints,pool)
        if result['status']=='feasible':
            recovered=result['deck']
            if check(recovered)['valid']: return recovered, None
        if result['status']=='infeasible':
            return None, {'status':'infeasible','message':result['message'],
                          'conflicts':[result],'feasibility':result,'code':None}
        return None, {'status':'search_exhausted','message':'信息不足或搜索结果未通过最终校验；不证明全局无解',
                      'feasibility':result,'code':None}
    target=STYLES[style]
    from deck_methods import card_roles, selection_priorities, axis_candidates, UNIT_TYPES
    priorities=selection_priorities(requested_goal,style)
    candidate_roles={c['card_id']:card_roles(catalog.official_details(c['card_id'])) for c in pool}
    paired_candidates=axis_candidates(catalog,pool,requested_goal,set(counts))
    method_decisions=[]
    # 子轴参与排序（所有者 2026-10-06）：优先补**卡组已有但薄弱**的子轴（贴膜/走路/回手重用部署…
    # 或构筑目标里点名的子轴），不奖励引入全新流派。软加分，位次在角色匹配之后。
    gap_labels=set()
    try:
        import archetype as _archetype
        from understanding import _roles as _role_map
        seed_snapshot={'cards':[{'card_id':i,'count':n} for i,n in counts.items() if n]}
        gaps=_archetype.sub_axis_gaps(catalog,dict(counts),_role_map(catalog.cards))
        strongest=max((info['copies'] for info in gaps.values()),default=0)
        for label,info in gaps.items():
            if info.get('weakest'):
                gap_labels.add(label)
        # 构筑目标点名的子轴也算缺口（例如 goal 里写"走路""贴膜"）
        for label in _archetype.SUB_AXIS_KEYWORDS:
            if any(word in requested_goal for word in _archetype.SUB_AXIS_KEYWORDS[label]):
                gap_labels.add(label)
        del seed_snapshot, strongest
    except Exception:
        gap_labels=set()
    def sub_axis_match(ident):
        if not gap_labels:return False
        try:
            return bool(gap_labels & set(_archetype.card_sub_axes(catalog,ident)))
        except Exception:
            return False
    def rank(c):
        owned=constraints.get('inventory',{}).get(c['card_id'],0)
        spare=type(owned) is int and owned>counts[c['card_id']]
        cost=c['cost'] if type(c['cost']) is int else 999
        reserve_first=mode=='classic' and initial['metrics']['reserve_count']==0 and sum(counts.values())==sum(e['count'] for e in core)
        present={role for ident,n in counts.items() if n for role in candidate_roles.get(ident,{})}
        role_match=[r for r in priorities if r not in present and r in candidate_roles[c['card_id']]]
        axis_match=not counts[c['card_id']] and any(counts[e['partner']] for e in paired_candidates.get(c['card_id'],[]))
        has_unit=any(catalog.cards[i]['type'] in UNIT_TYPES for i,n in counts.items() if n)
        return (0 if reserve_first and c['reserved'] else 1, 0 if spare else 1,
                abs(cost-target), -int(axis_match), -len(role_match), 0 if sub_axis_match(c['card_id']) else 1,
                0 if not has_unit and c['type'] in UNIT_TYPES else 1,counts[c['card_id']], c['card_id'])
    rejected=[]
    while sum(counts.values())<39:
        chosen=None; rejected=[]
        for c in sorted(pool,key=rank):
            ident=c['card_id']
            if counts[ident]>=catalog.profile['rules']['copy_limits'][c['rarity']]: continue
            next_counts=counts.copy(); next_counts[ident]+=1
            trial={**deck,'cards':[{'card_id':k,'count':v} for k,v in sorted(next_counts.items())]}
            report=check(trial)
            problems=blocking(report)
            if problems:
                rejected.extend(problems); continue
            chosen=(next_counts,trial); break
        if chosen is None:
            deck,failure=recover()
            if failure: return failure
            counts=Counter({e['card_id']:e['count'] for e in deck['cards']})
            method_decisions=[]
            break
        previous_roles={r for ident,n in counts.items() if n for r in candidate_roles.get(ident,{})}
        axis_links=[e for e in paired_candidates.get(ident,[]) if counts[e['partner']] and not counts[ident]]
        counts,deck=chosen
        gained=[r for r in priorities if r not in previous_roles and r in candidate_roles[ident]]
        if gained or axis_links:method_decisions.append({'card_id':ident,'soft_roles':gained,'axis_links':axis_links,
            'return_stage':2 if axis_links else 4,'reason':'库存和费用接近条件内优先补已有组件的候选轴或显式职责；保留配对条件，不是数量模板或已证明协同'})
    final=check(deck)
    if not final['valid']:
        deck,failure=recover()
        if failure: return failure
        counts=Counter({e['card_id']:e['count'] for e in deck['cards']})
        method_decisions=[]
        final=check(deck)
    goal={'aggro':'低费单位施压','balanced':'费用与单位节奏','control':'中后期费用规划'}[style]
    # Alternatives conservatively lock all constructed copies of each core ID.
    original={**deck,'cards':[{'card_id':k,'count':v} for k,v in sorted(counts.items())]}
    alt_base={**base,'deck':deck,'original_deck':original,
              'constraints':{**constraints,'locked_cards':list({e['card_id'] for e in core})}}
    return {'status':'proposed','message':'本地启发式构筑已通过完整规则与收藏预算校验','deck':deck,
            'code':catalog.export(deck),'validation':final,'style':style,'core':core,'goal':requested_goal,
            'method_decisions':method_decisions,
            'deck_cards':[{'count':e['count'],**catalog.cards[e['card_id']]} for e in deck['cards']],
            'diagnosis':catalog.diagnose(deck),'advice':advice(catalog,deck,goal),
            'plan':goal+'；按部署费、条件轴和职责作软排序，未验证协同结算、取胜路线或胜率',
            'alternatives':alternatives(catalog,alt_base,final,goal),
            'cost_provenance':{'game_version':catalog.profile['game_version'],'profile_version':catalog.profile['profile_version'],
                'cost_by_rarity':catalog.profile['rules']['wildcard_cost_by_rarity'],
                'sources':catalog.profile.get('sources'), 'unit':'每缺少一张消耗对应稀有度万能牌'},
            'scope':'确定性费用启发式；没有调用AI、账号接口或执行合成；收藏仅随请求存在于内存'}
