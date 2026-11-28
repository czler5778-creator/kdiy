"""Discover deck mechanisms from current card text; saved decks are calibration only."""
import hashlib
import json
import re
from pathlib import Path
from engine import ROOT, InputError
from corrections import apply_card_rules, note_for_axis, route_override
from store import load as load_release
from axis_features import AXES, VERSION as FEATURE_VERSION, index_features, links as feature_links


def load(path): return json.loads(path.read_text(encoding='utf-8'))


def analyze(catalog, deck, mode='standard', goal='', corrections=None):
    """Understand a deck from the bound card facts.

    `corrections` are the owner's recorded fixes to the program's own labels; they are applied
    after the literal reading and reported in strategy.corrections_applied.
    """
    rules_path=ROOT/'data/quality/understanding-rules-v1.json'; rules=load(rules_path)
    counts={e['card_id']:e['count'] for e in deck['cards']}
    cards={i:{**catalog.cards[i],'count':n} for i,n in counts.items()}
    release=load_release(ROOT/'data/provenance/releases',catalog.release_id)
    indexed=index_features(cards,{i:r['json'] for i,r in release['cards'].items()})
    def evidence(i):
        c=cards[i]
        raw=release['cards'][i]['json']
        promoted=[x['basis'] for x in indexed[i]['veteran'] if x['role']=='promoted_form']
        promoted_text='；'.join('老兵形态：'+(release['cards'][p]['json'].get('text',{}).get('zh-Hans') or '无额外牌效文字') for p in promoted if p in release['cards'])
        return {'card_id':i,'name':c['name'],'count':c['count'],'cost':c['cost'],
                'effect':c['effect'],'promoted_effect':promoted_text,'attributes':c['attributes'],
                'axis_features':indexed[i],
                'attack':raw.get('attack'),'defense':raw.get('defense'),'operation_cost':raw.get('operationCost')}
    axes=[]; pairs=[]; identified=set()
    component_views=[(i,c,'') for i,c in cards.items()]
    seen=set()
    for i,values in indexed.items():
        for f in [f for fs in values.values() for f in fs if f['role']=='generated_component' and f.get('usable_friendly_component')]:
            key=(i,f['generated_card_id'])
            if key in seen:continue
            seen.add(key);component_views.append((i,f['component'],'条件生成链：'+f['basis']+'；'+f['acquisition_condition']))
    for rule in rules['axes']:
        if rule['id'] in ('veteran','operation'):continue # Structured attributes supersede text-only rules.
        enable=[]; payoff=[];provider_conditions={}
        for i,c,acquisition in component_views:
            content=c['effect'] or ''
            if rule['id']=='guard_keywords':
                attrs=c['attributes'] or []
                content+=' '+' '.join({'guard':'守护','blitz':'闪击'}.get(a,a) for a in attrs)
            if re.search(rule['enabler'],content):enable.append(i)
            if re.search(rule['payoff'],content):payoff.append(i)
            if acquisition and (re.search(rule['enabler'],content) or re.search(rule['payoff'],content)):
                provider_conditions.setdefault(i,[]).append(acquisition)
        enable=list(dict.fromkeys(enable));payoff=list(dict.fromkeys(payoff))
        if not enable and not payoff:continue
        links=[(a,b) for a in enable for b in payoff if a!=b]
        if not links: continue
        axes.append({'id':rule['id'],'name':rule['name'],'core':[evidence(i) for i in payoff],
                     'support':[evidence(i) for i in enable], 'conditions':rule['condition'],
                     'status':'存在候选配合' if links else
                              '发现单侧组件，需寻找支持／收益（这一侧单独存在时不构成该轴）',
                     'basis':'卡牌原文／关键词自动发现；关系为待核查假设', 'pair_count':len(links)})
        identified.update(enable+payoff)
        for a,b in links:
            pairs.append({'left':evidence(a),'right':evidence(b),'axis':rule['name'],
                          'reason':'来源与收益／条件文字候选；需核对触发主体和时序。'+' / '.join(provider_conditions.get(a,[])+provider_conditions.get(b,[])),
                          'conditions':rule['condition'],'basis':'文本发现候选'})
    for axis,(name,condition) in AXES.items():
        matches=feature_links(axis,cards,indexed)
        if not matches:continue
        enable=list(dict.fromkeys(a for a,b,reason in matches));payoff=list(dict.fromkeys(b for a,b,reason in matches))
        axes.append({'id':axis,'name':name,'core':[evidence(i) for i in payoff],
                     'support':[evidence(i) for i in enable],'conditions':condition,
                     'status':'存在候选配合','basis':'官方基础属性／牌效／晋升关联；条件未对局模拟','pair_count':len(matches)})
        identified.update(enable+payoff)
        pairs.extend({'left':evidence(a),'right':evidence(b),'axis':name,'reason':reason,
                      'conditions':condition,'basis':'特征与目标类型筛选候选'} for a,b,reason in matches)
    calibrated=[]; matched=[]
    edges=load(ROOT/'data/quality/owner-strategy-edges.json')
    for path in sorted((ROOT/'data/quality/plans').glob('owner-*.json')):
        plan=load(path)
        for edge in edges.get(plan['id'],[]):
            a=edge['enabler']
            for b in edge['beneficiaries']:
                if a in cards and b in cards and a!=b:
                    key=(a,b,edge['role'])
                    if key not in {(p['left']['card_id'],p['right']['card_id'],p['axis']) for p in calibrated}:
                        calibrated.append({'left':evidence(a),'right':evidence(b),'axis':edge['role'],
                                           'reason':edge['reason'],'conditions':'伙伴在卡组中不代表组合已启动',
                                           'basis':'所有者策略校准＋当前卡牌原文'})
        # Exact card-copy composition is required to attribute a saved owner's whole plan.
        source=load(ROOT/plan['source']['path'])
        item=next((x for x in source['decks'] if x['id']==plan['id']),None)
        if item and catalog.parse(item['code'])==deck:
            matched.append({'name':plan['name'],'description':plan['win_condition'],
                            'resource_plan':plan['resource_plan'],'pitfall':plan['avoid'],
                            'basis':'所有者提供的相同卡组说明；非实战强度证明'})
    phases=[{'phase':'启动与前期','description':'从低费组件、触发来源及防守手段建立轴；不预设一定抢前线或一定跳费'},
            {'phase':'资源与运转','description':'检查补牌、减费、手牌位置与轴的触发条件，确认资源和场面能持续'},
            {'phase':'收益与终结','description':'兑现成长、铺场、直伤或高费终结；暂未验证实际斩杀数值与完整操作顺序'}]
    unknown=[evidence(i) for i in cards if i not in identified]
    for axis in axes:
        note=note_for_axis(corrections or [],axis)
        if note:axis['owner_note']=note
    strategy=synthesize(catalog,cards,axes,unknown,matched,corrections,deck=deck)
    # 轴的完整结构挂进 strategy，供雷达等下游按轴ID取值；主轴的轴ID也一并保存，避免只靠名字匹配。
    strategy['axes']=[{'id':a.get('id'),'name':a.get('name'),'pair_count':a.get('pair_count',0),
                       'core':a.get('core') or [],'support':a.get('support') or [],
                       'conditions':a.get('conditions',''),'status':a.get('status','')} for a in axes]
    main_name=strategy.get('main_axis')
    strategy['main_axis_id']=next((a.get('id') for a in axes if a.get('name')==main_name),None)
    return {'schema_version':1,'kind':'local_understanding','goal':goal,'matched_plans':matched,
            'summary':strategy['label']+('：'+strategy['win_condition'] if strategy['win_condition'] else ''),
            'strategy':strategy,
            'axes':axes,'pairs':calibrated+pairs,'phases':phases,'unclassified':unknown,
            'limitations':['文本共同出现不证明存在实际协同；留意触发主体、目标、位置与时序',
                           '支持任意已绑定官方卡池中的新卡组；新数据版本须先迁移/验证，未知牌不猜效果',
                           '可用所选AI继续发现新轴；模型解释亦须审阅，不是胜率或对局模拟'],
            'provenance':{'game_version':catalog.profile['game_version'],'release':catalog.release_id,
                          'rules_version':rules['version'],'feature_version':FEATURE_VERSION,
                          'feature_sha256':hashlib.sha256((ROOT/'tools/mvp/axis_features.py').read_bytes()).hexdigest(),
                          'rules_sha256':hashlib.sha256(rules_path.read_bytes()).hexdigest()}}


# Card roles are read per effect, and ONE effect can carry several roles at once: 返回手牌 both
# answers a threat (解场手段) and delays the opponent's resource (断水手段). Owner correction
# 2026-10-06: 狼群战术／希佩尔海军上将号 carry 回手 + 断水 together; a single-label reading lost one
# of them, and 抑制 was even recorded as 补牌 because only the first match per clause was kept.
ROLE_PATTERNS={
    'draw':r'抽(?:取)?\s*(?:\d+|[一二三四五六七八九])\s*张牌|抽牌直到|抽取所有',
    # 解场：原来只认"消灭…敌方单位"，漏了"消灭 1 个步兵/空军"这类**指定兵种**的解场（猛袭、空中男爵、
    # 一日之狮、单刀直入…），导致解场数量被低估、这些牌在散件里也归不了类。补上兵种与"压制并消灭"。
    # 缩放型伤害/收益（所有者 2026-10-06 指出）：`震洋特攻摩托艇`"对 1 个单位造成等同于**本局对战友方
    # 失去的指挥点槽数 +1** 的伤害"——它既是 1 费解场件，也是**槽损失轴的兑现端**（炸槽越多越强）。
    # 原先角色表对它完全没识别（roles 为空），导致该轴的收益端被低估、打脸/直伤数值偏小。
    'scaling':r'造成等同于[^。]{0,24}(?:指挥点槽|失去的|花费|攻击力|防御力|数量|明牌数)'
              r'|等同于本局对战友方失去的指挥点槽数',
    'removal':r'消灭\s*(?:\d+\s*个?)?(?:攻击力[^。]{0,20}的)?(?:敌方)?(?:单位|步兵|坦克|炮兵|战斗机|轰炸机|空军|陆军)'
              r'|(?:压制|抑制|撤退|返回手牌)[^。]{0,16}(?:消灭|消灭之)'
              r'|(?:将|使)[^。]{0,25}敌方[^。]{0,20}(?:撤退|压制)'
              r'|(?:将|使)[^。]{0,20}(?:单位|敌方单位|其)[^。]{0,10}返回(?:其)?手(?:牌|中)'
              r'|返回(?:其)?手(?:牌|中)'
              r'|(?:将|使|把)[^。]{0,20}?(?:其|该|这个|它)?[^。]{0,6}抑制'  # "将其抑制"／"抑制 1 个单位"都算
              r'|(?:将|使)[^。]{0,20}?(?:其|该|这个|它)[^。]{0,6}(?:撤退|压制|消灭)'
              r'|抑制[^。]{0,12}单位'
              r'|对\s*(?:敌方|所有敌方|1\s*个(?:敌方)?|一个)(?:(?!总部|敌方总部)[^。]){0,30}?造成\s*\d+\s*点?伤害',
    'denial':r'返回(?:其)?手(?:牌|中)|弃\s*(?:\d+\s*)?张(?:手)?牌|弃牌'
             r'|无法(?:增加|获得)[^。]{0,10}指挥点槽|(?:阻止|不能|无法)[^。]{0,10}抽(?:牌|卡)',
    'generation':r'(?:将|获得)[^。]{0,40}加入手(?:中|牌)|研发|开发',
    'ramp':r'(?:额外获得|获得)[^。]{0,12}指挥点槽'
           r'|(?:具有|减少|降低|获得)[^。]{0,8}-\s*\d+\s*(?:部署)?(?:行动)?花费'
           r'|(?:部署|行动)?花费[^。]{0,6}(?:减少|降低|为 0)',
    'buff':r'获得\s*\+\d+|具有\s*\+\d+|\+\d+/\+\d+',
}
ROLE_LABELS={'draw':'补牌','removal':'解场／压制','denial':'断水／资源压制','generation':'生成／研发','ramp':'跳费／回槽／减费','buff':'增益',
             # 缩放型伤害/收益（如震洋特攻摩托艇按已失去槽数造伤）：既是小费解场件，也是槽损失轴的兑现端。
             'scaling':'缩放收益（按已失去/已花费的资源计算）'}
FUNCTION_LABELS={'removal':'威胁处理','denial':'资源压制','draw':'资源补充','generation':'资源补充',
                 'ramp':'资源加速','buff':'场面增益','scaling':'缩放收益'}
# The same roles, phrased as the two questions the plan asks about a deck.
THREAT_ROLES=('removal',)
SUPPRESSION_ROLES=('denial',)
SUSTAIN_ROLES=('draw','generation','ramp')

def functions_of(roles):
    return list(dict.fromkeys(FUNCTION_LABELS[r] for r in roles if r in FUNCTION_LABELS))

def effect_labels(roles):
    return [ROLE_LABELS[r] for r in roles if r in ROLE_LABELS]


def _clauses(text):
    """Split into sentences, dropping text nested inside 「」/“”/『』.

    A granted or triggered ability quoted inside a sentence is not what the card itself does:
    攻击特攻 grants "亡计：对敌方总部造成1点伤害", which is not 特攻 answering a threat.
    """
    parts=re.split(r'(?<=[。；;])',text)
    out=[];depth=0
    for part in parts:
        if not depth:
            # Only the outermost level may contribute a role.
            out.append(re.sub(r'[「『“][^」』”]*[」』”]','',part))
        depth+=part.count('「')+part.count('『')+part.count('“')
        depth-=part.count('」')+part.count('』')+part.count('”')
        depth=max(depth,0)
    return out


def _roles(cards):
    """Role tags per card, read per clause: one effect may carry several roles at once.

    Enemy resource actions never count as friendly draw/generation/ramp. All matching roles for a
    clause are kept (an effect can be both 解场 and 断水), unlike the earlier first-match-only read.
    """
    found={}
    for ident,card in cards.items():
        text=card.get('effect') or '';roles=[]
        clean='。'.join(_clauses(text))
        for piece in re.split(r'[。；;]',clean):
                if re.search(r'敌方.{0,10}(?:抽|获得|研发|开发)|敌方手牌',piece):continue
                for role,pattern in ROLE_PATTERNS.items():
                    if re.search(pattern,piece) and role not in roles:roles.append(role)
        # 有些效果跨句描述同一件事（"部署：抑制 1 个敌方单位和其相邻单位"里"单位"在下一段），
        # 逐个分句会漏掉；对剥离引号后的**整段文字**再扫一遍补齐。
        for role,pattern in ROLE_PATTERNS.items():
            if role in roles:continue
            if re.search(r'敌方.{0,10}(?:抽|获得|研发|开发)|敌方手牌',clean):continue
            if re.search(pattern,clean):roles.append(role)
        found[ident]=roles
    return found


# 一条轴"在干什么"：断水轴是资源压制，回手轴是威胁处理＋重用部署。
# 名字里有重叠项（回手既出现于威胁处理也出现于资源压制）时，先判更专门的意图。
AXIS_INTENTS=(('资源压制','断水'),('资源压制','限制对手资源'),('威胁处理','解场'),('威胁处理','移除'),
              ('威胁处理','压制'),('威胁处理','回手'),('资源收益','亡计'),('资源收益','补牌'),
              ('资源收益','抽牌'),('资源收益','手牌'),('资源收益','研发'),('资源收益','生成'),
              ('资源加速','跳费'),('资源加速','回槽'),('资源加速','指挥点'),('资源加速','炸槽'),
              ('场面收益','增益'),('场面收益','buff'),('场面收益','贴膜'),('场面收益','守护'),
              ('场面收益','走路'),('场面收益','行动收益'),('场面收益','老兵'),('场面收益','组合词条'))

# 同一批牌常同时属于两条轴（狼群/希佩尔既是回手来源也是断水来源）。此时主轴看**意图**：
# 把牌指向对手（处理威胁、压制资源）比指向自己刷部署更常是主轴（所有者 2026-10-06）。
# 这个优先级只在意图覆盖张数接近（10% 以内）时用来打破平局。
INTENT_PRIORITY={'资源压制':3,'威胁处理':2,'资源加速':1,'资源收益':1,'场面收益':0,'其他':0}
# 虚轴（原型）对应的机制意图，用于判断"原型与真实机制主轴是否同一类"。
INTENT_BY_ARCHETYPE={'快攻轴':'场面收益','中速轴':'场面收益','控制轴':'威胁处理',
                     '跳费轴':'资源加速','组合技轴':'资源收益'}


def _axis_intent_span(axes,roles,copies_of):
    """每类意图覆盖多少张牌：**每张牌只数一次**，归到它所属轴里优先级最高的意图。

    早先的实现按轴循环，同一张牌被多条轴各数一次，导致"组件多但重复计数"的轴虚高
    （实测德芬车走路轴 10 张卡被数成 22 张）。现在先取全池并集，再逐张归属。
    """
    span={}
    axis_intent={id(a):a.get('intent') for a in axes}
    membership={}
    for axis in axes:
        for entry in (axis.get('core') or [])+(axis.get('support') or []):
            ident=_entry_ident(entry)
            if ident:
                membership.setdefault(ident,set()).add(axis_intent[id(axis)])
    for ident,intents in membership.items():
        candidates=[name for name in intents if name]
        chosen=max(candidates,key=lambda name:(INTENT_PRIORITY.get(name,0),)) if candidates else '其他'
        span[chosen]=span.get(chosen,0)+copies_of(ident)
    return span


def _entry_ident(entry):
    if isinstance(entry,str):return entry
    if isinstance(entry,dict):return entry.get('card_id') or entry.get('id')
    return None

def _intent_of(name):
    text=str(name or '')
    for intent,key in AXIS_INTENTS:
        if key in text:return intent
    return '其他'


def derivations(catalog,cards,role_of=None,context=None):
    """派生池：生成卡实际能带来什么（"开发 1 张德国反制"这类牌的能力集不看本体文字）。

    第 15 侦察营只写"开发 1 张德国反制"，但德国反制里有空袭（回手＋弃牌）、暂避锋芒（回手）、
    暗夜猎手（消灭＋抽牌）……所以它的能力集包含解场与断水。只写生成、不写池子会把这一整块丢掉。
    池内卡牌的角色必须在**整个卡池**上算（池子里的牌不在本卡组里）。
    `context` 给运行时条件（如 `main_nation`），用于解析"开发 1 张主国空军"这类描述。
    """
    from derive import reachable
    role_of=role_of if role_of is not None else _roles(catalog.cards)
    context=context or {}
    rows=[]
    for ident in cards:
        info=reachable(catalog,ident,role_of,list(ROLE_PATTERNS),ROLE_LABELS,context=context)
        if info['pool_source'] in ('none',) or not (info['pool_size'] or info['unresolved']):continue
        rows.append(info)
    rows.sort(key=lambda row:(-row['pool_size'],row['name']))
    from derive import keyword_coverage
    unlocked={}
    for row in rows:
        for role in row['unlocked_roles']:unlocked[role]=unlocked.get(role,0)+1
    unlocked_cards={}
    for row in rows:
        for role,names in row.get('unlocked_detail',{}).items():
            unlocked_cards[role]=unlocked_cards.get(role,0)+len(names)
    unresolved=[row for row in rows if row['unresolved']]
    return {'cards':rows,
            'unlocked_roles':{ROLE_LABELS[r]:n for r,n in unlocked.items()},
            'unlocked_capability_cards':{name:n for name,n in unlocked_cards.items()},
            'keyword_coverage':keyword_coverage(catalog),
            'keyword_scope':'印制词条＝官方attributes ＋ 所有者卡面补录（可追溯来源）；'
                            '牌文里出现的词条单独记为"引用／授予"，不当作本卡印制词条',
            'unresolved_pools':[{'card_id':row['card_id'],'name':row['name'],
                                 'text':(row['unresolved'] or [''])[0]} for row in unresolved],
            'scope':'派生池按官方 can_create 字段、效果文本里的卡名引用、或可确定的属性筛选得出；'
                    '带数值门槛或未录入属性的池子标记为未记录，不猜测，也不计入能力集'}


def _entry_card(cards,entry):
    """One axis entry → the deck card it names, whichever report shape produced it.

    轴条目有两种形状：`deck_methods.review` 给 `{card_id,name,count,…}`，`analyze()` 给 `card_id` 字符串。
    页面上出现 `[object Object]` 就是因为这里只处理了字符串。
    """
    if isinstance(entry,str):return cards.get(entry)
    if isinstance(entry,dict):
        ident=entry.get('card_id') or entry.get('id')
        if ident in cards:return cards[ident]
        if entry.get('name'):return {'card_id':ident,'name':entry['name'],
                                     'count':entry.get('count') or 0,'cost':entry.get('cost') or 0}
    return None


def _names(cards,identifiers,limit=4):
    rows=[row for row in (_entry_card(cards,entry) for entry in identifiers) if row]
    rows.sort(key=lambda c:(-c['count'],c['cost'] if type(c['cost']) is int else 99,c['name']))
    return [c['name']+'×'+str(c['count']) for c in rows[:limit]]


def synthesize(catalog,cards,axes,unclassified,matched,corrections=None,deck=None):
    """One auditable deck-level plan: what the deck runs on, how it cycles, how it ends, what breaks it.

    Every sentence is bound either to a discovered axis (with its cards and counts) or to a literal
    read of the deck's costs and roles. Nothing here claims a simulated outcome or a win rate.
    `corrections` are the owner's recorded classification fixes; they are applied on top of the
    literal reading and every application is reported in `corrections_applied`.
    """
    total=sum(c['count'] for c in cards.values())
    # 主国取自卡组本身（deck['main']）；没有卡组上下文时退回卡池里的德国/第一张所属国，只用于
    # 解析"开发 1 张主国空军"这类描述，不参与任何强度判断。
    main_nation=(deck or {}).get('main') or (catalog.cards[next(iter(cards))]['faction'] if cards else None)
    def ident(row):
        if isinstance(row,str):return row
        return row.get('card_id') or row.get('id')
    def copies(rows):return sum(cards[ident(row)]['count'] for row in rows if ident(row) in cards)
    # 主轴按"这套牌实际投入了多少张"排序，而不是按收益端张数：一套牌里有大量断水组件时，
    # 断水就是这套牌在用的主轴，回手（收益端）只是它的一个副轴（所有者 2026-10-06 指出）。
    intent=_intent_of
    for axis in axes:
        # 轴的两种形状（analyze 的 core/support 与 review 的 payoffs/sources）统一到 core/support，
        # 合成器与下游（雷达、页面）只处理一种。
        if 'payoffs' in axis and 'core' not in axis:axis['core']=axis['payoffs']
        if 'sources' in axis and 'support' not in axis:axis['support']=axis['sources']
        axis.setdefault('core',[]);axis.setdefault('support',[])
        axis.setdefault('pair_count',len(axis.get('relations') or axis.get('core') or []))
        axis['use_copies']=copies(axis['core'])+copies(axis['support'])
        axis['intent']=intent(axis['name'])
    # 主轴：先看该轴意图覆盖多少张（跨轴的重复计数已按意图合并），接近时再按"指向对手优先"。
    intent_span=_axis_intent_span(axes,None,lambda i:cards[i]['count'])
    for axis in axes:
        axis['intent_span']=intent_span.get(axis['intent'],0)
    def main_key(axis):
        span=axis['intent_span']
        return (span,INTENT_PRIORITY.get(axis['intent'],0),axis['use_copies'],copies(axis['core']),
                axis.get('pair_count',0),axis['name'])
    ranked=sorted(axes,key=main_key,reverse=True)
    # 只有意图覆盖张数确实更高才算主轴；差距在 10% 以内时交给优先级（指向对手优先）。
    if len(ranked)>=2:
        top,second=ranked[0],ranked[1]
        if (second['intent_span'] and top['intent_span']<=second['intent_span']*1.1
                and INTENT_PRIORITY.get(second['intent'],0)>INTENT_PRIORITY.get(top['intent'],0)):
            ranked[0],ranked[1]=ranked[1],ranked[0]
    roles=_roles(cards)
    applied=apply_card_rules(corrections or [],cards,roles)
    counts={r:[i for i in cards if r in roles[i]] for r in ROLE_PATTERNS}
    curve={}
    for card in cards.values():curve[card['cost']]=curve.get(card['cost'],0)+card['count']
    cheap=sum(n for cost,n in curve.items() if type(cost) is int and cost<=2)
    expensive=sum(n for cost,n in curve.items() if type(cost) is int and cost>=5)
    main=ranked[0] if ranked else None
    supports=ranked[1:3]
    plan={}
    if main:
        core_ids=[ident(c) for c in main['core']][:6];support_ids=[ident(c) for c in main['support']][:6]
        intent_note=('意图：'+main['intent']+'（该轴在组内共占'+str(main['use_copies'])+'张）')
        plan={'label':'围绕「'+main['name']+'」的'+str(len(axes))+'轴结构（主轴意图：'+main['intent']+'）',
              'summary':('主轴为'+main['name']+'（意图 '+main['intent']+'，组内占'+str(main['use_copies'])+'张）：收益端为'
                         +('、'.join(_names(cards,core_ids)) or '尚未识别')+
                         '，触发来源为'+('、'.join(_names(cards,support_ids)) or '尚未识别')+'。'+
                         ('辅助轴：'+('、'.join(a['name']+'（'+str(a.get('use_copies',0))+'张/'+str(a.get('intent',''))+'，'
                                              +str(len(a['core']))+'收益／'+str(len(a['support']))+'来源）' for a in supports))+'。' if supports else '')+
                         '整组共'+str(total)+'张普通卡，2费及以下'+str(cheap)+'张、5费及以上'+str(expensive)+'张。'),
              'main_axis':main['name'],'main_axis_intent':main['intent'],'main_axis_use_copies':main['use_copies'],
              'main_axis_cards':_names(cards,core_ids),
              'intent_note':intent_note+'；主轴按"这套牌实际投入的组件数量"判定，不是按收益端张数',
              'support_axes':[a['name'] for a in supports],
              'support_axis_details':[{'name':a['name'],'intent':a.get('intent',''),
                                       'use_copies':a.get('use_copies',0),
                                       'payoffs':len(a['core']),'sources':len(a['support'])} for a in supports]}
        if main['pair_count']==0 or not main['support']:
            plan['startup']=('已识别收益端（'+('、'.join(_names(cards,core_ids)) or '待定')+'），但未识别到明确的启动／来源组件；'+
                             '投入前先确认这些收益靠什么生效（自身部署条件、生成链或对手动作），否则视为单侧组件。')
        else:
            plan['startup']=('启动前提：'+'、'.join(_names(cards,support_ids,3))+'等来源与收益端同时在手／在场；'+
                             '费用顺序按来源先到、收益后到检查，来源未上手时按下述风险处理。')
        plan['operation']=('运转：'+main['conditions']+'。轴的先后顺序未对局验证，'
                           +('多个轴共用组件，须检查是否争用同一手牌与行动费；' if supports else '该轴为单轴结构，容错较低；'))
        plan['win_condition']=('条件化终结路径：以'+main['name']+'的收益端累积兑现；'+
                               ('具体斩杀数值、触发顺序与对手干扰后的结果未验证。' if main['core'] else '收益端尚未识别，无法给出终结路径。'))
        gaps=[]
        if not counts['removal']:gaps.append('没有识别到解场／回手类文字')
        if not counts['draw'] and not counts['generation']:gaps.append('没有识别到补牌或生成资源类文字，续航依赖起手')
        if not counts['ramp'] and expensive>=4:gaps.append('存在'+str(expensive)+'张5费及以上，但未识别到跳费／回槽')
        plan['gaps']=gaps
    else:
        plan={'label':'未识别到成对机制轴',
              'summary':'当前卡牌之间未识别到同时具备来源与收益的机制轴；可能是组件被拆散、依赖未识别条件，或本来就是以费用身材为主的卡组。',
              'main_axis':'未识别','main_axis_cards':[],'support_axes':[],
              'startup':'需要先明确这套牌想靠什么建立优势，再检查是否有对应来源与收益端。',
              'operation':'未识别到轴，无法描述运转顺序。','win_condition':'未识别到主轴，暂不能给出条件化终结路径。',
              'gaps':['未识别到成对轴，可能是数据或识别边界，不等于这套牌没有思路']}
    plan['resources']=('资源：'+('、'.join(_names(cards,counts['draw'],2))+'提供补牌；' if counts['draw'] else '')+                      ('、'.join(_names(cards,counts['generation'],2))+'提供生成／研发；' if counts['generation'] else '')+
                      ('、'.join(_names(cards,counts['ramp'],2))+'提供跳费／回槽；' if counts['ramp'] else '')+
                      '费用分布上2费及以下'+str(cheap)+'张、5费及以上'+str(expensive)+'张；不足时只靠起手资源。'
                      if (counts['draw'] or counts['generation'] or counts['ramp']) else
                      '资源：未识别到补牌、生成或跳费类文字；手牌与费用只靠起手和每回合自然增长。')
    # 派生池：生成卡的能力集要看池子，不看本体那一句"开发"。
    plan['derivations']=derivations(catalog,cards,context={'main_nation':main_nation})
    unlocked=plan['derivations']['unlocked_capability_cards']
    if unlocked:
        plan['resources']+=('；其中生成类卡通过派生池另外带来'
                            +'、'.join(name+str(n)+'张卡可选' for name,n in unlocked.items())+'；')
    # 虚轴（打法原型）：真实轴说不清"这套牌整体怎么赢"时补上，并写明分量、证据与缺口。
    try:
        import archetype as _archetype
        plan['archetype']=_archetype.classify(catalog,{'cards':[{'card_id':i,'count':c['count']} for i,c in cards.items()]},
                                              role_of=roles,axes=axes,
                                              strays=[c['card_id'] for c in unclassified])
    except Exception as error:  # 虚轴是补充层：失败不能拖垮整轮分析
        plan['archetype']={'primary':'未判定','error':type(error).__name__+': '+str(error)[:160],
                           'scope':'虚轴判定失败，仅真实轴可用'}
    # 机制执行（补充层）：识别"部署-撤退循环／行动回蓝循环"等引擎并**有界执行**。
    # 这是 L1 机制执行器的接入点——AI 因此能看到"这套牌能不能循环、每轮代价与伤害"。
    # 失败不得拖垮分析，但必须如实写进结果（不静默）。
    try:
        import sys as _sys
        _sim = str(ROOT / 'tools' / 'sim')
        if _sim not in _sys.path:
            _sys.path.insert(0, _sim)
        from adapter import mechanism_scan as _mechanism_scan
        plan['mechanism'] = _mechanism_scan({i: c['count'] for i, c in cards.items()})
    except Exception as error:  # noqa: BLE001
        plan['mechanism'] = {'engines': [], 'runs': [],
                             'error': type(error).__name__ + ': ' + str(error)[:160],
                             'note': '机制执行未接入，本轮不含执行级结论'}
    # 真实轴的"机制主轴"是按收益端张数排的；弱判定用**本卡组副本数**（早先误用全池计数，
    # 异常被 try 吞掉，导致该判据从未生效）。
    def _payoff(axis):
        return sum(cards[i]['count'] for i in (_entry_ident(r) for r in (axis.get('core') or []))
                   if i in cards) if axis else 0
    def _pairs(axis):
        return axis.get('pair_count',0) if axis else 0
    by_payoff=sorted(axes,key=lambda a:-_payoff(a))
    top_axis=by_payoff[0] if by_payoff else None
    second=by_payoff[1] if len(by_payoff)>1 else None
    dominance=(_payoff(top_axis)/_payoff(second)) if (top_axis and _payoff(second)) else 99
    weak=bool(plan.get('archetype')) and (plan['main_axis']=='未识别'
                                          or ((_pairs(top_axis)<=3 or _payoff(top_axis)<=3) and dominance<1.4))
    plan['archetype']['real_axis_weak']=weak
    # 所有者选择"两者都要"：原型是主轴栏的标签（它回答"这套牌怎么赢"），真实轴作为机制层并列显示。
    # 触发条件：原型命中且强度 ≥0.67，且**与真实机制主轴不是同一类意图**（同类就不改标签）。
    arche=plan['archetype'] if isinstance(plan.get('archetype'),dict) else {}
    primary=arche.get('primary')
    score=next((row['score'] for row in arche.get('ranked') or [] if row['axis']==primary),0)
    real_intent=plan.get('main_axis_intent')
    # 触发条件：原型满分（核心+加分全达标）或 ≥0.67 时作为主轴标签；不再要求"意图必须不同"——
    # 原型回答"这套牌怎么赢"，机制主轴回答"靠哪条引擎"（可能同类，也可能不同），两者并列显示。
    # 并列冲突（同分不同原型）时用机制主轴意图偏好挑一个，并把冲突记录下来，不假装唯一。
    # 并列冲突已由分类器内部按"加分命中→核心余量→专门性"决定（见 archetype.classify），
    # 这里直接采用它的 primary，不再二次改判——两处都改会导致合并层与校准层不一致。
    arche['tied_with']=[row['axis'] for row in (arche.get('ranked') or []) if row['score']==score]
    promote=bool(primary not in (None,'未命中','未判定') and score>=0.6)
    # OTK 引擎已命中时，**单引擎**牌组的"怎么赢"就是那套终结，把标签写成 OTK；多引擎/已有组合腿的
    # 牌组维持原标签（日波自炸有 3 张终结牌、所有者认可是"快攻＋组合技"，不夺其标签）。
    otk=(arche.get('otk_engine') or {})
    single_engine=otk.get('available') and len(otk.get('payoff_cards') or []) <= 1
    if single_engine and otk.get('dedicated') and primary in ('快攻轴','中速轴'):
        primary='组合技轴（OTK）'
        score=max(score,0.667)
        promote=True
    # 机制主轴＝**按收益端副本数最强的那条真实轴**（my_payoff 排序），不是计划里的 main_axis——
    # 两者会不同（虎王 OTK：计划主轴是"手牌位置轴"，但收益端最强的是"走路／行动收益轴"）。
    mechanic_axis=top_axis['name'] if top_axis else plan['main_axis']
    plan['real_mechanic_main_axis']=mechanic_axis
    if promote:
        plan['archetype_main_axis']=primary
        plan['archetype_role']='主轴标签（原型＝这套牌怎么赢）'
        plan['main_axis_label']=primary
        plan['main_axis_label_from']='虚轴：'+str(arche.get('primary'))+'（强度'+str(score)+'）'
        plan['real_mechanic_axis_note']=('机制主轴仍是「'+str(mechanic_axis)+'」（意图'
                                         +str(real_intent)+'，收益端'+str(_payoff(top_axis))+'张）；'
                                         '原型标签用于解释整组怎么赢，两者并列不互相覆盖')
        if weak:plan['archetype_role']='主轴标签（真实轴仅'+str(_pairs(top_axis))+'条配对/收益端'+str(_payoff(top_axis))+'张，本身说不清）'
    else:
        plan['main_axis_label']=plan['main_axis']
        plan['main_axis_label_from']='真实轴'
        arche['supplement_only']=True
    plan['risks']=[]
    if main and (main['pair_count']==0 or not main['support']):plan['risks'].append('主轴只有收益端或只有来源，投入前须先确认另一半如何满足')
    if len(axes)>=3:plan['risks'].append('识别到'+str(len(axes))+'条轴，须核对是否争用同一手牌、行动费或场位')
    if unclassified:plan['risks'].append('有'+str(len(unclassified))+'张卡未归入任何轴，可能承担未识别的职责或纯费用身材')
    if not counts['removal']:plan['risks'].append('未识别到解场文字，被对手铺场时缺少书面答案')
    unresolved=plan['derivations']['unresolved_pools']
    if unresolved:
        plan['risks'].append('有'+str(len(unresolved))+'张生成卡的派生池无法从牌文确定（如'
                             +'、'.join(row['name'] for row in unresolved[:3])+'），其能力集未计入，须人工核对')
    plan['unknowns']=[]
    if main and main['conditions']:plan['unknowns'].append(main['conditions'])
    plan['unknowns']+=['轴的启动顺序与触发时序未对局验证',
                       '对手干扰（移除来源或收益端）后的退路未验证',
                       '未统计上手概率，不确定上手情形只按组件数量推断']
    if matched:plan['unknowns'].append('该组与已校准卡组逐卡一致，说明文字来自所有者，实战强度仍未确认')
    plan['basis']='程序按当前卡牌原文与数量合成：轴来自文本／属性候选关系，角色标签为字面匹配；不构成胜率承诺，也未进行对局模拟'
    plan['scope']='单卡职责→轴（来源／收益／条件）→整组思路；未完成完整结算、上手概率与实战强度验证'
    plan['axis_count']=len(axes)
    plan['cards']=total
    plan['curve']={'cheap_le2':cheap,'high_ge5':expensive}
    plan['bridge']=bridges(cards,axes,unclassified,roles)
    plan['assessment']=assess(cards,plan,axes)
    plan['multi_facet']=multi_facet(cards,roles,ranked,counts,axes)
    plan['corrections_applied']=applied
    if applied:
        plan['basis']+='；已应用所有者纠错'+str(len(applied))+'条（'+'、'.join(sorted({a['title'] for a in applied}))+'）'
    return plan


def axis_members(axis):
    """(source ids, payoff ids) for either report shape (analyze: support/core, review: sources/payoffs)."""
    def ids(rows):
        return [row if isinstance(row,str) else row['card_id'] for row in rows or []]
    return ids(axis.get('support')) or ids(axis.get('sources')), ids(axis.get('core')) or ids(axis.get('payoffs'))


def bridges(cards,axes,unclassified,roles):
    """Why a card sits outside the discovered axes, and what it still does for the deck.

    "Not in an axis" only means no source→payoff pair was recognised for it — that says nothing
    about value. A card can carry a function (解场／断水…) without being part of an axis: a 回手牌
    answers a threat on its own, while an *axis* built on 回手 needs a payoff for being
    returned/redeployed. The two questions are reported separately.
    """
    ids=[c['card_id'] for c in unclassified]
    partner={}
    for axis in axes:
        sources,payoffs=axis_members(axis)
        members=set(sources)|set(payoffs)
        for i in ids:
            if i in members:partner.setdefault(i,set()).add(axis['name'])
    rows=[]
    for i in ids:
        card=cards[i];card_roles=roles.get(i,[]);tied=sorted(partner.get(i,()))
        if tied:
            kind='轴间润滑'
            why='同时被'+('、'.join(tied))+'引用为组件，但不在任一轴的来源／收益配对上'
        elif len(card_roles)>=2:
            kind='万金油'
            why='不依赖特定轴，同时承担'+('、'.join(effect_labels(card_roles)))+'等通用职责'
        elif card_roles:
            kind='通用职责'
            why='独立承担'+effect_labels(card_roles)[0]+'职责，不需要搭档即可使用'
        else:
            high=type(card['cost']) is int and card['cost']>=4
            kind='独立卡位'
            why=('高费'+str(card['cost'])+'费）' if high else '低费')+'面板／文字未匹配到轴或通用职责，需按实际对局任务判断；未被轴使用不等于弱'
        rows.append({'card_id':i,'name':card['name'],'count':card['count'],'cost':card['cost'],
                     'kind':kind,'why':why,'roles':effect_labels(card_roles),
                     'functions':functions_of(card_roles),'axes':tied,'effect':card.get('effect')})
    rows.sort(key=lambda r:({'轴间润滑':0,'万金油':1,'通用职责':2,'独立卡位':3}[r['kind']],-r['count'],r['name']))
    counts={kind:sum(1 for r in rows if r['kind']==kind) for kind in ('轴间润滑','万金油','通用职责','独立卡位')}
    function_counts={}
    for row in rows:
        for name in row['functions']:function_counts[name]=function_counts.get(name,0)+row['count']
    return {'cards':rows,'counts':counts,'function_counts':function_counts,
            'scope':'未被轴使用只表示未识别出来源→收益配对，不等于价值低；卡牌自身功能（解场／断水／补牌…）与它是否构成某条轴是两件事，分开报告'}


# Where an unresolved judgement should actually go, so "待核查" is a destination, not a dead end.
# Order matters: the first matching group wins, so put the specific wording first.
UNCERTAINTY_ROUTES=[
    (('客户端','对局','实战','轨迹','导入'),'客户端取证','ITEM-0042','用客户端对局轨迹核对，或保留为未验证'),
    (('胜率','强度','环境','流行','样本','评估','测试','是否只','依赖单一','依赖一张','抽取单一','稳定性','卡手','手感','人评'),
     '需要人评或实测','ITEM-0015','由所有者评价或带日期的实测/环境样本支持，不在此处下结论'),
    (('时序','先后','顺序','触发顺序','结算顺序'),'时序边界','ITEM-0043','按19条时序契约的观察口径取证'),
    (('词条','关键词','定义','术语'),'词条定义','ITEM-0017','查机制库词条；官方无条文时保留未知'),
    (('具体规则','具体数值','数值','下限','上限','叠加','是否同时','是否能','是否可','未验证','无法从文本','文本未','cards中未','文本中未','未提供'),
     '文本与语义','ITEM-0022','按逐卡从句索引核对原文与数值，再判断条件是否成立'),
    (('模拟','完整结算','多回合','实际可完成率','未经模拟','卸不掉','节奏'),'需要模拟','ITEM-0018','由无界面对局模拟验证；当前不冒充已结算'),
]
UNCERTAINTY_FALLBACK=('独立文本推断','ITEM-0017','保留为待核查；有官方原文或用户观察后再升级')


def route_uncertainties(items,origin='AI',corrections=None):
    """Classify each unresolved item and name its destination instead of leaving a bare list.

    An owner verdict recorded for a matching item wins over the keyword rule, and says so.
    """
    rows=[]
    for text in items or []:
        if not isinstance(text,str) or not text.strip():continue
        override=route_override(corrections or [],text)
        if override:
            rows.append({'text':text,'origin':origin,'category':'所有者已判定',
                         'destination':override['destination'],'action':override.get('note')
                         or ('按所有者纠错「'+override['title']+'」处理'),
                         'matched':[],'owner_rule':override['rule'],'owner_source':override['source']})
            continue
        for keywords,category,destination,action in UNCERTAINTY_ROUTES:
            hit=[k for k in keywords if k in text]
            if hit:
                rows.append({'text':text,'origin':origin,'category':category,
                             'destination':destination,'action':action,'matched':hit})
                break
        else:
            category,destination,action=UNCERTAINTY_FALLBACK
            rows.append({'text':text,'origin':origin,'category':category,
                         'destination':destination,'action':action,'matched':[]})
    summary={}
    for row in rows:summary[row['destination']]=summary.get(row['destination'],0)+1
    return {'items':rows,'counts':summary,
            'scope':'分类由关键词规则给出，只说明该问题应由谁解决；不代表该问题已有答案'}


def multi_facet(cards,roles,ranked,counts,axes):
    """One card can serve several purposes at once; the plan must not read a single label as the whole.

    Per facet: what the deck mainly runs on (axis), how it answers threats, how it drags the
    opponent's resources, which cards carry several jobs, and what the main axis still lacks.
    """
    copies=lambda ids:sum(cards[i]['count'] for i in ids)
    multi=[]
    for i,card in cards.items():
        roles_i=roles.get(i,[])
        if len(roles_i)>=2:
            multi.append({'card_id':i,'name':card['name'],'count':card['count'],
                          'roles':effect_labels(roles_i),'functions':functions_of(roles_i),
                          'effect':card.get('effect')})
    multi.sort(key=lambda r:(-r['count'],r['name']))
    main=ranked[0] if ranked else None
    main_sources,main_payoffs=(axis_members(main) if main else ([],[]))
    gaps=[]
    if not main:
        gaps.append('未识别到成对机制轴')
    else:
        if not main_sources:gaps.append('主轴「'+main['name']+'」缺少来源（触发／启动）组件')
        if not main_payoffs:gaps.append('主轴「'+main['name']+'」缺少收益（兑现）组件')
    return {'axis':(main['name'] if main else '未识别'),
            'axis_use':(('来源'+str(copies(main_sources))+'张，收益'+str(copies(main_payoffs))+'张')
                        if main else '未识别到成对轴'),
            'axis_has_sources':bool(main_sources),'axis_has_payoffs':bool(main_payoffs),
            'threat_handling':{'copies':copies(counts['removal']),'cards':_names(cards,counts['removal'],4),
                               'note':'回手／抑制／撤退／消灭／对单位伤害都算处理威胁，限制各不相同'},
            'resource_suppression':{'copies':copies(counts['denial']),'cards':_names(cards,counts['denial'],4),
                                    'note':'弃牌、阻止抽牌、阻止加槽，以及让对方为重打回手单位再付费用'},
            'multi_role_cards':multi[:6],
            'axis_gaps':gaps,
            'note':'同一张牌可以同时是解场手段与断水来源（例如"将单位返回手牌并弃牌"）；'
                   '判断一张牌要看它自己做什么、对哪条轴有贡献、有没有收益端兑现，不能只贴一个标签'}


def assess(cards,plan,axes):
    """Four structural dimensions with explicit anchors. No numeric total and no win rate.

    Each dimension answers one question and always carries the counterexample that would overturn
    it, so "可用" never reads as "这套牌强".
    """
    main=next((a for a in axes if a['name']==plan.get('main_axis')),None)
    sources=ident_set(main['support']) if main else set()
    payoffs=ident_set(main['core']) if main else set()
    roles=_roles(cards)
    counts={r:[i for i in cards if r in roles[i]] for r in ROLE_PATTERNS}
    copies=lambda ids:sum(cards[i]['count'] for i in ids)
    removal_copies=copies(counts['removal'])
    denial_copies=copies(counts['denial'])
    draw_copies=copies(counts['draw'])+copies(counts['generation'])
    rows=[
        {'dimension':'启动与主轴可靠性','level':'结构成立' if (sources and payoffs) else '需要补一侧',
         'evidence':(('主轴「'+str(plan.get('main_axis'))+'」来源'+str(copies(sources))+'张、收益'
                     +str(copies(payoffs))+'张') if (sources and payoffs) else
                     '主轴只有'+('收益端' if payoffs else '来源端' if sources else '单侧组件')+('（'+str(plan.get('main_axis'))+'）' if main else '')),
         'anchor':'来源与收益都识别到即为结构成立；只识别到一侧即需要补另一侧',
         'counterexample':'来源或收益被对手处理、或需要同一张牌同时充当两侧时，该判断不成立',
         'next_step':('先确认这两侧是否够用：来源被移除后还剩几条路；只有一侧时优先补另一侧的数量或替代件。'
                      if (sources and payoffs) else
                      '先给缺失的一侧找件：'+('收益端已有 '+('、'.join(_names(cards,[i for i in payoffs],3)) or '待定')
                        +'，需要能触发它的来源' if payoffs else
                        '来源端已有 '+('、'.join(_names(cards,[i for i in sources],3)) or '待定')
                        +'，需要能兑现它的收益端'))},
        {'dimension':'资源与续航','level':'有显式来源' if draw_copies else '依赖起手',
         'evidence':('补牌／生成合计'+str(draw_copies)+'张；2费及以下'+str(plan['curve']['cheap_le2'])+'张' if draw_copies else
                     '未识别到补牌或生成文字；2费及以下'+str(plan['curve']['cheap_le2'])+'张，资源只靠起手与自然增长'),
         'anchor':'识别到补牌／生成文字即为有显式来源；没有则标注依赖起手，不推断实际续航',
         'counterexample':'补牌到手但当回合卸不掉，或费用不足时，显式来源不等于可用资源',
         'next_step':('检查补牌到手的当回合能否把牌打出去（费用与可行动单位），否则补牌会积在手牌；'
                      '没有补牌时优先用低费可主动换取资源的牌，而不是加高费收益端。' if draw_copies else
                      '先补一张低费补牌或生成件，或确认起手曲线能靠自然抽牌运转；不要先加高费收益端。')},
        {'dimension':'威胁处理（解场手段）','level':'有文字依据' if removal_copies else '文本未覆盖',
         'evidence':(('能在场上处理威胁的牌共'+str(removal_copies)+'张（'+'、'.join(_names(cards,counts['removal'],4))+'）'
                      +('；其中'+('、'.join(_names(cards,[i for i in counts['removal'] if 'denial' in roles[i]],3)))
                        +'兼有断水效果——同一条效果可以两件事都做' if any('denial' in roles[i] for i in counts['removal']) else '')
                      +'。回手把威胁移出场面（对手可再打出），压制/抑制使其当回合不能行动，消灭与对单位伤害才是永久处理')
                     if removal_copies else
                     '未识别到能在场上处理威胁的文字（消灭／撤退／压制／抑制／对单位伤害／回手），被对手铺场时缺少书面答案'),
         'anchor':'手段按功能算，不按"永久处理"算：返回手牌／抑制／撤退都算处理威胁的一种，只是各有限制；弃牌与封锁资源不属于威胁处理',
         'counterexample':'对手能把回手的单位重新打出、或压制到期恢复时，这次处理只买到时间，不等于解决',
         'next_step':('逐张核对这些手段的限制：回手要算对手重打费用，压制只封当回合，消灭与伤害受目标限制；'
                      '按对手主要威胁的类型补缺口，不按数量补。' if removal_copies else
                      '先在本国可用卡池里找一张低费解场（伤害／消灭／压制／回手），替换一张与主轴无关的卡位；'
                      '若确定要靠交换防守，请把这条写进思路而不是当作已有答案。')},
        {'dimension':'资源压制（断水手段）','level':'有文字依据' if denial_copies else '文本未覆盖',
         'evidence':('断水／资源压制文字合计'+str(denial_copies)+'张（'+'、'.join(_names(cards,counts['denial'],4))+'）：弃牌、阻止抽牌、阻止加槽，或用回手让对方重付费用'
                     if denial_copies else
                     '未识别到弃牌、阻止抽牌、阻止加槽或回手类资源压制文字；这套牌靠场面交换而不是拖慢对手资源'),
         'anchor':'只按原文识别；这里是"拖慢对手资源"的手段，与"处理场上威胁"分开计算，同一张牌可以两者都有',
         'counterexample':'对手手牌已满或费用充裕时，弃牌与封锁的收益下降；资源压制不能替代处理场上威胁',
         'next_step':('核对压制是否落在对手的关键回合（例如对手准备大跳费或组合技之前），而不是无差别使用；'
                      '不要因为断水多就认为不需要解场。' if denial_copies else
                      '若想压制对手资源，需要弃牌／阻止抽牌／阻止加槽类文字；只有回手时对方仍能重打，压制力有限。')},
        {'dimension':'抗干扰与恢复','level':'有备用路径' if len(axes)>=2 else '单轴结构',
         'evidence':('识别到'+str(len(axes))+'条轴，主轴受损时存在其他收益路径' if len(axes)>=2 else
                     '只识别到'+str(len(axes))+'条轴，主轴被打断后缺少备用收益路径'),
         'anchor':'多轴即记为有备用路径；不判断这些轴是否真的互补',
         'counterexample':'多轴争用同一手牌或行动费时，"多轴"反而是负担',
         'next_step':('核对备用轴是否与主轴争用同一批手牌与行动费；争用的话它是负担而不是备份。'
                      if len(axes)>=2 else
                      '先给主轴找一条能独立运转的备份路径（另一组来源→收益），或明确接受单轴风险。')},
    ]
    blocking=[row['dimension'] for row in rows if row['level'] in ('需要补一侧','单轴结构')]
    return {'dimensions':rows,'blocking':blocking,
            'verdict':('结构可用：主轴来源与收益齐备' if not blocking else '结构待补：'+ '、'.join(blocking)),
            'no_numeric_total':True,
            'scope':'五维结构检查（启动／资源／威胁处理／资源压制／抗干扰），锚点写在每维里；'
                    '不是强度分、不是胜率，也没有把各维相加成一个总分'}


def ident(row):return row if isinstance(row,str) else row['card_id']


def ident_set(rows):return {ident(row) for row in rows}


def enrich(catalog, local, model_result, deck):
    ids={e['card_id'] for e in deck['cards']}
    def string(value): return isinstance(value,str) and bool(value.strip()) and len(value)<=4000
    if not isinstance(model_result,dict):raise InputError('AI理解必须返回JSON对象，实际收到'+type(model_result).__name__)
    if not string(model_result.get('summary')):raise InputError('AI理解缺少整组总结（summary）')
    for key,limit in [('axes',8),('pairs',24),('phases',6)]:
        rows=model_result.get(key)
        if not isinstance(rows,list) or len(rows)>limit:
            raise InputError('AI理解条目数量或格式错误：'+key+'（须为不超过'+str(limit)+'项的数组，实际'
                             +type(rows).__name__+('／'+str(len(rows))+'项' if isinstance(rows,list) else '')+'）')
        for index,row in enumerate(rows,1):
            if not isinstance(row,dict):raise InputError('AI理解条目必须是对象：'+key+' 第'+str(index)+'项')
            card_ids=row.get('card_ids')
            if not isinstance(card_ids,list) or not card_ids or len(card_ids)>39:
                raise InputError('AI理解每条须给出1至39个当前卡组卡牌ID：'+key+' 第'+str(index)+'项的card_ids无效')
            unknown=[i for i in card_ids if i not in ids]
            if unknown:
                raise InputError('AI理解引用了当前卡组以外的卡牌ID：'+'、'.join(map(str,unknown[:5]))
                                 +'（当前仅允许：'+'、'.join(sorted(ids)[:8])+' 等）')
            if not string(row.get('description')) or (key!='phases' and not string(row.get('conditions'))):
                raise InputError('AI理解需说明依据及条件：'+key+' 第'+str(index)+'项')
            row['evidence']=[{'card_id':i,'name':catalog.cards[i]['name'],'effect':catalog.cards[i]['effect'],
                              'attributes':catalog.cards[i]['attributes']} for i in card_ids]
            row['basis']='AI策略推断；所列原文由程序绑定，语义未实战验证'
    # 工具质量问题一律降级保留，不整轮失败：程序自己有五维、轴与缺口，AI 只是补充。
    # 只有"模型把不存在的卡牌说成在场"这类真正的答错才回喂修正（见 refine）。
    warnings=[]
    uncertainties=model_result.get('uncertainties')
    if not isinstance(uncertainties,list) or any(not string(x) for x in uncertainties):
        warnings.append('AI未按格式给出 uncertainties，已忽略；待核查改用程序声明的未验证项')
        model_result['uncertainties']=[]
        uncertainties=[]
    elif len(uncertainties)>30:
        warnings.append('AI给出超过30条 uncertainties，已保留前30条')
        model_result['uncertainties']=uncertainties[:30]
    elif not uncertainties:
        warnings.append('AI没有给出 uncertainties，待核查改用程序声明的未验证项')
    assessment=model_result.get('assessment')
    if isinstance(assessment,dict) and re.search(r'\d+\s*(?:分|/100|％|%)',json.dumps(assessment,ensure_ascii=False)):
        warnings.append('AI整体评价出现数值分数，已忽略该评价（契约不允许百分制／总分）')
        model_result['assessment']=None
        assessment=None
    if assessment is not None:
        if not isinstance(assessment,dict):
            warnings.append('AI整体评价不是JSON对象，已忽略；程序五维仍在下方')
            model_result['assessment']=None
        elif not string(assessment.get('verdict')):
            warnings.append('AI整体评价缺少 verdict，已忽略；程序五维仍在下方')
            model_result['assessment']=None
        else:
            dimensions=assessment.get('dimensions')
            kept=[]
            malformed=0
            for index,row in enumerate(dimensions if isinstance(dimensions,list) else [],1):
                if not isinstance(row,dict) or not all(string(row.get(k)) for k in ('dimension','level','evidence')):
                    malformed+=1
                    warnings.append('AI整体评价第'+str(index)+'条字段不全，已跳过该条')
                    continue
                kept.append(row)
            if not kept:
                # 没有可用分维时把结论包成一条，保留可用信息；不再整轮失败。
                kept=[{'dimension':'AI整体结论','level':'见结论','evidence':assessment['verdict'],
                       'counterexample':'未给出分维依据，无法逐维核对'}]
                if not dimensions:
                    warnings.append('AI整体评价未给出 dimensions，已按单条结论保留；对照程序五维阅读')
                else:
                    warnings.append('AI整体评价的 dimensions 全部不可用，已按单条结论保留')
            assessment['dimensions']=kept
            # 维名与程序五维对齐只是提示，不作为失败条件；缺哪维由服务端补占位（不冒充成 AI 写了）。
            wanted=[row['dimension'] for row in ((local.get('assessment') or {}).get('dimensions') or [])]
            if wanted:
                got=[row['dimension'] for row in assessment['dimensions']]
                missing=[name for name in wanted if name not in got]
                extra=[name for name in got if name not in wanted]
                if missing:assessment['missing_dimensions']=missing
                if extra:assessment['extra_dimensions']=extra
                if missing or extra:
                    warnings.append('AI整体评价的维度与程序五维不完全一致（缺：'+('、'.join(missing) or '无')
                                    +'；多出：'+('、'.join(extra) or '无')+'），已按原样保留并标注')
            assessment['basis']='AI结构判断；锚点由程序在 local.strategy.assessment 中给出，未验证'
    if warnings:
        model_result['warnings']=warnings
    suggestions=model_result.get('suggestions')
    if suggestions is not None:
        if not isinstance(suggestions,list) or len(suggestions)>6:
            raise InputError('AI修改建议须为不超过6条的数组（suggestions）')
        for index,row in enumerate(suggestions,1):
            if not isinstance(row,dict) or not all(string(row.get(k)) for k in ('action','reason','expected')):
                raise InputError('AI修改建议每条须含 action、reason、expected：第'+str(index)+'条')
            targets=row.get('targets',[])
            if not isinstance(targets,list):
                raise InputError('AI修改建议的 targets 须为当前卡组ID数组：第'+str(index)+'条')
            unknown=[i for i in targets if i not in ids]
            if unknown:
                raise InputError('AI修改建议引用了当前卡组以外的卡牌ID：'+'、'.join(map(str,unknown[:5])))
            row['targets']=[{'card_id':i,'name':catalog.cards[i]['name'],'effect':catalog.cards[i]['effect']} for i in targets]
            row['basis']='AI修改建议；未生成卡组代码、未通过构筑校验，采纳须走换卡流程'
    strategy=model_result.get('strategy')
    if strategy is None:
        model_result.pop('strategy',None)
    else:
        if not isinstance(strategy,dict):
            raise InputError('AI整组思路（strategy）必须是JSON对象，包含label、main_axis、summary等字段')
        for key in ('label','main_axis','summary','win_condition'):
            if not string(strategy.get(key)):
                raise InputError('AI整组思路缺少或未说明：strategy.'+key+'（须为1至4000字符文本）')
        for key in ('startup','resources','operation'):
            if key in strategy and strategy[key] is not None and not string(strategy[key]):
                raise InputError('AI整组思路字段须为1至4000字符文本：strategy.'+key)
        for key in ('support_axes','risks','unknowns'):
            rows=strategy.get(key,[])
            if not isinstance(rows,list) or len(rows)>12 or any(not string(x) for x in rows):
                raise InputError('AI整组思路字段须为不超过12条的文本数组：strategy.'+key)
        for key in ('win_condition_cards','main_axis_cards'):
            rows=strategy.get(key,[])
            if not isinstance(rows,list):
                raise InputError('AI整组思路字段须为卡牌ID数组：strategy.'+key)
            unknown=[i for i in rows if i not in ids]
            if unknown:
                raise InputError('AI整组思路引用了当前卡组以外的卡牌ID：'+'、'.join(map(str,unknown[:5])))
            strategy[key]=[{'card_id':i,'name':catalog.cards[i]['name'],'effect':catalog.cards[i]['effect']} for i in rows]
        strategy['basis']='AI策略推断；所列原文由程序绑定，语义未实战验证'
    return {**local,'ai':model_result}


# AI 常按自己的说法写维度名（"资源""解场""抗压"），完全相等对齐会把它们判成"漏维"。
# 这里给同义名归并：键＝AI 可能写的写法（含子串触发词），值＝程序五维的标准名。
DIMENSION_SYNONYMS = {
    '威胁处理（解场手段）': ('威胁', '解场', '移除', '清场', '处理手段'),
    '资源压制（断水手段）': ('资源压制', '断水', '弃牌', '压制对手'),
    '资源与续航': ('续航', '资源与', '资源', '补牌', '手牌'),
    '启动与主轴可靠性': ('启动', '主轴可靠', '可靠', '成形', '稳定性'),
    '抗干扰与恢复': ('抗干扰', '恢复', '抗压', '韧性', '被解'),
}


def _canonical_dimension(name):
    """把 AI 写的维度名归一到程序标准名；无法判断时返回原名。"""
    if not isinstance(name, str):
        return name
    text = name.strip()
    if text in DIMENSION_SYNONYMS:
        return text
    for canonical, words in DIMENSION_SYNONYMS.items():
        if any(word in text for word in words):
            return canonical
    return text


def pad_assessment(local_plan, ai_result):
    """Give the AI evaluation the same five rows as the program, without inventing AI content.

    The program's own reading already covers every dimension; where the model did not answer a
    dimension, the row keeps the program's level/evidence and says so explicitly.
    同时统计**漏维率**：每次真实调用都会得到 ai_dimensions_given / ai_dimensions_missing 与比率，
    供 ITEM-0065 的"AI 漏维频率"用——没有真实调用时不会编数字。
    """
    assessment = (ai_result or {}).get('assessment')
    if not isinstance(assessment, dict):
        return ai_result
    # 服务端在 refine 后调用时传入的是完整分析结果（本地五维在 strategy 里），
    # 测试里也可能直接传 local.strategy，两种形状都接受。
    local = (local_plan or {}).get('assessment') or (local_plan or {}).get('strategy', {}).get('assessment') or {}
    wanted = [row['dimension'] for row in (local.get('dimensions') or [])]
    # 同义维名先归并：AI 写"资源"应算命中"资源与续航"，而不是被判成漏维。
    got = {_canonical_dimension(row.get('dimension')): row for row in assessment.get('dimensions') or []}
    if not wanted or not got:
        return ai_result
    program = {row['dimension']: row for row in local['dimensions']}
    rows = []
    extra = []
    for name in wanted:
        if name in got:
            row = dict(got[name])
            row['source'] = 'AI'
            rows.append(row)
        elif name in program:
            rows.append({'dimension': name, 'level': program[name]['level'],
                         'evidence': program[name]['evidence'],
                         'counterexample': program[name].get('counterexample', ''),
                         'source': '程序（AI未给出该维）'})
    for name, row in got.items():
        if name not in wanted:
            # Not a forced parallel row (e.g. "AI整体结论"): keep it out of the five but do not drop it.
            extra.append({**row, 'source': 'AI（程序五维之外的维度）'})
    if extra:
        assessment['extra_dimensions'] = extra
    assessment['dimensions'] = rows
    # 漏维计数：同义维名归并后仍未命中的才算漏。真实调用会把这些数字带进结果，
    # 便于统计"AI 漏维频率"（无真实调用时不会凭空生成数字）。
    given = sum(1 for row in rows if row.get('source') == 'AI')
    missing = [row['dimension'] for row in rows if row.get('source') != 'AI']
    assessment['ai_dimensions_given'] = given
    assessment['ai_dimensions_missing'] = missing
    assessment['ai_missing_rate'] = round(len(missing) / len(rows), 3) if rows else None
    assessment['dimension_source_note'] = '标注“程序”的行是程序读数占位，AI 没有给出该维判断；不是把程序结论冒充成 AI 结论'
    return ai_result


def refine(catalog, local, context, profile, call, deck, attempts=2):
    """Ask the model, retry only on evidence, and never discard the local analysis.

    A contract violation (the model named a card that is not in the deck) is fed back once with the
    real card list. Provider failures (timeout, empty body) use their own retry budget — see
    engine.model_call. Anything still failing is reported as an AI-layer failure; `local` keeps the
    program's own answer either way.
    """
    """Ask the model for an understanding report and re-ask with a correction on contract violations.

    A rejected report is a model mistake the model can fix when it is told exactly
    which ID or field was wrong, so each retry carries the previous failure text.
    Only the last failure is reported; no raw provider body is kept.
    """
    reminder=''; last=None
    for attempt in range(1,attempts+1):
        try:
            return enrich(catalog,local,call(context,profile,reminder) if reminder else call(context,profile),deck)
        except InputError as error:
            last=error
            reminder=('上一次回复未通过程序校验：'+str(error)[:300]
                      +'。请只使用所给cards中的card_id，并提供summary、axes、pairs、phases、uncertainties字段后重新返回完整JSON。')
    raise InputError('模型理解报告第'+str(attempts)+'次仍未通过程序校验：'+str(last))
