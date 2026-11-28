"""Four-layer conditional value evidence, not a strength/win-rate scoring engine."""
import json
from collections import Counter
from functools import lru_cache

from deck_methods import card_roles,ROLE_NAMES,review as method_review

POLICY='单卡作用、轴内贡献与替换得失分开说明；相同收益不重复加分。官方事实可核，策略价值仍需按条件验证；不输出固定强度分或胜率。'

def counts(deck):return Counter({e['card_id']:e['count'] for e in deck['cards']})

@lru_cache(maxsize=1)
def _pool_dual_index():
    """卡池级双视角索引（`artifacts/understanding/pool-dual-analysis.json`，由 pool_dual_analysis.py 生成）。

    只读回执、不重算：候选卡价值档案因此能引用"这张卡在**整个卡池**里通常担任什么角色"，
    而不是只看它在这一副牌里的位置。回执缺失时返回 None，调用方跳过该字段（不静默降级成错误结论）。
    """
    try:
        from engine import ROOT
        path = ROOT / 'artifacts/understanding/pool-dual-analysis.json'
        if not path.exists():
            return None
        data = json.loads(path.read_text(encoding='utf-8'))
        return {row['card_id']: row for row in data.get('cards', [])}
    except (OSError, ValueError):
        return None


def pool_view(ident):
    """单张卡的池级双视角（作为散件／作为轴的一部分），供候选卡档案与说明引用。"""
    index = _pool_dual_index()
    if not index:
        return None
    row = index.get(ident)
    if not row:
        return None
    axis = row.get('as_axis') or {}
    stray = row.get('as_stray') or {}
    axes = axis.get('axes') or {}
    return {
        'primary_role': row.get('primary_role'),
        'axis_roles': [{'axis': name, 'roles': roles} for name, roles in axes.items()],
        'source_signals': axis.get('source_signals'),
        'payoff_signals': axis.get('payoff_signals'),
        'stray_bucket': stray.get('bucket'),
        'why_not_axis': stray.get('why_not_axis'),
        'when_valuable': stray.get('when_valuable'),
        'standalone_viable': stray.get('standalone_viable'),
        'scope': '池级双视角：轴参与来自卡池级轴引擎（广口径角色不计入）；散件功能来自功能桶判据；'
                 '不是强度评分，也不代表本组一定可选',
    }


def card_value(catalog,ident,mode,axis_rows=()):
    c=catalog.official_details(ident);roles=card_roles(c)
    peers=[catalog.cards[i] for i in catalog.cards if i!=ident and catalog.cards[i]['collectible'] and catalog.cards[i]['type']==c['type'] and (mode!='standard' or not catalog.cards[i]['reserved'])]
    peers=sorted(peers,key=lambda p:(abs(p['cost']-c['cost']),p['card_id']))[:3]
    axes=[]
    for a in axis_rows:
        if ident not in a['sources']+a['payoffs']:continue
        axes.append({'name':a['name'],'position':('来源与收益' if ident in a['sources'] and ident in a['payoffs'] else '来源' if ident in a['sources'] else '收益'),
                     'conditions':a['conditions'],'source_copies':a['source_copies'],'payoff_copies':a['payoff_copies'],
                     'relations':[p for p in a['relations'] if ident in (p['source'],p['payoff'])],
                     'status':'条件配合候选，未执行完整结算'})
    return {'card_id':ident,'name':c['name'],'facts':{k:c.get(k) for k in ['cost','attack','defense','operation_cost','effect','type','faction']},
            'duties':[{'name':ROLE_NAMES[k],'basis':v} for k,v in roles.items()],
            'independent_value':'以官方原文及部署/行动费用判断独立任务；文字未匹配到职责不等于没有价值。',
            # 卡池级双视角（作为散件／作为轴的一部分）：让 AI 参考"这张卡在整个卡池里通常怎么用"。
            'pool_view':pool_view(ident),
            'axes':axes,'benchmarks':[{'card_id':p['card_id'],'name':p['name'],'cost':p['cost'],'effect':p['effect'],'faction':p['faction']} for p in peers],
            'benchmark_scope':'同类型/相近部署费的官方对照，不是强度排序；异国卡仅供比较，不表示当前组可选。',
            'cost_and_risk':'部署之外核行动费、搭档上手、场位及触发时序；来晚/无搭档/资源不足时须比较独立退路。',
            'decision':'条件选择' if axes else '依据不足，结合整组职责比较','confidence':'面板与卡文可核；策略结论未验证'}

def metrics(catalog,deck):
    roles=Counter();curve=Counter()
    for e in deck['cards']:
        c=catalog.official_details(e['card_id']);curve[c['cost']]+=e['count']
        for role in card_roles(c):roles[role]+=e['count']
    return {'role_copies':dict(roles),'deployment_curve':dict(curve),'scope':'职责候选可重叠；副本数量不等于成功概率或独立收益数量'}

def report(catalog,deck,mode,goal='',before=None,method=None,memory=None):
    method=method or method_review(catalog,deck,goal);memory=memory or {}
    current=counts(deck);cards=[{**card_value(catalog,i,mode,method['axes']),'count':n} for i,n in current.items()]
    marginal=None
    if before is not None:
        prior=counts(before);prior_method=method_review(catalog,before,goal);before_metrics=metrics(catalog,before);after_metrics=metrics(catalog,deck)
        changes=[]
        for i in sorted(set(prior)|set(current)):
            if prior[i]==current[i]:continue
            dossier=card_value(catalog,i,mode,method['axes'])
            changes.append({'card_id':i,'name':dossier['name'],'before':prior[i],'after':current[i],'delta':current[i]-prior[i],
                            'duties':dossier['duties'],'effect':dossier['facts']['effect'],
                            'tradeoff':'增加的副本重新检查启动与补缺，不能重复奖励协同' if current[i]>prior[i] else '移除后须核原职责由谁接替，不能只看加入牌的优势'})
        axis_before={a['id']:a for a in prior_method['axes']};axis_after={a['id']:a for a in method['axes']}
        axis_deltas=[{'name':(axis_after.get(k) or axis_before[k])['name'],'before_sources':axis_before.get(k,{}).get('source_copies',0),'after_sources':axis_after.get(k,{}).get('source_copies',0),'before_payoffs':axis_before.get(k,{}).get('payoff_copies',0),'after_payoffs':axis_after.get(k,{}).get('payoff_copies',0),'scope':'仅识别出的条件轴副本变化，不证明启动概率或效果'} for k in sorted(set(axis_before)|set(axis_after))]
        marginal={'changes':changes,'axis_deltas':axis_deltas,'before':before_metrics,'after':after_metrics,
                  'role_deltas':{k:after_metrics['role_copies'].get(k,0)-before_metrics['role_copies'].get(k,0) for k in set(before_metrics['role_copies'])|set(after_metrics['role_copies'])},
                  'comparison_basis':'同一目标与约束下的实际副本/职责变化；加入与移除一起比较，尚未证明策略改善',
                  'strategy_improved':None,'measured_win_rate':None}
    report = {'version':'value-system-v1','policy':POLICY,'goal':goal,'mode':mode,'game_version':catalog.profile['game_version'],'release_id':catalog.release_id,
            'cards':cards,'axes':method['axes'],'deck_metrics':metrics(catalog,deck),'marginal':marginal,
            'environment':{'observations':memory.get('environment_observations',[]),'status':'用户带日期观察，非环境认证' if memory.get('environment_observations') else '环境未知'},
            'case_refs':[{'id':c['id'],'revision':c['revision'],'name':c['name'],'corrections':c['strategy']['corrections']} for c in memory.get('cases',[])],
            'instructions':['说明单卡自身作用、配合谁/怎样配合、启动资源和失效情形、为什么占卡位及移除损失。',
                            '按前后变化解释副本边际价值，不将单卡/轴/整组同一收益重复相加，不编百分制总分。',
                            '用户核心是限制而非强度证明；事实/条件推断/用户环境观察分开，硬约束优先。'],
            'quality':'策略价值未验证；不等同合法性已通过'}
    # 三条链（解析／换卡／生成）都经这里取价值报告，雷达图在同一处挂载，避免各页各算一套。
    from radar import attach as attach_radar
    attach_radar(catalog,report,deck,mode,before=before,
                 label='调整后' if before is not None else '本卡组',before_label='调整前')
    return report

def context(catalog,deck,mode,goal='',method=None,memory=None,candidates=()):
    value=report(catalog,deck,mode,goal,method=method,memory=memory)
    # Bounded extra candidates; original candidate eligibility remains the authority.
    value['candidate_values']=[card_value(catalog,c['card_id'],mode) for c in list(candidates)[:24]]
    value['candidate_scope']='额外价值档案最多24项；未列档案不表示不可选或弱牌，完整合法候选仍以candidates为准'
    return value
