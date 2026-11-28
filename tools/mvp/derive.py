"""Derivative pools: what a generator card can actually put into your hand.

A generator's own text ("开发 1 张德国反制") says nothing about what that pool *does*. Two cards
with identical wording can unlock 解场, 断水, 高油 or 抑制 depending on the pool, so the pool is
recorded here and the reachable capabilities are computed from it. This is a literal reading of
官方牌文 + 卡池筛选，不含概率、不含对手信息。

Sources, in order of authority:
  * `can_create`（官方快照字段，195 张有值）—— 具名派生，最可靠。
  * 效果文本里的「卡名」引用 —— 79 张，用来补齐快照没写的具名派生。
  * `开发/研发 <属性描述>` —— 只描述池子（13 张），按属性筛选卡池，记 `selector` 与 `pool_size`。
"""
import json
import re
from pathlib import Path

# 词条名**单一来源**：当前机制库（路径由 tools/provenance/layout.py 的 library_path() 派生）的 mechanisms（官方对照，已验收）。
# 以前我在这里硬编码中文词表，结果漏了官方战斗关键词「烟幕／奋战／冲击」，还把 smokescreen 写成「烟雾」。
ROOT = Path(__file__).resolve().parents[2]


def _current_library_path():
    """当前机制库路径：按 tools/provenance/layout.py 的 library_path() 派生，不再写死版本号。"""
    try:
        import sys as _sys
        _sys.path.insert(0, str(ROOT / 'tools' / 'provenance'))
        import layout as _layout
        path = Path(_layout.library_path())
        return path if path.is_absolute() else ROOT / path
    except Exception:
        # 兜底：按 data/mechanics/library-v<N>.json 的最大版本号派生（不写死 N）
        found = sorted((ROOT / 'data' / 'mechanics').glob('library-v*.json'),
                       key=lambda p: int(''.join(c for c in p.stem if c.isdigit()) or 0))
        if not found:
            raise
        return found[-1]


LIBRARY_PATH = _current_library_path()
# 机制库里 key → 中文名；只取"能力/词条"类，不取阶段与动作类（hand/attack_trigger/…）。
KEYWORD_LIBRARY_KEYS = ('ambush', 'blitz', 'fury', 'guard', 'heavyArmor', 'smokescreen', 'intel',
                        'shock', 'veteran', 'covert', 'salvage', 'bond', 'mobilize', 'alpine',
                        'pincer', 'suppress', 'forecast')
# 官方定义的战斗关键词集合（机制库 combat_keywords 的 statement）。
COMBAT_KEYWORDS_ZH = ('伏击', '闪击', '奋战', '守护', '重甲', '冲击', '烟幕')
# 牌文里出现但**不是**本卡能力标记的词（阶段/动作/泛指），排除以免误判。
KEYWORD_TEXT_NOISE = ('动员', '老兵', '隐蔽', '缴获', '羁绊', '山地', '钳击', '研发', '开发',
                      '背面', '海战', '空战', '渗透')


def _load_keyword_table():
    try:
        library = json.loads(LIBRARY_PATH.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {}
    mechanisms = library.get('mechanisms') or {}
    table = {}
    for key in KEYWORD_LIBRARY_KEYS:
        row = mechanisms.get(key)
        if isinstance(row, dict) and row.get('name') and not row['name'].isascii():
            # 库里有的名字带括注（"抑制（Suppress）""缴获（Salvage）"）→ 只取主名用于牌文匹配。
            table[key] = re.split(r'[（(]', row['name'])[0].strip()
    return table


KEYWORD_EN_ZH = _load_keyword_table()
# 牌文匹配用的中文词条名（排除阶段/动作类噪声词）。
KEYWORD_WORDS = tuple(name for name in dict.fromkeys(KEYWORD_EN_ZH.values())
                      if name not in KEYWORD_TEXT_NOISE)

# 效果文本里的池子描述 → 卡池筛选条件。只识别能确定性表达的部分；
# 识别不了的记 `unresolved`，宁可说"未记录"也不猜一个池子出来。
POOL_FILTERS = (
    ('type', r'反制', {'type': 'countermeasure'}),
    ('type', r'指令', {'type': 'order'}),
    ('type', r'步兵', {'type': 'infantry'}),
    ('type', r'坦克', {'type': 'tank'}),
    ('type', r'轰炸机', {'type': 'bomber'}),
    ('type', r'战斗机|空军', {'type': ('fighter', 'bomber')}),
    ('type', r'炮兵', {'type': 'artillery'}),
)
FACTION_WORDS = ('德国', '英国', '美国', '苏联', '日本', '法国', '意大利', '波兰', '芬兰', '澳新',
                 '澳大利亚', '新西兰', '加拿大', '印度', '中国', '匈牙利', '罗马尼亚', '保加利亚',
                 '捷克斯洛伐克', '南斯拉夫', '希腊', '荷兰', '比利时', '挪威', '瑞典', '西班牙')
FACTION_MAP = {'德国': 'Germany', '英国': 'Britain', '美国': 'USA', '苏联': 'Soviet Union',
               '日本': 'Japan', '法国': 'France', '意大利': 'Italy', '波兰': 'Poland',
               '芬兰': 'Finland', '澳新': 'Anzac', '澳大利亚': 'Australia', '新西兰': 'New Zealand'}
QUOTED = re.compile(r'[「“"]([^」”"]{2,30})[」”"]')


def _strip_nested_quotes(text):
    """引号成对但会嵌套（"…每回合，友方首次开发时，再开发 1 张“惩戒”。"），
    直接按引号切会得到 `惩戒` 与之字形变体。这里把内层中文引号统一后再取。
    """
    return (text.replace('“', '「').replace('”', '」')
                .replace('"', '「', 1).replace('"', '」', 1))
# 只认这些**属性词**；其余（"海军牌""攻击力不大于 2 的英国空军""花费不大于 4 的英国指令"）
# 需要数值/词条判定，本项目尚无该数据 → 记 unrecorded，绝不用一个宽泛筛选冒充池子。
TYPE_WORDS = {'反制': 'countermeasure', '指令': 'order', '步兵': 'infantry', '坦克': 'tank',
              '轰炸机': 'bomber', '驱逐舰': 'destroyer', '巡洋舰': 'cruiser', '战斗机': 'fighter',
              '炮兵': 'artillery', '工兵': 'engineer'}
# 子类别判定（所有者 2026-10-06 提供规则）：
#  海军   = ID/牌名带英文缩写前缀（IJN/HMS/KM/USS/RM/ORP）或 U 系列潜艇；
#           海军陆战队、红海军、航空海战部队、商船队、护航队、海军力量等非舰船不算。
#  坦克   = 花费≤3 为轻型，≥4 为中重型。
#  特种   = 英国特种部队（伞兵／空降／突击队等），所有者给出的名单为准。
def keywords_in_text(text):
    """效果文本里出现的词条（闪击／守护／压制／亡计…）。

    注意区分：文本里出现词条，说的是"这张牌引用／检查／授予该词条"，**不等于这张牌本身有该词条**
    （"若其具有闪击，改为将其消灭"是检查别人）。本函数只回答"文本提到了哪些词条"。
    """
    text = text or ''
    return sorted({word for word in KEYWORD_WORDS if word in text})


# 明确表示"授予"的标记（"使其具有""获得""赋予"）。
KEYWORD_GRANT_WORDS = ('获得', '赋予')
# 授予对象不是本卡的措辞（"使…获得""友方…获得""给…"）→ 不是本卡的印制词条候选。
KEYWORD_OTHER_TARGET = ('使', '所有友方', '友方', '使其', '给', '将', '每个', '随机')
# 条件前缀：出现这些说明是在**检查**别人的词条，不是授予。
KEYWORD_CONDITION_PREFIX = ('若', '如果', '若是')


def keyword_effects(text):
    """文本里每个词条是被"引用／检查"还是被"授予"。

    "具有"有歧义：`使其具有闪击` 是授予，`若其具有闪击` 是检查 —— 用条件前缀与授予标记区分。
    """
    text = text or ''
    out = {}
    for word in KEYWORD_WORDS:
        if word not in text:
            continue
        usage = '引用'
        for sentence in re.split(r'[。；;]', text):
            index = sentence.find(word)
            if index < 0:
                continue
            before = sentence[:index]
            # 条件句（"若其具有闪击…"）是检查，先排除。
            if any(marker in before for marker in KEYWORD_CONDITION_PREFIX):
                continue
            if any(marker in before for marker in KEYWORD_GRANT_WORDS) or '具有' in before:
                usage = '授予'
                break
        out[word] = usage
    return out


def card_keywords(catalog, ident):
    """一张牌**印制**的词条集合＝快照 attributes 的词条 ＋ 所有者卡面补录（可追溯来源）。

    刻意不把"牌文提到的词条"并进来：那些是这张牌引用／授予的词条，不是它自己的印刷词条。
    """
    card = catalog.cards.get(ident) or {}
    declared = {row for row in (card.get('attributes') or []) if ':' not in row}
    override = KEYWORD_OVERRIDES.get(ident) or {}
    return sorted(declared | set(override.get('keywords') or []))


def conditional_keywords(catalog, ident):
    """**条件获得**的词条：牌文说这个词条要靠条件／触发才拿到（"移至前线时，获得守护"）。

    所有者 2026-10-06 给的口径：**卡面直接印的词条只有无条件获得的**——所以"要满足条件才拿到"的
    词条**一律不进 `printed`**，只进本层。两层严格分开，但都要记录（否则会读成"这牌没这个能力"）。
    返回 [{keyword, timing, trigger, basis}]：timing 是获得时机，trigger 是条件片段。
    """
    card = catalog.cards.get(ident) or {}
    text = card.get('effect') or ''
    # 只有"单位"才有印制词条；指令/反制是效果牌（"手牌中的所有单位…具有闪击"说的不是它自己）。
    if card.get('type') not in ('infantry', 'tank', 'artillery', 'fighter', 'bomber'):
        return []
    declared = card_keywords(catalog, ident)
    declared_zh = {KEYWORD_EN_ZH.get(row.rstrip('123'), row) for row in declared}
    printed_change = {name for name in KEYWORD_WORDS if name in declared_zh}
    found = []
    for keyword, usage in keyword_effects(text).items():
        if usage != '授予':
            continue
        if keyword in printed_change:
            # 官方/所有者已确认自带该词条：按"自带"计，不再重复记为条件获得。
            continue
        for sentence in re.split(r'[。；;]', text):
            index = sentence.find(keyword)
            if index < 0:
                continue
            before = sentence[:index]
            if any(marker in before for marker in KEYWORD_OTHER_TARGET):
                continue
            if any(marker in before for marker in KEYWORD_GRANT_WORDS) or '具有' in before:
                found.append({'keyword': keyword,
                              'timing': _acquisition_timing(before),
                              'trigger': before.strip('：:，, ') or '未写明条件',
                              'basis': sentence.strip()[:60]})
                break
    # 官方 attributes 里"要条件才拿"的条目视为数据异常：显式报出来，不静默当成自带。
    # 判据：同一词条既在官方 attributes（自称无条件），又在牌文里被写成"要条件才获得"。
    conditional_grants = {item['keyword'] for item in found if not item['keyword'].startswith('（')}
    suspicious = sorted((printed_change & conditional_grants))
    if suspicious:
        found.append({'keyword': '（数据异常）' + '、'.join(suspicious),
                      'timing': '官方attributes与牌文条件冲突',
                      'trigger': 'attributes 标为自带、牌文却说要条件获得',
                      'basis': '按所有者口径"卡面只印无条件获得的词条"，本条应复核'})
    return found


def _acquisition_timing(before):
    """条件获得的时机：部署时／触发后／站位于某线时（从牌文前缀粗分类，供人读）。"""
    if '部署' in before:
        return '部署时获得'
    if '支援阵线' in before or '前线' in before:
        return '站位于指定阵线时'
    if re.search(r'时|后', before):
        return '触发后获得'
    return '未写明时机'


def text_inferred_keywords(catalog, ident):
    """兼容旧名：条件获得的词条候选（等同于 conditional_keywords）。"""
    return conditional_keywords(catalog, ident)


def keyword_report(catalog, ident):
    """一张牌的词条全貌：**自带**（printed）／**条件获得**（conditional）／牌文引用（reference）。

    三层各是一条独立事实，绝不合并（所有者 2026-10-06：条件获得的词条不能跟自带的放一起，
    但也要知道它能通过条件获得什么）。
    """
    card = catalog.cards.get(ident) or {}
    declared = sorted(row for row in (card.get('attributes') or []) if ':' not in row)
    override = KEYWORD_OVERRIDES.get(ident) or {}
    text = card.get('effect') or ''
    conditional = conditional_keywords(catalog, ident)
    mention_usage = keyword_effects(text)
    printed_zh = {KEYWORD_EN_ZH.get(row.rstrip('123'), row) for row in card_keywords(catalog, ident)}
    conditional_zh = {row['keyword'] for row in conditional}
    reference = {name: usage for name, usage in mention_usage.items()
                 if name not in printed_zh and name not in conditional_zh}
    return {'card_id': ident, 'name': card.get('name'), 'type': card.get('type'),
            'printed': card_keywords(catalog, ident),
            'printed_declared': declared,
            'printed_from_owner_face': list(override.get('keywords') or []),
            'owner_source': override.get('source'),
            'conditional': conditional,
            'conditional_scope': '要靠条件／触发才获得，与自带（printed）分开计量' if conditional else None,
            'text_mentions': keywords_in_text(text),
            'text_usage': mention_usage,
            'text_inferred_keywords': conditional,
            'reference_only': reference,
            'reference_scope': '牌文提到但不属于本卡自带或条件获得（检查别人／给己方其他单位）' if reference else None,
            'inference_scope': '条件获得的词条记在 conditional，不写入官方 attributes、不混进 printed' if conditional else None}


def keyword_coverage(catalog):
    """词条覆盖：只看 attributes 会漏掉多少张牌。"""
    declared_only = 0
    text_only = 0
    both = 0
    owner_added = 0
    for ident, card in catalog.cards.items():
        declared = {row for row in (card.get('attributes') or []) if ':' not in row}
        from_text = set(keywords_in_text(card.get('effect')))
        if ident in KEYWORD_OVERRIDES:
            owner_added += 1
        if declared and from_text:
            both += 1
        elif declared:
            declared_only += 1
        elif from_text:
            text_only += 1
    return {'declared_and_text': both, 'declared_only': declared_only, 'text_only': text_only,
            'owner_face_overrides': owner_added,
            'scope': '只按 attributes 判断词条时，text_only 这些牌的"引用词条"会看不到；'
                     '而印制的词条以 attributes 为准，牌文提到词条不等于本卡有该词条'}


NAVAL_PREFIXES = ('ijn_', 'hms_', 'km_', 'uss_', 'rm_', 'orp_')
NAVAL_NAME_PREFIXES = ('IJN', 'HMS', 'KM', 'USS', 'RM', 'ORP')
NAVAL_EXCLUDE = ('海军陆战队', '红海军', '航空海战', '商船队', '护航队', '海军力量', '海军航空')
# 前缀法会误伤：带舰名前缀但不是舰船的卡（反制/指令等）。所有者 2026-10-06 指出
# 「HMS 塔尔博特」不算海军——它在卡池里是 1 费英国**反制**（友方总部即将受致命伤害时 +6 防御），
# 名字带 HMS 只是主题命名。逐条记录并注明来源，不靠猜。
NAVAL_ID_EXCLUDE = {
    'hms_talbot': '所有者判定：不是海军（卡池里是英国反制，不是舰船）',
}
NAVAL_NAME_EXCLUDE_NOTE = '资料里的舰名前缀例外；按所有者判定排除'
# 所有者按视频整理的英国特种部队。清单为主力名单（所有者 2026-10-06 追加确认「第 40 突击队也是突击队」）。
BRITISH_SPECIAL = (
    '10th_para_battalion', '1st_airborne', '5th_parachute_brigade', '2nd_parachute',
    '6th_airlanding_brigade', '7th_scottish_borderers', '1st_airlanding_brigade',
    'no_1_commando', 'no_3_commando', 'no_9_commando', 'no_10_commando', 'no_43_commando',
    'no_46_commando', '40_royal_marine', 'layforce',
)
BRITISH_SPECIAL_BOUNDARY = {
    '2nd_para_c': '图注说"这四张应该也是"，未在主力名单里',
    '1st_airlanding_brigade': '图注说"这四张应该也是"，未在主力名单里',
}
# 卡池里名字带"突击队"的英国单位必须都在名单里（第 46 突击队就是因为漏了这条才被发现）。
COMMANDO_NAME_HINT = '突击队'
UNRESOLVED_HINTS = ('海军', '不大于', '不小于', '攻击力', '防御力', '花费', '指挥点', '空军',
                    '特种', '中型', '重型', '轻型')
# 词条词表与英文→中文对照已上移到文件顶部，单一来源＝机制库（避免硬编码漏词）。
# 所有者按卡面确认并授权补录的词条（"从卡面来补属性"）。每条必须写来源与理由；
# 没有所有者确认的卡**不在此表**，也不自动照抄牌文——快照的 attributes 是本卡印制词条，
# 不能从"牌文提到某词条"推断（实测 400 张有属性的卡牌文里并没有对应词条名）。
KEYWORD_OVERRIDES = {}


def naval_note(ident, card):
    """为什么这张牌算／不算海军；排除项返回原因，便于页面与测试解释。"""
    name = card.get('name') or ''
    lowered = ident.lower()
    if ident in NAVAL_ID_EXCLUDE:
        return NAVAL_ID_EXCLUDE[ident]
    for word in NAVAL_EXCLUDE:
        if word in name or word in lowered:
            return '非舰船（' + word + '）'
    return None


def is_naval(ident, card):
    """海军：英文缩写前缀或 U 系列潜艇；非舰船的"海军"字样与逐条排除项不算（所有者规则）。"""
    if naval_note(ident, card):
        return False
    name = card.get('name') or ''
    lowered = ident.lower()
    if lowered.startswith(NAVAL_PREFIXES) or name.startswith(NAVAL_NAME_PREFIXES):
        return True
    if name.startswith('U-') or 'U 型潜艇' in name or 'u_boat' in lowered or 'uboat' in lowered:
        return True
    return False


def is_british_special(ident):
    return ident in BRITISH_SPECIAL or ident in BRITISH_SPECIAL_BOUNDARY


def tank_weight(card):
    """轻型≤3；中重型≥4（所有者给的划分）。无花费数据时返回 None，不猜。"""
    cost = card.get('cost')
    if type(cost) is not int:
        return None
    return '轻型' if cost <= 3 else '中重型'


def _matches(row, selector):
    ident = None
    for key, value in selector.items():
        if key == 'include_reserved' or value is None:
            continue
    # type / faction / 费用与攻击力门槛 / 子类别
    types = selector.get('type')
    if types and row['type'] not in ((types,) if isinstance(types, str) else tuple(types)):
        return False
    faction = selector.get('faction')
    if faction and faction not in (row['faction'], row['exile']):
        return False
    cost = row.get('cost')
    if selector.get('cost_le') is not None and not (type(cost) is int and cost <= selector['cost_le']):
        return False
    if selector.get('cost_ge') is not None and not (type(cost) is int and cost >= selector['cost_ge']):
        return False
    return True


def pool_for(catalog, ident, context=None):
    """The concrete cards a generator can produce, plus how the pool was determined.

    Returns {'cards':[...], 'source':'named'|'text'|'selector'|'unrecorded', 'selector':{...},
             'unresolved':[描述片段]} —— `unrecorded` 表示牌文说了要开发，但池子无法确定。
    """
    context = context or {}
    card = catalog.cards.get(ident) or {}
    by_name = {}
    for other, row in catalog.cards.items():
        by_name.setdefault(row['name'], []).append(other)
    named = [i for i in (card.get('can_create') or []) if i in catalog.cards and i != ident]
    if named:
        return {'cards': sorted(set(named)), 'source': 'named', 'selector': {}, 'unresolved': []}
    text = card.get('effect') or ''
    if not text:
        return {'cards': [], 'source': 'unrecorded', 'selector': {}, 'unresolved': []}
    quoted = []
    for name in QUOTED.findall(_strip_nested_quotes(text)):
        for other in by_name.get(name.strip(), []):
            if other != ident:
                quoted.append(other)
    # 嵌套引号（"…再开发 1 张“惩戒”"）解析不稳，改为：把引号都去掉后，只在**原文出现过引号**
    # 的牌名里匹配。避免把"消灭 1 个单位。将 1 张此单位的复制加入手中"里的普通名词当成派生目标。
    if not quoted and re.search(r'开发|研发|加入手(?:中|牌)', text) and re.search(r'[「」“”"]', text):
        inside = ''.join(re.findall(r'[「“"]([^」”"]*)[」”"]', _strip_nested_quotes(text)))
        for other, row in catalog.cards.items():
            if other == ident or len(row['name']) < 2:
                continue
            if row['name'] in inside:
                quoted.append(other)
    if quoted:
        return {'cards': sorted(set(quoted)), 'source': 'text', 'selector': {}, 'unresolved': []}
    # 引号里没有名字时，先按"开发/加入手牌"的属性描述走；但若同时含数值门槛或未录入词条就记未确定。
    if not re.search(r'开发|研发', text) and not re.search(r'加入手(?:中|牌)', text) \
            and not re.search(r'复制|召唤|加入支援阵线|置于卡组顶', text):
        return {'cards': [], 'source': 'none', 'selector': {}, 'unresolved': []}
    # ① 自身复制：牌文说"将本单位的复制"或直接点名自己（"将 1 个“M4A2”加入支援阵线"），
    #    池子就是**它自己（含老兵形态）**。这类牌此前被记 `unrecorded`，但派生池是确定的。
    self_named = bool(re.search(r'本单位的复制|此单位的复制|将 1 个复制|将 2 个.{0,6}复制|复制本单位', text))
    if not self_named and card.get('name') and card['name'] in text:
        self_named = bool(re.search(r'加入|复制|召唤|置于|洗入', text))
    if self_named:
        self_forms = [ident] if card.get('collectible', True) else []
        for attr in card.get('attributes') or []:
            if isinstance(attr, str) and attr.startswith('BecomesVeteran:'):
                target = attr.split(':', 1)[1]
                if target in catalog.cards:
                    self_forms.append(target)
        # 也把"本体/老兵形态"两种写法都算上（VeteranOf 指向本体时，本体也是池子的一员）。
        for attr in card.get('attributes') or []:
            if isinstance(attr, str) and attr.startswith('VeteranOf:'):
                source = attr.split(':', 1)[1]
                if source in catalog.cards:
                    self_forms.append(source)
        if self_forms:
            return {'cards': sorted(set(self_forms)), 'source': 'self_copy', 'selector': {},
                    'unresolved': []}
    # ② 随机兵种："随机将 1 张苏联步兵加入手牌" → 池＝该阵营该兵种的全部官方卡。
    faction_words = {'苏联': 'Soviet', '德国': 'Germany', '美国': 'USA', '英国': 'Britain',
                     '日本': 'Japan', '意大利': 'Italy', '法国': 'France', '波兰': 'Poland',
                     '澳大利亚': 'Anzac', '芬兰': 'Finland'}
    type_words = {'步兵': 'infantry', '坦克': 'tank', '炮兵': 'artillery',
                  '战斗机': 'fighter', '轰炸机': 'bomber', '空军': ('fighter', 'bomber'),
                  '陆军': ('infantry', 'tank', 'artillery')}
    if '随机' in text:
        found = []
        for word, faction in faction_words.items():
            if word in text:
                for word2, kind in type_words.items():
                    if word2 in text:
                        kinds = kind if isinstance(kind, tuple) else (kind,)
                        found = [i for i, row in catalog.cards.items()
                                 if i != ident and row.get('faction') == faction
                                 and row.get('type') in kinds and row.get('collectible')]
                        break
            if found:
                break
        if found:
            return {'cards': sorted(found), 'source': 'random_selector', 'selector': {},
                    'unresolved': []}
    selector = {}
    pools = []
    unresolved = []
    # 一句牌文可能描述两个池子（"开发 1 张英国特种单位。若有友方突击队，额外开发 1 张英国指令"），
    # 逐句解析并合并，别只取第一个能解析的。
    pieces = [row for row in re.split(r'[。；;]', _strip_nested_quotes(text)) if re.search(r'开发|研发', row)]
    for piece in pieces or [text]:
        one, note = _selector_for(piece, context)
        if note:
            unresolved.append(note)
            continue
        selector.update(one)
        pool = [i for i, row in catalog.cards.items() if i != ident and _matches(catalog, row, one, i)]
        if pool:
            pools.append(pool)
    if pools:
        return {'cards': sorted({i for pool in pools for i in pool}), 'source': 'selector',
                'selector': selector, 'unresolved': []}
    if unresolved:
        # 区分"真的缺数据"与"运行时才知道"：复制敌方单位／被消灭单位／对手卡组顶等，属于后者，
        # 如实标注原因，不用笼统的 unrecorded 掩盖。
        runtime = re.search(r'敌方|对手|被消灭单位|卡组顶的|明牌|收缴', text)
        return {'cards': [], 'source': 'runtime_dependent' if runtime else 'unrecorded',
                'selector': selector, 'unresolved': unresolved[:2]}
    runtime = re.search(r'敌方|对手|被消灭单位|卡组顶的|明牌|收缴', text)
    return {'cards': [], 'source': 'runtime_dependent' if runtime else 'unrecorded',
            'selector': selector, 'unresolved': [text.strip()[:80]]}


def _selector_for(piece, context):
    """一条"开发…"描述 → 卡池筛选条件；无法确定时返回 (None, 原因)。"""
    selector = {}
    faction = next((FACTION_MAP[word] for word in FACTION_WORDS if word in piece and word in FACTION_MAP), None)
    if faction:
        selector['faction'] = faction
    if '主国' in piece and context.get('main_nation'):
        selector['faction'] = context['main_nation']
    for word, card_type in TYPE_WORDS.items():
        if word in piece:
            selector['type'] = card_type
            break
    if '空军' in piece or '战斗机' in piece:
        selector['type'] = ('fighter', 'bomber')
    match = re.search(r'花费不大于\s*(\d+)', piece) or re.search(r'花费不超过\s*(\d+)', piece)
    if match:
        selector['cost_le'] = int(match.group(1))
    match = re.search(r'花费不小于\s*(\d+)', piece)
    if match:
        selector['cost_ge'] = int(match.group(1))
    match = re.search(r'攻击力不大于\s*(\d+)', piece)
    if match:
        selector['attack_le'] = int(match.group(1))
    if '海军' in piece:
        selector['subtype'] = 'naval'
    elif '特种' in piece:
        selector['subtype'] = 'british_special'
    if '中型' in piece or '重型' in piece:
        selector['tank_weight'] = '中重型'
    runtime_only = [hint for hint in ('敌方卡组', '卡组中的牌', '卡组中的') if hint in piece]
    if runtime_only:
        return None, '依赖运行时上下文（' + '、'.join(runtime_only) + '）：' + piece.strip()[:60]
    if not selector:
        return None, piece.strip()[:70]
    return selector, None


def _matches(catalog, row, selector, ident):
    """按筛选条件判断一张牌是否属于该池。攻击力门槛需要卡面数据，故接收 catalog。"""
    types = selector.get('type')
    if types and row['type'] not in ((types,) if isinstance(types, str) else tuple(types)):
        return False
    faction = selector.get('faction')
    if faction and faction not in (row['faction'], row['exile']):
        return False
    cost = row.get('cost')
    if selector.get('cost_le') is not None and not (type(cost) is int and cost <= selector['cost_le']):
        return False
    if selector.get('cost_ge') is not None and not (type(cost) is int and cost >= selector['cost_ge']):
        return False
    subtype = selector.get('subtype')
    if subtype == 'naval' and not is_naval(ident, row):
        return False
    if subtype == 'british_special' and not is_british_special(ident):
        return False
    weight = selector.get('tank_weight')
    if weight and tank_weight(row) != weight:
        return False
    attack_le = selector.get('attack_le')
    if attack_le is not None:
        attack = catalog.official_details(ident)['attack'] if catalog else None
        if not (type(attack) is int and attack <= attack_le):
            return False
    return True


def capabilities(catalog, identifiers, role_of, roles):
    """角色 → 可达卡牌：把派生池里每张牌的角色并进生成卡的能力集。"""
    found = {role: [] for role in roles}
    for ident in identifiers:
        if not catalog.cards.get(ident):
            continue
        for role in role_of.get(ident, ()):
            if role in found:
                found[role].append(ident)
    return {role: sorted(set(ids)) for role, ids in found.items() if ids}


def reachable(catalog, ident, role_of, roles, labels, limit=6, context=None):
    """For one generator card: its pool and the capabilities that pool unlocks.

    Capabilities are reported twice — as roles (解场／断水／补牌…) and as the concrete targets with
    their attributes and effect text — so a pool whose capability this project does not classify yet
    (例如 B-24J 的"抑制"、B-24D 的"具有 -3 花费") is still visible instead of silently empty.
    """
    pool = pool_for(catalog, ident, context)
    unlocked = capabilities(catalog, pool['cards'], role_of, roles)
    detail = {labels.get(role, role): [catalog.cards[i]['name'] for i in ids[:limit]]
              for role, ids in unlocked.items()}
    targets = []
    for other in pool['cards'][:limit]:
        row = catalog.cards[other]
        report = keyword_report(catalog, other)
        targets.append({'card_id': other, 'name': row['name'], 'type': row['type'],
                        'cost': row['cost'], 'attributes': list(row.get('attributes') or []),
                        'keywords': report['printed'],
                        'keywords_from_owner_face': report['printed_from_owner_face'],
                        'text_keywords': report['text_mentions'],
                        'text_keyword_usage': report['text_usage'],
                        'effect': row.get('effect') or '',
                        'roles': [labels.get(r, r) for r in role_of.get(other, ())]})
    attribute_counts = {}
    for other in pool['cards']:
        for attribute in catalog.cards[other].get('attributes') or []:
            attribute_counts[attribute] = attribute_counts.get(attribute, 0) + 1
    # B2：给出"随机开发/召唤到某个具体目标"的等概率区间（带假设），目标是几张时抽几张。
    size = len(pool['cards'])
    draws = 1
    if size and size <= 6:
        draws = size  # 池子本身小于 6 张时按一次取完算
    return {'card_id': ident, 'name': (catalog.cards.get(ident) or {}).get('name', ident),
            'pool_source': pool['source'], 'selector': pool['selector'],
            'pool_size': size, 'pool_sample': [catalog.cards[i]['name'] for i in pool['cards'][:limit]],
            'unlocked_roles': sorted(unlocked), 'unlocked_detail': detail,
            'targets': targets, 'target_attributes': attribute_counts,
            'draw_probability': draw_probability(size, samples=1, draws=draws) if size else
                                draw_probability(0),
            'unresolved': pool['unresolved']}


def draw_probability(pool_size, samples=1, draws=1):
    """派生池的**均匀随机概率区间**（工作项 B2）。

    只回答一个纯数学问题：从大小为 `pool_size` 的池子里无放回抽 `draws` 张，其中 `samples` 张是想要的，
    至少抽到 1 张的概率。**假设等概率**——官方是否加权、是否按稀有度分层、是否有保底，快照里都没有
    记录，所以给出的是**等概率假设下的数值**，必须与假设一起呈现，且不得用于强度或胜率结论。

    返回 {'probability', 'scope', 'assumptions', 'note'}；池子未确定时 probability=None 且不编数。
    """
    if not isinstance(pool_size, int) or pool_size <= 0:
        return {'probability': None, 'scope': '池子未确定，不给概率',
                'assumptions': [], 'note': '池子大小未知时不编概率'}
    samples = max(1, min(int(samples), pool_size))
    draws = max(1, min(int(draws), pool_size))
    miss = 1.0
    for step in range(draws):
        remaining = pool_size - samples - step
        if remaining < 0:
            miss = 0.0
            break
        miss *= remaining / (pool_size - step)
    return {'probability': round(1.0 - miss, 4),
            'scope': '等概率无放回，抽 %d 张的池子里有 %d 张目标' % (draws, samples),
            'assumptions': ['池内每张牌等概率', '无放回', '不考虑官方权重／稀有度分层／保底'],
            'note': '等概率假设下的数值，不是官方公布概率；只能用于比较池子大小，'
                    '不得据此声称强度、胜率或"必然抽到"'}


def coverage(catalog, role_of=None):
    """How much of the card-producing population has a recorded pool — the honest coverage number.

    Split by how the card produces cards: `develop`（开发／研发／加入手牌类，池子可能被记录）与
    `copy`（复制类：复制某张牌或运行时上下文的牌，天然无法在卡池里预先确定）。
    生成卡判定读角色标签与牌文，不用 `can_create` 字段——老兵升级关系也记在该字段里。
    """
    if role_of is None:
        from understanding import _roles
        role_of = _roles(catalog.cards)
    develop, copy = [], []
    for ident in role_of:
        text = catalog.cards[ident].get('effect') or ''
        if re.search(r'开发|研发', text):
            develop.append(ident)
        elif re.search(r'复制|加入手(?:中|牌)|加入卡组|加入支援阵线|加入前线', text):
            copy.append(ident)
    def buckets(ids):
        rows = {i: pool_for(catalog, i)['source'] for i in ids}
        counts = {}
        for source in rows.values():
            counts[source] = counts.get(source, 0) + 1
        return counts, sorted(i for i, s in rows.items() if s in ('unrecorded', 'none'))
    develop_counts, develop_unrecorded = buckets(develop)
    copy_counts, copy_unrecorded = buckets(copy)
    # B2：每个已确定池子给等概率抽样区间；同时给"抽 1 次"与"一次开发 3 张"两种口径。
    probabilities = {}
    for ids, bucket in ((develop, 'develop'), (copy, 'copy')):
        rows = []
        for ident in ids:
            info = pool_for(catalog, ident)
            size = len(info['cards'])
            if not size:
                continue
            rows.append({
                'card_id': ident, 'name': catalog.cards[ident]['name'],
                'pool_source': info['source'], 'pool_size': size,
                'p_any_specific_1': draw_probability(size, 1, 1)['probability'],
                'p_any_specific_full': draw_probability(size, 1, size)['probability'],
            })
        if rows:
            probabilities[bucket] = {
                'rows': sorted(rows, key=lambda r: r['pool_size']),
                'assumptions': draw_probability(2, 1, 1)['assumptions'],
                'note': '等概率假设下的数值（无放回）；官方权重／稀有度分层／保底均未记录，'
                        '不是官方概率，不得用于强度或胜率结论',
            }
    return {'develop': {'total': len(develop), 'by_source': develop_counts, 'unrecorded_ids': develop_unrecorded},
            'copy': {'total': len(copy), 'by_source': copy_counts, 'unrecorded_ids': copy_unrecorded},
            'draw_probability': probabilities}
