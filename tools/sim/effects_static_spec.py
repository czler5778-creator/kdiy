"""静态文本 → spec 解析器（轮 253，B 档并行；task-1 workerA）。

**本层不注册模板、不改任何状态**：它只把「静态／无触发头」牌文解析成**既有通用引擎已经在消费的
spec dict**，由 Lead 把 `recognized()` 接进 `card_rule_channels`（认账），执行仍走既有层。
因此 import 本模块不改变 `compile_effect`／模板集合（只会在
`effect_registry.state()['modules_without_templates']` 里多一条，属既有诊断、无 pin 断言它）。

## 五类 spec 与**既有消费者**（字段逐一按消费者代码核对）

  ① `panel_aura`     → `auras.board_auras` 规格 → `auras.attack_delta/defense_delta`
                        （读取点 `facts.Instance.current_stats`）。可用槽：attack／defense／types／
                        factions／exclude_source／qualifier{wounded}／count{kind…}／self_only／
                        attribute／word／name_prefix。
  ② `cost`           → 部署费：同一 aura 规格的 `cost` 槽 → `auras.cost_delta`（读取点
                        `Instance.current_cost`／`Actions.deploy_cost`）；
                        行动费：`op_cost` 槽 → `auras.op_cost_delta`（读取点 `Actions.act`）。
  ③ `restriction`    → `effects_restriction_conjunction.has_restriction(gs, inst, flag)`
                        （消费者：`Instance.pin`／`Actions.retreat`／`Combat.attack` face 分支／
                        `effect_lang` 抑制执行）；标志写在 `protect_flags`，牌文常驻同样生效。
  ④ `damage_modifier`→ 来源侧：`damage_modifiers.apply`（`damage.damage_unit` 单钩子）读的三种规则；
                        受害侧：`passives.combat_damage`／`passives.hq_damage` 的规格
                        （`scope`／`value`／`versus_types`／`cap`）。
  ⑤ `keyword_grant`  → 同一 aura 规格的 `keywords` 槽 → `combat.Combat.keywords`
                        （`heavy_armor` 等数值词条再从这里派生）＋ `facts.effective_attributes`。

## 锚定口径（宁可拒绝也不近似）

  · **逐句 fullmatch**：命中的那一句必须被本类语法整句解释；允许 `部署：/亡计：/指令：` 与
    「使」前缀（静态光环在牌文里常写「使…具有…」）。
  · ①／⑤（aura 类）要求牌文**其余句已被既有模板完整解释**（复用 `effect_registry.PATTERNS` 逐个
    试编译器；命中即可，与 `_matches` 的群体守卫同口径），否则整条拒绝——否则就是"半编译"。
  · ③／④ 的作用对象是**子句级**（消费者按标志／按句读），因此允许多子句牌：只解析本子句。
  · 筛选词只认**有卡池依据**的词：兵种（`effect_lang.TYPE_WORDS`）／国家（`FACTION_WORDS`）／
    词条（`keywords.attribute_for_word`）／已裁定词（`card_word_filters.RESOLVED`：流亡／老兵／
    精英／海军／特种…）／牌名前缀（ASCII 或引号名）。判不出 → `None`（**不猜**）。
  · 无消费者的限制（「无法移动」「无法攻击」整体禁攻的**非 bp43 写法**）一律拒绝并写明。
"""
import re

SPEC_CLASSES = ('panel_aura', 'cost', 'restriction', 'damage_modifier', 'keyword_grant')

ASSUMPTION = ('静态 spec 解析：只做"牌文→spec"，不注册模板、不改状态；执行走既有消费者'
              '（auras／passives／damage_modifiers／effects_restriction_conjunction／Combat.keywords）。'
              '逐句 fullmatch、筛选词只认有卡池依据的词；判不出返回 None（不猜）。')

# 允许的结算前缀（静态光环常写「使…」，指令/单位另有「部署：/亡计：/指令：」）
PREFIXES = ('部署：', '亡计：', '指令：', '使')
EFFECT_PREFIXES = ('部署：', '亡计：', '指令：')

# 用于 ①／⑤ 的"其余句已解释"检查：复用注册表里的既有模板（不新增）
GROUP_GUARD_TEMPLATES = ()          # 占位：群体守卫口径由 effect_lang 决定，见 _others_explained


# ── 词表（全部惰性取，避免在 effect_lang 的 discover() 期间循环 import）──────
def _type_words():
    from effect_lang import TYPE_WORDS
    return TYPE_WORDS


def _faction_words():
    from effect_lang import FACTION_WORDS
    return FACTION_WORDS


def _keyword_attr(word):
    import keywords
    return keywords.attribute_for_word(word)


def _words_with_basis():
    """有卡池依据的"词"（已裁定词 ＋ 词条词）；顺序敏感：长者优先。"""
    import card_word_filters
    words = set(card_word_filters.RESOLVED)
    return tuple(sorted(words, key=len, reverse=True))


# ── 通用小工具 ────────────────────────────────────────────────────────────
def _sentences(text):
    return [part.strip() for part in re.split(r'[。；]', text or '') if part.strip()]


def _strip_effect_prefix(sentence):
    out = (sentence or '').strip()
    changed = True
    while changed:
        changed = False
        for prefix in EFFECT_PREFIXES:
            if out.startswith(prefix):
                out = out[len(prefix):].strip()
                changed = True
    return out


def _strip_shi(body):
    """去掉句首可选的「使」（静态光环「使所有友方X具有…」与「所有友方X具有…」同义）。"""
    body = (body or '').strip()
    return body[1:].strip() if body.startswith('使') else body


def _spec(cls, consumer, spec, sentence, assumption='', **extra):
    out = {'class': cls, 'consumer': consumer, 'spec': spec, 'sentence': sentence,
           'assumption': (ASSUMPTION + ('；' + assumption if assumption else ''))}
    out.update(extra)
    return out


def _others_explained(text, matched):
    """①／⑤：牌文里其余每一句都必须已被**既有模板**完整解释（半编译检查）。"""
    from effect_registry import PATTERNS
    import effect_lang
    for sentence in _sentences(text):
        if sentence == matched:
            continue
        body = _strip_effect_prefix(sentence)
        if not body:
            continue
        masked = effect_lang.mask_trigger_clauses(sentence)
        explained = False
        for name, builder in PATTERNS:
            if builder(None, None, sentence, None) is None:
                continue
            if masked != sentence and builder(None, None, masked, None) is None:
                continue
            explained = True
            break
        if not explained:
            return False
    return True


# ── 筛选段解析（auras 规格的筛选键）──────────────────────────────────────
_ASCII_NAME_RE = re.compile(r'^[A-Za-z0-9][A-Za-z0-9 .\-]*$')
_QUOTED_RE = re.compile(r'^[“"](?P<name>[^”"]{1,20})[”"]$')


def parse_filter(raw):
    """筛选段 → auras 规格的筛选项 dict；判不出返回 `None`（调用方必须拒绝）。

    返回的键只用 `auras._spec_from_item` 已有的槽：types／factions／exclude_factions／
    attribute／word／qualifier／name_prefix。
    """
    text = (raw or '').strip()
    if text.endswith('单位'):
        text = text[:-2].strip()
    if not text:
        return {}
    quoted = _QUOTED_RE.match(text)
    if quoted:
        return {'name_prefix': quoted.group('name').strip()}
    # ① 非<国家> → 排除阵营
    if text.startswith('非') and len(text) > 1:
        code = _faction_words().get(text[1:].strip())
        if code is None:
            return None
        return {'exclude_factions': (code,)}
    # ② 受伤（qualifier 槽，目标必须已受伤）
    if text in ('受伤', '已受伤'):
        return {'qualifier': {'wounded': True}}
    types_map = _type_words()
    factions_map = _faction_words()
    # ③ 依次吃掉「国家」「词条/词」「兵种」三段（最多各一段，顺序固定）
    out = {}
    rest = text
    for word in sorted(factions_map, key=len, reverse=True):
        if rest.startswith(word):
            out['factions'] = (factions_map[word],)
            rest = rest[len(word):].strip()
            break
    for word in _words_with_basis():
        if rest.startswith(word):
            attribute = _keyword_attr(word)
            if attribute is not None:
                out['attribute'] = attribute
            else:
                out['word'] = word
            rest = rest[len(word):].strip()
            break
    for word, mapped in sorted(types_map.items(), key=lambda kv: -len(kv[0])):
        if rest == word or rest.startswith(word):
            tail = rest[len(word):].strip()
            if tail:
                return None                     # 兵种词后面还有东西 ⇒ 判不出
            if mapped:
                out['types'] = tuple(mapped)
            rest = ''
            break
    if rest:
        # ④ 牌名前缀（T-34 这类）
        if _ASCII_NAME_RE.match(rest):
            out['name_prefix'] = rest
        else:
            return None
    return out


# ── ① 静态面板光环 ───────────────────────────────────────────────────────
PANEL_RE = re.compile(
    r'^(?:(?P<scope>所有|其他|全体|全部)\s*)?友方(?P<filter>[^，。；]{0,14}?)'
    r'具有\s*(?P<mod>'
    r'(?P<attack1>[+-]\s*\d+\s*(?:点)?\s*(?:攻击力|防御力))'
    r'(?:\s*(?:和|、|与)\s*(?P<attack2>[+-]\s*\d+\s*(?:点)?\s*(?:攻击力|防御力)))?'
    r'|\+\s*(?P<ab_a>\d+)\s*\+\s*(?P<ab_d>\d+)'
    r')\s*。?$')


def _stat_value(raw):
    """`+2 攻击力` / `-1 防御力` → ('attack'|'defense', 数值)。"""
    if raw is None:
        return None
    match = re.fullmatch(r'\s*(?P<sign>[+-])\s*(?P<n>\d+)\s*(?:点)?\s*'
                         r'(?P<field>攻击力|防御力)\s*', raw)
    if match is None:
        return None
    value = int(match.group('n'))
    if match.group('sign') == '-':
        value = -value
    return ('attack' if match.group('field') == '攻击力' else 'defense'), value


def parse_panel_aura(text):
    """① 静态面板光环 → auras 规格（`attack`/`defense`／`count` ＋ 筛选键）。"""
    counted = _parse_count_panel(text)
    if counted is not None:
        return counted
    for sentence in _sentences(text):
        body = _strip_shi(_strip_effect_prefix(sentence))
        match = PANEL_RE.match(body)
        if match is None:
            continue
        if not _others_explained(text, sentence):
            return None
        filt = parse_filter(match.group('filter'))
        if filt is None:
            return None
        spec = {'attack': 0, 'defense': 0}
        if match.group('ab_a') is not None:
            spec['attack'] = int(match.group('ab_a'))
            spec['defense'] = int(match.group('ab_d'))
        else:
            pair = _stat_value(match.group('attack1'))
            if pair is None:
                return None
            spec[pair[0]] = pair[1]
            if match.group('attack2') is not None:
                second = _stat_value(match.group('attack2'))
                if second is None:
                    return None
                spec[second[0]] = second[1]
        spec['exclude_source'] = match.group('scope') == '其他'
        spec.update(filt)
        return _spec('panel_aura', 'auras.attack_delta／defense_delta（board_auras 规格）',
                     spec, sentence, '「其他」⇒ exclude_source；未写「其他」含来源自身（R39-a）')
    return None


# ── ①b 计数型面板光环（「每有 1 个X，具有 ±N …」）─────────────────────────
# 只接 `auras._count` **已实现**的 kind（相邻／前线友方／友方场上／其他友方具名／
# 受伤战场／敌方手牌／指挥点槽差）；词条/受伤作为**计数筛选**它不支持 ⇒ 拒绝。
_STAT = (r'(?:[+-]\s*\d+\s*(?:点)?\s*(?:攻击力|防御力)'
         r'(?:\s*(?:和|、|与)\s*[+-]\s*\d+\s*(?:点)?\s*(?:攻击力|防御力))?'
         r'|\+\s*\d+\s*\+\s*\d+)')
_COUNT_ADJACENT_RE = re.compile(
    r'^每有\s*1\s*个相邻(?P<faction>[^，。；]{0,6}?)单位[，,]\s*具有\s*(?P<stat>' + _STAT + r')\s*。?$')
_COUNT_FRONTLINE_RE = re.compile(
    r'^前线每有\s*1\s*个友方单位[，,]\s*具有\s*(?P<stat>' + _STAT + r')\s*。?$')
_COUNT_WOUNDED_RE = re.compile(
    r'^每有\s*1\s*个受伤单位[，,]\s*具有\s*(?P<stat>' + _STAT + r')\s*。?$')
_COUNT_OTHER_NAMED_RE = re.compile(
    r'^每有\s*1\s*个其他友方[“"](?P<name>[^”"]{1,20})[”"][，,]\s*具有\s*(?P<stat>'
    + _STAT + r')\s*。?$')
_COUNT_ENEMY_HAND_RE = re.compile(
    r'^敌方每有\s*1\s*张手牌[，,]\s*具有\s*(?P<stat>' + _STAT + r')\s*。?$')
_COUNT_CP_LEAD_RE = re.compile(
    r'^敌方每比友方多\s*1\s*个指挥点槽[，,]\s*具有\s*(?P<stat>' + _STAT + r')\s*。?$')
_COUNT_BOARD_RE = re.compile(
    r'^每有\s*1\s*个友方(?P<filter>[^，。；]{0,12}?)[，,]\s*具有\s*(?P<stat>'
    + _STAT + r')\s*。?$')


def _stat_spec(raw):
    """`+2 攻击力`／`-1 攻击力 和 +2 防御力`／`+1+1` → {'attack'/'defense': 值}。"""
    raw = (raw or '').strip()
    dual = re.fullmatch(r'\+\s*(?P<a>\d+)\s*\+\s*(?P<d>\d+)', raw)
    if dual is not None:
        return {'attack': int(dual.group('a')), 'defense': int(dual.group('d'))}
    spec = {'attack': 0, 'defense': 0}
    for piece in re.split(r'\s*(?:和|、|与)\s*', raw):
        pair = _stat_value(piece)
        if pair is None:
            return None
        spec[pair[0]] = pair[1]
    return spec


def _count_from_filter(filt):
    """筛选段 → `auras._count` 的计数规格（只支持 factions／types／name 三种）。"""
    count = {'kind': 'board_friendly'}
    if filt.get('factions'):
        count['factions'] = filt['factions']
    elif filt.get('types'):
        count['types'] = filt['types']
    elif filt.get('name_prefix'):
        count['kind'] = 'other_friendly_named'
        count['name'] = filt['name_prefix']
    elif filt.get('word') or filt.get('attribute') or filt.get('qualifier'):
        return None
    return count


def _parse_count_panel(text):
    sentence = _sentences(text)
    if len(sentence) != 1:
        return None
    body = _strip_shi(_strip_effect_prefix(sentence[0]))
    attempts = []
    match = _COUNT_ADJACENT_RE.match(body)
    if match is not None:
        count = {'kind': 'adjacent'}
        faction_word = (match.group('faction') or '').strip()
        if faction_word:
            code = _faction_words().get(faction_word)
            if code is None:
                return None
            count['factions'] = (code,)
        attempts.append((match, count))
    match = _COUNT_FRONTLINE_RE.match(body)
    if match is not None:
        attempts.append((match, {'kind': 'frontline_friendly'}))
    match = _COUNT_WOUNDED_RE.match(body)
    if match is not None:
        attempts.append((match, {'kind': 'wounded_battlefield'}))
    match = _COUNT_OTHER_NAMED_RE.match(body)
    if match is not None:
        attempts.append((match, {'kind': 'other_friendly_named',
                                 'name': match.group('name').strip()}))
    match = _COUNT_ENEMY_HAND_RE.match(body)
    if match is not None:
        attempts.append((match, {'kind': 'enemy_hand_size'}))
    match = _COUNT_CP_LEAD_RE.match(body)
    if match is not None:
        attempts.append((match, {'kind': 'cp_slot_lead'}))
    match = _COUNT_BOARD_RE.match(body)
    if match is not None:
        filt = parse_filter(match.group('filter'))
        if filt is None:
            return None
        count = _count_from_filter(filt)
        if count is None:
            return None
        attempts.append((match, count))
    for match, count in attempts:
        stats = _stat_spec(match.group('stat'))
        if stats is None:
            return None
        spec = dict(stats)
        spec['count'] = count
        spec['self_only'] = True
        return _spec('panel_aura', 'auras.attack_delta／defense_delta（board_auras 的 count 槽）',
                     spec, sentence[0],
                     '计数按当前场面每帧重算（auras._count）；只接「每有 1 个」，N≠1 的取整口径未核实 ⇒ 拒绝')
    return None


# ── ② 费用修正（部署费 / 行动费）──────────────────────────────────────────
COST_RE = re.compile(
    r'^(?:(?P<scope>所有|其他|全体|全部)\s*)?友方(?P<filter>[^，。；]{0,14}?)'
    r'具有\s*(?P<sign>[+-])\s*(?P<n>\d+)\s*(?:点)?\s*(?P<field>花费|行动花费)\s*。?$')
COUNT_COST_RE = re.compile(
    r'^每有\s*1\s*个友方(?P<filter>[^，。；]{0,12}?)[，,]\s*具有\s*'
    r'(?P<sign>[+-])\s*(?P<n>\d+)\s*(?:点)?\s*(?P<field>花费|行动花费)\s*。?$')


def _count_kind_for(filt):
    """计数型费用光环的 count 规格（只接 `board_friendly`：见 auras._count 的 kind 清单）。"""
    count = {'kind': 'board_friendly'}
    if filt.get('factions'):
        count['factions'] = filt['factions']
    elif filt.get('types'):
        count['types'] = filt['types']
    elif filt.get('word') or filt.get('attribute') or filt.get('qualifier'):
        return None                       # 计数不支持词条/受伤口径 ⇒ 拒绝（不近似）
    return count


def parse_cost(text):
    """② 费用修正 → 部署费（`cost` 槽）／行动费（`op_cost` 槽）规格。"""
    for sentence in _sentences(text):
        body = _strip_shi(_strip_effect_prefix(sentence))
        counted = COUNT_COST_RE.match(body)
        if counted is not None:
            if not _others_explained(text, sentence):
                return None
            filt = parse_filter(counted.group('filter'))
            if filt is None:
                return None
            count = _count_kind_for(filt)
            if count is None:
                return None
            value = int(counted.group('n')) * (-1 if counted.group('sign') == '-' else 1)
            spec = {'cost' if counted.group('field') == '花费' else 'op_cost': value,
                    'count': count, 'self_only': True}
            return _spec('cost', 'auras.cost_delta（部署费）／auras.op_cost_delta（行动费）',
                         spec, sentence,
                         '计数型＝board_friendly（含来源自身，R39-a）；self_only（该牌自己减费）')
        plain = COST_RE.match(body)
        if plain is None:
            continue
        if not _others_explained(text, sentence):
            return None
        filt = parse_filter(plain.group('filter'))
        if filt is None:
            return None
        value = int(plain.group('n')) * (-1 if plain.group('sign') == '-' else 1)
        spec = {'cost' if plain.group('field') == '花费' else 'op_cost': value}
        spec.update(filt)
        spec['exclude_source'] = plain.group('scope') == '其他'
        return _spec('cost', 'auras.cost_delta（部署费）／auras.op_cost_delta（行动费）',
                     spec, sentence)
    return None


# ── ③ 限制（常驻禁制标志）────────────────────────────────────────────────
# 只认**有消费者**的标志（`effects_restriction_conjunction.has_restriction` 的闭集）
RESTRICTION_FLAGS = {
    '无法被压制': '无法被压制',                # 消费者：facts.Instance.pin
    '无法被抑制': '无法被抑制',                # 消费者：effect_lang 抑制执行
    '无法撤退': '无法撤退',                    # 消费者：Actions.retreat
    '无法攻击敌方总部': '无法攻击敌方总部',    # 消费者：Combat.attack face 分支
    '无法被敌方指令指向': '无法被敌方指令指向',  # 消费者：Actions.play_order 选靶
}
_NO_CONSUMER = ('无法移动', '无法攻击', '无法失去冲击', '无法获得防御力')
_RESTRICTION_SPLIT = re.compile(r'\s*[或和、]\s*')
_RESTRICTION_HEAD_RE = re.compile(r'^无法(?P<body>[^。；]+?)\s*。?$')


def parse_restriction(text):
    """③ 限制 → `{'flags': [...]}`（子句级：牌文其余句归其它层，消费者按标志/句读）。"""
    for sentence in _sentences(text):
        body = _strip_effect_prefix(sentence)
        match = _RESTRICTION_HEAD_RE.match(body)
        if match is None:
            continue
        raw = match.group('body').strip()
        pieces = [piece for piece in _RESTRICTION_SPLIT.split(raw) if piece.strip()]
        flags = []
        for index, piece in enumerate(pieces):
            piece = piece.strip()
            clause = piece if piece.startswith('无法') else '无法' + piece
            flag = RESTRICTION_FLAGS.get(clause)
            if flag is None:
                if clause in _NO_CONSUMER or any(word in clause for word in _NO_CONSUMER):
                    return None                # 引擎里没有消费者的禁制 ⇒ 拒绝（不当"已接住"）
                return None
            if flag not in flags:
                flags.append(flag)
        if not flags:
            return None
        return _spec('restriction',
                     'effects_restriction_conjunction.has_restriction（Instance.pin／'
                     'Actions.retreat／Combat.attack face／抑制执行）',
                     {'flags': flags, 'protect_flags': list(flags)}, sentence,
                     '常驻禁制按标志∪牌文判定；无消费者的禁制（无法移动/无法攻击）整条拒绝')
    return None


# ── ④ 伤害修正（来源侧 / 受害侧）──────────────────────────────────────────
SOURCE_MIN_ATTACK_RE = re.compile(
    r'^攻击力不小于\s*(?P<min>\d+)\s*的友方(?P<filter>[^，。；]{0,10}?)造成的伤害\s*'
    r'(?P<sign>[+-])\s*(?P<n>\d+)\s*。?$')
SOURCE_NON_COMBAT_RE = re.compile(
    r'^友方单位造成的非对战、非攻击伤害\s*(?P<sign>[+-])\s*(?P<n>\d+)\s*。?$')
HEAVY_ARMOR_VS_ORDER_RE = re.compile(r'^友方单位的重甲也降低指令伤害\s*。?$')
VERSUS_REDUCTION_RE = re.compile(
    r'^(?:本单位)?(?:受到的对战伤害|受到的对战伤害)\s*(?P<sign>[+-])\s*(?P<n>\d+)\s*。?$')
VERSUS_QUALIFIED_RE = re.compile(
    r'^对抗(?P<versus>陆军|空军|坦克|步兵|炮兵|战斗机|轰炸机)时[，,]\s*'
    r'受到的对战伤害\s*(?P<sign>[+-])\s*(?P<n>\d+)\s*。?$')
VS_CAP_RE = re.compile(r'^本单位受到的对战伤害至多为\s*(?P<cap>\d+)\s*。?$')
HQ_REDUCTION_RE = re.compile(r'^友方总部受到的伤害\s*-(?P<n>\d+)\s*。?$')


def parse_damage_modifier(text):
    """④ 伤害修正 → 来源侧（`damage_modifiers.apply`）／受害侧（`passives` 规格）。"""
    for sentence in _sentences(text):
        body = _strip_shi(_strip_effect_prefix(sentence))
        match = SOURCE_MIN_ATTACK_RE.match(body)
        if match is not None:
            filt = parse_filter(match.group('filter'))
            if filt is None:
                return None
            value = int(match.group('n')) * (-1 if match.group('sign') == '-' else 1)
            spec = {'kind': 'source_attack_min_bonus', 'value': value,
                    'min_attack': int(match.group('min')),
                    'types': filt.get('types'), 'factions': filt.get('factions')}
            return _spec('damage_modifier', 'damage_modifiers.apply（damage.damage_unit 钩子）',
                         spec, sentence,
                         '加成按"来源属于拥有方＋兵种＋当前攻击力阈值"判定；与重甲/减伤的先后沿用现有单钩子顺序')
        match = SOURCE_NON_COMBAT_RE.match(body)
        if match is not None:
            value = int(match.group('n')) * (-1 if match.group('sign') == '-' else 1)
            return _spec('damage_modifier', 'damage_modifiers.apply（damage.damage_unit 钩子）',
                         {'kind': 'source_non_combat_bonus', 'value': value}, sentence,
                         '对战类来源（对战/总部攻击/反制）不算"非对战、非攻击"')
        if HEAVY_ARMOR_VS_ORDER_RE.match(body) is not None:
            return _spec('damage_modifier', 'damage_modifiers.apply（damage.damage_unit 钩子）',
                         {'kind': 'heavy_armor_vs_order', 'heavy_armor_reduces_order_damage': True},
                         sentence, '指令结算期间对拥有方单位的伤害按重甲扣减（下限 0）')
        match = VERSUS_QUALIFIED_RE.match(body)
        if match is not None:
            filt = parse_filter(match.group('versus'))
            if filt is None:
                return None
            value = int(match.group('n')) * (-1 if match.group('sign') == '-' else 1)
            return _spec('damage_modifier', 'passives.combat_damage（受害者自身被动 spec）',
                         {'template': 'unit_combat_damage_reduction',
                          'scope': 'self_combat', 'value': value,
                          'versus_types': list(filt.get('types') or ())}, sentence,
                         '对抗兵种限定：攻击者兵种不在 versus_types 时不减（不计总部）')
        match = VS_CAP_RE.match(body)
        if match is not None:
            return _spec('damage_modifier', 'passives.combat_damage（受害者自身被动 spec）',
                         {'template': 'unit_combat_damage_cap', 'scope': 'self_combat',
                          'cap': int(match.group('cap'))}, sentence,
                         '上限在倍率与减伤之后结算（所有者指令：先倍率→再减伤→最后上限）')
        match = HQ_REDUCTION_RE.match(body)
        if match is not None:
            return _spec('damage_modifier', 'passives.hq_damage（该方总部减伤）',
                         {'template': 'hq_damage_reduction', 'scope': 'hq',
                          'side': 'self', 'value': -int(match.group('n'))},
                         sentence, '来源必须是受伤方自己场上的单位')
        match = VERSUS_REDUCTION_RE.match(body)
        if match is not None:
            value = int(match.group('n')) * (-1 if match.group('sign') == '-' else 1)
            return _spec('damage_modifier', 'passives.combat_damage（受害者自身被动 spec）',
                         {'template': 'unit_combat_damage_reduction',
                          'scope': 'self_combat', 'value': value}, sentence)
    return None


# ── ⑤ 静态关键词授予 ─────────────────────────────────────────────────────
KEYWORD_GRANT_RE = re.compile(
    r'^(?:(?P<scope>所有|其他|全体|全部)\s*)?友方(?P<filter>[^，。；]{0,14}?)'
    r'具有\s*(?P<words>(?:[^，。；]{1,8}?)(?:\s*(?:和|、|与)\s*[^，。；]{1,8}?)*)\s*。?$')
_KEYWORD_SPLIT = re.compile(r'\s*(?:和|、|与)\s*')


def parse_keyword_grant(text):
    """⑤ 静态关键词授予 → auras 规格的 `keywords` 槽（消费者 `Combat.keywords`）。"""
    types_map = _type_words()
    for sentence in _sentences(text):
        body = _strip_shi(_strip_effect_prefix(sentence))
        match = KEYWORD_GRANT_RE.match(body)
        if match is None:
            continue
        if all(word in body for word in types_map):
            return None
        words = [word for word in _KEYWORD_SPLIT.split(match.group('words')) if word.strip()]
        attributes = []
        for word in words:
            attribute = _keyword_attr(word.strip())
            if attribute is None:
                break
            attributes.append(attribute)
        else:
            if not attributes:
                continue
            if not _others_explained(text, sentence):
                return None
            filt = parse_filter(match.group('filter'))
            if filt is None:
                return None
            spec = {'keywords': tuple(attributes)}
            spec.update(filt)
            spec['exclude_source'] = match.group('scope') == '其他'
            return _spec('keyword_grant',
                         'auras.board_auras 的 keywords 槽 → combat.Combat.keywords',
                         spec, sentence,
                         '数值型词条（+N 重甲的数量）不在 keywords 集合通道，需 pending 处理')
    return None


# ── 统一入口 ─────────────────────────────────────────────────────────────
_PARSERS = (('panel_aura', parse_panel_aura), ('cost', parse_cost),
            ('restriction', parse_restriction), ('damage_modifier', parse_damage_modifier),
            ('keyword_grant', parse_keyword_grant))


def parse(text, card_type=None):
    """牌文 → spec dict（带 `class`／`consumer`／`spec`）或 `None`（说不清）。

    `card_type` 只为将来按卡类型分流保留（当前五类都不需要它）。
    """
    stripped = (text or '').strip()
    if not stripped:
        return None
    for _cls, parser in _PARSERS:
        result = parser(stripped)
        if result is not None:
            return result
    return None


def recognized(text, card_type=None):
    """`card_rule_channels.recognized` 兼容形状（Lead 只加一行调用即可认账）。"""
    hit = parse(text, card_type)
    if hit is None:
        return None
    return {'channel': 'static_spec', 'class': hit['class'],
            'planner': hit['consumer'], 'spec': hit['spec'],
            'assumption': hit['assumption']}


def parse_all(text, card_type=None):
    """列出每一类各自的解析结果（诊断用；`parse` 取第一个命中）。"""
    out = []
    for cls, parser in _PARSERS:
        hit = parser((text or '').strip())
        if hit is not None:
            out.append(hit)
    return out
