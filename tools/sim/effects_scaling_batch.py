r"""数值缩放／计数／区间族批（ITEM-0091，2026-10-16，族批执行者 sweep-scaling-family）。

为什么单列一层：本层只通过 `effect_registry.pattern` 注册模板，由
`effect_registry.discover()` 按文件名自动发现——**不修改任何既有文件**（尤其 effect_lang.py）。
本层承接的是全量分析 `family=数值缩放/计数/区间` 里"计数口径已经能说清、形状整句锚定"的一批；
口径说不清的一律返回 None 并逐条记进模块 docstring（拒绝同样可核对，见测试里的反例）。

## 单一实现来源（不写第二份口径）

  · 计数来源：`effects_counted_value.COUNT_SOURCES` 里已登记的三种（友方单位数／敌方单位数／
    友方比敌方多控制单位数量）**直接复用其 `count_value`**；本层只补牌文级新含义
    （敌方手牌数／友方单位类型数／所有友方空军攻击力之和／其他友方空军数），逐条见
    `EXTRA_DAMAGE_SOURCES` 与 `_read_extra_source`。
  · 兵种／阵营过滤：`effect_lang._parse_unit_filter`（编译期）＋ `effect_lang._filter_ok`（运行期）。
  · 限定词（受伤／守护／老兵…）：`effect_lang._parse_qualifier` ＋ `effect_lang._qualifier_ok`。
  · 词条（隐蔽…）：`keywords.attribute_for_word` ＋ `facts.effective_attributes`。
  · "友方单位类型数"：与 `effect_lang._damage_scaled` 里那份集合推导同口径
    （`{facts.get(cid)['type'] for cid in 本方场上单位}`）；测试里用真实卡
    `damage_scaled`（对敌方总部造成等同于友方单位类型数的伤害）**实测对照**两者相等。
  · "攻击力"：`facts.Instance.current_stats(facts, gs)`（唯一面板定义，含实例修正与光环）。
  · 卡名解析：`spawn_ops.resolve_named_unit`（唯一卡名→卡号入口）。
  · 牌库写入：与 `effect_lang._shuffle_named` 同一写法（`gs.new_instance` ＋ `player.deck.append`），
    但**不洗切**——牌文写的是"加入卡组"而不是"洗入卡组"（假设见下）。

## 承接的真实牌（逐卡一句；测试逐卡 pin）

  · `shark_mk_iii`「部署：对 1 个敌方目标造成等同于其他友方空军数的伤害。」
        → `damage_by_counted_source`（其他＝排除施放者自身，需 `requires_source`）
  · `defend_in_depth`「对 1 个单位造成等同于敌方手牌数的伤害。」
        → `damage_by_counted_source`（敌方手牌数＝对手 hand 长度）
  · `joint_operation`「对 1 个单位造成等同于友方单位类型数 +1 的伤害。」
        → `damage_by_counted_source`（类型去重数 ＋1）
  · `pound`「对 1 个陆军造成等同于所有友方空军攻击力之和的伤害。」
        → `damage_by_counted_source`（逐个 `current_stats` 求和；目标须是陆军）
  · `stars_stripes`「对敌方支援阵线所有单位造成等同于该阵线单位数的伤害。」
        → `aoe_zone_damage_by_zone_count`
  · `unity_is_strength`「每有 1 个友方步兵，使 1 个友方步兵获得一次 +1+1。」
        → `buff_chosen_by_per_count`
  · `counter_offensive`「每有 1 个受伤单位，使 1 个步兵或坦克获得一次 +2+1。」
        → `buff_chosen_by_per_count`（无阵营词＝双方，沿用既有口径）
  · `field_recon`「每有 1 个友方隐蔽单位，使 1 个步兵或坦克获得一次 +2+2。」
        → `buff_chosen_by_per_count`（隐蔽＝已登记词条 covert）
  · `focused_attack`「友方单位每有一种单位类型，使所有友方步兵和坦克获得一次 +1+1。」
        → `aoe_buff_by_distinct_types`
  · `combined_arms`「友方单位每有一种单位类型，使 1 个友方坦克获得一次 +1+1。」
        → `buff_chosen_by_distinct_types`
  · `henschel_hs_126`「部署：指向 1 个友方坦克，同一阵线每有一种非坦克类型，使其获得一次 +1+1。」
        → `buff_target_by_lane_distinct_types`
  · `naval_support`「使 1 个单位的攻击力等同于其防御力。」
        → `attack_set_equal_defense_any`（无阵营词 ⇒ 目标由玩家给，不额外判阵营）
  · `tiger_moth`「部署：使 1 个友方单位获得 +1 防御力，使其攻击力等同于其防御力。」
        → `defense_then_attack_set_equal_defense`（先加防御，再把攻击设成**加过之后**的当前防御）
  · `4th_alpini_regiment`「部署：友方卡组每有 10 张牌，将 1 张“第 4 山地团”加入卡组。」
        → `add_named_to_deck_per_count`

## 明确拒绝（口径说不清；测试逐条断言本层不命中）

  · `132nd_omsk`「每有 1 个对战词条数不小于 2 的友方单位…」／`monastyr`「消灭所有对战词条数不大于 1 的单位。」：
    "对战词条"是什么集合（哪些 attributes 算、是否含授予的词条）未登记，计数口径说不清。
  · `7th_scottish_borderers`「每溢出 1 情报，…」：溢出量需要情报事件的账本，当前没有。
  · `133rd_ironman`「此前每有一回合在前线…」：需要逐回合位置账本。
  · `48th_armored_infantry`「每有 1 个相邻单位，受到的伤害 -2。」：位置计数（无相邻口径）＋被动减伤。
  · `m6`「每有 1 个攻击力不小于 4 的友方单位，友方总部受到的伤害 -1。」：
    计数可判，但消费点是被动总部减伤（passives 现只收静止量），本层无写入口。
  · `sdf`「每有 1 个友方守护单位，其他友方单位具有 +1 攻击力。」：静态光环的"值＝计数"
    需要扩 `auras.py` 契约（attack 现为静止 int）。
  · `red_bull`「友方回合开始时，攻击力翻倍。」：需要"回合开始"派发点把本模板当自指事件接线。
  · `cannone_da_47`「友方回合结束时，若友方单位数不大于敌方单位，…」：两个计数的比较守卫。
  · `katyusha`／`convoy_attack`（0-1／0-2 伤害）：`randomness.Rng` 没有整数区间 API，分布口径无据。
  · `158th_bushmasters`／`sustained_pressure`／`uprising`／`the_tide_turns`／`sabae_regiment`／
    `flight_to_oblivion`：依据是**事件量／回合累计量／历史账本**（修复数值、本回合行动费、此前被消灭的
    波兰单位数、洗入的海军牌数、攻击力…），不是可读的场上/手牌/卡组字段。
  · `bypass`「…前线所有友方德国坦克**花费**之和…」：过滤可判，但"花费"是 `cost` 还是
    `operation_cost` 牌文没有区分，两种读法数值不同 ⇒ 拒绝（不猜）。
  · `15th_engineers`「部署：前线每有 1 个单位，获得 1 个指挥点槽。使所有友方单位获得同等攻击力。」：
    两句子效果（指挥点槽 ＋ 整组攻击力）＋"同等攻击力"的先行词是本句计数量，需要合并结算契约。
  · `henschel_hs_126` 之外的否定式过滤（"非坦克"以外的未登记否定词）一律拒绝；本层只实现牌文
    已给出的"非坦克"（读作 `type != 'tank'`，写进 assumption）。
  · `synthetic_rubber`「使 1 个单位获得 +4 防御力，使其攻击力等同于其防御力。」：形状同
    `tiger_moth` 但**无阵营词**，而它当前已被历史 `defense_delta`（`re.search`，只吃前半句）
    承接 ⇒（a）历史优先级在本层之前、本层抢不到；（b）本层据此把"友方"写成**必需**，
    不去产生第二条重复命中。**这是既有缺陷**（第二子句"使其攻击力等同于其防御力"被丢弃），
    属需要 Lead 在共享文件里定夺的事项（见交付报告），本层不改既有文件、也不偷偷改顺序。
  · `1st_florida`／`retribution_c`／`spearhead`／"随机分配／相邻／单卡面板"形状：需要随机分配
    落点或相邻口径，不在本层。

## 未核实口径（写进编译结果与每次执行的 `assumption`）

  · 计数一律在**结算时**读取（不是打出时锁定）。
  · 无阵营词的计数按**双方**计（沿用 `effects_scaling`／`scaling_program` 的"无阵营词＝双方"口径）。
  · 被抑制／压制／隐蔽的单位**仍计入**。
  · "使 1 个X获得一次 +A+B"读作：对该玩家自选目标施加 N 次（N＝计数）；牌文没写是否应分配给 N 个目标。
  · "加入卡组"＝加入牌库**底**、**不洗切**（牌文写的是加入不是洗入）；同名多张取解析器第一张。
"""
import re

from actions import Mutation
from damage import damage_unit
from effect_registry import declare_priority, pattern
from facts import ON_BOARD

# 结算时机前缀：不是效果本身（与 effects_aoe_scaled_by／effects_targeting 同口径）。
# `〇+[，,]` 分支＝统一守卫（effect_lang.mask_trigger_clauses）掩掉触发从句后的形态，
# 保证"掩码后仍能命中"这一不变式成立。**故意不用**宽前缀 `[^，。]{0,20}`：那会把
# "敌方单位部署时，对 1 个敌方目标造成等同于…的伤害。"这类带真触发的句子整句吃掉，
# 等于悄悄丢掉触发条件（宁缺勿错）。
PREFIX = r'^(?:部署：|亡计：|指令：|战吼：|〇+[，,]\s*)?'

# 目标兵种词（必须是 effect_lang.TYPE_WORDS 里的键；编译期核对一次）
TARGET_KINDS = ('目标', '单位', '陆军', '空军', '步兵', '坦克', '炮兵', '战斗机', '轰炸机')

PRIORITY = ('damage_by_counted_source', 'aoe_zone_damage_by_zone_count',
            'buff_chosen_by_per_count', 'aoe_buff_by_distinct_types',
            'buff_chosen_by_distinct_types', 'buff_target_by_lane_distinct_types',
            'attack_set_equal_defense_any', 'defense_then_attack_set_equal_defense',
            'add_named_to_deck_per_count')

COUNT_ASSUMPTION = ('计数在结算时读取（非打出时锁定，未核实）；只数在场单位'
                    '（不含手牌/卡组/总部，牌文另写者除外）；被抑制/压制/隐蔽的单位仍计入（未核实）')

CHOSEN_ASSUMPTION = ('计数在结算时读取；"使 1 个X获得一次 +A+B"读作对玩家自选目标施加 N 次'
                     '（N＝计数）——牌文没写是否分配给 N 个目标，未核实')


def _other(side):
    return 'opp' if side == 'self' else 'self'


def _effect_lang():
    import effect_lang
    return effect_lang


# ── 只读复用现场实现（取不到一律拒绝，不自己猜一份） ────────────────────────
def _parser_helpers():
    """(parse_filter, filter_ok, parse_qualifier, qualifier_ok)；缺任一返回 None。"""
    el = _effect_lang()
    parse_filter = getattr(el, '_parse_unit_filter', None)
    filter_ok = getattr(el, '_filter_ok', None)
    parse_qualifier = getattr(el, '_parse_qualifier', None)
    qualifier_ok = getattr(el, '_qualifier_ok', None)
    if None in (parse_filter, filter_ok, parse_qualifier, qualifier_ok):
        return None
    return parse_filter, filter_ok, parse_qualifier, qualifier_ok


def _type_words():
    return getattr(_effect_lang(), 'TYPE_WORDS', None)


def _attr_for_word(word):
    import keywords
    return keywords.attribute_for_word(word)


def _filter_spec(raw):
    """过滤词 → spec；解析不了返回 None（不猜）。"""
    helpers = _parser_helpers()
    if helpers is None:
        return None
    return helpers[0](raw)


def _filter_hit(actions_, inst, spec):
    helpers = _parser_helpers()
    if helpers is None:
        return None                      # "校验器不可用" ≠ "不通过"
    return bool(helpers[1](actions_, inst, spec))


def _qualifier_spec(raw):
    helpers = _parser_helpers()
    if helpers is None:
        return None
    return helpers[2](raw)


def _qualifier_hit(actions_, inst, spec):
    helpers = _parser_helpers()
    if helpers is None:
        return None
    return bool(helpers[3](actions_, inst, spec))


def _sole_sentence(text):
    """整句锚定：恰好一句效果句时返回它，否则 None（多句要落多子句 IR，不做半编译）。"""
    parts = [part.strip() for part in re.split(r'[。；]', text or '') if part.strip()]
    return parts[0] if len(parts) == 1 else None


def _unit_type_count(gs, side):
    """本方场上单位的**类型去重数**（与 effect_lang._damage_scaled 同一推导）。"""
    return len({gs.facts.get(inst.card_id)['type']
                for inst in gs.players[side].units_on_board()})


# ══════════════════════════════════════════════════════════════════════════
# 模板 1：damage_by_counted_source
#   「[前缀]对 1 个[阵营][兵种]造成等同于<计数来源>(+N)的伤害。」
# 正例：shark_mk_iii／defend_in_depth／joint_operation／pound
# 反例（必须不命中，见测试）：mass_attack（既有 damage_counted_value 的地盘）、
#   未登记来源（"等同于敌方明牌数量的伤害"）、固定数值伤害。
# ══════════════════════════════════════════════════════════════════════════
DAMAGE_BY_SOURCE_RE = re.compile(
    PREFIX + r'对\s*1\s*个(?:(?P<rel>敌方|友方))?(?P<kind>' + '|'.join(TARGET_KINDS) +
    r')造成等同于(?P<src>[^，。]{1,24}?)(?P<mod>\s*\+\s*\d+)?\s*的伤害。?$')

# 本层补充的计数含义（**只补牌文级新含义**；三种已登记来源走 effects_counted_value）
EXTRA_DAMAGE_SOURCES = ('敌方手牌数', '友方单位类型数', '所有友方空军攻击力之和', '其他友方空军数')

# 空军＝effect_lang.TYPE_WORDS['空军'] 的同一份定义（惰性取，取不到就拒绝）
AIR_TYPES = ('fighter', 'bomber')


def _read_extra_source(gs, side, src, source_inst):
    """本层补充来源的运行时读数；说不清返回 None（调用方必须拒绝）。"""
    if src == '敌方手牌数':
        return len(gs.players[_other(side)].hand)
    if src == '友方单位类型数':
        return _unit_type_count(gs, side)
    if src == '所有友方空军攻击力之和':
        facts = gs.facts
        return sum(inst.current_stats(facts, gs)['attack']
                   for inst in gs.players[side].units_on_board()
                   if facts.get(inst.card_id)['type'] in AIR_TYPES)
    if src == '其他友方空军数':
        if source_inst is None:
            return None          # "其他"没有先行词 ⇒ 说不清，拒绝（不猜）
        facts = gs.facts
        return sum(1 for inst in gs.players[side].units_on_board()
                   if inst is not source_inst and facts.get(inst.card_id)['type'] in AIR_TYPES)
    return None


@pattern('damage_by_counted_source')
def _damage_by_counted_source(actions, side, text, card_id):
    """对 1 个（阵营／兵种）目标造成等同于<计数来源>的伤害（目标由玩家指定）。"""
    sentence = _sole_sentence(text)
    if sentence is None:
        return None
    match = DAMAGE_BY_SOURCE_RE.match(sentence)
    if match is None:
        return None
    kind = match.group('kind')
    rel = match.group('rel')
    src = match.group('src').strip()
    modifier = int(re.sub(r'\s+', '', match.group('mod'))[1:]) if match.group('mod') else 0
    if kind not in ('目标', '单位'):
        words = _type_words()
        if not words or kind not in words or not words[kind]:
            return None
    import effects_counted_value
    from effect_registry import build as _build
    if _build('damage_counted_value', None, None, sentence, None) is not None:
        return None                      # 既有层（damage_counted_value）先手，本层不抢（避免重复命中）
    counted = effects_counted_value.COUNT_SOURCES.get(src)
    if counted is None and src not in EXTRA_DAMAGE_SOURCES:
        return None
    based_on = src if counted is None else '已登记来源：%s' % src

    def run(actions_, side_, target=None, **_ignored):
        gs = getattr(actions_, 'gs', None)
        if gs is None:
            return {'ok': False, 'reason': '缺少对局上下文，无法读取数量', 'assumption': COUNT_ASSUMPTION}
        if target is None:
            return {'ok': False, 'reason': '该效果需要指定目标（玩家自选）',
                    'assumption': COUNT_ASSUMPTION}
        if getattr(target, 'zone', None) not in ON_BOARD:
            return {'ok': False, 'reason': '目标不在场上', 'assumption': COUNT_ASSUMPTION}
        if rel is not None:
            owner = side_ if rel == '友方' else _other(side_)
            if getattr(target, 'owner', None) != owner:
                return {'ok': False, 'reason': '目标阵营不符（需要%s）' % rel,
                        'assumption': COUNT_ASSUMPTION}
        if kind not in ('目标', '单位'):
            spec = {'types': _type_words()[kind], 'faction': None, 'factions': None}
            hit = _filter_hit(actions_, target, spec)
            if hit is None:
                return {'ok': False, 'reason': '兵种过滤校验器不可用，拒绝执行（不猜）',
                        'assumption': COUNT_ASSUMPTION}
            if not hit:
                return {'ok': False, 'reason': '目标不是「%s」' % kind,
                        'assumption': COUNT_ASSUMPTION}
        if counted is not None:
            base = effects_counted_value.count_value(gs, side_, counted)
        else:
            base = _read_extra_source(gs, side_, src, _ignored.get('source'))
        if base is None:
            return {'ok': False, 'reason': '该计数来源在当前上下文不可读（不猜）',
                    'assumption': COUNT_ASSUMPTION}
        amount = base + modifier
        actual = damage_unit(actions_, target, amount)
        return {'ok': True, 'damage': actual, 'damage_requested': amount, 'count': base,
                'modifier': modifier, 'count_source': src, 'based_on': based_on,
                'target': target.inst, 'assumption': COUNT_ASSUMPTION}

    return {'name': 'damage_by_counted_source', 'count_source': src, 'based_on': based_on,
            'modifier': modifier, 'run': run, 'requires_target': True, 'player_target': True,
            'requires_source': src == '其他友方空军数', 'limit': 1,
            'assumption': COUNT_ASSUMPTION}


# ══════════════════════════════════════════════════════════════════════════
# 模板 2：aoe_zone_damage_by_zone_count
#   「[前缀]对<战线>所有单位造成等同于该阵线单位数的伤害。」
# 正例：stars_stripes（敌方支援阵线）
# 反例：固定数值的 aoe_damage_zone（"对敌方支援阵线所有单位造成 2 点伤害。"）、
#   "对所有敌方目标造成等同于友方空军数的伤害。"（effects_aoe_scaled_by 的地盘）
# ══════════════════════════════════════════════════════════════════════════
AOE_ZONE_COUNT_RE = re.compile(
    PREFIX + r'对(?P<where>敌方支援阵线|敌方前线|支援阵线|前线)所有单位'
             r'造成等同于该阵线单位数的伤害。?$')


@pattern('aoe_zone_damage_by_zone_count')
def _aoe_zone_damage_by_zone_count(actions, side, text, card_id):
    """对该阵线所有单位造成等同于**该阵线单位数**的伤害（数量在一次结算里锁定）。"""
    sentence = _sole_sentence(text)
    if sentence is None:
        return None
    match = AOE_ZONE_COUNT_RE.match(sentence)
    if match is None:
        return None
    where = match.group('where')
    zone_words = getattr(_effect_lang(), 'ZONE_WORDS', None)
    if not zone_words:
        return None
    zone = zone_words.get(where.replace('敌方', ''))
    if zone is None:
        return None
    opp_only = where.startswith('敌方')

    def run(actions_, side_, target=None, **_ignored):
        gs = getattr(actions_, 'gs', None)
        if gs is None:
            return {'ok': False, 'reason': '缺少对局上下文，无法统计阵线单位',
                    'assumption': COUNT_ASSUMPTION}
        sides = (_other(side_),) if opp_only else (side_, _other(side_))
        victims = [inst for victim_side in sides
                   for inst in gs.players[victim_side].units_on_board()
                   if inst.zone == zone]
        value = len(victims)                 # 先锁定数量，再逐个结算
        hits, actual = [], {}
        import death_rules as _dr
        _dr.begin_death_batch(gs)
        try:
            for inst in victims:
                actual[inst.inst] = damage_unit(actions_, inst, value)
                hits.append(inst.inst)
        finally:
            _dr.end_death_batch(gs)
        return {'ok': True, 'damage': value, 'damage_requested': value, 'count': value,
                'zone': zone, 'hits': hits, 'actual_damage': actual,
                'assumption': COUNT_ASSUMPTION}

    return {'name': 'aoe_zone_damage_by_zone_count', 'zone': where, 'run': run,
            'requires_target': False, 'assumption': COUNT_ASSUMPTION}


# ══════════════════════════════════════════════════════════════════════════
# 模板 3：buff_chosen_by_per_count
#   「[前缀][前线]每有 1 个[其他][阵营]<限定词/兵种/词条>(单位)，使 1 个[阵营]<过滤>获得一次 +A+B。」
# 正例：unity_is_strength／counter_offensive／field_recon
# 反例：effects_scaling.self_buff_scaled 的地盘（"…，获得一次 +1+1。"，自指而非指向目标）、
#   计数词无法判定（"每有 1 个对战词条数不小于 2 的友方单位…"）
# ══════════════════════════════════════════════════════════════════════════
BUFF_CHOSEN_BY_COUNT_RE = re.compile(
    PREFIX + r'(?P<zone>前线)?每有\s*1\s*个(?P<other>其他)?(?:(?P<cside>友方|敌方))?'
             r'(?P<cqual>[^，。]{1,10}?)(?:单位)?[，,]\s*使\s*1\s*个'
             r'(?:(?P<trel>其他友方|友方|敌方))?(?P<tfilter>[^，。]{1,10}?)'
             r'获得一次\s*\+(?P<atk>\d+)\+(?P<def>\d+)。?$')


def _count_rule(side_word, qual, other_only):
    """计数条件：返回 (sides, spec)；spec = ('qualifier'|'filter'|'attribute'|'none', payload)。

    判定词表全部来自现场实现：限定词走 effect_lang.QUALIFIERS、兵种/阵营走
    effect_lang._parse_unit_filter、词条走 keywords.attribute_for_word；都不认 ⇒ None（拒绝）。
    """
    if side_word == '友方':
        sides = ('self',)
    elif side_word == '敌方':
        sides = ('opp',)
    else:
        sides = ('self', 'opp')            # 无阵营词 ⇒ 双方（沿用既有口径）
    if not qual:
        return sides, ('none', None)
    parsed = _qualifier_spec(qual)
    if parsed:
        return sides, ('qualifier', parsed)
    spec = _filter_spec(qual)
    if spec is not None:
        return sides, ('filter', spec)
    attribute = _attr_for_word(qual)
    if attribute is not None:
        return sides, ('attribute', attribute)
    return None


def _count_units(actions_, side_, sides, rule, zone, other_only, source_inst):
    """按计数条件数单位；校验器不可用时返回 None（≠ 0）。"""
    gs = actions_.gs
    kind, payload = rule
    total = 0
    for relative in sides:
        target_side = side_ if relative == 'self' else _other(side_)
        for inst in gs.players[target_side].units_on_board():
            if other_only and source_inst is not None and inst is source_inst:
                continue
            if zone and inst.zone != zone:
                continue
            if kind == 'qualifier':
                hit = _qualifier_hit(actions_, inst, payload)
            elif kind == 'filter':
                hit = _filter_hit(actions_, inst, payload)
            elif kind == 'attribute':
                hit = payload in gs.facts.effective_attributes(inst)
            else:
                hit = True
            if hit is None:
                return None
            if hit:
                total += 1
    return total


def _target_passes(actions_, side_, target, trel, tfilter):
    """目标侧校验：阵营词＋过滤词；返回 (ok, reason)。"""
    if getattr(target, 'zone', None) not in ON_BOARD:
        return False, '目标不在场上'
    if trel is not None:
        owner = side_ if trel in ('友方', '其他友方') else _other(side_)
        if getattr(target, 'owner', None) != owner:
            return False, '目标阵营不符（需要%s）' % trel
    if tfilter:
        spec = _filter_spec(tfilter)
        if spec is None:
            return False, '目标过滤词「%s」解析不了（不猜）' % tfilter
        hit = _filter_hit(actions_, target, spec)
        if hit is None:
            return False, '兵种/阵营过滤校验器不可用，拒绝执行（不猜）'
        if not hit:
            return False, '目标不满足「%s」' % tfilter
    return True, ''


@pattern('buff_chosen_by_per_count')
def _buff_chosen_by_per_count(actions, side, text, card_id):
    """每有 1 个<计数条件>单位，使 1 个<过滤>获得一次 +A+B（目标由玩家指定，施加 N 次）。"""
    sentence = _sole_sentence(text)
    if sentence is None:
        return None
    match = BUFF_CHOSEN_BY_COUNT_RE.match(sentence)
    if match is None:
        return None
    rule = _count_rule(match.group('cside'), (match.group('cqual') or '').strip(),
                       bool(match.group('other')))
    if rule is None:
        return None
    zone = 'frontline' if match.group('zone') else None
    tfilter = (match.group('tfilter') or '').strip()
    if tfilter and _filter_spec(tfilter) is None:
        return None
    atk, defe = int(match.group('atk')), int(match.group('def'))
    trel = match.group('trel')
    other_only = bool(match.group('other'))
    sides, condition = rule

    def run(actions_, side_, target=None, **_ignored):
        if getattr(actions_, 'gs', None) is None:
            return {'ok': False, 'reason': '缺少对局上下文，无法读取数量',
                    'assumption': CHOSEN_ASSUMPTION}
        if target is None:
            return {'ok': False, 'reason': '该效果需要指定目标（玩家自选）',
                    'assumption': CHOSEN_ASSUMPTION}
        ok, reason = _target_passes(actions_, side_, target, trel, tfilter)
        if not ok:
            return {'ok': False, 'reason': reason, 'assumption': CHOSEN_ASSUMPTION}
        times = _count_units(actions_, side_, sides, condition, zone, other_only,
                             _ignored.get('source'))
        if times is None:
            return {'ok': False, 'reason': '计数条件校验器不可用，拒绝执行（不猜）',
                    'assumption': CHOSEN_ASSUMPTION}
        if times:
            target.attack_delta += atk * times
            target.defense_delta += defe * times
            actions_.mutations.append(Mutation('buff_scaled', target, value=times,
                                               attack=atk * times, defense=defe * times,
                                               based_on='每有 1 个%s单位'
                                                        % (match.group('cqual') or '') + (
                                                            '（%s）' % '前线' if zone else '')))
        return {'ok': True, 'times': times, 'attack': atk * times, 'defense': defe * times,
                'target': target.inst, 'zone': zone or '全场',
                'assumption': CHOSEN_ASSUMPTION}

    return {'name': 'buff_chosen_by_per_count', 'attack': atk, 'defense': defe,
            'zone': zone, 'run': run, 'requires_target': True, 'player_target': True,
            'assumption': CHOSEN_ASSUMPTION}


# ══════════════════════════════════════════════════════════════════════════
# 模板 4：aoe_buff_by_distinct_types（整组）
#   「[前缀]友方单位每有一种单位类型，使所有友方<过滤>获得一次 +A+B。」
# 正例：focused_attack
# ══════════════════════════════════════════════════════════════════════════
AOE_BY_TYPES_RE = re.compile(
    PREFIX + r'友方单位每有一种单位类型[，,]\s*使所有友方(?P<tfilter>[^，。]{1,12}?)'
             r'获得一次\s*\+(?P<atk>\d+)\+(?P<def>\d+)。?$')


@pattern('aoe_buff_by_distinct_types')
def _aoe_buff_by_distinct_types(actions, side, text, card_id):
    """使所有友方<过滤>获得（友方单位**类型去重数** × A/B）的一次性增益。"""
    sentence = _sole_sentence(text)
    if sentence is None:
        return None
    match = AOE_BY_TYPES_RE.match(sentence)
    if match is None:
        return None
    tfilter = (match.group('tfilter') or '').strip()
    spec = _filter_spec(tfilter) if tfilter else {'types': None}
    if spec is None:
        return None
    atk, defe = int(match.group('atk')), int(match.group('def'))

    def run(actions_, side_, target=None, **_ignored):
        gs = getattr(actions_, 'gs', None)
        if gs is None:
            return {'ok': False, 'reason': '缺少对局上下文，无法读取数量',
                    'assumption': COUNT_ASSUMPTION}
        count = _unit_type_count(gs, side_)
        hits, skipped = [], []
        for inst in gs.players[side_].units_on_board():
            hit = _filter_hit(actions_, inst, spec)
            if hit is None:
                return {'ok': False, 'reason': '兵种/阵营过滤校验器不可用，拒绝执行（不猜）',
                        'assumption': COUNT_ASSUMPTION}
            if not hit:
                skipped.append(inst.inst)
                continue
            if count:
                inst.attack_delta += atk * count
                inst.defense_delta += defe * count
            hits.append(inst.inst)
        if count and hits:
            actions_.mutations.append(Mutation('buff_scaled', None, value=count,
                                               attack=atk * count, defense=defe * count,
                                               hits=hits, based_on='友方单位类型数'))
        return {'ok': True, 'count': count, 'attack': atk * count, 'defense': defe * count,
                'hits': hits, 'skipped': skipped, 'assumption': COUNT_ASSUMPTION}

    return {'name': 'aoe_buff_by_distinct_types', 'attack': atk, 'defense': defe,
            'filter': tfilter, 'run': run, 'requires_target': False,
            'assumption': COUNT_ASSUMPTION}


# ══════════════════════════════════════════════════════════════════════════
# 模板 5：buff_chosen_by_distinct_types（单体指向）
#   「[前缀]友方单位每有一种单位类型，使 1 个[阵营]<过滤>获得一次 +A+B。」
# 正例：combined_arms
# ══════════════════════════════════════════════════════════════════════════
CHOSEN_BY_TYPES_RE = re.compile(
    PREFIX + r'友方单位每有一种单位类型[，,]\s*使\s*1\s*个'
             r'(?:(?P<trel>其他友方|友方|敌方))?(?P<tfilter>[^，。]{1,12}?)'
             r'获得一次\s*\+(?P<atk>\d+)\+(?P<def>\d+)。?$')


@pattern('buff_chosen_by_distinct_types')
def _buff_chosen_by_distinct_types(actions, side, text, card_id):
    """使 1 个<过滤>获得（友方单位**类型去重数** × A/B）的增益；目标由玩家指定。"""
    sentence = _sole_sentence(text)
    if sentence is None:
        return None
    match = CHOSEN_BY_TYPES_RE.match(sentence)
    if match is None:
        return None
    tfilter = (match.group('tfilter') or '').strip()
    if tfilter and _filter_spec(tfilter) is None:
        return None
    trel = match.group('trel')
    atk, defe = int(match.group('atk')), int(match.group('def'))

    def run(actions_, side_, target=None, **_ignored):
        gs = getattr(actions_, 'gs', None)
        if gs is None:
            return {'ok': False, 'reason': '缺少对局上下文，无法读取数量',
                    'assumption': CHOSEN_ASSUMPTION}
        if target is None:
            return {'ok': False, 'reason': '该效果需要指定目标（玩家自选）',
                    'assumption': CHOSEN_ASSUMPTION}
        ok, reason = _target_passes(actions_, side_, target, trel, tfilter)
        if not ok:
            return {'ok': False, 'reason': reason, 'assumption': CHOSEN_ASSUMPTION}
        count = _unit_type_count(gs, side_)
        if count:
            target.attack_delta += atk * count
            target.defense_delta += defe * count
            actions_.mutations.append(Mutation('buff_scaled', target, value=count,
                                               attack=atk * count, defense=defe * count,
                                               based_on='友方单位类型数'))
        return {'ok': True, 'count': count, 'attack': atk * count, 'defense': defe * count,
                'target': target.inst, 'assumption': CHOSEN_ASSUMPTION}

    return {'name': 'buff_chosen_by_distinct_types', 'attack': atk, 'defense': defe,
            'run': run, 'requires_target': True, 'player_target': True,
            'assumption': CHOSEN_ASSUMPTION}


# ══════════════════════════════════════════════════════════════════════════
# 模板 6：buff_target_by_lane_distinct_types
#   「[前缀]指向 1 个[阵营]<过滤>，同一阵线每有一种非坦克类型，使其获得一次 +A+B。」
# 正例：henschel_hs_126
# 未核实：「非坦克类型」读作 type ≠ 'tank'（牌文唯一可判读法）；"同一阵线"取**目标所在**的阵线。
# ══════════════════════════════════════════════════════════════════════════
LANE_DISTINCT_TYPES_RE = re.compile(
    PREFIX + r'指向\s*1\s*个(?:(?P<trel>友方))?(?P<tfilter>[^，。]{1,10}?)[，,]\s*'
             r'同一阵线每有一种非坦克类型[，,]\s*使其获得一次\s*\+(?P<atk>\d+)\+(?P<def>\d+)。?$')

LANE_TYPES_ASSUMPTION = ('计数在结算时读取；「同一阵线」＝目标所在阵线；「非坦克类型」读作 '
                         'type != tank（牌文唯一可判读法，未核实）；被抑制/压制/隐蔽的单位仍计入')


@pattern('buff_target_by_lane_distinct_types')
def _buff_target_by_lane_distinct_types(actions, side, text, card_id):
    """指向 1 个友方坦克：其所在阵线每有一种非坦克类型，使其获得一次 +A+B。"""
    sentence = _sole_sentence(text)
    if sentence is None:
        return None
    match = LANE_DISTINCT_TYPES_RE.match(sentence)
    if match is None:
        return None
    tfilter = (match.group('tfilter') or '').strip()
    if tfilter and _filter_spec(tfilter) is None:
        return None
    atk, defe = int(match.group('atk')), int(match.group('def'))

    def run(actions_, side_, target=None, **_ignored):
        gs = getattr(actions_, 'gs', None)
        if gs is None:
            return {'ok': False, 'reason': '缺少对局上下文，无法读取数量',
                    'assumption': LANE_TYPES_ASSUMPTION}
        if target is None:
            return {'ok': False, 'reason': '该效果需要指定目标（玩家自选）',
                    'assumption': LANE_TYPES_ASSUMPTION}
        ok, reason = _target_passes(actions_, side_, target, '友方', tfilter)
        if not ok:
            return {'ok': False, 'reason': reason, 'assumption': LANE_TYPES_ASSUMPTION}
        facts = gs.facts
        types = {facts.get(inst.card_id)['type'] for inst in gs.players[side_].units_on_board()
                 if inst.zone == target.zone and facts.get(inst.card_id)['type'] != 'tank'}
        count = len(types)
        if count:
            target.attack_delta += atk * count
            target.defense_delta += defe * count
            actions_.mutations.append(Mutation('buff_scaled', target, value=count,
                                               attack=atk * count, defense=defe * count,
                                               based_on='同一阵线非坦克类型数'))
        return {'ok': True, 'count': count, 'types': sorted(types), 'zone': target.zone,
                'attack': atk * count, 'defense': defe * count, 'target': target.inst,
                'assumption': LANE_TYPES_ASSUMPTION}

    return {'name': 'buff_target_by_lane_distinct_types', 'attack': atk, 'defense': defe,
            'run': run, 'requires_target': True, 'player_target': True,
            'assumption': LANE_TYPES_ASSUMPTION}


# ══════════════════════════════════════════════════════════════════════════
# 模板 7／8：攻击力 := 当前防御力
#   · attack_set_equal_defense_any：「[前缀]使 1 个[阵营]<过滤>的攻击力等同于其防御力。」
#         正例 naval_support（无阵营词 ⇒ 目标由玩家给，不额外判阵营）
#         注：带"友方"的正则已有历史模板 set_attack_equal_defense 承接（历史优先级在前），
#             本模板只在它不命中时生效，**不改**它的口径。
#   · defense_then_attack_set_equal_defense：
#         「[前缀]使 1 个**友方**<过滤>获得 ±N 防御力，使其攻击力等同于其防御力。」正例 tiger_moth
#         顺序敏感：第二条读的是**加过 ±N 之后**的当前防御（`current_stats(facts, gs)`）。
#         "友方"必需：无阵营词的同形牌（synthetic_rubber）已被历史 defense_delta 承接，
#         本层不产生第二条重复命中（该牌的第二子句被丢弃是既有缺陷，见模块 docstring）。
# 写回方式与历史 set_attack_equal_defense 完全一致：`set_attack_delta(defense − base_attack)`。
# ══════════════════════════════════════════════════════════════════════════
ATTACK_EQ_DEF_RE = re.compile(
    PREFIX + r'使\s*1\s*个(?:(?P<trel>其他友方|友方|敌方))?(?P<tfilter>[^，。]{0,8}?)'
             r'的攻击力等同于其防御力。?$')
DEF_THEN_ATTACK_EQ_RE = re.compile(
    PREFIX + r'使\s*1\s*个(?P<trel>友方)(?P<tfilter>[^，。]{0,8}?)获得\s*'
             r'(?P<sign>[+-])(?P<n>\d+)\s*防御力[，,]\s*使其攻击力等同于其防御力。?$')


def _set_attack_equal_defense(actions_, target):
    stats = target.current_stats(actions_.gs.facts, actions_.gs)
    target.set_attack_delta(stats['defense'] - stats['base_attack'])
    return stats['defense']


@pattern('attack_set_equal_defense_any')
def _attack_set_equal_defense_any(actions, side, text, card_id):
    """使 1 个<过滤>的攻击力等同于其防御力（目标由玩家指定；无阵营词则不判阵营）。"""
    sentence = _sole_sentence(text)
    if sentence is None:
        return None
    match = ATTACK_EQ_DEF_RE.match(sentence)
    if match is None:
        return None
    tfilter = (match.group('tfilter') or '').strip()
    if tfilter == '单位':
        tfilter = ''                        # 裸"单位"＝不筛（与 _parse_unit_filter 同口径）
    if tfilter and _filter_spec(tfilter) is None:
        return None
    trel = match.group('trel')

    def run(actions_, side_, target=None, **_ignored):
        if getattr(actions_, 'gs', None) is None:
            return {'ok': False, 'reason': '缺少对局上下文，无法读取面板'}
        if target is None:
            return {'ok': False, 'reason': '该效果需要指定目标（玩家自选）'}
        ok, reason = _target_passes(actions_, side_, target, trel, tfilter)
        if not ok:
            return {'ok': False, 'reason': reason}
        value = _set_attack_equal_defense(actions_, target)
        actions_.mutations.append(Mutation('set_stats', target, attack=value,
                                           source='攻击力等同于防御力'))
        return {'ok': True, 'attack': value, 'target': target.inst}

    return {'name': 'attack_set_equal_defense_any', 'run': run, 'requires_target': True,
            'player_target': True}


@pattern('defense_then_attack_set_equal_defense')
def _defense_then_attack_set_equal_defense(actions, side, text, card_id):
    """使 1 个友方单位先获得 ±N 防御力，再使其攻击力等同于（已加成的）当前防御力。"""
    sentence = _sole_sentence(text)
    if sentence is None:
        return None
    match = DEF_THEN_ATTACK_EQ_RE.match(sentence)
    if match is None:
        return None
    tfilter = (match.group('tfilter') or '').strip()
    if tfilter == '单位':
        tfilter = ''
    if tfilter and _filter_spec(tfilter) is None:
        return None
    value = int(match.group('sign') + match.group('n'))
    trel = match.group('trel')

    def run(actions_, side_, target=None, **_ignored):
        if getattr(actions_, 'gs', None) is None:
            return {'ok': False, 'reason': '缺少对局上下文，无法读取面板'}
        if target is None:
            return {'ok': False, 'reason': '该效果需要指定目标（玩家自选）'}
        ok, reason = _target_passes(actions_, side_, target, trel, tfilter)
        if not ok:
            return {'ok': False, 'reason': reason}
        target.defense_delta += value
        attack = _set_attack_equal_defense(actions_, target)
        actions_.mutations.append(Mutation('set_stats', target, attack=attack, defense=value,
                                           source='+防御力后攻击力等同于防御力'))
        return {'ok': True, 'defense': value, 'attack': attack, 'target': target.inst}

    return {'name': 'defense_then_attack_set_equal_defense', 'defense': value, 'run': run,
            'requires_target': True, 'player_target': True}


# ══════════════════════════════════════════════════════════════════════════
# 模板 9：add_named_to_deck_per_count
#   「[前缀]友方卡组每有 N 张牌，将 1 张“X”加入卡组。」
# 正例：4th_alpini_regiment（每 10 张 ⇒ 牌库张数 // 10 张复制）
# 未核实：「加入卡组」＝加入牌库底、**不洗切**（牌文写的是加入而不是洗入）；同名多张取解析器第一张。
# ══════════════════════════════════════════════════════════════════════════
DECK_PER_COUNT_RE = re.compile(
    PREFIX + r'友方卡组每有\s*(?P<per>\d+)\s*张牌[，,]\s*将\s*1\s*张[“”](?P<name>[^””]+)[“”]'
             r'加入卡组。?$')

DECK_ASSUMPTION = ('「加入卡组」＝加入牌库**底**、不洗切（牌文写的是"加入"而不是"洗入"，未核实）；'
                   '同名多张取 spawn_ops.resolve_named_unit 的第一张；张数在结算时读牌库长度')


@pattern('add_named_to_deck_per_count')
def _add_named_to_deck_per_count(actions, side, text, card_id):
    """牌库每有 N 张牌就加入 1 张“X”（份数＝结算时牌库长度 // N）。"""
    sentence = _sole_sentence(text)
    if sentence is None:
        return None
    match = DECK_PER_COUNT_RE.match(sentence)
    if match is None:
        return None
    per = int(match.group('per'))
    if per <= 0:
        return None
    name = match.group('name')

    def run(actions_, side_, target=None, **_ignored):
        gs = getattr(actions_, 'gs', None)
        if gs is None:
            return {'ok': False, 'reason': '缺少对局上下文，无法读取牌库',
                    'assumption': DECK_ASSUMPTION}
        from spawn_ops import resolve_named_unit
        request = resolve_named_unit(gs.facts, name)
        if not request.ok:
            return {'ok': False, 'reason': request.reason, 'named': name,
                    'assumption': DECK_ASSUMPTION}
        player = gs.players[side_]
        times = len(player.deck) // per
        added = []
        for _ in range(times):
            inst = gs.new_instance(request.card_id, side_, 'deck')
            player.deck.append(inst)          # 与 effect_lang._shuffle_named 同一写入方式
            added.append(inst.inst)
        if added:
            actions_.mutations.append(Mutation('add_to_deck', None, side=side_,
                                               count=len(added), card_id=request.card_id))
        return {'ok': True, 'added': added, 'count': len(added), 'per': per,
                'deck_size': len(player.deck), 'named': name,
                'named_card_id': request.card_id, 'assumption': DECK_ASSUMPTION}

    return {'name': 'add_named_to_deck_per_count', 'per': per, 'card_name': name,
            'run': run, 'requires_target': False, 'assumption': DECK_ASSUMPTION}


# 本层模板在全局择优顺序里的位置：全部排在历史 PRIORITY 与既有层声明之后
# （既有 damage_counted_value／effects_aoe_scaled_by／effects_scaling 先手，本层只补空缺）。
declare_priority(PRIORITY)
