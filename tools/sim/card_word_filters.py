"""筛选词判定器（通道级）：`matches_word(facts, inst, word) -> True/False/None` 单一入口。

**为什么需要它**：族批里成批的卡因为「筛选词判不出来」被如实拒绝（`海军`／`流亡`／`特种`／`老兵`…）。
这些词其实**大多有裁定依据**（所有者 2026-10-08 的 32 条裁定 `artifacts/sim/owner-rulings-20261008/
rulings.json`），只是判定逻辑散落在各层里。本模块把它们收成**唯一入口**，并逐词写明依据；
依据不足的词一律返回 `None`（调用方据此拒绝，**不得猜**）。

## 逐词依据（裁定编号／卡池字段）

  · `精英` → 卡池原始记录 `rarity == 'Elite'`（**R21**「精英就是卡牌稀有度的精英」；
    `facts.get()` 的精简行没有 `rarity`，必须读 `facts.catalog.cards`）。
  · `海军` → 卡名**前缀** ∈ `{IJN,HMS,KM,USS,RM,ORP}` 且排除 `hms_talbot`（**R22** 原话；
    常量直接复用 `effect_lang.NAVY_NAME_PREFIXES`／`NAVY_EXCLUDED_CARD`，不自建名单）。
  · `流亡` → 卡池原始记录 `exile` 非空（**R23**「流亡是指带流亡词条的单位」；实测 16 张）。
  · `特种` → 卡号 ∈ `effect_lang.SPECIAL_UNIT_IDS`（**R26** 显式名单＋**R29** 的 A 项裁决；
    常量复用，不重抄名单）。
  · `突击队` → `SPECIAL_UNIT_IDS` 里以 `_commando` 结尾的 6 张（**R26** 括注「以及所有英国突击队
    （第 9／1／43／46／10／3 突击队）」——名单本身来自裁定，本模块只做同源子集切分）。
  · `老兵` → 原始属性里含 `VeteranOf:<本体>` 词条（**R15**「以卡池属性 BecomesVeteran／VeteranOf
    为评审依据」；与 `effect_lang` 里 `veteran` 限定词的判据逐字同口径）。
  · 词条类（`闪击`／`烟幕`／`守护`／`伏击`／`山地`／`隐蔽`／`冲击`／`狂热`／`重甲`／`钳击`／`隐秘`／
    `动员`／`协力`／`打捞`）→ **委托 `keywords.has_word`**（`keywords.KEYWORD_NAMES`＝官方词条
    中文名 → 卡池属性键的既有译名表；`重甲` 按 `heavyArmorN` 前缀，其余按属性键全等）。
    判定口径是**实例级** `facts.effective_attributes(inst)`＝卡面自带 ∪ 效果授予 − 已被移除。
    **注意**：`动员`／`协力`／`打捞` 三个词条的**效果语义**在 `keywords.UNRESOLVED` 里仍未建模；
    本模块只回答"该实例是否带此词条"（`attributes` 字段能判），调用方若要结算其效果仍需该词条语义。
  · `主国` → **R24**「主国就是当前构筑的主国」＝**构筑级**属性，不是卡牌字段 ⇒ 只有调用方给出
    上下文（`context={'main_nation': 'USA'}`）时才判定（比较该卡 `faction`）；缺上下文返回 `None`。

## 依据不足（一律 `None`，逐条写明缺什么）

  · `研发`：卡池没有 `research` 字段／前缀规则／名单，也没有相关裁定 ⇒ 判不出；
  · `明牌`：是**可见性状态**（`randomness.visible_hand` 的读数），不是卡牌字段 ⇒ 需要区/可见性上下文；
  · `构筑之外的`：卡池无对应字段（`collectible=false` 是否等价**未核实**）⇒ 判不出；
  · `相近`（如「花费相近的英国空军」）：裁定与规则都没给阈值口径 ⇒ 判不出。
  · 其它未登记词：一律 `None`（**未知词绝不返回 False**——那会把"判不出"伪装成"不匹配"）。

## 接口

  · `matches_word(facts, inst, word, context=None)` — 单一入口；`inst` 可以是实例或卡号字符串；
    返回 `True`／`False`／`None`（判不出）。
  · `matches_any(...)`／`matches_all(...)` — 多词组合的便利封装：任一为 `None` 且没有决定性结果时
    返回 `None`（拒绝优先，不近似）。
  · `word_basis(word)`／`RESOLVED`／`CONTEXT_DEPENDENT`／`UNRESOLVED`／`describe()` — 依据与清单。
  · 本模块**只读**（不改任何状态），不 import `random`，可被任一族层/通道复用。
"""
import effect_lang
import keywords

# ── 词 → 依据（可解析的词；值＝依据文本）────────────────────────────────────
RESOLVED = {
    '精英': 'R21：卡池原始记录 rarity == Elite',
    '海军': 'R22：卡名前缀 ∈ {IJN,HMS,KM,USS,RM,ORP}，排除 hms_talbot',
    '流亡': 'R23：卡池原始记录 exile 非空',
    '特种': 'R26＋R29：卡号 ∈ effect_lang.SPECIAL_UNIT_IDS（17 张）',
    '突击队': 'R26 括注：SPECIAL_UNIT_IDS 中以 _commando 结尾的 6 张',
    '老兵': 'R15：原始属性含 VeteranOf:<本体> 词条',
    '闪击': 'keywords.KEYWORD_NAMES → 属性键 blitz（实例级 effective_attributes）',
    '烟幕': 'keywords.KEYWORD_NAMES → 属性键 smokescreen（实例级）',
    '守护': 'keywords.KEYWORD_NAMES → 属性键 guard（实例级）',
    '伏击': 'keywords.KEYWORD_NAMES → 属性键 ambush（实例级）',
    '山地': 'keywords.KEYWORD_NAMES → 属性键 alpine（实例级）',
    '隐蔽': 'keywords.KEYWORD_NAMES → 属性键 covert（实例级）',
    '冲击': 'keywords.KEYWORD_NAMES → 属性键 shock（实例级）',
    '狂热': 'keywords.KEYWORD_NAMES → 属性键 fury（实例级）',
    '重甲': 'keywords.KEYWORD_NAMES → 属性键 heavyArmor 前缀（heavyArmorN）',
    '钳击': 'keywords.KEYWORD_NAMES → 属性键 pincer（实例级）',
    '隐秘': 'keywords.KEYWORD_NAMES → 属性键 covert（实例级；与隐蔽同键）',
    '动员': 'keywords.KEYWORD_NAMES → 属性键 mobilize（实例级；**效果语义**未建模）',
    '协力': 'keywords.KEYWORD_NAMES → 属性键 bond（实例级；**效果语义**未建模）',
    '打捞': 'keywords.KEYWORD_NAMES → 属性键 salvage（实例级；**效果语义**未建模）',
}
# 缺上下文时 None、给了上下文才判定
CONTEXT_DEPENDENT = {
    '主国': ('R24：主国＝当前构筑的主国（构筑级属性，不是卡牌字段）⇒ 需 context='
             "{'main_nation': <faction>}；缺上下文返回 None"),
}
# 依据不足（逐词写明缺什么）
UNRESOLVED = {
    '研发': '卡池无 research 字段／前缀规则／裁定名单 ⇒ 判不出（缺所有者裁定或字段）',
    '明牌': '是可见性状态（randomness.visible_hand 的读数），不是卡牌字段 ⇒ 缺区/可见性上下文',
    '构筑之外的': '卡池无对应字段（collectible=false 是否等价未核实）⇒ 判不出',
    '相近': '「花费相近」没有阈值口径（裁定与规则均未给）⇒ 判不出',
}

REQUIRED_WORDS = ('精英', '海军', '流亡', '特种', '主国', '老兵', '山地', '守护', '隐蔽',
                  '冲击', '烟幕', '伏击', '闪击')

_PREFIXES = tuple(effect_lang.NAVY_NAME_PREFIXES)
_EXCLUDED_NAVY = effect_lang.NAVY_EXCLUDED_CARD
_SPECIAL_IDS = frozenset(effect_lang.SPECIAL_UNIT_IDS)
_COMMANDO_IDS = frozenset(cid for cid in _SPECIAL_IDS if cid.endswith('_commando'))


def _card_id(inst):
    """接受实例或卡号字符串；其它输入返回 None（调用方据此拒绝）。"""
    if inst is None:
        return None
    card_id = getattr(inst, 'card_id', None)
    if card_id is None and isinstance(inst, str):
        card_id = inst
    if not isinstance(card_id, str) or not card_id:
        return None
    return card_id


def _raw(facts, card_id):
    """卡池**原始记录**（`rarity`／`exile` 只在这里）；卡号不在池里返回 None。"""
    catalog = getattr(facts, 'catalog', None)
    cards = getattr(catalog, 'cards', None)
    if not isinstance(cards, dict) or card_id not in cards:
        return None
    return cards.get(card_id) or {}


def _name(facts, card_id):
    raw = _raw(facts, card_id)
    if raw is None:
        return None
    name = raw.get('name')
    if name:
        return name
    try:
        return (facts.get(card_id) or {}).get('name')
    except KeyError:
        return None


def _faction(facts, card_id):
    try:
        card = facts.get(card_id)
    except KeyError:
        return None
    return (card or {}).get('faction')


def _is_elite(facts, card_id):
    raw = _raw(facts, card_id)
    if raw is None:
        return None
    return (raw.get('rarity') or '') == 'Elite'


def _is_navy(facts, card_id):
    """**海军**（goal 轮 89，按所有者 2026-10-17 新裁定）：

    口径＝**牌名前缀含各国海军缩写**（`KM`／`USS`／`HMS`／`IJN`／`RM`／`ORP`／`HMAS`／`HMNZS`／`MN`，
    德国潜艇另用 `U-`）——判定集中在 `naval_rules.is_naval_card`，本函数只做委托；
    **不再**沿用 R22 对 `hms_talbot` 的排除（新裁定是纯前缀规则）。
    （"被授予算作海军"属**动态**口径，需 `gs` 上下文，走 `_is_navy_dynamic`。）
    """
    if _raw(facts, card_id) is None:
        return None
    import naval_rules
    return naval_rules.is_naval_card(facts, card_id)


def _is_navy_dynamic(gs, inst):
    """动态总判定（静态前缀 ∨ 已授予 ∨ 卡组顶被标成海军）；需要 `gs`。"""
    import naval_rules
    return naval_rules.is_naval_instance(gs, inst)


def _is_exile(facts, card_id):
    raw = _raw(facts, card_id)
    if raw is None:
        return None
    return bool(raw.get('exile'))


def _is_special(facts, card_id):
    if _raw(facts, card_id) is None:
        return None
    return card_id in _SPECIAL_IDS


def _is_commando(facts, card_id):
    if _raw(facts, card_id) is None:
        return None
    return card_id in _COMMANDO_IDS


def _is_veteran(facts, card_id):
    """R15：原始属性里有 `VeteranOf:<本体>` ⇒ 这是老兵（晋升）卡。

    与 `effect_lang` 里 `veteran` 限定词的判据**逐字同口径**（那里读同一份 `raw_attributes`）。
    """
    raw = _raw(facts, card_id)
    if raw is None:
        return None
    attributes = getattr(facts, 'raw_attributes', None)
    if attributes is None:
        attributes = {cid: list(card.get('attributes') or [])
                      for cid, card in facts.catalog.cards.items()}
    return any(str(a).startswith('VeteranOf:') for a in (attributes.get(card_id) or []))


_FIELD_JUDGES = {
    '精英': _is_elite,
    '海军': _is_navy,
    '流亡': _is_exile,
    '特种': _is_special,
    '突击队': _is_commando,
    '老兵': _is_veteran,
}


def _keyword_proxy(inst, card_id):
    """词条类判定要一个**实例**（`keywords.has_word` 读 `effective_attributes`）。

    调用方传卡号字符串时构造一个无修正的临时实例（判定＝卡面自带）；传实例时原样使用。
    """
    if getattr(inst, 'card_id', None) is not None:
        return inst
    import facts as facts_module
    return facts_module.Instance('%s#word_filter' % card_id, card_id, 'self')


def _is_keyword_word(word):
    """该词是否走 `keywords.KEYWORD_NAMES` 的词条通道（重甲/闪击/烟幕/守护/…）。"""
    return keywords.attribute_for_word(word) is not None


def word_basis(word):
    """该词的依据文本；未登记返回 None。"""
    text = (word or '').strip() if isinstance(word, str) else ''
    if text in RESOLVED:
        return RESOLVED[text]
    if text in CONTEXT_DEPENDENT:
        return CONTEXT_DEPENDENT[text]
    if text in UNRESOLVED:
        return UNRESOLVED[text]
    return None


def matches_word(facts, inst, word, context=None):
    """该实例是否命中该筛选词：`True`／`False`／**判不出＝`None`**。

    `inst` 可为实例或卡号字符串；`context` 目前只服务 `主国`（`{'main_nation': <faction>}`）。
    未知词、空词、卡号不在卡池、缺上下文 ⇒ 一律 `None`（调用方据此拒绝，不得当成 False）。
    """
    if not isinstance(word, str):
        return None
    text = word.strip()
    if not text:
        return None
    card_id = _card_id(inst)
    if card_id is None:
        return None
    if _raw(facts, card_id) is None:
        return None
    if text in CONTEXT_DEPENDENT:
        main_nation = None
        if isinstance(context, dict):
            main_nation = context.get('main_nation')
        if not isinstance(main_nation, str) or not main_nation:
            return None                     # R24：构筑级属性，缺上下文判不出
        faction = _faction(facts, card_id)
        if faction is None:
            return None
        return faction == main_nation
    judge = _FIELD_JUDGES.get(text)
    if judge is not None:
        # goal 轮 89：**海军**在给了 `gs` 时用**动态**口径（含"算作海军"的授予/卡组顶）
        if text == '海军' and isinstance(context, dict) and context.get('gs') is not None:
            return _is_navy_dynamic(context['gs'], inst)
        return judge(facts, card_id)
    if _is_keyword_word(text):
        # 词条类：**委托** keywords.has_word（实例级 effective_attributes；
        # 重甲按 heavyArmorN 前缀；认不出的词它会返回 None）
        return keywords.has_word(facts, _keyword_proxy(inst, card_id), text)
    return None                              # 未知词／依据不足的词：绝不返回 False


def matches_any(facts, inst, words, context=None):
    """任一命中即 `True`；全部确定不命中才 `False`；出现 `None` 且没有 `True` ⇒ `None`。"""
    outcome = False
    for word in words or ():
        value = matches_word(facts, inst, word, context)
        if value is None:
            outcome = None
        elif value:
            return True
    return outcome


def matches_all(facts, inst, words, context=None):
    """全部命中才 `True`；任一确定不命中即 `False`；否则 `None`。"""
    outcome = True
    for word in words or ():
        value = matches_word(facts, inst, word, context)
        if value is None:
            outcome = None
        elif not value:
            return False
    return outcome


def describe():
    """清单读数（供回执/报告）。"""
    return {'resolved': sorted(RESOLVED),
            'resolved_count': len(RESOLVED),
            'context_dependent': sorted(CONTEXT_DEPENDENT),
            'unresolved': sorted(UNRESOLVED),
            'required_words': list(REQUIRED_WORDS),
            'required_missing': [w for w in REQUIRED_WORDS
                                 if w not in RESOLVED and w not in CONTEXT_DEPENDENT],
            'attribute_words': sorted(w for w in _FIELD_JUDGES if w in keywords.KEYWORD_NAMES),
            'basis': dict(RESOLVED, **{k: v for k, v in CONTEXT_DEPENDENT.items()}),
            'unresolved_reasons': dict(UNRESOLVED)}
