"""群体氛围／群体修正层：把「使（所有｜其他｜全体｜全部）友方<筛选>（获得｜具有）<修正>」编译成
**静态光环规格**（`aura`），由既有 `auras` 在每次读取面板时应用。

为什么单列一层：这类句子是**群体常驻修正**，单体模板（`attack_delta`／`defense_delta`／
`grant_keyword`／`action_cost_delta`）被第五十六／五十八批的**群体作用域守卫**挡下后，
**没有任何层接手**（`static_stat_aura` 只认「具有 ±N 攻击力/防御力」这一种；
`aoe_buff_*` 是"打出即结算"的即时增益、`group_temporary_stat` 只认"直到回合结束"的临时增益）。
本层补的就是它们之间的空档：

  · `214th_amur`「使所有友方 T-34 具有 +1 重甲和 -1 行动花费。」（卡名前缀＋双修正）
  · `panzer_iiif`「所有友方德国坦克具有闪击。部署：使其他友方坦克获得 +1+1。」（**首句此前被静默丢弃**）

## 为什么是 spec-only 模板（不 declare_combined、不抢既有选中模板）

`auras._compiled_auras` 用 `effect_lang.compile_all`（＝**全部**命中，不是择优那一条）取 `aura` 规格，
因此一条**只登记规格**的模板可以给「多子句卡」补上它缺的那半句，而**不动**该卡的选中模板
（`panzer_iiif` 的第二句仍由既有 `aoe_buff_friendly` 承担；没有子句被丢，也不需要 `declare_combined`）。
整张牌只有静态句时，本层才会成为选中模板——那时 `run` 只回报规格、零状态改动。

## 三条硬口径（"宁可拒绝也不近似"）

1. **整句锚定 + 逐句完整**：命中句必须被本层语法**整句**解释；牌文里**其余每一句**也必须
   已被某个既有模板完整解释（否则就是"半编译"，整条拒绝）。含未建模条件（若/如果/否则）的
   其它句同样拒绝（与 `deploy_effects`／`turn_flow` 的 fail-closed 同口径）。
2. **不抢既有形状**：同一句若已被 `static_stat_aura`／`group_temporary_stat`／`aoe_buff_friendly`／
   `aoe_buff_excluding_faction`／`aoe_buff_named_unit` 完整解释，本层**整条让位**
   （否则同一份牌文会被 `compile_all` 注册两次 → 面板**重复计**）。
3. **触发前缀一律拒绝**：「友方回合开始时，」属于事件型获得增益（`2e_rmt` 由
   `effects_turn_start_group_buff` 承接）；「…后，」「若…，」「本回合，」也不能当常驻光环。
   范围词只来自 `effects_aura.STATIC_AURA_HEAD_RE`（不写第二张表）。

## 需要 Lead 改共享文件的清单（本层规格已经用到，但 `auras` 还没有这些槽）

`auras._spec_from_item` 只复制 `attack/defense/types/factions/exclude_source/cost/…`，
**没有**下面这些槽 ⇒ 用到它们的牌把整条规格放进 `pending_aura`（**不进 `aura`**），
并如实标 `not_wired=True`＋`needs_slots`：这样既不生效、也**不会按错误的目标集半应用**
（实测：把 `attribute` 留在 `aura` 里时，`type_4_chito` 的 +2 攻击力会加给**所有**友方单位）。

  · `keywords`  ：`auras._spec_from_item` 复制 ＋ 读取方 `combat.Combat.keywords` 把来源提供的
                  关键词并入（重甲/闪击等）；
  · `op_cost`   ：读取方 `actions.Actions.act` 的行动费计算。**更省的替代**：
                  `action_cost_auras`＋`action_cost_aura_marker` 已有行动费光环通道
                  （`269th_rifles_vet`／`greif` 已接线），可让它接受"混合修正"句；
  · `name_prefix`：`auras._matches` 按 `facts.get(inst.card_id)['name']` 前缀匹配；
  · `attribute` ：`auras._matches` 按 `facts.effective_attributes(inst)` 匹配（「山地」＝`alpine`、
                  「守护」＝`guard`、「冲击」＝`shock`、「隐蔽」＝`covert`）；
  · 回执：`receipt_execution_coverage._wired_maps` 的光环集要加本模板名
    （否则今天真生效的那张牌会被记成"未接线"）。

**未做**（逐卡理由见 `REFUSED`）：临时到期（`for_the_emperor`／`out_of_the_sun`／`heatwave`／
`snowstorm`）、绝对设值（`scorched_earth`）、无字段筛选（`yak_9_pl` 的「流亡」／`counterattack`
的「老兵」）、敌方范围（`scatter_tactics`）、多子句未建模（`ura`／`eastern_front_bound`／
`the_great_expanse`／`claim_objective`／`101st_bezhitsa`／`way_of_subjects`）。
"""
import re

from effect_registry import build, declare_priority, pattern

PRIORITY = ('group_aura_modifier',)
declare_priority(PRIORITY)

# 只登记规格：`auras` 每次读面板时消费；本模板不改任何实例状态
SPEC_ONLY_NOTE = ('这是**静态光环规格**（spec-only）：由 `auras.board_auras`→`attack_delta`／'
                  '`defense_delta`／`cost_delta` 在每次读取时应用，本调用零状态改动')

# 需要 Lead 加进 `auras` 的槽（本层规格已在使用）
SLOT_KEYWORDS = 'keywords'
SLOT_OP_COST = 'op_cost'
SLOT_NAME_PREFIX = 'name_prefix'
SLOT_ATTRIBUTE = 'attribute'

# 静态光环没有触发前缀；回合开始型由独立事件模板承接。
TOLERATED_PREFIXES = ()
# 结算时机前缀（不是效果本身）
EFFECT_PREFIXES = ('部署：', '亡计：', '指令：', '抽取：', '揭示：', '钳击：')
# 未建模条件的 fail-closed 标记（与 deploy_effects 同口径）
_COND_RE = re.compile(r'若|如果|否则')
# 句首从句（真从句）与统一守卫留下的等长掩码
_CLAUSE_HEAD_RE = re.compile(r'^(?:[^，。]{2,44}?[时后]|(?:若|如果)[^，。]{0,40})[，,]?$')
_MASKED_CLAUSE_RE = re.compile(r'^〇+[，,]?$')
# 前缀：容忍「友方回合开始时，」或统一守卫的 `〇+，`（原文与掩码两种形态都要吃到）
_PREFIX = (r'^(?:(?P<lead>〇+|[^，。]{2,20}?[时后])[，,]\s*)?')
SENTENCE_RE = re.compile(
    _PREFIX + r'使\s*(?P<scope>所有|其他|全体|全部)?\s*友方(?P<filter>[^，。；]{0,18}?)'
    r'(?P<verb>获得|具有)\s*(?P<mod>[^。；]+?)\s*。?$')
BARE_SENTENCE_RE = re.compile(
    _PREFIX + r'(?P<scope>所有|其他|全体|全部)?\s*友方(?P<filter>[^，。；]{0,18}?)'
    r'具有\s*(?P<mod>[^。；]+?)\s*。?$')

# 修正段：`+A+B` 或 1..3 个「±N 攻/防/花费/行动花费/重甲」/关键词，用 和·、·与 连接
_DUAL_RE = re.compile(r'^\+\s*(?P<attack>\d+)\s*\+\s*(?P<defense>\d+)$')
_TOKEN_RE = re.compile(r'^(?P<sign>[+-])?\s*(?P<value>\d+)\s*(?:点)?\s*'
                       r'(?P<field>攻击力|防御力|花费|行动花费|重甲)$')
_KEYWORD_RE = re.compile(r'^(闪击|守护|烟幕|伏击|狂热|冲击)$')
_TOKEN_SPLIT_RE = re.compile(r'\s*(?:和|、|与)\s*')
# 时长词：出现即"临时"→ 属 `group_temporary_stat` 或需到期账本，本层拒绝
_DURATION_RE = re.compile(r'直到|本回合|下个')
# 卡名前缀（形如 T-34）：只接受 ASCII 字母/数字/空格/点/连字符，避免把中文词条当成卡名
_NAME_PREFIX_RE = re.compile(r'^[A-Za-z0-9][A-Za-z0-9 .\-]*$')
# 已**应用同一份数值**（同一群目标）的既有模板：本层对这些句子让位，避免 compile_all 重复注册
SAME_EFFECT_TEMPLATES = ('static_stat_aura', 'aoe_buff_friendly', 'aoe_buff_excluding_faction',
                         'aoe_buff_named_unit', 'aoe_buff_by_lane_peers',
                         'aoe_buff_by_distinct_factions', 'aoe_defense_friendly',
                         'aoe_defense_other_friendly', 'group_temporary_stat',
                         'cost_delta', 'action_cost_aura_marker')
# **标记型**模板（只登记 kind／标记，不是效果执行体）："其余句已解释"的判定要排除它们，
# 否则一个只命中片段的标记会把"没人管的子句"误判成已解释。
MARKER_TEMPLATES = frozenset({'hq_defense_gain_watch', 'pincer_ability_marker',
                              'action_cost_aura_marker', 'restriction_standing_marker'})

ASSUMPTION = (
    '群体常驻修正＝来源在场上即生效的静态光环（`auras` 每次读面板按当前场面重算）；'
    '「非<国家>」用**阵营补集**编码（卡池 faction 恰为 FACTION_WORDS 的 11 个码，补集精确）；'
    '范围词只来自 effects_aura.STATIC_AURA_HEAD_RE；触发型效果由事件层承接，不能充作光环；'
    '重甲写作 `heavyArmorN`（只接受 N=1..3）；`花费`＝部署费、`行动花费`＝行动费（两个不同字段）')

# 本层**故意不接**的真实牌（逐卡写明理由；测试逐卡断言不命中）
REFUSED = (
    ('for_the_emperor', '「+1 攻击力和 -1 行动花费，直到回合结束」：临时到期账本不在光环机制里'),
    ('out_of_the_sun', '「-1 行动花费」＋第二句是条件增益（若…）→ 半编译'),
    ('heatwave', '「所有陆军…，空军…」无「友方」范围词（含敌方未核实）＋临时'),
    ('scorch' + 'ed_earth', '「行动花费为 4」是绝对设值，不是 ±N 修正'),
    ('snowstorm', '绝对设值＋「直到下个友方回合开始」的到期'),
    ('counterattack', '筛选词「老兵」无字段，且第二句（随机战斗）未建模'),
    ('eastern_front_bound', '筛选词「山地」有字段但第二句（抽 1 张山地单位）未建模'),
    ('ura', '同句还有「溢出的伤害会转移到敌方总部」（未建模）'),
    ('the_great_expanse', '多子句＋计数（每获得 1 个指挥点槽）'),
    ('claim_objective', '计数（单位行动每花费过 1 个指挥点）＋「一次」'),
    ('scatter_tactics', '范围是**敌方**＋触发＋临时（光环只对本方盘面生效）'),
    ('way_of_subjects', '授予对象是**卡组中的牌**（不在盘面）'),
    ('101st_bezhitsa', '「获得 +2 攻击力，失去 2 个指挥点」是回合开始**触发**结算，不是光环'),
)


def _faction_words():
    """阵营词表（惰性取：本层在 effect_lang 的 discover 期间被 import）。"""
    from effect_lang import FACTION_WORDS
    return FACTION_WORDS


def _all_faction_codes():
    return tuple(sorted(set(_faction_words().values())))


def _parse_unit_filter(raw):
    """筛选词解析**复用** `effects_aura._parse_unit_filter`（同一份口径）；取不到就拒绝。"""
    import effects_aura
    parser = getattr(effects_aura, '_parse_unit_filter', None)
    if parser is None:
        return None
    return parser(raw)


def _parse_filter(raw):
    """筛选段 → `(规格 dict, 需要的槽)`；解析不了返回 None（拒绝）。"""
    text = (raw or '').strip()
    if text.endswith('单位'):
        text = text[:-2].strip()
    if not text:
        return {'types': None, 'factions': None, 'exclude_source': False}, []
    # ① 否定式「非<国家>」→ 用阵营补集编码（不需要新槽）
    if text.startswith('非'):
        code = _faction_words().get(text[1:].strip())
        if code is None:
            return None
        complement = tuple(c for c in _all_faction_codes() if c != code)
        return ({'types': None, 'factions': complement, 'exclude_source': False,
                 'negated_faction': code}, [])
    # ② 词条（山地→alpine 有字段；流亡/老兵 没有 → 拒绝）
    import keywords
    attribute = keywords.attribute_for_word(text)
    if attribute is not None:
        return ({'types': None, 'factions': None, 'exclude_source': False,
                 'attribute': attribute}, [SLOT_ATTRIBUTE])
    # ②.5 **可判筛选词**（goal 通道级）：只在 `keywords` 判不出时才用 ⇒ 既有卡（山地/守护…）
    # 的取值路径**不变**；新通道覆盖老兵／流亡／特种／海军／精英／突击队等"无属性映射"的词。
    # 依据不足的词 `matches_word` 返回 None ⇒ 继续走老路径并如实拒绝（**不猜**）。
    import card_word_filters
    if card_word_filters.matches_word.__module__ and card_word_filters.word_basis(text) is not None:
        return ({'types': None, 'factions': None, 'exclude_source': False,
                 'word': text}, [])
    # ③ 兵种／国家（复用 effect_lang 的筛选口径）
    spec = _parse_unit_filter(text)
    if spec is not None:
        types = spec.get('types') or None
        factions = spec.get('factions') or ((spec['faction'],) if spec.get('faction') else None)
        if not types and not factions:
            return None           # 解析器"吃了字但没给出任何约束"（如「流亡」）→ 拒绝，不当成"无筛选"
        return ({'types': tuple(types) if types else None,
                 'factions': tuple(factions) if factions else None,
                 'exclude_source': False}, [])
    # ④ 卡名前缀（形如 T-34）
    if _NAME_PREFIX_RE.match(text):
        return ({'types': None, 'factions': None, 'exclude_source': False,
                 'name_prefix': text}, [SLOT_NAME_PREFIX])
    return None


def _parse_modifier(raw):
    """修正段 → `(规格 dict, 需要的槽)`；整段解释不了返回 None（拒绝）。"""
    text = (raw or '').strip()
    if not text or _DURATION_RE.search(text):
        return None
    dual = _DUAL_RE.match(text)
    if dual:
        attack, defense = int(dual.group('attack')), int(dual.group('defense'))
        if not attack and not defense:
            return None
        return {'attack': attack, 'defense': defense}, []
    out = {'attack': 0, 'defense': 0}
    needs = []
    for token in _TOKEN_SPLIT_RE.split(text):
        token = token.strip()
        if not token:
            return None
        keyword = _KEYWORD_RE.match(token)
        if keyword is not None:
            import keywords
            attribute = keywords.attribute_for_word(keyword.group(1))
            if attribute is None:
                return None
            out.setdefault('keywords', []).append(attribute)
            if SLOT_KEYWORDS not in needs:
                needs.append(SLOT_KEYWORDS)
            continue
        field = _TOKEN_RE.match(token)
        if field is None:
            return None
        value = int(field.group('value'))
        if field.group('sign') == '-':
            value = -value
        name = field.group('field')
        if name == '攻击力':
            out['attack'] += value
        elif name == '防御力':
            out['defense'] += value
        elif name == '花费':
            out['cost'] = out.get('cost', 0) + value
        elif name == '行动花费':
            out['op_cost'] = out.get('op_cost', 0) + value
            if SLOT_OP_COST not in needs:
                needs.append(SLOT_OP_COST)
        elif name == '重甲':
            if abs(value) not in (1, 2, 3):
                return None
            out.setdefault('keywords', []).append('heavyArmor%d' % abs(value))
            if SLOT_KEYWORDS not in needs:
                needs.append(SLOT_KEYWORDS)
        else:                                                    # pragma: no cover
            return None
    if not any(out.get(key) for key in ('attack', 'defense', 'cost', 'op_cost', 'keywords')):
        return None
    return out, needs


def _sentences(text):
    return [part.strip() for part in re.split(r'[。；]', text or '') if part.strip()]


def _strip_prefix(sentence):
    out = sentence.strip()
    changed = True
    while changed:
        changed = False
        for prefix in EFFECT_PREFIXES:
            if out.startswith(prefix):
                out = out[len(prefix):].strip()
                changed = True
    return out


def _is_clause_only(sentence):
    """整句只是一个从句（或统一守卫把它替换成的等长 〇 掩码）——不是"未建模的效果句"。"""
    body = _strip_prefix(sentence)
    if body and set(body) <= {'〇'}:
        return True
    if _MASKED_CLAUSE_RE.match(body):
        return True
    return bool(_CLAUSE_HEAD_RE.match(body.rstrip('，,')))


def _already_applied(sentence):
    """该句是否已由**应用同一份数值**的既有模板承担（本层让位，返回模板名或 None）。"""
    for name in SAME_EFFECT_TEMPLATES:
        if build(name, None, None, sentence, None) is not None:
            return name
    return None


def _sentence_explained_by_existing(sentence):
    """该句是否已被**既有模板**完整解释（返回模板名或 None）。

    与 `effect_lang._matches` 的两条守卫同口径：
      · **群体作用域守卫**：群体句不得由单体模板"解释"（守卫会挡下它）；
        判据比共享正则宽一档——补上「（所有｜其他｜全体｜全部）友方…」（无「使」）的写法，
        否则「所有友方X具有Y。」这类句子会被单体 `grant_keyword` 当成已解释；
      · **掩码不变式**：只在原文命中的模板会被 `_matches` 丢弃，因此这里也要求它在
        掩码形态下仍命中。
    """
    import effect_lang
    from effect_registry import PATTERNS
    mine = set(PRIORITY)
    group_like = bool(effect_lang.GROUP_SCOPE_TEXT_RE.search(sentence)) or bool(
        re.search(r'(?:所有|其他|全体|全部)\s*友方', sentence))
    masked = effect_lang.mask_trigger_clauses(sentence)
    for name, builder in PATTERNS:
        if name in mine or name in MARKER_TEMPLATES:
            continue
        if not builder(None, None, sentence, None):
            continue
        if masked != sentence and builder(None, None, masked, None) is None:
            continue
        if group_like and name in effect_lang.SINGLE_TARGET_TEMPLATES:
            continue
        return name
    return None


def _others_are_explained(text, matched):
    """牌文里**其余每一句**都必须已被某个既有模板完整解释（否则半编译 → 拒绝）。"""
    for sentence in _sentences(text):
        if sentence == matched:
            continue
        body = _strip_prefix(sentence)
        if _is_clause_only(sentence):
            continue
        if _COND_RE.search(body):
            return False
        if _sentence_explained_by_existing(sentence) is None:
            return False
    return True


def _match_sentence(text):
    """返回 `(句子, match)`；候选句必须**未被"应用同一数值"的既有模板承担**，且只能有一句。

    让位判据用的是 `SAME_EFFECT_TEMPLATES` 闭集（而不是"任一模板命中"）：后者会被
    **标记型**模板（如 `hq_defense_gain_watch` 只是登记观察标记）误判，实测会把带触发前缀的
    那张牌在**掩码形态**下整条丢掉（`_matches` 的掩码不变式随即丢弃原文命中）。
    """
    candidates = []
    for sentence in _sentences(text):
        body = _strip_prefix(sentence)
        match = SENTENCE_RE.match(body) or BARE_SENTENCE_RE.match(body)
        if match is None:
            continue
        if _already_applied(sentence) is not None:
            continue                      # 同一份数值已由既有模板应用 → 本层不登记
        candidates.append((sentence, match))
    if len(candidates) != 1:
        return None                       # 0 句＝不命中；≥2 句＝说不清，拒绝
    return candidates[0]


@pattern('group_aura_modifier')
def _group_aura_modifier(actions, side, text, card_id):
    """「[友方回合开始时，]使（所有｜其他｜全体｜全部）友方<筛选>（获得｜具有）<修正>。」→ 光环规格。

    拒绝（返回 None）：句子解释不了／筛选词没有卡池字段／修正段不是闭集里的写法／
    出现时长词（临时）／牌文里还有未建模的句子／同一句已被既有模板完整解释。
    """
    import effects_aura
    shared = getattr(effects_aura, 'STATIC_AURA_HEAD_RE', None)
    if shared is None:
        return None                           # 范围词闭集取不到 → 整层拒绝编译（不猜）
    scope_group = re.search(r'\(\?P<scope>([^)]+)\)', shared.pattern)
    if scope_group is None:                   # pragma: no cover
        return None
    scope_words = tuple(scope_group.group(1).split('|'))

    matched = _match_sentence(text)
    if matched is None:
        return None
    sentence, match = matched
    lead = (match.groupdict().get('lead') or '').strip()
    if lead and set(lead) <= {'〇'}:
        lead = ''                             # 统一守卫的掩码不携带从句信息（原文那次调用才算数）
    if lead == '友方回合开始时':
        # A start-of-turn "获得 +1+1" is an accumulating event, not a static
        # aura. effects_turn_start_group_buff handles the exact v219 wording.
        return None
    if lead and not any(word in lead for word in TOLERATED_PREFIXES):
        # 有触发/条件前缀但不是闭集里那一个 → 一次性触发，不能当常驻光环
        return None
    scope = match.group('scope')
    if scope is not None and scope not in scope_words:
        return None
    if not _others_are_explained(text, sentence):
        return None
    filter_spec = _parse_filter(match.group('filter'))
    if filter_spec is None:
        return None
    filter_dict, needs = filter_spec
    parsed_modifier = _parse_modifier(match.group('mod'))
    if parsed_modifier is None:
        return None
    modifier, mod_needs = parsed_modifier
    for slot in mod_needs:
        if slot not in needs:
            needs.append(slot)
    # goal 第 40 批（Lead 集成）：`auras` 已实现的槽**不再算缺槽** ⇒ 这些牌可从 `pending_aura` 解封。
    # 安全边界：`keywords` **只在存在性词条**时可扣减；出现 `[+-]N 重甲/…` 这类**数值型**词条时
    # 集合通道会丢数量 ⇒ 仍按缺槽处理（继续留 `pending_aura`，不半应用）。
    # goal 第 41 批（Lead 集成）：**数值型词条也放行**——`combat.Combat.heavy_armor` 本来就从
    # `keywords(inst)` 解析 `heavyArmorN`（取最大、封顶），族批给的 `keywords: ['heavyArmor1']`
    # 正是既有编码 ⇒ 不再算缺槽（第 40 批的保守安全阀撤除）。
    import auras as _auras
    provided = set(getattr(_auras, 'PROVIDED_SPEC_SLOTS', ()))
    needs = [slot for slot in needs if slot not in provided]
    aura = {'attack': int(modifier.get('attack') or 0),
            'defense': int(modifier.get('defense') or 0),
            'types': filter_dict.get('types'),
            'factions': filter_dict.get('factions'),
            'exclude_source': bool(scope == '其他')}
    for key in ('cost', 'keywords', 'op_cost', 'name_prefix', 'attribute', 'word'):
        if modifier.get(key):
            aura[key] = modifier[key]
        elif filter_dict.get(key):
            aura[key] = filter_dict[key]
    result = {'name': 'group_aura_modifier', 'run': _spec_only_run(aura),
              'requires_target': False, 'state_changed': False, 'scope': scope,
              'filter': match.group('filter'), 'modifier': match.group('mod'),
              'needs_slots': list(needs), 'not_wired': bool(needs),
              'assumption': ASSUMPTION}
    if needs:
        # **缺槽时整条不进 `aura`**：`auras._spec_from_item` 会照常应用它认识的键
        # （attack/defense/…），却**丢掉** keywords／op_cost／name_prefix／attribute
        # ⇒ 结果是"按错误的目标集结算"（实测 `type_4_chito` 的 +2 攻击力会加给**所有**友方，
        # 而不是「冲击」单位）。宁可整条不生效（如实标 not_wired），也不做半应用。
        result['pending_aura'] = aura
    else:
        result['aura'] = aura
    if filter_dict.get('negated_faction'):
        result['negated_faction'] = filter_dict['negated_faction']
    return result


def _spec_only_run(aura):
    def run(actions_, side_, target=None, **_ignored):
        return {'ok': True, 'passive': 'group_aura_modifier', 'aura': dict(aura),
                'state_changed': False, 'note': SPEC_ONLY_NOTE}
    return run
