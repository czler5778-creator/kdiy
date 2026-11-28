# -*- coding: utf-8 -*-
"""缩放依据族的**规划器**：把 S1（24 张）牌文的缩放依据翻成显式计划，判不出来一律 None＋原因。

## 本模块**不接线**、不注册模板

`tools/sim/scaling_program.py` 是**纯分析＋纯规划**模块：它**不**调用
`effect_registry.pattern`，因此不会往编译器里加第二条执行路径（测试里有断言：import 本模块
不改变 `effect_registry.PATTERNS` 的长度）。接线由 Lead 在共享文件里按本模块给出的
`steps`／`consumers` 做。

## 单一实现来源（不重写第二份词表／判定）

规划器**只**通过只读复用现有实现来解析依据：

  · 兵种／阵营过滤：`effect_lang._parse_unit_filter`（词表唯一来源）
  · 运行时过滤校验：`effect_lang._filter_ok`
  · 限定词（攻击力不小于 N／受伤／未受伤／守护／老兵／被抑制或被压制／花费不大于 N…）：
    `effect_lang._parse_qualifier` 与 `effect_lang._qualifier_ok`（判定唯一来源）
  · 战线常量的中文名：`effect_lang.ZONE_WORDS` → `facts.FRONTLINE`／`facts.SUPPORT`
  · 词条（"隐蔽"等）→ 卡池属性：`keywords.attribute_for_word`
  · "友方单位类型数" 的定义：`effect_lang.damage_scaled.run` 里那份集合推导
    （＝本方**场上**单位 `type` 的去重计数），本模块沿用同一读法。

取不到上述任一实现时，规划器**拒绝**（返回 None）而不是自己猜一份。

## 计数的阵营口径（沿用既有读法，不新增）

牌文没有阵营词时按**双方**计（与 `effect_lang.destroy_all_filtered` 的
`spec["side"] is None → sides=('self','opp')`、`effects_scaling.damage_all_by_action_cost`
的"所有单位＝双方"同口径）；"其他友方X"＝本方且排除来源自身。

## 已知口径缺口（如实记录，不在本模块偷偷绕开）

`effect_lang._qualifier_ok` 判定 `attack_min` 时调 `inst.current_stats(facts)`
（**不传 gs**），因此**不含** `auras.py` 的静态光环加成。110_panzergrenadier／m6 的
"攻击力不小于 4" 沿用这份口径 → 计划里记为 `assumption`，是否改为传 `gs`（一行）由 Lead 定。

## 输出

`plan(text)` → `ScalingPlan` 或 **None**（判不出来）；`evaluate(text)` 同时给出拒绝原因
（`Refusal`: kind／reason／needs）。`audit(...)` 把 S1 的 24 张跑成逐卡清单；
`python -X utf8 tools/sim/scaling_program.py --write` 落
`artifacts/sim/scaling-family-20261008/inventory.json` ＋ `README.md`。

跑（只看读数）：
    python -X utf8 tools/sim/scaling_program.py
测试：
    python -X utf8 tools/sim/test_sim_scaling_program.py
"""
import argparse
import datetime
import hashlib
import json
import pathlib
import re
import sys
from dataclasses import asdict, dataclass, field
from typing import Optional, Tuple

ROOT = pathlib.Path(__file__).resolve().parents[2]
SIM = ROOT / 'tools' / 'sim'
DEFAULT_CLUSTERS = ROOT / 'artifacts' / 'sim' / 'missing-template-clusters-2026-10-08' / 'cards.json'
DEFAULT_OUT = ROOT / 'artifacts' / 'sim' / 'scaling-family-20261008'

# S1 的 24 张（task-6 的族归属；作为期望集合，输入漂移时立刻失败）
S1_EXPECTED = (
    '110_panzergrenadier', '133rd_ironman', '78th_steel_regiment', 'by_the_sword',
    'cannone_da_47', 'convoy_attack', 'counter_offensive', 'field_recon',
    'infantry_regiment_13', 'joint_operation', 'm6', 'macchi_c_200', 'mass_attack',
    'naval_support', 'pound', 'red_bull', 'ruffians', 'rush_production', 'sdf',
    'seagull', 'shark_mk_iii', 'stars_stripes', 'tiger_moth', 'unity_is_strength',
)

VERDICT_SERVABLE = 'servable'          # 形状已能判定 → 只差接线
VERDICT_REFUSED = 'refused'            # 依据判不出来 → 必须保持拒绝

BASIS_KINDS = (
    'filtered_unit_count',       # 每有 1 个<过滤> / <阵营><过滤>数
    'stat_sum_over_filter',      # 所有友方空军攻击力之和
    'distinct_unit_type_count',  # 友方单位类型数（口径＝damage_scaled.run 的集合推导）
    'target_set_size',           # 该阵线单位数（＝目标集合自身大小）
    'self_current_stat',         # 本单位当前面板值（攻击力翻倍）
    'target_current_stat',       # 目标当前面板值（攻击力等同于其防御力）
    'count_compare',             # 友方单位数不大于敌方单位（两个可判定计数比较）
    'none',                      # 非缩放（固定 ±A±B）
)

# 依据 → 已有定义/消费点的定位键（真正行号在 inventory 里现算，避免手抄漂移）
BASIS_CONSUMER_HINTS = {
    'filtered_unit_count': ('effect_lang.py', 'def _filter_ok'),
    'stat_sum_over_filter': ('facts.py', 'def current_stats'),
    'distinct_unit_type_count': ('effect_lang.py', "if '友方单位类型数' in ref:"),
    'target_set_size': ('state.py', 'def units_on_board'),
    'self_current_stat': ('facts.py', 'def current_stats'),
    'target_current_stat': ('effect_lang.py', 'def _attack_equal_defense'),
    'count_compare': ('state.py', 'def units_on_board'),
    'none': ('effect_lang.py', 'def _self_buff'),
}

# 形状优先的定位（basis 为 'none' 的两张形状完全不同：门槛型伤害加成 vs 固定 ±A±B）
SHAPE_CONSUMER_HINTS = {
    'qualified_damage_bonus': ('passives.py', 'def combat_damage'),
    'fixed_dual_stat_on_deploy': ('effects_buff_signs.py', 'def _signed_dual_stat'),
}

REFUSAL_KINDS = (
    'missing_ledger',        # 需要逐回合/事件累计账本（无此账本）
    'missing_rng_range',     # 需要随机整数区间 API 与分布口径（Rng 无）
    'unmodelled_filter',     # 过滤词解析不了（引号卡名/否定式/未登记词）
    'unmodelled_basis',      # 依据不在已建模/已定义集合里
    'ambiguous_basis',       # 两种读法给出不同数值，无口径
    'multi_sentence',        # 多句（整句锚定：不做半编译）
    'unmodelled_shape',      # 形状本身不在本规划器覆盖范围
    'parser_unavailable',    # 单一实现（effect_lang 私有函数）取不到
)


# ── 只读复用现场实现 ────────────────────────────────────────────────────────
def _effect_lang():
    """惰性取 effect_lang（本模块可能在 effect_lang 初始化期间被 import）。"""
    import effect_lang
    return effect_lang


class _ParserUnavailable(Exception):
    pass


class _FilterUnparsed(Exception):
    def __init__(self, raw, rest):
        super().__init__(raw)
        self.raw = raw
        self.rest = rest


def _compact(text):
    """去掉所有空白：牌文里的空格只是排版（"每有 1 个"），正则只按字面匹配。"""
    return re.sub(r'\s+', '', text or '')


def _sentences(text):
    return [part.strip() for part in re.split(r'[。；]', text or '') if part.strip()]


def _locate(relpath, needle):
    """把（文件，片段）定位成 `文件:行`；找不到返回 `文件:?`。只读一次，结果缓存。

    相对路径先按仓库根找，再按 `tools/sim/` 找（本模块引用的都是 sim 下的实现）。
    """
    cache = _locate.__dict__.setdefault('_cache', {})
    key = (relpath, needle)
    if key in cache:
        return cache[key]
    for base in (ROOT, SIM):
        path = base / relpath
        if not path.exists():
            continue
        try:
            for index, line in enumerate(path.read_text(encoding='utf-8').split('\n'), 1):
                if needle in line:
                    cache[key] = '%s:%d' % (str(path.relative_to(ROOT)).replace('\\', '/'), index)
                    return cache[key]
        except OSError:
            continue
    cache[key] = '%s:?' % relpath
    return cache[key]


_PIN_SCAN_EXCLUDE = ('test_sim_scaling_program.py',)   # 本模块自己的测试不算"既有测试的口径"


def _test_source_hits(card_id):
    """该卡号出现在哪些**既有**测试源码里：返回 [{'loc': '文件:行', 'line': 行文本}]。

    语义要说清：命中只代表"卡号被写死在该测试文件里"，**可能是拒绝清单 pin，也可能只是夹具**。
    因此每命中一行都带上**行文本**，由读的人判断（README 里逐卡列出）。
    """
    cache = _test_source_hits.__dict__.setdefault('_cache', {})
    if card_id in cache:
        return cache[card_id]
    hits = []
    needle_a = "'%s'" % card_id
    needle_b = '"%s"' % card_id
    for path in sorted(SIM.glob('test_sim_*.py')):
        if path.name in _PIN_SCAN_EXCLUDE:
            continue
        try:
            lines = path.read_text(encoding='utf-8').split('\n')
        except OSError:
            continue
        for index, line in enumerate(lines, 1):
            if needle_a in line or needle_b in line:
                hits.append({'loc': '%s:%d' % (path.name, index), 'line': line.strip()[:120]})
    cache[card_id] = hits
    return hits


# ── 过滤/限定词解析（只包一层，判定仍是现场那一份） ──────────────────────────
@dataclass(frozen=True)
class UnitFilter:
    sides: Tuple[str, ...]
    types: Tuple[str, ...] = ()
    faction: Optional[str] = None
    factions: Tuple[str, ...] = ()
    qualifier: Optional[str] = None
    qualifier_value: Optional[int] = None
    attribute: Optional[str] = None
    zone: Optional[str] = None
    exclude_source: bool = False

    def spec(self):
        return {'types': self.types or None, 'faction': self.faction,
                'factions': self.factions or None}

    def as_dict(self):
        return asdict(self)

    def count(self, gs, side, source=None):
        """只读统计：满足该过滤器的**场上**单位数（在哪个区都用 `units_on_board()`）。

        `_filter_ok`／`_qualifier_ok` 是现场的**同一份**校验实现；两者取不到时抛
        `_ParserUnavailable`（调用方必须拒绝，不得把"校验器不可用"当成计数 0）。
        """
        el = _effect_lang()
        checker = getattr(el, '_filter_ok', None)
        qualifier_ok = getattr(el, '_qualifier_ok', None)
        if checker is None or qualifier_ok is None:
            raise _ParserUnavailable('effect_lang._filter_ok/_qualifier_ok 不可用')
        shim = _ActionsShim(gs)
        spec = self.spec()
        qspec = {'qualifier': self.qualifier, 'qualifier_value': self.qualifier_value}
        total = 0
        for relative in self.sides:
            other = 'opp' if side == 'self' else 'self'
            target_side = side if relative == 'self' else other
            for inst in gs.players[target_side].units_on_board():
                if self.exclude_source and source is not None and inst.inst == source.inst:
                    continue
                if self.zone and inst.zone != self.zone:
                    continue
                if (self.types or self.faction or self.factions) and not checker(shim, inst, spec):
                    continue
                if self.qualifier and not qualifier_ok(shim, inst, qspec):
                    continue
                if self.attribute and self.attribute not in gs.facts.effective_attributes(inst):
                    continue
                total += 1
        return total


class _ActionsShim:
    """只提供 `_filter_ok`／`_qualifier_ok` 需要的 `.gs`（不触碰任何状态）。"""

    def __init__(self, gs):
        self.gs = gs


_ZONE_PREFIXES = ('前线', '支援阵线')
# 顺序敏感：长词先匹配（"其他友方" 必须先于 "友方"）
_SIDE_PREFIXES = (('其他友方', ('self',), True), ('所有友方', ('self',), False),
                  ('全体友方', ('self',), False), ('友方', ('self',), False),
                  ('敌方', ('opp',), False))


def parse_filter(raw):
    """把牌文里的过滤段解析成 `UnitFilter`；解析不了抛 `_FilterUnparsed`（调用方拒绝）。

    段语法（只按真实牌文归纳，多一个字符就拒绝）：
        [战线][限定词(…的)][阵营/其他友方][词条][兵种/阵营]
    限定词与过滤词都交给现场那一份解析器；本函数只负责**切段**与**完整性**。
    """
    el = _effect_lang()
    parse_unit_filter = getattr(el, '_parse_unit_filter', None)
    parse_qualifier = getattr(el, '_parse_qualifier', None)
    zone_words = getattr(el, 'ZONE_WORDS', None)
    if parse_unit_filter is None or parse_qualifier is None or not zone_words:
        raise _ParserUnavailable('effect_lang._parse_unit_filter/_parse_qualifier/ZONE_WORDS 不可用')
    try:
        import keywords
    except ImportError as exc:                                   # pragma: no cover
        raise _ParserUnavailable('keywords 不可用：%r' % exc)

    original = (raw or '').strip()
    text = original
    if text.endswith('单位') or text.endswith('卡牌'):
        text = text[:-2]
    sides, exclude, zone = [], False, None
    qualifier = qualifier_value = None
    attribute = None
    guard = 0
    while text:
        guard += 1
        if guard > 8:
            raise _FilterUnparsed(original, text)
        matched = False
        for word in _ZONE_PREFIXES:
            if text.startswith(word):
                zone = zone_words[word]
                text = text[len(word):]
                matched = True
                break
        if matched:
            continue
        for word, side_tuple, is_exclude in _SIDE_PREFIXES:
            if text.startswith(word):
                sides.extend(side_tuple)
                exclude = exclude or is_exclude
                text = text[len(word):]
                matched = True
                break
        if matched:
            continue
        # 限定词：整段（"受伤"／"守护"／"老兵"）或"…的"前缀（"攻击力不小于 4 的"）；
        # 候选必须是**整段**被现场解析器吃下（QUALIFIERS 自带 ^…$ 锚定）。
        candidate = text[:text.index('的') + 1] if '的' in text else text
        parsed = parse_qualifier(candidate)
        if parsed:
            qualifier = parsed.get('qualifier')
            qualifier_value = parsed.get('qualifier_value')
            text = text[len(candidate):]
            continue
        attribute_key = keywords.attribute_for_word(text)
        if attribute_key is not None:
            attribute = attribute_key
            text = ''
            continue
        spec = parse_unit_filter(text)
        if spec is None:
            raise _FilterUnparsed(original, text)
        types = tuple(spec.get('types') or ())
        factions = tuple(spec.get('factions') or ())
        faction = spec.get('faction')
        return UnitFilter(sides=tuple(dict.fromkeys(sides or ['self', 'opp'])),
                          types=types, faction=faction, factions=factions,
                          qualifier=qualifier, qualifier_value=qualifier_value,
                          attribute=attribute, zone=zone, exclude_source=exclude)
    if not sides:
        sides = ['self', 'opp']                    # 牌文无阵营词 → 双方（既有读法）
    return UnitFilter(sides=tuple(dict.fromkeys(sides)), qualifier=qualifier,
                      qualifier_value=qualifier_value, attribute=attribute, zone=zone,
                      exclude_source=exclude)


# ── 计划与拒绝 ─────────────────────────────────────────────────────────────
@dataclass(frozen=True)
class ScalingPlan:
    card_id: Optional[str]
    sentence: str
    shape: str
    basis: str
    basis_text: str
    filter: Optional[dict]
    target_filter: Optional[dict]
    per_unit: Optional[dict]
    modifier: int
    expression: str
    target: str
    effect: str
    cap: Optional[int]
    steps: Tuple[str, ...]
    consumers: Tuple[str, ...]
    assumptions: Tuple[str, ...]
    open_questions: Tuple[str, ...]
    needs_new_step: bool
    reclassify_to: Optional[str] = None

    def as_dict(self):
        """JSON 友好的字典：元组一律转列表（内存记录与落盘 JSON 形状一致）。"""
        data = asdict(self)
        for key in ('steps', 'consumers', 'assumptions', 'open_questions'):
            data[key] = list(data[key])
        for key in ('filter', 'target_filter'):
            if not data[key]:
                continue
            for field_name in ('sides', 'types', 'factions'):
                data[key][field_name] = list(data[key].get(field_name) or ())
        data['basis_kind_valid'] = self.basis in BASIS_KINDS
        return data


@dataclass(frozen=True)
class Refusal:
    card_id: Optional[str]
    sentence: str
    kind: str
    reason: str
    needs: str
    basis_text: str = ''

    def as_dict(self):
        return asdict(self)


@dataclass(frozen=True)
class Verdict:
    sentence: str
    card_id: Optional[str] = None
    plan: Optional[ScalingPlan] = None
    refusal: Optional[Refusal] = None

    @property
    def verdict(self):
        return VERDICT_SERVABLE if self.plan is not None else VERDICT_REFUSED


# ── 形状表 ─────────────────────────────────────────────────────────────────
# 每条形状：正则只吃**整句**（_compact 后），过滤/限定词交给 parse_filter。
PER_COUNT = r'每有1个(?P<filter>.{1,26}?)'

SHAPES = (
    ('per_count_buff_self',
     re.compile(r'^(?:部署：)?(?P<pos>前线|支援阵线)?' + PER_COUNT +
                r'，获得一次(?P<a>[+-]\d+)(?P<d>[+-]\d+)$')),
    ('per_count_buff_chosen',
     re.compile(r'^(?:部署：)?(?P<pos>前线|支援阵线)?' + PER_COUNT +
                r'，使1个(?P<target>.{1,16}?)获得一次(?P<a>[+-]\d+)(?P<d>[+-]\d+)$')),
    ('hq_damage_reduction_per_count',
     re.compile(r'^(?:部署：)?(?P<pos>前线|支援阵线)?' + PER_COUNT +
                r'，友方总部受到的伤害-(?P<n>\d+)$')),
    ('qualified_damage_bonus',
     re.compile(r'^(?P<filter>.{1,30}?)造成的伤害(?P<sign>[+-])(?P<n>\d+)$')),
    ('damage_scaled_by_count',
     re.compile(r'^(?:部署：)?对1个(?P<tfilter>.{1,10}?)造成等同于'
                r'(?P<basis>.{1,26}?)(?P<mod>\+\d+)?的伤害$')),
    ('draw_scaled_by_count',
     re.compile(r'^抽取等同于(?P<basis>.{1,22}?)的卡牌$')),
    ('aoe_damage_by_target_set_size',
     re.compile(r'^对(?P<tfilter>.{1,20}?)所有单位造成等同于该阵线单位数的伤害$')),
    ('self_attack_double_at_turn_start',
     re.compile(r'^友方回合开始时，攻击力翻倍$')),
    ('target_attack_equal_defense',
     re.compile(r'^使1个(?P<tfilter>.{0,8}?)的攻击力等同于其防御力$')),
    ('defense_then_attack_equal_defense',
     re.compile(r'^部署：使1个(?P<tf>.{1,10}?)获得(?P<sign>[+-])(?P<n>\d+)防御力，'
                r'使其攻击力等同于其防御力$')),
    ('count_compare_self_damage',
     re.compile(r'^友方回合结束时，若友方单位数不大于敌方单位，对本单位造成(?P<n>\d+)点伤害$')),
    ('aura_attack_scaled_by_count',
     re.compile(r'^' + PER_COUNT +
                r'，(?P<scope>其他|所有|全体)?友方(?P<tfilter>.{0,10}?)具有\+(?P<n>\d+)攻击力$')),
    ('fixed_dual_stat_on_deploy',
     re.compile(r'^本回合，友方(?P<faction>.{1,6}?)单位部署时，使其获得'
                r'(?P<a>[+-]\d+)(?P<d>[+-]\d+)$')),
)

# 具体拒绝规则（形状没命中时按顺序给更具体的原因）
REFUSAL_RULES = (
    (re.compile(r'此前每有|每有一回合在前线'),
     'missing_ledger',
     '「此前每有一回合在前线」需要"本单位在前线待过几回合"的逐回合账本，当前 facts/state 没有这个账本',
     '先在状态层建"逐回合位置账本"（或由 turn_start 事件累计），再谈缩放'),
    (re.compile(r'累计失去的防御力'),
     'missing_ledger',
     '「累计失去的防御力」需要回合内"友方总部掉血"的累加器（没有该事件量）',
     '先让总部掉血走统一事件并累加（hq_defense_lost），再接上限 4'),
    (re.compile(r'\d+[-–~]\d+点伤害'),
     'missing_rng_range',
     '「0-2 点伤害」是随机整数区间：`randomness.Rng` 只有 shuffle/pick/choose，'
     '没有区间 API；区间分布（是否均匀）也无依据',
     '先给 Rng 加区间 API 并核定分布口径；在此之前按纪律保持拒绝'),
)

CONSUMER_HINTS = {
    'per_count_buff_self': (
        'effect_lang.py:_qualifier_ok（"攻击力不小于 N/受伤/守护"判定的唯一实现）',
        'effect_lang.py:_filter_ok（兵种/阵营校验的唯一实现）',
        'effects_scaling.py:_buff_self_by_spent_cp.run（同一层的"先算量再写回面板"写法模板）',
        'effects_scaling.py:_buff_self_by_deployed_action_cost.run（事件驱动单次结算的接线位）',
    ),
    'per_count_buff_chosen': (
        'effect_lang.py:_qualifier_ok（计数条件判定）',
        'effect_lang.py:_self_buff.run（"使 1 个<过滤>获得 +A+B"的目标由调用方供给，requires_target=True）',
        'effects_scaling.py:_buff_self_by_spent_cp.run（写回 attack_delta/defense_delta 的消费点）',
    ),
    'hq_damage_reduction_per_count': (
        'passives.py:hq_damage(gs, side, amount)（总部减伤的唯一消费点）',
        'passives.py:PASSIVE_TEMPLATES（现在只收"静止量"规格，需要能承载 basis）',
        'effect_lang.py:_qualifier_ok（attack_min 判定）',
    ),
    'qualified_damage_bonus': (
        'combat.py:伤害结算（攻击方加成步**现在不存在**，需新增）',
        'passives.py:combat_damage(gs, victim, amount, attacker)（现为受害方视角，可作改写参照）',
        'effect_lang.py:_qualifier_ok（"攻击力不小于 4"判定）',
    ),
    'damage_scaled_by_count': (
        'effects_counted_value.py:damage_counted_value（2026-10-16 落地的运行时计数实现：友方单位数／敌方单位数／差值）',
        'effect_lang.py:damage_scaled_unit.run（"对 1 个敌方单位造成等同于…的伤害"的现成消费点）',
        'effect_lang.py:damage_scaled.run（"友方单位类型数"的唯一定义）',
        'effects_aoe_scaled_by.py:_aoe_scaled_by_friendly_count.run（"友方<过滤>数"的现成计数写法）',
    ),
    'draw_scaled_by_count': (
        'effects_counted_value.py:draw_counted_value（2026-10-16 落地：先按运行时计数算张数，再复用 draw 模板）',
        'deck.py:Deck.draw(side, value, actions)（抽牌唯一入口）',
        'effect_lang.py:_draw.run（固定张数的抽牌消费点；需要"先算张数"的新形状）',
    ),
    'aoe_damage_by_target_set_size': (
        'effects_aoe_scaled_by.py:_aoe_scaled_by_friendly_count.run（群体缩放伤害的现成写法）',
        'state.py:Player.units_on_board + facts.FRONTLINE/SUPPORT（阵线过滤的单一来源）',
    ),
    'self_attack_double_at_turn_start': (
        'facts.py:Instance.current_stats（"攻击力"的唯一定义）',
        'effects_scaling.py:_buff_self_by_spent_cp.run（attack_delta 写回）',
        'turn_flow.py:回合开始派发点（"友方回合开始时"已接线）',
    ),
    'target_attack_equal_defense': (
        'effect_lang.py:_attack_equal_defense.run（消费者已在；只差把正则从"1 个友方单位"放宽）',
    ),
    'defense_then_attack_equal_defense': (
        'effect_lang.py:_defense_delta.run（"使 1 个<过滤>获得 +N 防御力"）',
        'effect_lang.py:_attack_equal_defense.run（"攻击力等同于其防御力"）',
        'event_program.py:BODY_SHAPES + plan_body（多子句逐句匹配；部署头已接线）',
    ),
    'count_compare_self_damage': (
        'state.py:Player.units_on_board（两个计数的单一来源）',
        'event_program.py:conditions 元组（回合结束头已接线，需要新的计数比较守卫）',
        'effect_lang.py:_damage_own（"对本单位造成 N 点伤害"）',
    ),
    'aura_attack_scaled_by_count': (
        'auras.py:board_auras（每次查询重算；"值＝计数"的光环可在此承载）',
        'effects_aura.py:aura 规格（attack 现在是静止 int，需要能承载 basis）',
        'effect_lang.py:_qualifier_ok（guard 判定）',
    ),
    'fixed_dual_stat_on_deploy': (
        'effects_buff_signs.py:_signed_dual_stat（±A±B 的唯一实现；该层**故意**不接带触发从句的句子）',
        'event_program.py:BODY_SHAPES + plan_body（观察者正文形状，部署头已接线）',
    ),
}


def _shape_plan(shape, match, card_id, sentence):
    """把命中的形状翻成计划；过滤/依据判不出来时返回 Refusal。"""
    groups = match.groupdict()

    def filtered(raw, pos=None):
        # pos 是正则捕获到的**中文**战线词（前线／支援阵线），拼回过滤段由 parse_filter 统一处理
        if pos:
            raw = pos + raw
        return parse_filter(raw)

    try:
        if shape == 'per_count_buff_self':
            unit_filter = filtered(groups['filter'], groups.get('pos'))
            attack, defense = int(groups['a']), int(groups['d'])
            return ScalingPlan(
                card_id, sentence, shape, 'filtered_unit_count', groups['filter'],
                unit_filter.as_dict(), None, {'attack': attack, 'defense': defense}, 0,
                '攻击/防御各 +(每满足<basis>的单位数 × 1)', 'self', 'buff_self_scaled',
                None,
                ('统计满足 basis 的场上单位数 N', '本单位 attack_delta += N×%+d' % attack,
                 '本单位 defense_delta += N×%+d' % defense),
                CONSUMER_HINTS[shape],
                ('计数含施放者自身（牌文无"其他"）', '被抑制/压制/隐蔽的单位仍计入（未核实）'),
                (), True)
        if shape == 'per_count_buff_chosen':
            unit_filter = filtered(groups['filter'], groups.get('pos'))
            target_filter = parse_filter(groups['target'])
            attack, defense = int(groups['a']), int(groups['d'])
            return ScalingPlan(
                card_id, sentence, shape, 'filtered_unit_count', groups['filter'],
                unit_filter.as_dict(), target_filter.as_dict(),
                {'attack': attack, 'defense': defense}, 0,
                '对 1 个<目标过滤>施加（每满足<basis>的单位数 × 1）次 +A+B',
                'chosen_filtered', 'buff_chosen_scaled', None,
                ('统计满足 basis 的场上单位数 N', '把 N 次 +A+B 施加到调用方给出的目标'),
                CONSUMER_HINTS[shape],
                ('目标由调用方供给（与 effect_lang.self_buff 对"使 1 个<过滤>获得 +A+B"同口径）',
                 '无阵营词的目标过滤按调用方靶处理，不做额外阵营判定（未核实）'),
                ('N 次施加到同一目标 vs 分配给 N 个目标：牌文未写，接线前需 Lead 定口径',), True)
        if shape == 'hq_damage_reduction_per_count':
            unit_filter = filtered(groups['filter'], groups.get('pos'))
            per = int(groups['n'])
            return ScalingPlan(
                card_id, sentence, shape, 'filtered_unit_count', groups['filter'],
                unit_filter.as_dict(), None, {'hq_damage_reduction': per}, 0,
                '友方总部受到的伤害 -(每满足<basis>的单位数 × %d)' % per,
                'hq_self', 'hq_damage_reduction', None,
                ('统计满足 basis 的场上单位数 N', '总部伤害结算时减 N×%d' % per),
                CONSUMER_HINTS[shape],
                ('减伤对所有来源的总部伤害生效（与 passives.hq_damage 同口径，未核实）',
                 'attack_min 判定沿用 _qualifier_ok（不传 gs → **不含静态光环**加成）'),
                (), True)
        if shape == 'qualified_damage_bonus':
            unit_filter = parse_filter(groups['filter'])
            bonus = int(groups['sign'] + groups['n'])
            return ScalingPlan(
                card_id, sentence, shape, 'none', groups['filter'],
                unit_filter.as_dict(), None, {'damage_bonus': bonus}, 0,
                '满足该过滤/限定条件的来源造成的伤害 +%d' % bonus,
                'filtered_source', 'damage_bonus', None,
                ('伤害结算时判定**来源**是否满足过滤/限定条件', '满足则伤害量 +%d' % bonus),
                CONSUMER_HINTS[shape],
                ('加成的施加粒度（每次伤害实例 vs 每次攻击）、是否同时作用于总部，均未核实',),
                ('攻击方加成步现在不存在，需要新增（受害方视角已有 passives.combat_damage）',),
                True)
        if shape == 'damage_scaled_by_count':
            target_filter = parse_filter(groups['tfilter'])
            basis_text = groups['basis']
            modifier = int(groups.get('mod') or 0)
            basis, extra = _classify_basis(basis_text)
            if basis is None:
                return Refusal(card_id, sentence, 'unmodelled_basis',
                               '缩放依据 %r 不在已建模/已定义集合里' % basis_text,
                               '先给该依据立定义（口径来源）或保持拒绝', basis_text)
            return ScalingPlan(
                card_id, sentence, shape, basis, basis_text, None,
                target_filter.as_dict(), {'damage_from_basis': modifier}, modifier,
                '%s%s 点伤害' % (_BASIS_EXPR[basis], (' +%d' % modifier) if modifier else ''),
                'chosen_filtered', 'damage_scaled', None,
                ('算出依据值 V', '对调用方给出的目标造成 V%s 点伤害' % ('+%d' % modifier if modifier else '')),
                CONSUMER_HINTS[shape] + extra,
                ('依据读数取代码里的同一份定义（见 consumers）',),
                (), True)
        if shape == 'draw_scaled_by_count':
            basis_text = groups['basis']
            basis, extra = _classify_basis(basis_text)
            if basis != 'filtered_unit_count':
                return Refusal(card_id, sentence, 'unmodelled_basis',
                               '抽牌张数的依据 %r 不是已建模的单位计数' % basis_text,
                               '给该依据立定义或保持拒绝', basis_text)
            unit_filter = parse_filter(basis_text[:-1] if basis_text.endswith('数') else basis_text)
            return ScalingPlan(
                card_id, sentence, shape, basis, basis_text, unit_filter.as_dict(), None,
                {'draw': None}, 0, '抽取 %s 张牌' % _BASIS_EXPR[basis],
                'self', 'draw_scaled', None,
                ('算出依据值 V', 'Deck.draw(side, V, actions)'),
                CONSUMER_HINTS[shape] + extra,
                ('抽牌仍走 Deck.draw 的既有上限/疲劳口径',),
                (), True)
        if shape == 'aoe_damage_by_target_set_size':
            target_filter = parse_filter(groups['tfilter'])
            return ScalingPlan(
                card_id, sentence, shape, 'target_set_size', '该阵线单位数',
                None, target_filter.as_dict(), {'damage_from_basis': 0}, 0,
                '对目标集合内每个单位造成（该集合大小）点伤害',
                'zone_all_opp', 'aoe_damage_scaled', None,
                ('先定出目标集合（该阵线单位）', '再按集合大小逐个造成等量伤害'),
                CONSUMER_HINTS[shape],
                ('"该阵线"＝目标过滤指到的那个阵线（敌方支援阵线）', '敌方场上无单位时不转移伤害到总部'),
                (), True)
        if shape == 'self_attack_double_at_turn_start':
            return ScalingPlan(
                card_id, sentence, shape, 'self_current_stat', '攻击力翻倍',
                None, None, {'attack_multiplier': 2}, 0,
                '本单位当前攻击力 ×2（等价于 attack_delta += 当前攻击力）',
                'self', 'stat_multiply', None,
                ('友方回合开始时触发', '读 current_stats().attack',
                 'attack_delta += 该值'),
                CONSUMER_HINTS[shape],
                ('"翻倍"读作 +当前攻击力；当前攻击力含实例修正（current_stats 口径）',),
                ('是否也应翻倍光环部分（current_stats(facts, gs) 才含 aura）需定口径',), True)
        if shape == 'target_attack_equal_defense':
            target_filter = parse_filter(groups['tfilter'])
            return ScalingPlan(
                card_id, sentence, shape, 'target_current_stat', '其防御力',
                None, target_filter.as_dict(), {'set_attack_to_defense': True}, 0,
                '目标攻击力 := 目标当前防御力',
                'chosen_unit', 'attack_set_equal_defense', None,
                ('读目标 current_stats().defense', 'attack_delta := defense − base_attack'),
                CONSUMER_HINTS[shape],
                ('"使 1 个单位"没有阵营词：与同层 self_buff 对"使 1 个单位获得 +A+B"同口径，'
                 '目标由调用方供给（不额外判阵营）',),
                ('现有 set_attack_equal_defense 正则硬要求"1 个**友方**单位"，放宽前请确认口径',),
                False)
        if shape == 'defense_then_attack_equal_defense':
            target_filter = parse_filter(groups['tf'])
            value = int(groups['sign'] + groups['n'])
            return ScalingPlan(
                card_id, sentence, shape, 'target_current_stat', '其防御力',
                None, target_filter.as_dict(),
                {'defense': value, 'set_attack_to_defense': True}, 0,
                '目标 +%d 防御力；随后 目标攻击力 := 其（已加成的）当前防御力' % value,
                'chosen_filtered', 'defense_then_attack_set', None,
                ('对同一目标先 defense_delta += %d' % value,
                 '再 attack_delta := current defense − base_attack',
                 '两条子句绑定**同一个**目标（"其"的先行词）'),
                CONSUMER_HINTS[shape],
                ('第二条子句的"其防御力"读的是**加过 +%d 之后**的当前防御力（顺序敏感）' % value,),
                ('现有多子句 IR 的 BODY_SHAPES 没有"使其攻击力等同于其防御力"这一形状，需新增',),
                False)
        if shape == 'count_compare_self_damage':
            value = int(groups['n'])
            return ScalingPlan(
                card_id, sentence, shape, 'count_compare', '友方单位数不大于敌方单位',
                None, None, {'self_damage': value}, 0,
                '若 本方场上单位数 ≤ 敌方场上单位数 → 对本单位造成 %d 点伤害' % value,
                'self', 'conditional_self_damage', None,
                ('回合结束时分别数双方场上单位', '比较后满足才对本单位造成 %d 点伤害' % value),
                CONSUMER_HINTS[shape],
                ('两个计数都只数**场上**单位（与 units_on_board 同口径）',),
                ('需要一个新的计数比较守卫；判不出来时必须整条不结算',), True)
        if shape == 'aura_attack_scaled_by_count':
            unit_filter = parse_filter(groups['filter'])
            scope = groups.get('scope') or '所有'
            # 目标段要带上范围词：正则里的 "友方" 是字面量，单独看会丢掉"其他/所有"
            target_raw = ('其他' if scope == '其他' else '') + '友方' + (groups['tfilter'] or '')
            target_filter = parse_filter(target_raw)
            return ScalingPlan(
                card_id, sentence, shape, 'filtered_unit_count', groups['filter'],
                unit_filter.as_dict(), target_filter.as_dict(),
                {'attack_per_unit': int(groups['n'])}, 0,
                '（满足 basis 的单位数 × %d）点攻击力，作为%s友方<目标过滤>的静态光环'
                % (int(groups['n']), scope),
                'aura_other_friendly' if scope == '其他' else 'aura_friendly',
                'aura_attack_scaled', None,
                ('每次读面板时重算满足 basis 的单位数 N',
                 '把 N×%d 作为攻击力光环施加到%s友方<目标过滤>' % (int(groups['n']), scope)),
                CONSUMER_HINTS[shape],
                ('光环"来源必须在场"；被抑制来源返回空串（与 auras.py 同口径）',),
                ('auras.py 的 attack 现在是静止 int，承载"值＝计数"需要扩契约',), True)
        if shape == 'fixed_dual_stat_on_deploy':
            faction_word = groups['faction']
            unit_filter = parse_filter('友方%s单位' % faction_word)
            attack, defense = int(groups['a']), int(groups['d'])
            return ScalingPlan(
                card_id, sentence, shape, 'none', faction_word,
                unit_filter.as_dict(), None, {'attack': attack, 'defense': defense}, 0,
                '被部署的%s单位获得 %+d%+d（固定值，**不是**缩放）' % (faction_word, attack, defense),
                'actor', 'fixed_dual_stat', None,
                ('部署观察者：筛出%s单位' % faction_word,
                 '对被部署单位写 attack_delta/defense_delta'),
                CONSUMER_HINTS[shape],
                ('本句是**固定 ±A±B**，与 T7 静态光环/一次性修正同族；'
                 'effects_buff_signs 明确不接带触发从句的句子',),
                ('本卡不属于缩放族（task-6 的 S1 归属是 "+2-1" 被区间正则误命中），'
                 '应改挂 EM（部署观察者正文形状）',),
                False, reclassify_to='EM')
    except _ParserUnavailable as exc:
        return Refusal(card_id, sentence, 'parser_unavailable',
                       '单一实现不可用：%s' % exc, '恢复 effect_lang 的私有解析器后再规划')
    except _FilterUnparsed as exc:
        return Refusal(card_id, sentence, 'unmodelled_filter',
                       '过滤段 %r 里 %r 解析不了（拒绝优先：引号卡名/否定式/未登记词）'
                       % (exc.raw, exc.rest),
                       '给该过滤词立依据（词表或卡池字段）或保持拒绝', exc.raw)
    return None


_BASIS_EXPR = {
    'filtered_unit_count': '（满足过滤/限定条件的场上单位数）',
    'stat_sum_over_filter': '（该过滤集合的攻击力之和）',
    'distinct_unit_type_count': '（本方场上单位类型去重数）',
    'target_set_size': '（目标集合大小）',
}


def _classify_basis(basis_text):
    """把"等同于<X>"里的 X 归类；返回 (basis_kind|None, 额外消费点提示)。"""
    text = basis_text
    if text == '友方单位类型数':
        return 'distinct_unit_type_count', (
            'effect_lang.py:damage_scaled.run（"友方单位类型数"的唯一定义：本方场上单位 type 去重）',)
    if text.startswith('所有') and '攻击力之和' in text:
        return 'stat_sum_over_filter', (
            'facts.py:Instance.current_stats（"攻击力"的唯一定义，求和前逐个读）',)
    if text.endswith('数'):
        inner = text[:-1]
        try:
            parse_filter(inner)
        except (_FilterUnparsed, _ParserUnavailable):
            return None, ()
        return 'filtered_unit_count', ()
    return None, ()


def evaluate(text, card_id=None):
    """单句牌文 → Verdict（plan 或 refusal）。多句一律拒绝（整句锚定，不做半编译）。"""
    sentences = _sentences(text)
    compact = _compact(text)
    if len(sentences) > 1:
        return Verdict(text, card_id, None, Refusal(
            card_id, text, 'multi_sentence',
            '牌文有 %d 句：本规划器按**整句**规划，多句要落到多子句 IR，不能半编译' % len(sentences),
            '需要多子句 IR（event_program.plan_body）逐句落形状后再规划'))
    if not compact:
        return Verdict(text, card_id, None, Refusal(
            card_id, text, 'unmodelled_shape', '空牌文', '提供牌文'))
    for shape, pattern in SHAPES:
        match = pattern.match(compact)
        if not match:
            continue
        result = _shape_plan(shape, match, card_id, compact)
        if isinstance(result, ScalingPlan):
            return Verdict(compact, card_id, result, None)
        if isinstance(result, Refusal):
            return Verdict(compact, card_id, None, result)
    for pattern, kind, reason, needs in REFUSAL_RULES:
        hit = pattern.search(compact)
        if hit:
            return Verdict(compact, card_id, None,
                           Refusal(card_id, compact, kind, reason, needs, hit.group(0)))
    return Verdict(compact, card_id, None, Refusal(
        card_id, compact, 'unmodelled_shape',
        '形状不在本规划器覆盖范围（没有匹配的缩放形状）',
        '要么补形状，要么登记为该依据未建模'))


def plan(text, card_id=None):
    """形状/依据可判定 → `ScalingPlan`；否则 **None**（判不出来不猜）。"""
    return evaluate(text, card_id).plan


def explain(text, card_id=None):
    """诊断用：{'verdict','plan','refusal'}（JSON 友好）。"""
    verdict = evaluate(text, card_id)
    return {'verdict': verdict.verdict,
            'plan': verdict.plan.as_dict() if verdict.plan else None,
            'refusal': verdict.refusal.as_dict() if verdict.refusal else None}


# ── 逐卡清单 ───────────────────────────────────────────────────────────────
def load_s1_cards(clusters_path=DEFAULT_CLUSTERS):
    """从 task-6 的逐卡族产物里取 S1 的 24 张；与期望集合不一致直接失败。"""
    raw = pathlib.Path(clusters_path).read_bytes()
    payload = json.loads(raw.decode('utf-8'))
    rows = [row for row in payload['cards'] if row.get('family') == 'S1']
    ids = tuple(sorted(row['card_id'] for row in rows))
    if ids != tuple(sorted(S1_EXPECTED)):
        raise SystemExit('S1 归属与期望不一致：%s' % (sorted(set(ids) ^ set(S1_EXPECTED)),))
    return rows, hashlib.sha256(raw).hexdigest()


def _measured(sentence, card_id):
    """现成实现的实测读数（只读）：现在命中的模板／plan_body 结果／测试里是否被 pin。"""
    out = {'compile_effect_now': None, 'plan_body_sentence': None,
           'plan_body_extracted_body': None, 'test_source_hits': []}
    try:
        el = _effect_lang()
        compiled = el.compile_effect(sentence)
        out['compile_effect_now'] = compiled['name'] if compiled else None
    except Exception as exc:                                     # noqa: BLE001
        out['compile_effect_now'] = 'ERROR:%r' % exc
    try:
        import event_program
        out['plan_body_sentence'] = event_program.plan_body(sentence) is not None
        # 若整句命中 event_program 的某个文本触发头，再对**抽出的正文**跑一次 plan_body
        for head_name, head_re in event_program.HEADS.items():
            match = head_re.fullmatch(sentence)
            if not match:
                continue
            body = match.groupdict().get('body')
            if body is not None:
                out['plan_body_extracted_body'] = event_program.plan_body(body) is not None
            out['matched_head'] = head_name
            break
    except Exception as exc:                                     # noqa: BLE001
        out['plan_body_sentence'] = 'ERROR:%r' % exc
    out['test_source_hits'] = _test_source_hits(card_id)
    return out


def audit(clusters_path=DEFAULT_CLUSTERS):
    """S1 逐卡清单：每张卡的依据种类、可服务/拒绝、拒绝原因、接线点建议。"""
    rows, input_sha = load_s1_cards(clusters_path)
    records = []
    for row in sorted(rows, key=lambda item: item['card_id']):
        sentence = row.get('first_failing_sentence') or row['text']
        verdict = evaluate(sentence, row['card_id'])
        record = {
            'card_id': row['card_id'],
            'name': row.get('name'),
            'type': row.get('type'),
            'faction': row.get('faction'),
            'evidence_kind': row.get('evidence_kind'),
            'sentence': sentence,
            'card_text': row['text'],
            'verdict': verdict.verdict,
        }
        if verdict.plan:
            plan_dict = verdict.plan.as_dict()
            plan_dict['basis_consumer_locations'] = [
                _locate(*SHAPE_CONSUMER_HINTS.get(plan_dict['shape'],
                                                 BASIS_CONSUMER_HINTS[plan_dict['basis']]))]
            record['plan'] = plan_dict
            record['needs_new_step'] = plan_dict['needs_new_step']
            record['reclassify_to'] = plan_dict['reclassify_to']
            record['refusal'] = None
        else:
            record['plan'] = None
            record['needs_new_step'] = None
            record['reclassify_to'] = None
            record['refusal'] = verdict.refusal.as_dict()
        record['measured'] = _measured(sentence, row['card_id'])
        records.append(record)
    summary = _summary(records, input_sha, clusters_path)
    return records, summary


def _summary(records, input_sha, clusters_path):
    servable = [r for r in records if r['verdict'] == VERDICT_SERVABLE]
    refused = [r for r in records if r['verdict'] == VERDICT_REFUSED]
    shapes = {}
    basis = {}
    refusal_kinds = {}
    for record in servable:
        shapes[record['plan']['shape']] = shapes.get(record['plan']['shape'], 0) + 1
        basis[record['plan']['basis']] = basis.get(record['plan']['basis'], 0) + 1
    for record in refused:
        kind = record['refusal']['kind']
        refusal_kinds[kind] = refusal_kinds.get(kind, 0) + 1
    return {
        'cards': len(records),
        'servable': len(servable),
        'servable_existing_consumer_only': sum(1 for r in servable if not r['needs_new_step']),
        'servable_needs_new_step': sum(1 for r in servable if r['needs_new_step']),
        'refused': len(refused),
        'reclassify_out_of_s1': [r['card_id'] for r in servable if r['reclassify_to']],
        'shape_counts': dict(sorted(shapes.items())),
        'basis_counts': dict(sorted(basis.items())),
        'refusal_kind_counts': dict(sorted(refusal_kinds.items())),
        'test_source_hits': {r['card_id']: r['measured']['test_source_hits']
                             for r in records if r['measured']['test_source_hits']},
        'test_source_hits_note': '命中＝该卡号被写死在这些**既有**测试文件里；'
                                 '可能是拒绝清单 pin，也可能只是夹具，逐行文本见 inventory.json。'
                                 '接线前先读这些 pin，别偷偷放宽既有口径。',
        'input': {'path': str(pathlib.Path(clusters_path).relative_to(ROOT)).replace('\\', '/'),
                  'sha256': input_sha},
    }


def canonical_json(data):
    return json.dumps(data, ensure_ascii=False, indent=2, sort_keys=False) + '\n'


def render_readme(summary, records):
    lines = []
    add = lines.append
    add('# 缩放依据族（S1，24 张）规划器与逐卡清单')
    add('')
    add('本目录由 `tools/sim/scaling_program.py` 生成（**只规划、不接线**）。'
        '规划器不注册任何模板，接线由 Lead 在共享文件里按 `plan.steps`／`plan.consumers` 做。')
    add('')
    add('## 复跑')
    add('')
    add('```')
    add('python -X utf8 tools/sim/scaling_program.py --write          # 重建 inventory.json 与 README.md')
    add('python -X utf8 tools/sim/test_sim_scaling_program.py        # 形状/拒绝/逐卡断言')
    add('```')
    add('')
    add('## 读数')
    add('')
    add('- 输入：`%s`（sha256 `%s…`）' % (summary['input']['path'], summary['input']['sha256'][:16]))
    add('- 逐卡 %d：**可服务 %d**（只差接线）／**必须保持拒绝 %d**'
        % (summary['cards'], summary['servable'], summary['refused']))
    add('- 可服务里：**现有消费者即可承接（只差形状/放宽）%d**；**需要新增消费点/扩契约 %d**'
        % (summary['servable_existing_consumer_only'], summary['servable_needs_new_step']))
    add('- 归属修正（不属于缩放族）：%s' % (summary['reclassify_out_of_s1'] or '无'))
    add('- 形状分布：`%s`' % json.dumps(summary['shape_counts'], ensure_ascii=False))
    add('- 依据分布：`%s`' % json.dumps(summary['basis_counts'], ensure_ascii=False))
    add('- 拒绝原因分布：`%s`' % json.dumps(summary['refusal_kind_counts'], ensure_ascii=False))
    add('')
    add('## 逐卡清单')
    add('')
    add('| 卡 | 判定 | 形状/依据 | 接线点（现有消费者） | 需新增消费点 | 拒绝原因 |')
    add('|---|---|---|---|---|---|')
    for record in records:
        if record['plan']:
            plan = record['plan']
            consumers = '；'.join(plan['consumers'][:2])
            add('| `%s` | 可服务 | %s / %s | %s | %s | — |'
                % (record['card_id'], plan['shape'], plan['basis'], consumers,
                   '是' if plan['needs_new_step'] else '否'))
        else:
            add('| `%s` | **拒绝** | — | — | — | `%s`：%s |'
                % (record['card_id'], record['refusal']['kind'], record['refusal']['reason']))
    add('')
    add('## 逐张依据与提案')
    for record in records:
        add('### `%s` %s（%s）' % (record['card_id'], record['name'], record['verdict']))
        add('- 牌文（失败句）：%s' % record['sentence'])
        if record['plan']:
            plan = record['plan']
            add('- 形状 `%s`｜依据 `%s` = %s｜算式：%s'
                % (plan['shape'], plan['basis'], plan['basis_text'], plan['expression']))
            add('- 过滤：`%s`｜目标过滤：`%s`｜目标：%s｜效果：%s'
                % (json.dumps(plan['filter'], ensure_ascii=False),
                   json.dumps(plan['target_filter'], ensure_ascii=False),
                   plan['target'], plan['effect']))
            add('- 依据的**现有定义/消费点**：%s' % '；'.join(plan['basis_consumer_locations']))
            add('- 接线点建议：%s' % '；'.join(plan['consumers']))
            add('- 步骤：%s' % ' → '.join(plan['steps']))
            if plan['assumptions']:
                add('- 未核实/假设：%s' % '；'.join(plan['assumptions']))
            if plan['open_questions']:
                add('- 待裁定：%s' % '；'.join(plan['open_questions']))
        else:
            add('- 拒绝 `%s`：%s' % (record['refusal']['kind'], record['refusal']['reason']))
            add('- 需要什么：%s' % record['refusal']['needs'])
        if record['measured']['test_source_hits']:
            add('- **该卡号出现在既有测试里**（可能是拒绝 pin，也可能只是夹具；接线前先读）：')
            for hit in record['measured']['test_source_hits']:
                add('    - `%s` — `%s`' % (hit['loc'], hit['line']))
        add('- 实测：现在 `compile_effect` → %s；`plan_body`（整句）→ %s；'
            '`plan_body`（抽出正文）→ %s%s'
            % (record['measured']['compile_effect_now'],
               record['measured']['plan_body_sentence'],
               record['measured']['plan_body_extracted_body'],
               ('（命中触发头 `%s`）' % record['measured']['matched_head'])
               if record['measured'].get('matched_head') else ''))
        add('')
    add('## 限制（未宣称）')
    add('')
    add('- 规划器**不接线**：`plan` 只说明"依据是什么、在哪个文件哪一步消费、缺什么"，'
        '不代表效果已可执行；执行验证由接线后的 `tools/sim/` 套件承担。')
    add('- 判不出来的依据一律返回 `None`（`plan()`）＋`Refusal` 原因；'
        '`unmodelled_filter`／`unmodelled_basis`／`ambiguous_basis` 三类都不是"以后再说"，'
        '而是**接线前必须先补依据**。')
    add('- 行号（`file:line`）是生成时实测的，源码被并行改动后会漂移；'
        '定位片段（函数名/代码行）同时写进 `inventory.json`。')
    add('- `officially_verified=false`：本产物不含客户端行为依据。')
    add('')
    return '\n'.join(lines) + '\n'


def main():
    parser = argparse.ArgumentParser(description='缩放依据族（S1）规划器与逐卡清单（只规划，不接线）')
    parser.add_argument('--write', action='store_true')
    parser.add_argument('--clusters', default=str(DEFAULT_CLUSTERS))
    parser.add_argument('--out-dir', default=None)
    args = parser.parse_args()

    records, summary = audit(args.clusters)
    print('S1 逐卡 %d：可服务 %d（现有消费者即可 %d／需新增消费点 %d）／保持拒绝 %d'
          % (summary['cards'], summary['servable'], summary['servable_existing_consumer_only'],
             summary['servable_needs_new_step'], summary['refused']))
    print('形状：%s' % json.dumps(summary['shape_counts'], ensure_ascii=False))
    print('依据：%s' % json.dumps(summary['basis_counts'], ensure_ascii=False))
    print('拒绝原因：%s' % json.dumps(summary['refusal_kind_counts'], ensure_ascii=False))
    for record in records:
        if record['verdict'] == VERDICT_REFUSED:
            print('  拒绝 %-24s %s' % (record['card_id'], record['refusal']['kind']))
    if args.write:
        out_dir = pathlib.Path(args.out_dir) if args.out_dir else DEFAULT_OUT
        out_dir.mkdir(parents=True, exist_ok=True)
        payload = canonical_json({
            'item': 'ITEM-0091',
            'scope': 'S1 缩放依据族（24 张）规划器逐卡清单（只规划，不接线）',
            'generated_by': 'tools/sim/scaling_program.py',
            'basis_kinds': list(BASIS_KINDS),
            'refusal_kinds': list(REFUSAL_KINDS),
            'summary': summary,
            'cards': records,
        })
        (out_dir / 'inventory.json').write_text(payload, encoding='utf-8', newline='\n')
        (out_dir / 'README.md').write_text(render_readme(summary, records),
                                           encoding='utf-8', newline='\n')
        print('已写 %s（inventory.json %d 字节）' % (out_dir, len(payload.encode('utf-8'))))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
