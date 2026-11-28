"""Auditable features in the bound official snapshot, not a battle evaluator."""
import re

VERSION = 'pool-axes-v2.2'
ROLE_NAMES = {'enemy_discard':'让对手弃牌','enemy_top':'可将对手资源回顶','deny_draw':'阻止对手抽牌',
              'enemy_transform_resource':'转化对手手牌','base_attack4':'基础攻击力至少4','friendly_threshold':'己方4攻条件收益',
              'threshold_counter':'针对4攻单位','conditional_attack':'增攻／改变攻击力候选',
              'bounce':'回手来源','bounce_payoff':'回手触发收益','deck_remove':'卡组移除来源',
              'deck_remove_payoff':'被移出卡组收益','battlefield_remove':'战场移除来源','deployment_reuse':'可重用部署',
              'promotion_source':'晋升来源／条件','friendly_payoff':'老兵配合收益','enemy_counter':'反制敌方老兵',
              'promotion_trigger':'晋升当刻收益','promoted_form':'关联老兵形态','veteran_form':'关联原始形态',
              'conversion_source':'转化来源','conversion_payoff':'转化触发收益','friendly_target':'己方目标文字',
              'enemy_target':'敌方目标文字','open_target':'可选目标文字','operating_unit':'可行动单位类型',
              'friendly_action_payoff':'友军行动收益','self_action_payoff':'自身行动收益',
              'frontline_payoff':'移至前线收益','operation_discount':'行动减费／额外行动支持'}
AXES = {
    'denial': ('断水／限制对手资源轴', '弃牌减少手牌；回顶通常延迟新资源，不等于永久无牌。多组件是资源压制组合候选。'),
    'attack4': ('4攻轴', '按结算时攻击力及陆军／坦克等目标限制判断；基础4攻与条件增攻分开，不能把攻击时加攻视为部署时达标。'),
    'removal': ('回手／重用部署轴', '本轴是"把单位收回手牌再重打"的资源复用：来源＝返回手牌，收益＝被返回手中的触发或再次部署（部署：…）。返回手牌本身不处理场上威胁，因此不是解场；真正消灭／撤退／压制威胁另算。'),
    'veteran': ('老兵晋升轴', '晋升条件须实际满足；老兵形态由官方关联读取，敌方老兵反制不作为友方收益。'),
    'transform': ('转化轴', '友方执行转换与转换友方目标不同；须核对目标、区域、转换次数和继承效果，不把控制当转化。'),
    'operation': ('走路／行动收益轴', '行动包括移动或攻击；移至前线另列条件。德国／类型限制、可行动状态和行动费用须满足；蓝色军团按实际行动支出增益，减费也会减少该收益。'),
}
KEYWORD_AXES={
    'smoke_loss':('烟幕消失轴','smokescreen','烟幕',r'友方单位失去烟幕时'),
    'pincer':('钳击轴','pincer','钳击',r'其他友方钳击单位|本单位获得钳击加成时'),
    'alpine':('山地轴','alpine','山地',r'友方山地单位'),
    'mobilize':('动员轴','mobilize','动员',r'友方动员单位|本单位失去动员时|若具有动员'),
}
AXES['high_operation']=('高油／行动费用轴','基础行动费≥3与当前行动费分开；部署、行动、实际支出是不同触发。减费可能降低阈值及按支出收益；走路只是关联，不独立证明高油组合。')
for axis,(name,attr,word,pattern) in KEYWORD_AXES.items():
    AXES[axis]=(name,'关键词来源与收益候选；获得／失去、触发主体、相邻场位和发力时段按原文核对，不承诺即时触发。')
AXES.update({'order_play':('使用指令轴','己方使用、敌方使用与已使用指令条件分开；国别、次数、回合和实际费用须满足。'),
             'wounded':('受伤／自伤收益轴','伤害、存活、受伤状态及总部受伤分开；不能把敌方伤害指令当己方自伤来源。'),
             'repair':('修复触发轴','修复来源与被完全修复的收益分开；需核对目标及受伤状态。'),
             # 第 15 条（所有者 2026-10-06 指出遗漏）：日波自炸的整条思路是"**自己**主动牺牲指挥点槽，
             # 用失去的槽数换缩放收益"——与 denial（让对手掉资源）方向相反，原 14 条轴里没有这条，
             # 导致 1 费的震洋特攻摩托艇（按失去槽数+1 造伤）在轴视角里完全看不见、roles 也是空的。
             'slot_loss':('槽损失收益轴（自损槽换缩放收益）',
                          '来源＝主动失去自己的指挥点槽；收益＝按"本局对战友方失去的指挥点槽数"缩放。'
                          '已失去的槽数须与实际打出的张数相符，不能把单张牺牲重复计入。')})
ROLE_NAMES.update({'slot_loss_source':'主动失去自己的指挥点槽','slot_loss_payoff':'按已失去槽数缩放的收益','generated_component':'条件获得轴组件（生成／晋升等）','high_base':'基础行动费≥3','high_threshold':'高油阈值收益','spent_payoff':'按行动费／实际支出收益',
                   'oil_modifier':'行动费调整文字','movement_related':'走路关联（非高油证据）',
                   'keyword_carrier':'原生关键词','keyword_grant':'给予关键词来源','keyword_payoff':'关键词条件收益',
                   'order_source':'指令来源','order_payoff':'己方使用指令收益','enemy_order_counter':'对敌方使用指令的反应',
                   'self_damage_source':'友方／自身伤害来源','wound_payoff':'本单位受伤收益','hq_damage_payoff':'己方总部受伤收益',
                   'repair_source':'完全修复来源','repair_payoff':'被完全修复收益'})


def features(card, raw):
    text = card.get('effect') or ''
    result = {axis: [] for axis in AXES}
    def add(axis, role, pattern=None, basis=None):
        match = re.search(pattern, text) if pattern else None
        if pattern is None or match:
            result[axis].append({'role': role, 'label':ROLE_NAMES[role], 'basis': basis or match.group(0)})
    add('denial', 'enemy_discard', r'(?<!因)敌方(?:随机)?弃|敌方使用指令后，其随机弃|从敌方[^。]{0,20}选择[^。]{0,8}弃')
    add('denial', 'enemy_top', r'敌方[^。]{0,35}(?:返回|放回)[^。]{0,8}卡组顶|返回其所有者卡组顶')
    add('denial', 'deny_draw', r'敌方无法.{0,18}抽牌')
    add('denial', 'enemy_transform_resource', r'(?:敌方手牌|敌方.{0,8}手牌).{0,18}转换')
    if isinstance(raw.get('attack'), (int, float)) and raw['attack'] >= 4:
        add('attack4', 'base_attack4', basis='官方基础攻击力='+str(raw['attack']))
    add('attack4', 'friendly_threshold', r'攻击力不小于 4 的友方|友方.{0,12}攻击力不小于 4|若此前其攻击力不小于 4|每抽到 1 张攻击力不小于 4')
    add('attack4', 'threshold_counter', r'消灭 1 个攻击力不小于 4|攻击力不小于 4 的单位无法攻击')
    add('attack4', 'conditional_attack', r'具有 \+\d+ 攻击力|获得 \+\d+ 攻击力|攻击力等同于')
    add('removal', 'bounce', r'将.{0,30}(?:单位|本单位|其|所有敌方单位).{0,12}返回(?:手牌|手中|所有者手牌)')
    add('removal', 'bounce_payoff', r'本单位被返回手中时')
    add('removal', 'deck_remove', r'(?:从卡组顶移除|移除卡组顶)')
    add('removal', 'deck_remove_payoff', r'被从卡组中移除时')
    add('removal', 'battlefield_remove', r'移除 ?(?:1 个|所有)(?:友方|敌方)?单位|将其移除|移除本单位')
    add('removal', 'deployment_reuse', r'部署：')
    add('veteran', 'promotion_source', r'升为老兵(?!时)')
    add('veteran', 'friendly_payoff', r'友方单位升为老兵时|单位升为老兵时|友方老兵单位|1 个老兵单位获得')
    if '敌方单位升为老兵时' in text:
        result['veteran'] = [x for x in result['veteran'] if x['role'] != 'friendly_payoff']
        add('veteran', 'enemy_counter', basis=text)
    add('veteran', 'promotion_trigger', r'升为老兵时')
    for attr in raw.get('attributes', []):
        if attr.startswith('BecomesVeteran:'):
            add('veteran', 'promoted_form', basis=attr.split(':', 1)[1])
        if attr.startswith('VeteranOf:'):
            add('veteran', 'veteran_form', basis=attr.split(':', 1)[1])
    add('transform', 'conversion_source', r'(?:将|回合结束时，).{0,65}(?:转换|转化)为')
    add('transform', 'conversion_payoff', r'友方(?:转换|转化)卡牌时')
    # Keep target/zone evidence separate from ownership of the acting player.
    if any(x['role']=='conversion_source' for x in result['transform']):
        for label, pattern in [('friendly_target', r'将(?:本单位| 1 个友方单位|卡组中的|卡组顶)|将 1 张手牌转换|选择 1 张手牌'),
                               ('enemy_target', r'将[^。]{0,30}敌方[^。]{0,20}转换|敌方单位部署时|敌方使用指令时'),
                               ('open_target', r'将 1 个(?:花费不大于 \d+ 的)?单位[^。]{0,12}转换|其所有者的所有单位')]:
            add('transform', label, pattern)
    if raw.get('type') in ('infantry','tank','artillery','fighter','bomber'):
        add('operation','operating_unit',basis='官方单位类型='+raw['type']+'；行动花费='+str(raw.get('operationCost')))
    add('operation','friendly_action_payoff',r'友方(?:德国)?单位行动后|友方单位移动或攻击时')
    add('operation','self_action_payoff',r'本单位(?:部署或)?行动后|^行动后')
    add('operation','frontline_payoff',r'(?<!敌方单位)移至前线时')
    if re.search(r'敌方单位移至前线时',text):
        result['operation']=[x for x in result['operation'] if x['role']!='frontline_payoff']
    add('operation','operation_discount',r'-\d+ 行动花费|行动花费(?:减)?为 0|能再次行动')
    oil=raw.get('operationCost')
    if type(oil) in (int,float) and oil>=3:add('high_operation','high_base',basis='官方基础行动花费='+str(oil))
    add('high_operation','high_threshold',r'(?:其他)?行动花费不小于 3 的友方单位|若有行动花费不小于 3 的友方单位')
    add('high_operation','spent_payoff',r'等同于其行动花费|获得行动花费的指挥点|行动每花费 \d+ 个指挥点')
    add('high_operation','oil_modifier',r'[+-]\d+ 行动花费|行动花费(?:减)?为 0|行动花费交换|攻击力和行动花费交换')
    if any(x['role'] in ('friendly_action_payoff','self_action_payoff','frontline_payoff') for x in result['operation']):
        add('high_operation','movement_related',basis='行动触发关联；未证明≥3或按支出收益')
    for axis,(name,attr,word,pattern) in KEYWORD_AXES.items():
        if attr in raw.get('attributes',[]):add(axis,'keyword_carrier',basis='官方关键词='+attr)
        add(axis,'keyword_grant',r'(?:使|获得)[^。]{0,35}(?:获得|具有)'+word)
        add(axis,'keyword_payoff',pattern)
    if raw.get('type')=='order':add('order_play','order_source',basis='官方类型=order')
    add('order_play','order_payoff',r'友方使用(?:英国|美国|德国|苏联|日本)?(?:第二张|的第一张)?指令(?:时|后)|本回合，若友方使用过指令')
    add('order_play','enemy_order_counter',r'敌方使用[^。]{0,20}指令(?:时|后)')
    add('wounded','self_damage_source',r'对本单位造成 \d+ 点伤害|对[^。]{0,12}友方[^。]{0,12}造成 \d+ 点伤害|对所有单位造成 \d+ 点伤害')
    add('wounded','wound_payoff',r'本单位受到伤害时|(?<!总部)受到伤害后|(?<!总部)受到伤害时|若已受伤|所有友方受伤单位|每有 \d+ 个受伤单位')
    add('wounded','hq_damage_payoff',r'友方总部受到伤害时')
    add('repair','repair_source',r'完全修复 (?:1 个|所有)(?:受伤的)?(?:友方)?单位|完全修复所有友方单位')
    add('repair','repair_payoff',r'被完全修复时')
    # 槽损失收益轴：来源＝主动失去自己的槽（排除"使敌方失去"）；收益＝按本局已失去槽数缩放。
    add('slot_loss','slot_loss_source',r'(?<!敌方)失去 *\d+ *个指挥点槽|友方失去 *\d+ *个指挥点槽|双方失去 *\d+ *个指挥点槽')
    add('slot_loss','slot_loss_payoff',
        r'等同于本局对战友方失去的指挥点槽数|本局对战友方失去的指挥点槽数不小于|每有 1 个指挥点槽的损失')
    add('slot_loss','slot_loss_payoff',r'友方失去 \d+ 个指挥点槽时')
    return result

def index_features(cards,raw_cards):
    """Follow direct official generation edges without inheriting generated stats."""
    indexed={i:features(card,raw_cards[i]) for i,card in cards.items()}
    for i in cards:
        veteran_targets={a.split(':',1)[1] for a in raw_cards[i].get('attributes',[]) if a.startswith('BecomesVeteran:')}
        for target in sorted(set(raw_cards[i].get('can_create',[]) or [])|veteran_targets):
            if target not in raw_cards:continue
            raw=raw_cards[target]
            generated={'effect':raw.get('text',{}).get('zh-Hans','')}
            title=raw.get('title',{}).get('zh-Hans','')
            text=cards[i].get('effect') or ''
            compact=lambda s:re.sub(r'\s+','',s)
            named=bool(title) and compact(title) in compact(text)
            clauses=[part for part in re.split(r'[。；，]|\\r\\n',text) if compact(title) in compact(part)] if title else []
            acquisition=any(re.search(r'加入|洗入|开发|转换|转化|复制',part) for part in clauses)
            # can_create can include later research stages or enemy transformed cards.
            usable=named and acquisition and any(not re.search(r'敌方[^。]{0,35}(?:转换|转化)|敌方[^。]{0,25}加入',part) and re.search(r'加入|洗入|开发|转换|转化|复制',part) for part in clauses)
            promotion=target in veteran_targets
            if promotion:usable=True
            zone='promotion' if promotion else 'hand' if any(re.search(r'加入手(?:牌|中)',part) for part in clauses) else 'battlefield' if any(re.search(r'加入(?:支援阵线|前线|战场|总部相邻)',part) for part in clauses) else 'unknown'
            for axis,rows in features(generated,raw).items():
                roles=[f['role'] for f in rows]
                if roles:indexed[i][axis].append({'role':'generated_component','label':ROLE_NAMES['generated_component'],
                    'basis':('官方BecomesVeteran → ' if promotion else '官方can_create → ')+target+'；'+generated['effect'],
                    'relation_kind':'promotion' if promotion else 'generation_reference',
                    'generated_card_id':target,'generated_roles':roles,'usable_friendly_component':usable,
                    'component':{'card_id':target,'name':title,'effect':generated['effect'],'faction':raw.get('faction'),'type':raw.get('type'),'attributes':raw.get('attributes',[])},
                    'acquisition_condition':text,'acquisition_zone':zone,
                    'relation_status':'具名获得候选' if usable else '仅官方可能关联，区域/阶段/归属尚未证明'})
    return indexed


def _direct_links(axis, cards, indexed):
    def has(i, role): return any(x['role'] == role for x in indexed[i][axis])
    rows = []
    for a in cards:
        for b in cards:
            if a == b: continue
            reason = None
            if axis=='high_operation' and has(a,'high_base') and (has(b,'high_threshold') or has(b,'spent_payoff')):
                if '其他行动花费' not in (cards[b]['effect'] or '') or a!=b:
                    reason='基础高油来源与费用收益；当前行动费、部署/行动时点及实际支出须另算，减费可能削弱收益'
            elif axis in KEYWORD_AXES and has(a,'keyword_carrier') and has(b,'keyword_payoff') and re.search(r'友方|每有',cards[b]['effect'] or ''):
                reason='原生关键词与条件收益；触发对象及获得/失去条件须核对'
            elif axis in KEYWORD_AXES and has(a,'keyword_grant') and has(b,'keyword_payoff'):
                reason='关键词赋予与条件收益候选；必须能指向该收益单位，自身赋予不等于给其他单位'
            elif axis=='order_play' and has(a,'order_source') and has(b,'order_payoff'):
                nations={'英国':'Britain','美国':'USA','德国':'Germany','苏联':'Soviet','日本':'Japan'}
                t=cards[b]['effect'] or ''
                if all('使用'+n+'指令' not in t or cards[a]['faction']==nation for n,nation in nations.items()):
                    reason='己方指令与使用收益；需支付费用并满足国别、次数及回合条件'
            elif axis=='wounded' and has(a,'self_damage_source') and has(b,'wound_payoff'):
                if '对本单位造成' not in (cards[a]['effect'] or ''):
                    reason='可伤害友方的来源与受伤收益候选；须符合目标类型并存活，总部受伤另算'
            elif axis=='repair' and has(a,'repair_source') and has(b,'repair_payoff'):
                reason='完全修复来源与修复收益；对象及修复前状态须核对'
            elif axis == 'denial' and indexed[a][axis] and indexed[b][axis]:
                reason = '两张牌共同限制对手资源；是压制组合候选，不宣称存在额外触发'
            elif axis == 'attack4' and has(a, 'base_attack4') and has(b, 'friendly_threshold'):
                # Respect explicit type filters in the threshold wording.
                t = cards[b]['effect'] or ''
                if ('友方坦克' not in t or cards[a]['type'] == 'tank') and ('友方陆军' not in t or cards[a]['type'] in ('tank','infantry','artillery')):
                    reason = '基础攻击力达标；仍需满足其他／部署／抽取及场位条件'
            elif axis == 'removal':
                if has(a, 'deck_remove') and has(b, 'deck_remove_payoff'):
                    reason = '卡组移除来源与被从卡组移除收益；需命中该牌'
                elif has(a, 'bounce') and (has(b, 'bounce_payoff') or has(b, 'deployment_reuse')):
                    if re.search(r'将 (?:1 个(?:友方)?单位|所有单位)返回|将其返回手牌',cards[a]['effect'] or '') and not re.search(r'敌方单位部署时|敌方使用指令时|选择手牌|控制 1 个敌方|移除 1 个单位',cards[a]['effect'] or ''):
                        reason = '友方可回手目标与回手收益／重用部署；须付重打费用'
            elif axis == 'veteran' and has(a, 'promotion_source') and has(b, 'friendly_payoff'):
                reason = '晋升来源与老兵收益；晋升条件和收益主体仍需满足'
            elif axis == 'transform' and has(a, 'conversion_source') and has(b, 'conversion_payoff'):
                reason = '转换来源与友方执行转换的触发收益；目标可为敌我，按原文判断'
            elif axis == 'operation':
                if has(a,'operating_unit') and has(b,'friendly_action_payoff'):
                    t=cards[b]['effect'] or ''
                    if '友方德国单位' not in t or cards[a]['faction']=='Germany':
                        reason='友方单位可行动，触发行动收益；需实际移动／攻击，部署不算行动'
                elif has(a,'operation_discount') and (has(b,'self_action_payoff') or has(b,'frontline_payoff') or has(b,'friendly_action_payoff')):
                    if re.search(r'使 (?:1 个(?:友方)?单位|所有友方单位)|其他友方坦克',cards[a]['effect'] or ''):
                        if '其他友方坦克' not in (cards[a]['effect'] or '') or cards[b]['type']=='tank':
                            reason='行动费用支持与行动／占线收益；目标条件和实际支出仍须满足'
            if reason: rows.append((a, b, reason))
    return rows

def links(axis,cards,indexed):
    """Match actual component text/type, then attribute conditional edges to provider."""
    variants={};values={};owners={};conditions={};zones={}
    for i,card in cards.items():
        variants[i]=card;owners[i]=i
        values[i]={axis:[f for f in indexed[i][axis] if f['role']!='generated_component']}
        for f in indexed[i][axis]:
            if f['role']!='generated_component' or not f.get('usable_friendly_component'):continue
            key=i+'→'+f['generated_card_id'];variants[key]=f['component'];owners[key]=i
            values[key]={axis:[{'role':role} for role in f['generated_roles']]}
            conditions[key]=f['basis']+'；获得条件：'+f['acquisition_condition']
            zones[key]=f.get('acquisition_zone','unknown')
    rows={}
    for a,b,reason in _direct_links(axis,variants,values):
        left,right=owners[a],owners[b]
        if left==right:continue # One choice cannot supply both alternatives simultaneously.
        if zones.get(a) in ('battlefield','promotion') and re.search(r'友方[^。]{0,20}单位部署时|友方轰炸机部署时',variants[b]['effect'] or ''):
            continue # Joining the battlefield or promotion is not playing from hand.
        chain=[conditions[k] for k in [a,b] if k in conditions]
        if chain:reason+='；条件生成链：'+' / '.join(chain)+'；需实际获得并满足使用/部署条件，未生成不计在场收益'
        rows[(left,right,reason)]=(left,right,reason)
    return list(rows.values())
