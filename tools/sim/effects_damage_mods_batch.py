"""减伤／上限／翻倍（含"对抗某兵种"）与"受伤触发"族层（ITEM-0091 族批）。

写域：本文件 + 自己的测试；**不改** `passives.py`／`combat.py`／`effect_lang.py`／
`receipt_*`／任何既有测试。需要共享文件配合的地方全部列在下面"交接"里。

## 为什么这些牌此前没有编译

`effects_aura` 的四条"受到的伤害"被动是**整句锚定 + 无计数**：
`_sole_effect_match` 要求剥掉从句后"整张牌只有这一句"，且正文出现 `每`／`等同于` 一律拒绝。
本族剩下的牌正好卡在两类边界上：

  · **计数型减伤**：值＝计数 × 单价，编译期不可知
    （`m6`「每有 1 个攻击力不小于 4 的友方单位，友方总部受到的伤害 -1。」／
     `48th_armored_infantry`「每有 1 个相邻单位，受到的伤害 -2。」）；
  · **本回合累计上限**（`seagull`「每回合，友方总部累计失去的防御力至多为 4。」）；
  · **受伤触发的 body**（`kings_own_scottish`「钳击：本单位受到伤害时，改为由钳击同伴承受。」／
    `gladiator_escort`「“斯特林 Mk I S3”受到伤害时，改为由本单位承受。」）；
  · **输出向群体倍率**（`71st_zhytomyr`「友方伏击单位造成的对战伤害翻倍。」）。

本层只做**规格登记 + 可复用的解析/执行体**：不改减伤结算顺序（先倍率→再固定减伤→最后上限，
所有者指令）、不另写一份战斗层逻辑、不新开第二条伤害路径。

## 交接（Lead 第 24 批**已全部落地**；本层随后只按接线后的契约对齐测试）

**已落地的调用形状（冻结：改动前先看这里）**

  · `passives.PASSIVE_TEMPLATES` 已含本层 4 个被动模板名；
  · `passives.combat_damage`：`delta, _step = spec_delta(gs, spec, 'self', source=victim)`，
    `scope` 允许 `self_combat` 与 `self_all_damage` 两种；
  · `passives.hq_damage`：`delta, _step = spec_delta(...)`，循环后
    `capped, _steps = cap_hq_damage(gs, side, value, specs)`；
  · `damage.damage_hq`：`amount, _steps = cap_hq_damage(gs, side, amount, board_specs(gs, side))`；
  · `passives.attacker_multiplier`：`group_mult, group_steps = group_multiplier(gs, attacker,
    board_specs(gs, attacker.owner))`；
  · `event_hooks.on_unit_damaged`：末尾追加 `on_unit_damaged_bodies(actions, inst, amount)`
    （既有 `damaged` 事件链：`damage.damage_unit` → `drain_events(Event('damaged'))` →
    `triggers.DamagedTriggerRule` → `event_hooks.on_unit_damaged` → 本层 body）。

  ⇒ 本层 `spec_delta` / `cap_hq_damage` 返回 **`(值, 明细)` 元组**，`group_multiplier` 返回
  **`(倍率, 明细)` 元组**（消费点按元组解包）；改签名前必须同步改共享文件，否则接线再次断裂。

**已在测试里如实标记、仍需 Lead 处理的**两个共享文件问题**（本层写域之外）**

  1. **`cap_hq_damage` 被重复调用**：`passives.hq_damage`（第 147 行）与 `damage.damage_hq`
     （第 18 行）**两处都调**，同一笔总部伤害会被预扣两次本回合额度——实测
     「`seagull` 在场、上限 4、3 点总部伤害」在攻击路径上只结算 **1** 点（应为 3，账本记到 4）。
     修法＝两处只保留一处（建议留在 `damage.damage_hq`：它是唯一的扣血点）。
     `HqCapWiringTests.test_attack_path_does_not_consume_the_cap_twice` 会 skip 并打印该读数，
     修好后自动转为正向断言。
  2. **`event_hooks` 的 `_damage_body_depth` 守卫挡不住要挡的那条链**：转移里那次
     `damage_unit` 的 `damaged` 事件被 `drain_events` **排队**到外层再派发，那时深度已归零。
     真正生效的是本层 `claim_redirect_mark`（认领即消费的标记）。守卫留着无害，
     但**不要**据此删掉标记，否则两个同牌互相钳击会互相转移成无限链（实测挂死）。

3. **冻结读数（Lead 写域）**：本层让 6 张牌从"未命中"变成"命中"
   （complete +5／partial +1／unmatched −6；unwired_total +6／categorized +5），
   因此 `test_sim_final_claims_audit.py` 的 `compile_complete`／`compile_unmatched`／
   `unwired_*`，以及 `test_sim_gap_cost_ranking.py` 的 `exact_match >= 30`
   （`gladiator_escort` 离开缺口清单后实测 29）需要在整合时一并更新。
   逐层净增量可复核：同一进程里先把本层模板从 `effect_registry.PATTERNS` 摘掉再算一次，
   两次读数相减（其余并行批次的贡献在两次读数里相同，会相互抵消）。

## 与既有模板的分工（边界，不抢形状）

  · `effects_aura` 的四条常量型被动继续由它承担：本层正则要求出现 `每有`／`每回合…累计`／
    `改为由…承受`／`友方X单位造成的对战伤害翻倍`，常量型牌文一个字都不匹配。
  · `scaling_program`（规划器，不是层）已把 `m6` 的计数**规划**出来
    （`PINNED_PLANS['m6'] = ('hq_damage_reduction_per_count', 'filtered_unit_count', True)`），
    但当时没有消费点（`effects_scaling_batch` 记的就是这条）。本层**复用**它的过滤解析
    （`scaling_program.parse_filter` → `UnitFilter.count`）与相邻口径
    （`position_rules.adjacent_count`，所有者裁定 R11），不写第二份计数实现。
    为避免与规划器形状名冲突（`test_sim_scaling_program` 断言"形状名不得是已注册模板"），
    本层模板名一律另取。
  · `252nd_rifles_vet`「无法被压制或被抑制。对抗陆军时，受到的对战伤害 -1。」**整条拒绝**：
    首句里的「无法被压制」在引擎里没有任何消费者（`effects_restriction_conjunction` 第 34-36 行
    已按同一纪律拒绝，`facts.Instance.pin` 不查 `protect_flags`）。只编译第二句＝把部分语义
    当完整，本层不做；等「无法被压制」有消费者后再放开多句形状。

## 未做（如实列出，原因在报告里）

  · 「受到的伤害减半」／「受到的伤害上限为 N」：卡池无同形真实牌文（`national_fire_service`
    的"每次…至多为 1"已由既有**反制车道**实现：`turn_flow.begin` 激活 ＋ `damage.damage_hq`
    上限 ＋ `turn_flow.end` 清理，本层不重复实现）。
  · `royal_ulster_rifles`／`sisu`／`retaliation`（友方**总部**受伤时…）：**总部受伤没有事件**
    （`damage_hq` 只写 log／mutation），body 无触发面可挂。
  · `kv2`（重甲也降低指令伤害）／`stug_iiig`（无视重甲）：重甲与指令/效果伤害的交互未建模。
  · `392nd_rifles_vet`（所有友方**受伤**单位具有 +2 攻击力）：筛选词是状态词，
    `effect_lang._parse_unit_filter` 拒绝；改 `auras.py`＋筛选器属共享文件，且属 T7/T8 光环族。

随机：本层只登记规格与解析，**不调用 rng**。
"""
import re

from actions import Mutation
from effect_registry import declare_priority, pattern
from facts import FRONTLINE, SUPPORT

# 本层模板的择优顺序（＝定义顺序）。正例在加入本层前**全部是未命中牌**（逐卡 pin 在测试里），
# 且与既有模板**不共现**，因此声明顺序不影响任何既有牌的选中模板。
PRIORITY = ('passive_hq_reduction_per_unit',
            'passive_unit_reduction_per_neighbor',
            'passive_hq_cumulative_damage_cap',
            'damaged_transfer_to_pincer_partner',
            'damaged_transfer_to_self_from_named',
            'passive_group_combat_multiplier')

# 需要 Lead 加进 `passives.PASSIVE_TEMPLATES` 的模板名（被动规格）
PASSIVE_TEMPLATE_NAMES = ('passive_hq_reduction_per_unit',
                          'passive_unit_reduction_per_neighbor',
                          'passive_hq_cumulative_damage_cap',
                          'passive_group_combat_multiplier')
# 需要 Lead 在 `event_hooks.on_unit_damaged` 挂上的受伤触发 body 模板名
DAMAGED_BODY_TEMPLATE_NAMES = ('damaged_transfer_to_pincer_partner',
                              'damaged_transfer_to_self_from_named')

_ON_BOARD = (SUPPORT, FRONTLINE)

PASSIVE_NOTE = ('这是被动修正：本层只**登记规格**（与 effects_aura 的四条同形：'
                '{ok, passive, spec, note}），真正的取数由本模块的解析函数完成；'
                '结算顺序不变——先倍率 → 再固定减伤 → 最后上限（所有者指令，非官方条文）')
WIRING_PASSIVE = ('已接线（Lead 第 24 批）：passives.PASSIVE_TEMPLATES 已含本模板名，'
                  '消费点按 (值, 明细) 元组解包调用 spec_delta／cap_hq_damage／group_multiplier')
WIRING_DAMAGED = ('已接线（Lead 第 24 批）：event_hooks.on_unit_damaged 末尾追加 '
                  'effects_damage_mods_batch.on_unit_damaged_bodies(actions, inst, amount)')

TRANSFER_ASSUMPTION = (
    '转移由本层 body 执行：先把受击单位**本次**受到的伤害还回去，再让承受方经既有'
    '`damage.damage_unit` 承担等量伤害。本实现落在既有 `damaged` 派发点（`damage.damage_unit`'
    '在**死亡结算之前**派发），因此"会不会因此被消灭"与原文一致；但**时序不完全等价**'
    '（官方是否在伤害落定前改换目标是未核实项）。只做**一层**转移：承受方挨的这一次会被'
    '`claim_redirect_mark` 标记并认领，认领后拒绝再转移（`drain_events` 是可重入队列，'
    '布尔"正在转移中"标记挡不住排队后的第二次派发）；下一次**独立**伤害照常可转移。'
    '承受方免疫时该伤害作废（与实际结算一致）。')

# 句首触发从句的**掩码形态**：`effect_lang.mask_trigger_clauses` 用等长 〇 覆盖从句后
# 仍须命中（`_matches` 的统一守卫不变式），故每个正则会同时吃原文与 `〇+，` 前缀。
_MASK_PREFIX = r'^(?:〇+[，,]\s*)?'

# ── 六条模板的整句形状（`fullmatch`，多一句就整条拒绝，不做半编译）──────
# 正例 m6「每有 1 个攻击力不小于 4 的友方单位，友方总部受到的伤害 -1。」
COUNTED_HQ_REDUCTION_RE = re.compile(
    _MASK_PREFIX + r'每有 *(?P<per>\d+) *个(?P<filter>[^，。；]{1,30})[，,]'
                   r'友方总部受到的伤害 *-(?P<value>\d+) *。?$')
# 正例 48th_armored_infantry「每有 1 个相邻单位，受到的伤害 -2。」
COUNTED_UNIT_REDUCTION_RE = re.compile(
    _MASK_PREFIX + r'每有 *(?P<per>\d+) *个相邻单位[，,]'
                   r'受到的伤害 *-(?P<value>\d+) *。?$')
# 正例 seagull「每回合，友方总部累计失去的防御力至多为 4。」
HQ_CUMULATIVE_CAP_RE = re.compile(
    _MASK_PREFIX + r'每回合[，,] *友方总部累计失去的防御力至多为 *(?P<cap>\d+) *。?$')
# 正例 kings_own_scottish「钳击：本单位受到伤害时，改为由钳击同伴承受。」
# 「钳击：」是**钳击门控**前缀，必须真的在牌文里（`_matches` 要求本模板声明 `pincer_gated`）；
# 掩码形态（从句被替换成等长 〇）走第二支，只为通过统一守卫的不变式。
PINCER_TRANSFER_RE = re.compile(
    r'^(?:钳击：\s*本单位受到伤害时[，,]\s*|〇+[，,]\s*)改为由钳击同伴承受 *。?$')
# 正例 gladiator_escort「“斯特林 Mk I S3”受到伤害时，改为由本单位承受。」
# 卡名是**从牌文解析出来的**（不硬编码）：`watched_names` 在运行期与该受害者卡名比对。
NAMED_TRANSFER_RE = re.compile(
    r'^(?:[“"](?P<name>[^”"]{1,24})[”"]受到伤害时[，,]\s*|〇+[，,]\s*)'
    r'改为由本单位承受 *。?$')
# 正例 71st_zhytomyr「友方伏击单位造成的对战伤害翻倍。」
GROUP_MULTIPLIER_RE = re.compile(
    _MASK_PREFIX + r'友方(?P<filter>[^，。；]{1,10}?)单位造成的对战伤害翻倍 *。?$')

# 每回合累计上限的账本键（按**回合号自键**，不需要显式清零；与 dead_by_turn 同纪律）
HQ_LOSS_LEDGER = 'hq_defense_loss_by_turn'
# "本次伤害是转移来的"标记（**认领即消费**，见 `claim_redirect_mark`）：只做一层转移
REDIRECT_MARK = '_damage_redirect_incoming'


def _body(text):
    return (text or '').strip()


def _event_amount(value, name='amount'):
    """事件量契约：**复用** `effects_hq_defense._event_amount`（不写第二份校验）。

    那只函数明确排除 `bool`（它是 int 的子类）、拒绝浮点/字符串/负数。取不到它就**拒绝**，
    不退回"自己猜一份"。
    """
    try:
        from effects_hq_defense import _event_amount as shared
    except ImportError as exc:                                   # pragma: no cover
        return False, '事件量契约不可用（effects_hq_defense 取不到：%r）' % exc
    return shared(value, name)


def _parse_unit_filter(raw):
    """过滤段解析**复用** `scaling_program.parse_filter`（同一份口径，不重写）。

    取不到规划器、或该段解析不了（`_FilterUnparsed`／`_ParserUnavailable`）一律返回 None
    —— 调用方必须据此**拒绝编译**（宁可不命中，也不自己猜一套筛选规则）。
    """
    try:
        import scaling_program
    except ImportError:                                          # pragma: no cover
        return None
    try:
        return scaling_program.parse_filter(raw)
    except Exception:                                            # noqa: BLE001
        return None


def _filter_from_spec(desc):
    """把规格里的过滤描述还原成 `UnitFilter`（元组字段可能被 JSON 化成列表）。"""
    try:
        import scaling_program
    except ImportError:                                          # pragma: no cover
        return None
    try:
        fields = dict(desc['filter'])
    except (KeyError, TypeError):
        return None
    for key in ('sides', 'types', 'factions'):
        if key in fields:
            fields[key] = tuple(fields[key])
    try:
        return scaling_program.UnitFilter(**fields)
    except TypeError:
        return None


def _compiled_for(gs, inst):
    """该实例牌文编译出的模板（被抑制则视为无牌文）。"""
    text = gs.facts.effective_text(inst)
    if not text or not text.strip():
        return None
    import effect_lang
    return effect_lang.compile_effect(text, gs.facts.get(inst.card_id).get('type'))


# ── 模板 1：每有 1 个<筛选>，友方总部受到的伤害 -N ────────────────
# 正例：m6（1 张）。反例（必须不命中，测试逐条 pin）：
#   · 593rd_jasco「友方总部受到的伤害 -1。」——无计数（既有 hq_damage_reduction 承担）；
#   · 48th_armored_infantry「每有 1 个相邻单位，受到的伤害 -2。」——主体不是总部；
#   · 合成「每有 2 个友方单位，友方总部受到的伤害 -1。」——取整口径未核实 → 拒绝。
@pattern('passive_hq_reduction_per_unit')
def _passive_hq_reduction_per_unit(actions, side, text, card_id):
    """「每有 1 个<筛选>，友方总部受到的伤害 -N。」（计数型总部减伤）。"""
    match = COUNTED_HQ_REDUCTION_RE.fullmatch(_body(text))
    if match is None:
        return None
    if int(match.group('per')) != 1:
        return None                     # 「每有 2 个…」的取整口径未核实
    unit_filter = _parse_unit_filter(match.group('filter'))
    if unit_filter is None:
        return None
    value = int(match.group('value'))
    spec = {'scope': 'hq', 'side': 'self', 'per_count': -value,
            'count': {'kind': 'unit_filter', 'filter': unit_filter.as_dict()}}

    def run(actions_, side_, target=None, **_ignored):
        return {'ok': True, 'passive': 'passive_hq_reduction_per_unit',
                'spec': dict(spec), 'note': PASSIVE_NOTE}
    return {'name': 'passive_hq_reduction_per_unit', 'value': value, 'per_count': -value,
            'count': spec['count'], 'filter': match.group('filter'), 'run': run,
            'requires_target': False, 'not_wired': False, 'wiring': WIRING_PASSIVE}


# ── 模板 2：每有 1 个相邻单位，受到的伤害 -N ─────────────────────
# 正例：48th_armored_infantry（1 张）。反例：
#   · 112th_infantry_regiment／26th_infantry_regiment「每有 1 个相邻单位，具有 +2 攻击力。」
#     ——是面板加成，不是减伤；
#   · 合成「每有 1 个友方单位，受到的伤害 -1。」——计数口径不明 → 拒绝。
@pattern('passive_unit_reduction_per_neighbor')
def _passive_unit_reduction_per_neighbor(actions, side, text, card_id):
    """「每有 1 个相邻单位，受到的伤害 -N。」（计数型本单位减伤）。

    `scope` 是 `self_all_damage` 而不是 `self_combat`：牌文写的是「受到的伤害」，
    不等于 `effects_aura` 的「受到的对战伤害」——消费点必须据此分开（见交接第 2 条）。
    """
    match = COUNTED_UNIT_REDUCTION_RE.fullmatch(_body(text))
    if match is None:
        return None
    if int(match.group('per')) != 1:
        return None
    value = int(match.group('value'))
    spec = {'scope': 'self_all_damage', 'per_count': -value,
            'count': {'kind': 'adjacent_units'}}

    def run(actions_, side_, target=None, **_ignored):
        return {'ok': True, 'passive': 'passive_unit_reduction_per_neighbor',
                'spec': dict(spec), 'note': PASSIVE_NOTE}
    return {'name': 'passive_unit_reduction_per_neighbor', 'value': value,
            'per_count': -value, 'count': spec['count'], 'run': run,
            'requires_target': False, 'not_wired': False, 'wiring': WIRING_PASSIVE}


# ── 模板 3：每回合，友方总部累计失去的防御力至多为 N ─────────────
# 正例：seagull（1 张）。反例：
#   · national_fire_service「本回合，每次友方总部受到的伤害至多为 1。」——"每次"是**单次**上限，
#     不是"每回合累计"（且已由既有反制车道实现）→ 本模板必须不命中。
@pattern('passive_hq_cumulative_damage_cap')
def _passive_hq_cumulative_damage_cap(actions, side, text, card_id):
    """「每回合，友方总部累计失去的防御力至多为 N。」（每回合累计上限）。"""
    match = HQ_CUMULATIVE_CAP_RE.fullmatch(_body(text))
    if match is None:
        return None
    cap = int(match.group('cap'))
    spec = {'scope': 'hq', 'side': 'self', 'cap_per_turn': cap}

    def run(actions_, side_, target=None, **_ignored):
        return {'ok': True, 'passive': 'passive_hq_cumulative_damage_cap',
                'spec': dict(spec), 'note': PASSIVE_NOTE}
    return {'name': 'passive_hq_cumulative_damage_cap', 'cap_per_turn': cap,
            'run': run, 'requires_target': False, 'not_wired': False,
            'wiring': WIRING_PASSIVE}


# ── 模板 4：钳击：本单位受到伤害时，改为由钳击同伴承受 ───────────
# 正例：kings_own_scottish（1 张）。反例：
#   · 去掉「钳击：」前缀的同句（合成）→ 拒绝（钳击门控就是牌文的语义）；
#   · gladiator_escort（主体是具名他卡）／royal_ulster_rifles（主体是总部）→ 各自另条。
@pattern('damaged_transfer_to_pincer_partner')
def _damaged_transfer_to_pincer_partner(actions, side, text, card_id):
    """「钳击：本单位受到伤害时，改为由钳击同伴承受。」——受伤触发 body。"""
    if PINCER_TRANSFER_RE.fullmatch(_body(text)) is None:
        return None

    def run(actions_, side_, target=None, amount=None, redirected=False, **_ignored):
        return _transfer(actions_, target, amount, destination='pincer_partner',
                         redirected=redirected)
    return {'name': 'damaged_transfer_to_pincer_partner', 'run': run,
            'requires_target': True, 'needs_event_amount': True, 'pincer_gated': True,
            'trigger': '本单位受到伤害时', 'not_wired': False, 'wiring': WIRING_DAMAGED,
            'assumption': TRANSFER_ASSUMPTION}


# ── 模板 5：“<卡名>”受到伤害时，改为由本单位承受 ─────────────────
# 正例：gladiator_escort（1 张）。反例：
#   · royal_ulster_rifles「友方总部受到伤害时，改为由本单位承受。」——总部受伤无事件 → 拒绝；
#   · sisu「…改为由敌方总部承受。」——承受方是总部（既有反制车道）。
@pattern('damaged_transfer_to_self_from_named')
def _damaged_transfer_to_self_from_named(actions, side, text, card_id):
    """「“<卡名>”受到伤害时，改为由本单位承受。」——受伤触发 body（**观察者**形态）。

    卡名从牌文解析并放进 `watched_names`；派发时由 `observers_on_damaged` 用
    **受害者卡名**比对（同名卡一律视为该卡，卡池里这些名字唯一，未核实是否有同名异卡）。
    """
    match = NAMED_TRANSFER_RE.fullmatch(_body(text))
    if match is None:
        return None
    name = match.group('name')
    watched = (name,) if name else ()          # 〇 掩码形态只是通过统一守卫，不携带卡名

    def run(actions_, side_, target=None, amount=None, bearer=None, redirected=False,
            **_ignored):
        return _transfer(actions_, target, amount, destination='bearer', bearer=bearer,
                         redirected=redirected)
    return {'name': 'damaged_transfer_to_self_from_named', 'watched_names': watched,
            'run': run, 'requires_target': True, 'needs_event_amount': True,
            'observer': True, 'trigger': '“<卡名>”受到伤害时', 'not_wired': False,
            'wiring': WIRING_DAMAGED, 'assumption': TRANSFER_ASSUMPTION}


# ── 模板 6：友方<词条>单位造成的对战伤害翻倍 ─────────────────────
# 正例：71st_zhytomyr（1 张）。反例：
#   · 2nd_marines_battalion「本单位受到的对战伤害翻倍。」——是"受到的"（受害者向）；
#   · 合成「友方单位造成的对战伤害翻倍。」——没有词条筛选，范围过宽 → 拒绝。
@pattern('passive_group_combat_multiplier')
def _passive_group_combat_multiplier(actions, side, text, card_id):
    """「友方<词条>单位造成的对战伤害翻倍。」（输出向群体倍率，只登记规格）。

    词条中文名 → 卡池属性键**复用** `keywords.attribute_for_word`；认不出来就拒绝编译。
    消费点需要按**来源方盘面**扫描（不是攻击者自身），见交接第 2 条。
    """
    match = GROUP_MULTIPLIER_RE.fullmatch(_body(text))
    if match is None:
        return None
    word = match.group('filter').strip()
    import keywords
    attribute = keywords.attribute_for_word(word)
    if attribute is None:
        return None
    spec = {'scope': 'friendly_group', 'word': word, 'attribute': attribute, 'multiplier': 2}

    def run(actions_, side_, target=None, **_ignored):
        return {'ok': True, 'passive': 'passive_group_combat_multiplier',
                'spec': dict(spec), 'note': PASSIVE_NOTE}
    return {'name': 'passive_group_combat_multiplier', 'multiplier': 2, 'word': word,
            'attribute': attribute, 'run': run, 'requires_target': False,
            'not_wired': False, 'wiring': WIRING_PASSIVE}


# ── 解析函数（消费点调用；不依赖共享文件的任何一行）───────────────
def _count_for(gs, desc, side, source, spec):
    """计数描述符 → 计数。返回 `(count, basis)`；判不出来返回 `(None, 原因)`。"""
    if gs is None:
        return None, '缺少对局上下文，无法计数'
    kind = (desc or {}).get('kind')
    if kind == 'adjacent_units':
        if source is None:
            return None, '相邻计数需要来源实例（source=）'
        import position_rules
        return (position_rules.adjacent_count(gs, source),
                'position_rules.adjacent_count（所有者裁定 R11：同阵线紧邻格、不跨空位）')
    if kind == 'unit_filter':
        unit_filter = _filter_from_spec(desc)
        if unit_filter is None:
            return None, '过滤规格无法还原（scaling_program 不可用或字段非法）'
        if source is None and spec.get('owner') is not None:
            source = gs.find(spec.get('owner'))
        try:
            return (unit_filter.count(gs, side, source),
                    'scaling_program.UnitFilter.count（effect_lang._filter_ok/_qualifier_ok）')
        except Exception as exc:                                 # noqa: BLE001
            return None, '计数失败：%s: %s' % (type(exc).__name__, exc)
    return None, '未知的计数口径：%r' % (kind,)


def spec_delta(gs, spec, side, source=None):
    """被动减伤的**单次增量**（负数＝减伤）。返回 `(delta, step)`。

    兼容两种规格形状，且是两者的**唯一**展开点：
      · 常量型（`effects_aura` 四条模板）：直接取 `spec['value']`；
      · 计数型（本层模板）：`spec['per_count']` × 计数。
    计数判不出来 → **0**（宁可不减伤，也不猜一个数），原因写在 step 里。
    """
    if not isinstance(spec, dict):
        return 0, {'skipped': 'spec 不是字典'}
    if 'per_count' in spec:
        counted, basis = _count_for(gs, spec.get('count'), side, source, spec)
        if counted is None:
            return 0, {'template': spec.get('template'), 'skipped': basis,
                       'count': spec.get('count')}
        delta = int(spec.get('per_count') or 0) * int(counted)
        return delta, {'template': spec.get('template'), 'per_count': spec.get('per_count'),
                       'count': counted, 'delta': delta, 'basis': basis}
    delta = int(spec.get('value') or 0)
    return delta, {'template': spec.get('template'), 'value': delta}


def cap_hq_damage(gs, side, amount, specs):
    """「每回合，友方总部累计失去的防御力至多为 N。」——本回合**累计**上限。

    **会写账本** `gs.hq_defense_loss_by_turn[gs.turn][side]`（按回合号自键，不需显式清零，
    与 `dead_by_turn` 同纪律）。返回 `(capped, steps)`。
    调用点＝总部伤害**扣血之前**（本层不改共享文件，见交接第 2 条）。

    多条上限同时存在时取**最严**的一条（官方未写叠加口径，按最保守读法，记在 step 里）；
    `amount` 不是非负整数时**原样放行**并记跳过（不把非法输入变成 0 伤害）。
    """
    steps = []
    if isinstance(amount, bool) or not isinstance(amount, int) or amount < 0:
        return amount, [{'template': 'passive_hq_cumulative_damage_cap', 'skipped':
                         'amount 必须是非负整数（收到 %r），原样放行' % (amount,)}]
    value = amount
    if gs is None:
        return value, steps
    caps = [int(sp.get('cap_per_turn') or 0) for sp in (specs or ())
            if isinstance(sp, dict)
            and sp.get('template') == 'passive_hq_cumulative_damage_cap'
            and sp.get('scope') == 'hq']
    if not caps:
        return value, steps
    ledger = getattr(gs, HQ_LOSS_LEDGER, None)
    if ledger is None:
        ledger = {}
        setattr(gs, HQ_LOSS_LEDGER, ledger)
    bucket = ledger.setdefault(gs.turn, {})
    lost = int(bucket.get(side, 0))
    cap = min(caps)
    allowed = max(0, cap - lost)
    if value > allowed:
        steps.append({'template': 'passive_hq_cumulative_damage_cap', 'cap': cap,
                      'cap_chosen': 'min(%s)' % caps, 'lost_before': lost,
                      'requested': value, 'allowed': allowed})
        value = allowed
    else:
        steps.append({'template': 'passive_hq_cumulative_damage_cap', 'cap': cap,
                      'lost_before': lost, 'requested': value, 'allowed': allowed,
                      'capped': False})
    bucket[side] = lost + value
    return value, steps


def group_multiplier(gs, attacker, specs):
    """「友方<词条>单位造成的对战伤害翻倍。」——**攻击方群体**输出倍率。

    返回 `(multiplier, steps)`；攻击者为 None／没有该词条／词条判不出来 → 1（不翻倍）。
    `specs` 由调用方给（应为 `passives.board_specs(gs, attacker.owner)`：来源方场上全部规格）。
    """
    steps = []
    multiplier = 1
    if gs is None or attacker is None:
        return multiplier, steps
    import keywords
    for spec in specs or ():
        if not isinstance(spec, dict):
            continue
        if spec.get('template') != 'passive_group_combat_multiplier':
            continue
        word = spec.get('word')
        matched = keywords.has_word(gs.facts, attacker, word)
        if matched is None:
            steps.append({'template': spec['template'], 'skipped': '词条判不出来',
                          'word': word})
            continue
        if not matched:
            continue
        factor = int(spec.get('multiplier') or 2)
        multiplier *= factor
        steps.append({'template': spec['template'], 'word': word, 'multiplier': factor,
                      'owner': spec.get('owner')})
    return multiplier, steps


# ── 受伤触发 body：转移的执行体与派发入口 ────────────────────────
def _redirect_marks(gs, create=False):
    marks = getattr(gs, REDIRECT_MARK, None)
    if marks is None and create:
        marks = {}
        setattr(gs, REDIRECT_MARK, marks)
    return marks


def claim_redirect_mark(gs, inst):
    """**认领**"本次伤害是转移来的"标记；认领即消费（一个伤害事件只消费一次）。

    为什么不用"当前是否在转移中"的布尔标记：`drain_events` 是**可重入的广度优先队列**
    （`actions.Actions.drain_events`），转移里那次 `damage_unit` 的 `damaged` 事件会被**排队**
    到外层循环再派发——那时布尔标记早就复位了，两个同族单位会互相转移成无限链。
    因此改成"给承受方留一次标记、由它自己的伤害事件认领掉"：认领后即失效，
    下一次**独立**伤害照常可转移（不会有陈旧标记）。
    """
    marks = _redirect_marks(gs)
    if not marks:
        return False
    return bool(marks.pop(getattr(inst, 'inst', None), False))


def _transfer(actions_, victim, amount, destination, bearer=None, redirected=False):
    """把受害者本次受到的伤害改由 `bearer` 承受（**只做一层**）。

    拒绝路径**一个状态都不改**（先预检，再动手）。`redirected=True` 表示本次伤害本身就是
    转移来的（`claim_redirect_mark` 认领到标记）⇒ 拒绝再转移，堵死无限链。
    """
    if victim is None:
        return {'ok': False, 'reason': '该效果需要受击实例（target=）'}
    if amount is None:
        return {'ok': False,
                'reason': '需要触发事件的伤害量（用 amount= 传入）；本模板不猜、不填 0'}
    ok, checked = _event_amount(amount)
    if not ok:
        return {'ok': False, 'reason': checked}
    if not checked:
        return {'ok': False, 'reason': '事件伤害量为 0，无需转移'}
    if actions_ is None or getattr(actions_, 'gs', None) is None:
        return {'ok': False, 'reason': '缺少对局上下文，无法转移伤害'}
    gs = actions_.gs
    if redirected:
        return {'ok': False, 'reason': '本次伤害已经是转移来的：只做一层转移（防互相转移的无限链）'}
    if getattr(victim, 'zone', None) not in _ON_BOARD:
        return {'ok': False, 'reason': '受击单位不在场上'}
    if destination == 'pincer_partner':
        import pincer_rules
        if not pincer_rules.active(gs, victim):
            return {'ok': False, 'reason': '钳击未生效（未配对／同伴不在场／一方被压制）'}
        bearer = pincer_rules.partner_of(gs, victim)
    if bearer is None or getattr(bearer, 'inst', None) is None:
        return {'ok': False, 'reason': '没有可承受伤害的实例'}
    if bearer is victim:
        return {'ok': False, 'reason': '承受方不得是受击单位自身'}
    if getattr(bearer, 'zone', None) not in _ON_BOARD:
        return {'ok': False, 'reason': '承受方不在场上'}
    refund = min(int(getattr(victim, 'damage', 0) or 0), checked)
    if refund <= 0:
        return {'ok': False, 'reason': '受击单位没有可返还的伤害（本次未实际受伤）'}
    # 预检全部通过：以下写入不会失败
    from immunity import unit_immune
    if not unit_immune(gs, bearer):
        # 只有"承受方真的会挨这一下"时才留标记（免疫时不会派发 damaged，留标记会变成陈旧标记）
        _redirect_marks(gs, create=True)[bearer.inst] = True
    victim.damage = int(victim.damage) - refund
    actions_.mutations.append(Mutation('damage_transfer_refund', victim, amount=refund,
                                       destination=destination))
    from damage import damage_unit
    actual = damage_unit(actions_, bearer, refund, source='伤害转移')
    actions_.mutations.append(Mutation('damage_transfer', bearer, amount=actual,
                                       source_inst=victim.inst, requested=refund))
    gs.log.append(('damage_transfer', victim.inst, bearer.inst, refund, actual))
    return {'ok': True, 'from': victim.inst, 'to': bearer.inst, 'refunded': refund,
            'dealt': actual, 'destination': destination,
            'assumption': TRANSFER_ASSUMPTION}


def observers_on_damaged(actions, victim, amount, redirected=None):
    """「“<卡名>”受到伤害时，改为由本单位承受。」的**观察者扫描**（受害者侧派发）。

    与 `event_hooks.on_friendly_unit_attacked` 同形：扫双方场上单位，命中
    `watched_names` 含受害者**卡名**的观察者模板，把受害者当 `target`、观察者当 `bearer`。
    `redirected=None` 时自行认领"本次是转移来的"标记（直接调用本函数时用）。
    """
    out = []
    if victim is None or not amount:
        return out
    gs = getattr(actions, 'gs', None)
    if gs is None:
        return out
    if redirected is None:
        redirected = claim_redirect_mark(gs, victim)
    victim_name = gs.facts.get(victim.card_id).get('name')
    if not victim_name:
        return out
    for _side_key, player in getattr(gs, 'players', {}).items():
        for obs in list(player.units_on_board()):
            if obs is victim:
                continue
            compiled = _compiled_for(gs, obs)
            if compiled is None or compiled['name'] != 'damaged_transfer_to_self_from_named':
                continue
            if victim_name not in (compiled.get('watched_names') or ()):
                continue
            result = compiled['run'](actions, obs.owner, target=victim, amount=amount,
                                     bearer=obs, redirected=redirected)
            out.append({'template': compiled['name'],
                        'trigger': '“%s”受到伤害时' % victim_name,
                        'source': obs.inst, 'target': victim.inst, 'result': result,
                        'assumption': TRANSFER_ASSUMPTION})
    return out


def on_unit_damaged_bodies(actions, inst, amount):
    """受伤触发 body 的**唯一入口**（受害者侧 + 观察者侧）。

    由既有 `damaged` 派发点调用（`event_hooks.on_unit_damaged` 的返回处追加，见
    `WIRING_DAMAGED`）：`damage.damage_unit` → `drain_events(Event('damaged'))` →
    `triggers.DamagedTriggerRule` → `event_hooks.on_unit_damaged` → 本函数。
    原有条目照旧返回，本函数只**追加**本族 body 的结果（不改既有派发顺序）。

    入口处**认领**一次"转移来的伤害"标记：本函数对每个伤害事件只被调用一次，
    因此标记保证恰好消费一次（不会留下陈旧标记）。
    """
    out = []
    if inst is None or not amount:
        return out
    gs = getattr(actions, 'gs', None)
    if gs is None:
        return out
    redirected = claim_redirect_mark(gs, inst)
    compiled = _compiled_for(gs, inst)
    if compiled is not None and compiled['name'] == 'damaged_transfer_to_pincer_partner':
        result = compiled['run'](actions, inst.owner, target=inst, amount=amount,
                                 redirected=redirected)
        out.append({'template': compiled['name'], 'trigger': '本单位受到伤害时',
                    'source': inst.inst, 'result': result,
                    'assumption': TRANSFER_ASSUMPTION})
    out.extend(observers_on_damaged(actions, inst, amount, redirected=redirected))
    if out:
        records = getattr(gs, 'damaged_body_triggers', None)
        if records is None:
            records = []
            gs.damaged_body_triggers = records
        records.extend(out)
    return out


# 本层在全局择优顺序里的位置：声明自己的顺序（注册表只认识已 @pattern 的名字）
declare_priority(PRIORITY)
