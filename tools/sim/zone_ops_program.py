"""区操作族（P1）规划器：卡池/卡组/手牌/弃牌堆/阵线的取放与洗切 → **显式计划**。

本模块**只出规划，不接线**：把牌文逐子句翻成 `ZonePlan`（operations ＋ 每条的区、方向、
数量、限定词、落点、绑定），未建模的部分写成显式 `blockers`，由调用方（Lead）决定接线或登记口径。
**判不出来一律 None 并给原因**：`plan_zone_ops(text) -> None` 时用
`plan_zone_ops_detailed(text) -> (None, reason)` 取具体分类。

复用（全部只读导入，不改任何既有文件）：
  · `effects_generate._parse_filter` / `FACTION_WORDS` / `TYPE_WORDS` —— 既有筛选口径（单一真源）；
    本模块只在其上加一层**已闭合的合取扩展**（"英国或美国轰炸机"＝阵营并集×同一兵种；
    "中型或重型坦克"＝已登记 size 词），其余仍拒绝。
  · `effects_hand._count_value` —— 数量词（1／一／二／两／三）。
  · `effect_lang.compile_all` —— 「移至前线」等区变更是否已有可复用形状（判"只差模板"还是"只差原语"）。

纪律：
  · **任一句不可判定 → 整条 None**（不半编译、不近似）。
  · 无卡池字段的筛选词（海军／特种／精英／主国／流亡／研发／构筑之外的）一律拒绝；
    本项目 `tools/mvp/derive.py` 已写明「海军所属不能仅凭扩展包名推断」，
    `effects_generate.py` 第 5 条同口径。
  · 「抽 1 张步兵，坦克，炮兵和战斗机」**不是并集**：它是"每类各抽 1 张"的复合抽取，
    逐项语义未建模 → 整条拒绝（不许当并集执行）。

区操作种类（`ZoneOp.op`）：
  · `draw`       卡组 → 手：`抽 N 张<限定>`
  · `develop`    卡池 → 手：`开发 N 张<限定>`（开发＝官方"随机 3 张选 1"，需 `choice`）
  · `add_to`     卡池 → 手/支援阵线：`随机将 N 张<限定>加入手牌/支援阵线`
  · `select_from`卡组顶 → 手（其余置底）：`从卡组顶 N 张中选择 1 张…`
  · `move`       阵线 → 阵线：`移至前线`（现有形状见 `effect_lang.compile_all`，本模块只声明需求）

接线落点（只读 grep 得到，详见 `artifacts/sim/zone-ops-family-20261008/inventory.json`）：
  `effects_generate.py:95 _parse_filter`／`:239 @pattern('draw_filtered')`／`:297 @pattern('develop_named')`、
  `events_hand` 的 `effects_hand.py:448 @pattern('select_from_deck_top')`、
  区变更写点 `movement.py:70 Movement.move`／`actions.py:278 move_zone`、
  抽牌通知 `event_hooks.py:194 notify_draw`。
**注意**：`effect_registry.discover()` 只自动 import `effects_*.py`；本模块按任务写域定名
`zone_ops_program.py`，因此**不会被自动发现**——接线时需由 `effects_zone_ops.py` 之类的层模块调用它，
或由 Lead 决定改名（属于接线决策，不在本模块内擅自处理）。
"""
from dataclasses import dataclass, field
import re

try:                       # 直接跑（python -X utf8 tools/sim/test_sim_zone_ops_program.py）
    import effect_lang
    import effects_generate
    import effects_hand
except ImportError:        # 包内导入
    from . import effect_lang
    from . import effects_generate
    from . import effects_hand


# ── 区常量（与 facts 同名，字符串值保持一致；不 import 以避免层间耦合）──────
ZONE_DECK = 'deck'
ZONE_HAND = 'hand'
ZONE_SUPPORT = 'support'
ZONE_FRONTLINE = 'frontline'
ZONE_POOL = 'pool'          # 卡池（开发/随机生成的来源，不在 zone 枚举里）
ZONE_DISCARD = 'discard'

# ── 已登记 size 词（"中型或重型坦克"用）；来源＝卡池没有该字段 → 只能按**卡池实测**登记。──
# 为空＝没有证据 → 相关写法一律拒绝。登记后仍需走 `_pool_size` 的实测校验（见 `size_supported`）。
SIZE_WORDS = {}             # 例：{'重型': 'heavy'} —— 未取得卡池字段依据前保持空

# 无依据筛选词（卡池无字段）：命中即拒绝，并如实写进原因。
# 注意「山地／重甲」**不列入**：它们是 `keywords.KEYWORD_NAMES` 已登记的词条，不在本模块越权裁定。
NO_BASIS_WORDS = ('海军', '特种', '精英', '主国', '流亡', '研发', '构筑之外')
# 隐藏信息/身份类：区操作规划器不碰（复制／收缴／转换）。
OPAQUE_WORDS = ('复制', '收缴', '转换', '算作', '视为')
# 条件/时域从句头：不是区操作本身，本层不接。
CONDITION_HEADS = ('若', '如果', '当', '若是', '下个', '直到', '在第四回合', '本回合')
# 区变更写点缺少的统一原语（按名报告，便于接线时定位）。
_ZONE_PRIMITIVE_NAMES = {
    'move_frontline': '把场上单位移到前线（movement.py:70 Movement.move）',
    'remove_from_board': '把场上单位移出战场（actions.py:278 move_zone／leave_board）',
    'return_to_board': '把弃牌堆/场外实例返回战场（无写点：需区变更统一入口）',
    'discard_from_hand': '指定手牌弃掉（deck.py:91 只有回合结束弃牌）',
}

_PREFIXES = ('部署：', '亡计：', '指令：', '战吼：')
_CLAUSE_SPLIT_RE = re.compile(r'[。；]')
_QUOTED_NAME_RE = re.compile(r'[“"]([^”"]+)[”"]')
_DEV_NAMED_RE = re.compile(r'^从(?P<names>(?:[“"][^”"]+[”"](?:、|和)?)+)中开发 *(?P<count>\d+) *张$')
_DEV_RE = re.compile(r'^开发 *(?P<count>\d+) *张 *(?P<filter>.+)$')
_GEN_RE = re.compile(r'^(?:随机)?将\s*(?:上\s*)?(?P<count>\d+)\s*(?:张|个)\s*(?P<filter>.+?)'
                     r'加入(?P<dest>手牌|手中|支援阵线)$')
_DRAW_RE = re.compile(r'^抽 *(?P<count>\d+) *张 *(?P<filter>.+)$')
_SELECT_TOP_RE = re.compile(r'^从(?:本方)?(?:卡组顶|牌库顶)\s*(?P<count>\d+)\s*(?:张|个)'
                            r'(?P<filter>[^，,。]*?)中?选择\s*(?P<pick>\d+)\s*张'
                            r'(?P<rest>.*)$')
# 卡组顶选择的后果（与 effects_hand._STEAL_TOP_CONSEQUENCE_RE 同形，只读复刻其形状文本）
_STEAL_TOP_RE = re.compile(r'^并抽取，将其余 *(\d+) *张置于卡组底\s*。?\s*$')
_MOVE_FRONT_RE = re.compile(r'^移至前线$')
_REMOVE_RE = re.compile(r'^移除 *(?P<count>\d+) *个单位$')
_RETURN_BOARD_RE = re.compile(r'^将其返回战场$')
_DISCARD_RE = re.compile(r'^(?:回合结束时)?弃掉$|^弃 *(?P<count>\d+) *张牌$')
_REPEAT_COUNT_RE = re.compile(r'第 *[一二三四五六七八九十\d]+ *次')
_COUNT_WORDS = ('一', '二', '两', '三')


@dataclass(frozen=True)
class ZoneFilter:
    """限定词（与 `effects_generate._parse_filter` 的 spec 同键；扩展项为 factions／sizes）。"""
    faction: str = None
    factions: tuple = None
    types: tuple = None
    cost_le: int = None
    cost_eq: int = None

    def as_spec(self):
        """转成 `effects_generate` 的 spec 键（接线时可原样喂 `_card_matches`）。"""
        return {'faction': self.faction, 'types': self.types,
                'cost_le': self.cost_le, 'cost_eq': self.cost_eq}

    def describe(self):
        parts = []
        if self.factions:
            parts.append('/'.join(self.factions))
        elif self.faction:
            parts.append(self.faction)
        if self.types:
            parts.append('/'.join(self.types))
        if self.cost_le is not None:
            parts.append('cost<=%d' % self.cost_le)
        if self.cost_eq is not None:
            parts.append('cost==%d' % self.cost_eq)
        return ' '.join(parts)


@dataclass(frozen=True)
class ZoneOp:
    """一条区操作。`kind` 决定哪些字段有意义；无依据的字段保持 None。"""
    op: str                  # draw｜develop｜add_to｜select_from｜move
    clause: str              # 该操作对应的牌文子句原文
    source_zone: str         # deck｜pool｜deck_top｜board
    dest_zone: str           # hand｜support｜frontline｜discard｜board
    count: int = None
    filter: ZoneFilter = None
    filter_raw: str = ''
    placement: str = None    # top｜bottom｜any（落点/顺序）
    binding: str = None      # self｜actor｜played_card（作用对象）
    choice_required: bool = False
    primitive: str = None    # 需要接线方提供的既有原语名（有则说明"只差接线"）
    template: str = None     # 已有可复用模板名（如 draw_filtered／develop_named）
    note: str = ''


@dataclass(frozen=True)
class Blocker:
    """本层**不接**的那部分：写明缺什么（不是错误，是如实口径）。"""
    clause: str
    kind: str                # 见 REFUSALS
    needs: str


@dataclass(frozen=True)
class ZonePlan:
    text: str
    operations: tuple        # (ZoneOp, ...)
    blockers: tuple = ()     # (Blocker, ...)
    conditions: tuple = ()
    notes: tuple = field(default=())

    @property
    def wireable(self):
        """全是既有模板、无阻塞 → 只写接线即可（判据可核，不代表已接线）。"""
        return not self.blockers and all(op.template for op in self.operations)


REFUSALS = {
    'compound_draw': '「抽 N 张<复数限定>」＝每类各抽 N 张，逐项语义未建模（不许当并集）',
    'filter_no_basis': '限定词在卡池里没有对应字段（海军/特种/精英/主国/流亡/研发/构筑之外的…）',
    'opaque_filter': '限定词需要身份/隐藏信息语义（复制/收缴/转换/算作…）',
    'zone_primitive_missing': '区变更写点没有该原语（移至前线/移出战场/返回战场/指定弃牌）',
    'scope_not_modeled': '作用域/触发头未建模（本回合…部署时／在第四回合抽取／本单位在前线时…）',
    'removal_delayed_return': '「移除…下个友方回合…返回战场」/「将上 N 个被消灭的…」需要延迟层与弃牌堆来源模型（未建模）',
    'discard_timing': '「回合结束时弃掉」的弃牌时机与手牌上限弃牌层未建模',
    'card_op_not_zone': '卡牌数值/费用操作（花费/攻击力…），不属于区操作族',
    'other_clause_unmapped': '子句不属于本层任何已登记区操作',
    'empty_text': '空牌文',
}


# ── 限定词解析：既有口径 ＋ 已闭合的合取扩展 ──────────────────────────
_CONJ_RE = {
    '或': re.compile(r'^(?P<left>.+?)或(?P<right>.+)$'),
    '和': re.compile(r'^(?P<left>.+?)和(?P<right>.+)$'),
    '、': re.compile(r'^(?P<left>.+?)、(?P<right>.+)$'),
}


def _split_conjunction(text, separator):
    """按指定连接词拆成 (A, B)；`separator=None` 或匹配不到时返回 (text, None)。"""
    if separator is None:
        return (text or '').strip(), None
    match = _CONJ_RE[separator].match((text or '').strip())
    if not match:
        return (text or '').strip(), None
    return match.group('left').strip(), match.group('right').strip()


# 「判不出来」的哨兵：`ZoneFilter()`（全 None）代表**合法的"任意牌"**，不能用 None 兼作失败值，
# 否则「抽 1 张牌」「花费为 1 的单位」这类会被误判成"无依据"。这是实测抓到的分类错误。
_UNSUPPORTED = object()


def _try_parse(raw, separator=None):
    """单次解析（内层）；判不出来返回 `_UNSUPPORTED`（注意不是 None——None 是"任意牌"）。"""
    text = (raw or '').strip()
    if not text or text in ('牌', '卡牌', '单位'):
        return ZoneFilter()
    if any(word in text for word in NO_BASIS_WORDS):
        return _UNSUPPORTED
    if any(word in text for word in OPAQUE_WORDS):
        return _UNSUPPORTED
    if _QUOTED_NAME_RE.search(text):
        return _UNSUPPORTED
    # 整词解析（separator=None）时，词里不允许残留连接词：'英国或轰炸机' 的「或」若被
    # 非贪婪式吃掉会错判成"英国"，必须拒绝（真实牌文的合取走 separator 分支）。
    if separator is None and re.search(r'[或和、]', text):
        return _UNSUPPORTED
    cost_le = cost_eq = None
    # 两种写法：'花费为 N 的<限定>' 与 '花费为 N'（无限定）。**必须并列写**——把「的」写成
    # 可选的 `的?` 时正则会在 `\s*` 处回退，把 rest 变成 '单位'（实测踩过）。
    match = re.match(r'^花费\s*(不大于|不小于|为|等于)\s*(\d+)(?:\s*的\s*(.*))?$', text)
    if match:
        kind, value = match.group(1), int(match.group(2))
        text = (match.group(3) or '').strip()
        if kind == '不大于':
            cost_le = value
        elif kind in ('为', '等于'):
            cost_eq = value
        else:                      # 不小于：本族没有对应字段口径，拒绝
            return _UNSUPPORTED
    if not text:
        return ZoneFilter(cost_le=cost_le, cost_eq=cost_eq)
    left, right = _split_conjunction(text, separator)
    if right is not None and not right.strip():
        right = None                     # 连接词后为空 → 不是合取
    left_faction, left_types = _single_token(left)
    if left_faction is None and left_types is None:
        return _UNSUPPORTED
    left_faction = left_faction or None          # 类别词返回 ()，归一化成 None（不限阵营）
    if right is None:
        # 纯阵营／纯兵种／类别词（types==() 表示不限兵种 → 归一化成 None）
        return ZoneFilter(faction=left_faction, types=left_types or None,
                          cost_le=cost_le, cost_eq=cost_eq)
    right_faction, right_types = _single_token(right)
    if right_faction is None and right_types is None:
        return _UNSUPPORTED
    # 合取（只收两种已闭合写法，其余一律拒绝）：
    #   ① 两侧都不带兵种 → 阵营并集：'英国或美国单位'
    #   ② 一侧纯阵营 + 另一侧"阵营+兵种" → 并集阵营套用该兵种：
    #      '英国或美国轰炸机'（＝英国轰炸机或美国轰炸机 的简写）
    # 其余（'英国或轰炸机'、兵种不同、缺阵营）一律拒绝，不猜。
    left_bare_faction = left_faction is not None and not left_types
    right_bare_faction = right_faction is not None and not right_types
    if left_bare_faction and right_bare_faction:
        # '英国或美国单位' / '英国或美国'
        return ZoneFilter(factions=(left_faction, right_faction), types=None,
                          cost_le=cost_le, cost_eq=cost_eq)
    if left_bare_faction and right_types:
        # '英国或美国轰炸机'（＝英国轰炸机或美国轰炸机 的简写）；右侧必须自带阵营
        if not right_faction:
            return _UNSUPPORTED            # '英国或轰炸机' → 语义不闭合
        return ZoneFilter(factions=(left_faction, right_faction), types=right_types,
                          cost_le=cost_le, cost_eq=cost_eq)
    if right_bare_faction and left_types:
        if not left_faction:
            return _UNSUPPORTED
        return ZoneFilter(factions=(left_faction, right_faction), types=left_types,
                          cost_le=cost_le, cost_eq=cost_eq)
    if left_types and right_types and left_faction and right_faction \
            and set(left_types) == set(right_types):
        return ZoneFilter(factions=(left_faction, right_faction), types=left_types,
                          cost_le=cost_le, cost_eq=cost_eq)
    # 一侧阵营一侧兵种而另一侧**没有阵营**（'英国或轰炸机'）、兵种不同、缺阵营 → 拒绝，不猜。
    return _UNSUPPORTED


def parse_filter(raw):
    """限定词 → `ZoneFilter`；判不出来返回 None（调用方据此整条拒绝）。

    支持（全部有依据）：空（无筛选）／「牌」「卡牌」「单位」；花费（不大于 N／为 N）＋可选限定；
    单个阵营；单个兵种；阵营＋兵种（"德国反制"）；阵营并集×同一兵种（"英国或美国轰炸机"）；
    阵营并集（"英国或美国单位"）。其余（"海军牌"／"特种单位"／"主国空军"／"构筑之外的牌"／
    "中型或重型坦克"／"步兵或坦克"／"英国或轰炸机"…）返回 None。
    """
    # 先按**整词**解析（不拆连接词），否则 '英国或美国轰炸机' 会被先按「和」拆开而误判。
    direct = _try_parse(raw, None)
    if direct is not _UNSUPPORTED:
        return direct
    for separator in ('或', '和', '、'):
        spec = _try_parse(raw, separator)
        if spec is not _UNSUPPORTED:
            return spec
    return None


def _strip_suffix(text):
    for suffix in ('单位', '牌'):
        if text.endswith(suffix) and len(text) > len(suffix):
            return text[:-len(suffix)].strip()
        if text == suffix:
            return ''
    return text


def _single_token(raw):
    """单个词 → (faction|None, types|None)；认不出返回 (None, None)。只读共享词表。

    「单位」「牌」这类**类别词**表示"不限兵种"，返回 `((), None)` 而不是 (None, None)——
    否则在剥离「花费为 N 的」之后，`单位` 会被当成"认不出"（实测踩过）。
    """
    text = (raw or '').strip()
    if text in ('单位', '牌', '卡牌'):
        return (), None
    stripped = _strip_suffix(text)
    if not stripped:
        return None, None
    if text in effects_generate.FACTION_WORDS:
        return effects_generate.FACTION_WORDS[text], None
    text = stripped
    faction = None
    for word in sorted(effects_generate.FACTION_WORDS, key=len, reverse=True):
        if text.startswith(word):
            faction = effects_generate.FACTION_WORDS[word]
            text = text[len(word):]
            break
    types = None
    if text:
        for word in sorted(effects_generate.TYPE_WORDS, key=len, reverse=True):
            if text == word:
                types = effects_generate.TYPE_WORDS[word]
                text = ''
                break
        if types is None:
            return None, None
    if faction is None and types is None:
        return None, None
    return faction, types


def filter_supported(raw):
    """公开判据：该限定词能不能判（供测试与逐卡清单直接引用）。"""
    return parse_filter(raw) is not None


def _looks_like_filter_list(fragment):
    """判断被逗号切开的碎片是不是「限定词清单」的一部分（用于 compound_draw 分类）。"""
    text = _strip_suffix((fragment or '').strip())
    if not text:
        return False
    if _split_conjunction(text, '或')[1] is not None:
        return True
    return _single_token(text) != (None, None)


def _strip_prefix(clause):
    text = (clause or '').strip()
    for prefix in _PREFIXES:
        if text.startswith(prefix):
            return text[len(prefix):].strip()
    return text


# ── 各子句解析 ──────────────────────────────────────────────────────
def _op_from_clause(clause):
    """一个子句 → (op|None, blocker|None)。"""
    text = _strip_prefix(clause)
    if not text:
        return None, None
    # 复活/回收类（「将上 1 个被消灭的友方陆军加入支援阵线」）：来源是**弃牌堆/场外实例**，
    # 不是卡池随机生成——"上 1 个被消灭的"指向历史实例，本层没有该来源模型 → 拒绝。
    if '被消灭的' in text or re.match(r'^将\s*上\s*\d+', text):
        return None, Blocker(clause, 'removal_delayed_return',
                             '来源是"上 N 个被消灭的…"（历史实例/弃牌堆），本层没有该来源模型')
    dev_named = _DEV_NAMED_RE.match(text)
    if dev_named:
        names = [n.strip() for n in _QUOTED_NAME_RE.findall(dev_named.group('names'))]
        count = int(dev_named.group('count'))
        if len(names) < 2 or count != 1:
            return None, Blocker(clause, 'other_clause_unmapped',
                                 '具名开发池需要 ≥2 个卡名且 count=1（effects_generate.develop_named 同口径）')
        return ZoneOp('develop', clause, ZONE_POOL, ZONE_HAND, count=1,
                      filter_raw='、'.join(names), choice_required=True,
                      template='develop_named', note='具名池：' + '、'.join(names)), None
    dev = _DEV_RE.match(text)
    if dev:
        count = int(dev.group('count'))
        raw_filter = dev.group('filter')
        spec = parse_filter(raw_filter)
        if spec is None:
            kind = ('opaque_filter' if any(w in raw_filter for w in OPAQUE_WORDS)
                    else 'filter_no_basis')
            return None, Blocker(clause, kind, '限定词「%s」判不出来' % raw_filter)
        # 按类别开发（"开发 1 张德国反制"）：**没有**既有消费者——`develop_named` 只吃引号具名池
        # （`_DEVELOP_NAMED_RE` 要求 ≥2 个卡名）。池要来自卡池筛选，属新层模块的活。
        note = ('按类别开发需新层模块提供候选池与 choice（既有 develop_named 只吃具名池）；'
                '池口径应复用 effects_generate._parse_filter 或本层筛选器')
        if count != 1:
            note = '「开发 N 张」(N=%d) 的次序与去重未说明；' % count + note
        return ZoneOp('develop', clause, ZONE_POOL, ZONE_HAND, count=count,
                      filter=spec, filter_raw=raw_filter, choice_required=True,
                      template=None, note=note), \
            (Blocker(clause, 'other_clause_unmapped', note) if count != 1 else None)
    gen = _GEN_RE.match(text)
    if gen:
        count = int(gen.group('count'))
        raw_filter = gen.group('filter')
        spec = parse_filter(raw_filter)
        if spec is None:
            return None, Blocker(clause, 'filter_no_basis',
                                 '限定词「%s」判不出来' % raw_filter)
        dest = ZONE_SUPPORT if gen.group('dest') == '支援阵线' else ZONE_HAND
        return ZoneOp('add_to', clause, ZONE_POOL, dest, count=count, filter=spec,
                      filter_raw=raw_filter, placement='any',
                      template=('random_add_to_support' if dest == ZONE_SUPPORT
                                else 'random_add_to_hand')), None
    draw = _DRAW_RE.match(text)
    if draw:
        count = int(draw.group('count'))
        raw_filter = draw.group('filter')
        spec = parse_filter(raw_filter)
        if spec is None:
            # 先判"无依据词"，再判"逐项清单"（顺序影响原因分类，不影响拒绝本身）
            if any(word in raw_filter for word in NO_BASIS_WORDS) or any(
                    word in raw_filter for word in OPAQUE_WORDS):
                return None, Blocker(clause, 'filter_no_basis',
                                     '限定词「%s」在卡池里没有对应字段' % raw_filter)
            if raw_filter not in ('牌', '卡牌') and any(
                    _looks_like_filter_list(fragment)
                    for fragment in re.split(r'[，,]', raw_filter)[1:]):
                return None, Blocker(clause, 'compound_draw',
                                     '「%s」是逐项清单（每类各抽），逐项语义未建模' % raw_filter)
            if raw_filter.count('和') and _looks_like_filter_list(
                    raw_filter.split('和', 1)[-1]):
                return None, Blocker(clause, 'compound_draw',
                                     '「%s」是逐项清单（每类各抽），逐项语义未建模' % raw_filter)
            return None, Blocker(clause, 'filter_no_basis',
                                 '限定词「%s」判不出来' % raw_filter)
        return ZoneOp('draw', clause, ZONE_DECK, ZONE_HAND, count=count, filter=spec,
                      filter_raw=raw_filter, placement='any', template='draw_filtered'), None
    select_top = _SELECT_TOP_RE.match(text)
    if select_top:
        if int(select_top.group('pick')) != 1:
            return None, Blocker(clause, 'other_clause_unmapped', '卡组顶只支持选 1 张')
        raw_filter = (select_top.group('filter') or '').strip()
        if raw_filter and parse_filter(raw_filter) is None:
            return None, Blocker(clause, 'filter_no_basis',
                                 '卡组顶限定词「%s」判不出来' % raw_filter)
        rest = select_top.group('rest').strip().lstrip('，。；')
        if not _STEAL_TOP_RE.match(rest):
            return None, Blocker(clause, 'other_clause_unmapped',
                                 '卡组顶选择的后果（%s）不在既有形状内' % (rest or '空'))
        return ZoneOp('select_from', clause, 'deck_top', ZONE_HAND,
                      count=int(select_top.group('count')),
                      filter=parse_filter(raw_filter) if raw_filter else None,
                      filter_raw=raw_filter, placement='rest_to_bottom', choice_required=True,
                      template='select_from_deck_top'), None
    if _MOVE_FRONT_RE.match(text):
        # 2026-10-16（tier A 第二切片）：`effects_zone_move` 落地了真实模板，优先用**实际模板名**
        # （`move_self_to_frontline`／`move_target_to_frontline`），不再只是 canonical 标签。
        names = [item.get('name') for item in (effect_lang.compile_all(text + '。') or []) if item.get('name')]
        template = names[0] if names else ('move_frontline' if _has_body_shape(text) else None)
        return ZoneOp('move', clause, 'board', ZONE_FRONTLINE, count=1, binding='self',
                      primitive='move_frontline', template=template,
                      note=('已有可复用模板：%s' % template if template
                            else '未接入 effect_lang 形状表：需新模板（落点 effects_zone_ops.py '
                                 '+ movement.py:70 Movement.move）')), None
    remove = _REMOVE_RE.match(text)
    if remove:
        return None, Blocker(clause, 'zone_primitive_missing',
                             _ZONE_PRIMITIVE_NAMES['remove_from_board'])
    if _DISCARD_RE.match(text):
        return None, Blocker(clause, 'discard_timing',
                             '弃牌时机／弃哪张未建模（deck.py:91 只有回合结束弃牌）')
    if _RETURN_BOARD_RE.match(text) or '返回战场' in clause:
        return None, Blocker(clause, 'removal_delayed_return',
                             '「返回战场」需要延迟效果层与区变更统一写点')
    if _REPEAT_COUNT_RE.search(text) or '第三次后' in clause:
        return None, Blocker(clause, 'other_clause_unmapped',
                             '「第 N 次后」计数层未建模')
    if any(word in text for word in ('进入战场', '被消灭')):
        return None, Blocker(clause, 'other_clause_unmapped',
                             '该子句不是本层已登记的区操作（战场进入/被消灭的区变更写点未收敛）')
    if any(word in text for word in ('花费', '攻击力', '防御力', '行动花费', '行动')):
        return None, Blocker(clause, 'card_op_not_zone',
                             '这是卡牌数值/费用操作，不属于区操作族')
    return None, Blocker(clause, 'other_clause_unmapped',
                         '子句不属于本层任何已登记区操作')


def _has_body_shape(text):
    """「移至前线」是不是已在 `event_program.BODY_SHAPES` 里（同口径的第二读数）。"""
    try:
        import event_program
    except ImportError:                       # pragma: no cover
        return False
    for _name, pattern, _binding in event_program.BODY_SHAPES:
        if pattern.fullmatch(text):
            return True
    return False


# ── 入口 ────────────────────────────────────────────────────────────
def plan_zone_ops_detailed(text):
    """带原因版本：返回 (ZonePlan|None, reason|None)。

    · 空文本 → (None, 'empty_text')
    · 至少一个已登记区操作 → (ZonePlan, None)；未建模的尾巴写成 `blockers`（写明缺什么）
    · **一个区操作都判不出** → (None, reason)（reason 是第一处 blocker 的 kind）
    """
    stripped = (text or '').replace('\r', '').strip()
    if not stripped:
        return None, 'empty_text'
    sentences = [s.strip() for s in _CLAUSE_SPLIT_RE.split(stripped) if s.strip()]
    operations, blockers, conditions = [], [], []
    for sentence in sentences:
        op, blocker = _op_from_clause(sentence)
        if op is not None:
            operations.append(op)
            if blocker is not None:
                # 同一子句既有计划又写明缺什么（如「开发 N 张」N>1）：两处都登记
                blockers.append(blocker)
            continue
        if blocker is not None:
            blockers.append(blocker)
            continue
        # 逗号级复查：以逗号拆开，看前半是不是**已登记的区操作**（如「移除 1 个单位，…」）
        fragments = [f.strip() for f in sentence.split('，') if f.strip()]
        if len(fragments) > 1:
            first_pass = []
            for index, fragment in enumerate(fragments):
                sub_op, sub_blocker = _op_from_clause(fragment)
                if sub_op is not None:
                    first_pass.append((index, sub_op))
                elif sub_blocker is not None:
                    first_pass.append((index, sub_blocker))
            if first_pass:
                for index, item in first_pass:
                    if isinstance(item, ZoneOp):
                        if index + 1 < len(fragments) and \
                                any(word in '，'.join(fragments[index + 1:])
                                    for word in ('返回战场', '返回手中', '返回手牌')):
                            blockers.append(Blocker(sentence, 'removal_delayed_return',
                                                    '「%s」后还有延迟返回从句，延迟层未建模'
                                                    % fragments[index]))
                        else:
                            operations.append(item)
                    else:
                        blockers.append(item)
                continue
        if _looks_like_scope(fragments[0] if fragments else sentence):
            conditions.append(sentence)
            continue
        blockers.append(Blocker(sentence, 'other_clause_unmapped',
                                '子句不属于本层任何已登记区操作'))
    if not operations:
        if blockers:
            return None, blockers[0].kind
        return None, 'other_clause_unmapped'
    return ZonePlan(stripped, tuple(operations), tuple(blockers), tuple(conditions)), None


def _looks_like_scope(fragment):
    text = (fragment or '').strip()
    return any(text.startswith(head) for head in CONDITION_HEADS) or text.endswith('时')


def plan_zone_ops(text):
    """牌文 → `ZonePlan`；判不出来返回 None（用 `plan_zone_ops_detailed` 取原因）。"""
    plan, _ = plan_zone_ops_detailed(text)
    return plan


def describe():
    """给回执／清单用的自述。"""
    return {
        'module': 'zone_ops_program',
        'ops': ['draw', 'develop', 'add_to', 'select_from', 'move'],
        'reused': ['effects_generate._parse_filter（口径单一真源，本层只加已闭合的合取扩展）',
                   'effects_generate.FACTION_WORDS/TYPE_WORDS', 'effects_hand._count_value',
                   'effect_lang.compile_all（判"只差模板"还是"只差原语"）'],
        'refuses': dict(REFUSALS),
        'no_basis_words': list(NO_BASIS_WORDS),
        'note': '本模块不会被 effect_registry 自动发现（只认 effects_*.py）——接线需经层模块调用或改名。'
                '只读导入既有模块，不修改任何既有文件。',
    }
