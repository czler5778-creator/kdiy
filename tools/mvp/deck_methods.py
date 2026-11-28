"""Deck construction method grounded in existing axes and versioned card facts.

Reports are structural evidence and hypotheses, never simulation or strategy certification.
Ratios and role targets are advisory; all selection still goes through the deck validator.
"""
import hashlib
import json
import re
from collections import Counter
from functools import lru_cache
from engine import ROOT, InputError

STAGES=['目标与思路','盟国与核心轴','骨架与时序','通用牌补缺','整组审查']
UNIT_TYPES={'infantry','tank','artillery','fighter','bomber'}
ROLE_NAMES={'draw':'补牌','generation':'生成／研发','ramp':'跳费','removal':'解场／压制',
            'denial':'断水／资源压制','buff':'增益','pressure':'终结／场面压力候选','frontline':'前线相关','mobility':'行动支持'}
PATTERNS={
 'draw':r'抽(?:取)?\s*(?:\d+|[一二三四五六七八九])\s*张牌|抽牌直到|抽取所有',
 'generation':r'(?:将|获得)[^。]{0,60}(?:加入手(?:中|牌)|研发|开发)|研发|开发|加入手(?:中|牌)',
 'ramp':r'(?:额外获得|获得)[^。]{0,15}指挥点槽',
 # 解场＝在场上处理威胁，按功能算（消灭／对单位伤害／撤退／抑制／回手）；弃牌与封锁资源是断水，另列 denial。
 'removal':r'消灭\s*(?:\d+\s*个?)?(?:攻击力[^。]{0,20}的)?敌方单位(?!\s*时)'
           r'|(?:将|使)[^。]{0,25}敌方[^。]{0,20}(?:撤退|压制)'
           r'|(?:将|使)[^。]{0,20}(?:单位|敌方单位|其)[^。]{0,10}返回(?:其)?手(?:牌|中)'
           r'|抑制\s*(?:\d+\s*个?)?单位'
           r'|对\s*(?:敌方|所有敌方|1\s*个(?:敌方)?|一个)(?:(?!总部|敌方总部)[^。]){0,30}?造成\s*\d+\s*点?伤害',
 'denial':r'返回(?:其)?手(?:牌|中)|弃\s*(?:\d+\s*)?张(?:手)?牌|弃牌'
          r'|无法(?:增加|获得)[^。]{0,10}指挥点槽|(?:阻止|不能|无法)[^。]{0,10}抽(?:牌|卡)',
 'buff':r'获得\s*\+\d+|具有\s*\+\d+|\+\d+/\+\d+',
 'frontline':r'前线|占线',
 'mobility':r'-\d+ 行动花费|行动花费(?:减)?为 0|能再次行动|再次攻击',
}


def card_roles(card):
    """Literal local candidates, keeping subject and full text for review."""
    from understanding import _clauses
    text=card.get('effect') or ''; roles={}
    for role,pattern in PATTERNS.items():
        matches=[]
        for sentence in _clauses(text):
            # Enemy resource disruption must not become friendly draw/generation/ramp.
            if role in {'draw','generation','ramp'} and re.search(r'敌方.{0,10}(?:抽|获得|研发|开发)|敌方手牌',sentence):
                continue
            match=re.search(pattern,sentence)
            if match:matches.append(match.group(0))
        if matches:roles[role]=matches
    hq=re.search(r'(?:对|使)[^。]{0,18}敌方总部[^。]{0,18}(?:伤害|防御)',text)
    if hq:roles['pressure']=[hq.group(0)+'；具体数值及条件须核对']
    elif card.get('type') in UNIT_TYPES and type(card.get('attack')) is int and card['attack']>=5:
        roles['pressure']=['基础攻击力≥5的场面压力候选；阈值是启发式，不表示斩杀']
    return roles


@lru_cache(maxsize=1)
def owner_sources():
    samples=[];hashes={}
    for name in ['owner-reference-decks-2026-10-02.json','owner-reference-deck-11-2026-10-02.json']:
        path=ROOT/'data/quality'/name
        hashes['data/quality/'+name]=hashlib.sha256(path.read_bytes()).hexdigest()
        samples.extend(json.loads(path.read_text(encoding='utf8'))['decks'])
    return samples,hashes


def matching_owner(catalog,deck):
    counts=Counter({e['card_id']:e['count'] for e in deck['cards']})
    samples,hashes=owner_sources()
    for sample in samples:
        original=catalog.parse(sample['code'])
        if deck['main']==original['main'] and deck['ally']==original['ally'] and counts==Counter({e['card_id']:e['count'] for e in original['cards']}):
            return {'id':sample['id'],'name':sample['name'],'description':sample['description'],
                    'resource_plan':sample['resource_plan'],'avoid':sample['avoid'],
                    'needs':sample.get('needs',[]),'source_hashes':hashes,
                    'basis':'所有者相同国家及逐卡副本的原思路；原始版本/模式/强度未确认'}
    return None


def selection_priorities(goal,style):
    priorities=[]
    for role,words in [('draw',['抽牌','补牌','续航']),('generation',['研发','开发','生成']),
                       ('ramp',['跳费','高费']),('buff',['贴膜','增益']),
                       ('removal',['解场','防守','控制']),('mobility',['走路','行动','机动'])]:
        if any(w in goal for w in words):priorities.append(role)
    if style=='control':priorities+=['removal','draw','generation']
    # No fixed proportions: a first explicit resource/removal candidate is a soft tie-break.
    return list(dict.fromkeys(priorities or ['draw','removal']))


@lru_cache(maxsize=8)
def pool_pairs(catalog,ids):
    from understanding import analyze
    report=analyze(catalog,{'cards':[{'card_id':i,'count':1} for i in ids]})
    return tuple((p['left']['card_id'],p['right']['card_id'],p['axis'],p['conditions'],p['reason'],p['basis']) for p in report['pairs'])


def axis_candidates(catalog,pool,goal,core):
    """Reuse actual paired relationships, never infer all-to-all from axis membership."""
    if not goal.strip() and not core:return {}
    result={}
    for left,right,name,conditions,reason,basis in pool_pairs(catalog,tuple(sorted(c['card_id'] for c in pool))):
        desired=left in core or right in core or any(t in goal for t in re.split(r'[／/（）轴、]',name) if len(t)>=2)
        if not desired:continue
        for ident,partner in [(left,right),(right,left)]:
            result.setdefault(ident,[]).append({'partner':partner,'axis':name,'conditions':conditions,'reason':reason,'basis':basis})
    return result


def candidate_context(catalog,deck,goal='',style=None,report=None):
    report=report or review(catalog,deck,goal,style)
    return {'version':'deck-methods-v1','steps':STAGES,
            'instructions':['围绕触发来源、收益、条件、场位、部署/行动资源及发力时段组织主轴和辅助轴。',
                '只把兼容性作为条件假设，说明轴被打断时如何返回前层调整。',
                '盟国按已指定国家的补缺职责解释；不擅自换盟国。',
                '曲线和单位/指令比例不是硬模板；空手和抽牌不天然冲突。',
                '终结需明确目标和条件，高费/高攻不等于已证明斩杀；没有环境证据时保持未知。'],
            'soft_priorities':selection_priorities(goal,style),'seed_review':{
                key:report[key] for key in ['review_id','goal','national_plan','metrics','issues','resource_note','verdicts']}|
                {'axes':[{k:a[k] for k in ['id','name','sources','payoffs','conditions','relations','field_dependencies','priority','deployment_range','operation_range']}
                         for a in report['axes']],'owner_plan':report['owner_plan']}}


def compute_roles(cards,curve,types):
    """Role buckets for a deck-level review, shared with the radar.

    One clause may yield several roles (回手 is 解场 and 断水 at once), so this collects every match.
    """
    roles={r:[] for r in ROLE_NAMES};curve=curve if curve is not None else Counter()
    for c in cards:
        curve[c['cost']]+=c['count'];types[c['type']]+=c['count']
        for r,bases in card_roles(c).items():roles[r].append({'card_id':c['card_id'],'name':c['name'],
            'count':c['count'],'cost':c['cost'],'operation_cost':c['operation_cost'],
            'effect':c['effect'],'basis':bases,'faction':c['faction'],'status':'文字／面板候选，非已执行能力'})
    return roles


def review(catalog,deck,goal='',style=None,local=None):
    if not isinstance(goal,str) or len(goal)>4000:raise InputError('审查目标须为最多4000字符文本')
    if style is not None and (not isinstance(style,str) or style not in {'aggro','balanced','control'}):raise InputError('审查风格无效')
    from understanding import analyze
    local=local or analyze(catalog,deck,goal=goal)
    cards=[{**catalog.official_details(e['card_id']),'count':e['count']} for e in deck['cards']]
    counts={c['card_id']:c['count'] for c in cards};by={c['card_id']:c for c in cards}
    owner=matching_owner(catalog,deck)
    curve=Counter();types=Counter()
    roles=compute_roles(cards,curve,types)
    issues=[]
    def issue(code,stage,gap,action,ids=None):
        issues.append({'code':code,'return_stage':stage,'stage_name':STAGES[stage-1],
                       'gap':gap,'action':action,'card_ids':ids or [],
                       'verdict':'审查提示，不是非法卡组或策略失败'})
    if not goal.strip() and not owner:issue('GOAL_UNDEFINED',1,'没有明确打法目标或已匹配整组思路','填写主轴希望怎样获益及何时兑现，再复测。')
    if not roles['draw'] and not roles['generation']:
        issue('RESOURCE_UNMAPPED',4,'未找到显式己方补牌或生成候选；不能因此断言无续航','核对间接生成、回手重用和手牌流转；需要时在收藏/预算内比较补缺牌。')
    if not roles['pressure']:
        issue('FINISH_UNMAPPED',1,'未找到直接总部伤害或面板压力候选；成长/铺场/研发终结可能尚未识别','写明终结轴的触发来源、目标、收益和条件；不要仅用高费或牌型证明取胜。')
    if not roles['removal']:
        issue('DEFENSE_UNMAPPED',4,'未匹配显式解场文字；交换、守护及节奏防守仍需核对','结合目标检查对手铺场/大单位时的应对，别为凑解牌比例破坏主轴。')
    early=sum(c['count'] for c in cards if c['cost']<=2)
    if not early:issue('EARLY_UNMAPPED',3,'没有部署费≤2的普通卡；降费/跳费仍可能改变动作路径','核对最初可执行动作、费用支持和存活计划；2费阈值只是提示。')
    axes=[]
    for a in local['axes']:
        sources=list(dict.fromkeys(c['card_id'] for c in a['support']))
        payoffs=list(dict.fromkeys(c['card_id'] for c in a['core']))
        ids=list(dict.fromkeys(sources+payoffs));deploy=[by[i]['cost'] for i in ids]
        oil=[by[i]['operation_cost'] for i in ids if type(by[i]['operation_cost']) is int]
        desired=(a['id'] in (owner or {}).get('needs',[]) or any(
            token in goal for token in re.split(r'[／/（）轴、]',a['name']) if len(token)>=2))
        axes.append({'id':a['id'],'name':a['name'],'sources':sources,'payoffs':payoffs,
            'source_copies':sum(counts[i] for i in sources),'payoff_copies':sum(counts[i] for i in payoffs),
            'priority':'目标／所有者思路支持的主轴候选' if desired else '辅助或其他主轴候选，需结合目标选择',
            'conditions':a['conditions'],'basis':a['basis'],
            'relations':[{'source':p['left']['card_id'],'payoff':p['right']['card_id'],
                          'conditions':p['conditions'],'reason':p['reason'],'basis':p['basis']}
                         for p in local['pairs'] if p['axis']==a['name']],
            'deployment_range':[min(deploy),max(deploy)],'operation_range':[min(oil),max(oil)] if oil else None,
            'timing':'费用带仅显示组件部署门槛；发力时段还取决于上手、行动、生成/晋升条件。',
            'field_dependencies':[{'card_id':i,'effect':by[i]['effect'],'requirement':'前线/部署/加入战场/相邻等条件须在实际场位满足'}
                for i in ids if re.search(r'前线|部署|加入(?:战场|支援)|相邻',by[i]['effect'] or '')],
            'evidence':[{'card_id':i,'name':by[i]['name'],'count':counts[i],'cost':by[i]['cost'],
                         'operation_cost':by[i]['operation_cost'],'effect':by[i]['effect']} for i in ids],
            'status':'候选关系，未证明完整结算或策略强度'})
    if not axes:issue('AXIS_UNMAPPED',2,'没有匹配到来源与收益成对的轴；不代表此组没有协同','明确主轴的触发来源、收益和条件，或保留以独立高质量交换为主的解释。')
    compatibility=[]
    for n,a in enumerate(axes):
        for b in axes[n+1:]:
            shared=sorted((set(a['sources'])|set(a['payoffs']))&(set(b['sources'])|set(b['payoffs'])))
            if shared:compatibility.append({'left':a['id'],'right':b['id'],'shared_cards':shared,
                'judgement':'共享组件候选，不自动等于兼容；一次性触发、场位和同回合资源需要分别核对。'})
    empty=any(re.search(r'没有手牌|手牌数小于',c['effect'] or '') for c in cards)
    resource_note='抽牌/生成候选数量不是可用资源总量；分清获得到手与部署、随机生成与确定检索。'
    if empty:resource_note+=' 空手与补牌可以兼容：逐次核对补牌量、卸牌部署/行动费和归零时点，不按抽牌总数惩罚。'
    ally=[c for c in cards if deck.get('ally') and deck['main'] not in {c['faction'],c['exile']}
          and deck['ally'] in {c['faction'],c['exile']}]
    ally_roles={r:sum(c['count'] for c in values if c['card_id'] in {a['card_id'] for a in ally}) for r,values in roles.items()}
    scenarios=[]
    scenario_actions={
        '来源先到':'核对来源能否独立交换、占线或提供资源；不要为等待收益而空耗可用动作。若来源离开后收益失效，返回主轴选择或来源副本配置。',
        '收益先到':'核对收益牌在未触发时的面板与独立用途；若无法兑现，比较来源密度、检索及替代用途，不把未触发加成计入收益。',
        '关键牌晚到':'核对其他轴与资源牌能否承担前期任务；如果计划只依赖一张晚到核心，返回目标与终结路径，比较备用路径。',
        '重复核心':'核对重复组件是否受手牌、战场空间或一次性触发限制；比较副本数和卸牌费用，不自动把重复当收益。',
        '轴被打断':'核对剩余组件的独立用途、重建来源和备用终结；比较补牌、解场或场位支持，避免补缺牌进一步稀释主轴。'}
    for name,condition,stage in [('来源先到','收益组件尚未上手',2),('收益先到','触发来源尚未上手',2),
                                ('关键牌晚到','计划中的核心未及时上手',1),('重复核心','重复组件占据手牌或场位',3),
                                ('轴被打断','来源/收益被移除或条件不再满足',4)]:
        scenarios.append({'name':name,'condition':condition,'return_stage':stage,'stage_name':STAGES[stage-1],
            'axes':[{'id':a['id'],'sources':a['sources'],'payoffs':a['payoffs'],'conditions':a['conditions']} for a in axes],
            'resource_cards':list(dict.fromkeys(c['card_id'] for r in ['draw','generation','mobility'] for c in roles[r])),
            'action':'回看'+STAGES[stage-1]+'：'+scenario_actions[name]+' 按实际部署/行动支出调整后重新审查并保存前后记录。',
            'status':'具名情形准备，尚未执行对局轨迹'})
    result={'version':'deck-methods-v1','goal':goal,'style':style,'owner_plan':owner,
        'deck_cards':[dict(e) for e in deck['cards']],
        'national_plan':{'main':deck['main'],'ally':deck.get('ally'),'ally_cards':[c['card_id'] for c in ally],
                         'ally_role_copies':ally_roles,'note':'按现有盟国的实际牌效解释补缺；没有盟国牌不等于必须加盟国，不自动更换国家。'},
        'metrics':{'total':sum(counts.values()),'hq_count':1,'type_counts':dict(types),'curve':dict(sorted(curve.items())),
                   'early_copies':early,'operation_cards':[{'card_id':c['card_id'],'count':c['count'],'deployment':c['cost'],
                   'operation':c['operation_cost']} for c in cards if c['type'] in UNIT_TYPES]},
        'roles':roles,'role_labels':ROLE_NAMES,'axes':axes,'compatibility':compatibility,
        'resource_note':resource_note,'issues':issues,'scenarios':scenarios,
        'opening':[{'card_id':c['card_id'],'name':c['name'],'cost':c['cost'],'operation_cost':c['operation_cost'],
                    'condition':'仅当费用足够且符合主轴启动/前期任务时考虑；部署后行动和晋升另需满足条件。'}
                   for c in sorted(cards,key=lambda x:(x['cost'],x['card_id'])) if c['cost']<=3][:6],
        'soft_priorities':selection_priorities(goal,style),
        'provenance':{'game_version':catalog.profile['game_version'],'release_id':catalog.release_id,
                      'method_source':'extra_input_skill/references/deckbuilding.md + 已有轴/所有者组卡校准'},
        'verdicts':{'facts':'官方面板和整组副本读数','relationships':'带条件的轴与角色候选',
                    'strategy_quality':'未验证','environment':'没有本轮实时环境证据','measured_win_rate':None},
        'scope':'结构审查与返回前层建议；不以曲线比例、单条事实或候选轴判策略通过。'}
    canonical=json.dumps({'deck':deck,'goal':goal,'style':style},ensure_ascii=False,sort_keys=True).encode()
    result['review_id']=hashlib.sha256(canonical).hexdigest()
    return result


def compare(before,after):
    """Store review iteration without attributing every change to deliberate strategy."""
    old=set(i['code'] for i in before['issues']);new=set(i['code'] for i in after['issues'])
    old_cards={e['card_id']:e['count'] for e in before['deck_cards']}
    new_cards={e['card_id']:e['count'] for e in after['deck_cards']}
    return {'before_review_id':before['review_id'],'after_review_id':after['review_id'],
            'card_changes':[{'card_id':i,'before':old_cards.get(i,0),'after':new_cards.get(i,0)}
                            for i in sorted(set(old_cards)|set(new_cards)) if old_cards.get(i,0)!=new_cards.get(i,0)],
            'return_stages':sorted({i['return_stage'] for i in before['issues']}),
            'removed_flags':sorted(old-new),'new_flags':sorted(new-old),
            'remaining_flags':sorted(old&new),'status':'结构提示前后变化，不证明调整提升策略质量'}
