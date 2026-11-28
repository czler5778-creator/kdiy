"""P3 编译批（task-7 / worker G）：**编译尺 unmatched 最短卡**的新模板层。

本层只通过 `effect_registry.pattern` 注册模板、用 `declare_priority` 声明相对顺序，
**不修改任何既有文件**（共享文件与既有 test/pin 一律不动）。

## ⚠ 文件名与发现规则（合并动作）

任务指定文件名是 `templates_compile_batch.py`，而 `effect_registry.discover()` 只 import
**`effects_*` 前缀**的模块 ⇒ 本模块**不会**被自动发现。测试文件显式 `import templates_compile_batch`，
因此 `python -X utf8 tools/sim/test_templates_compile_batch.py` 能完整演示"编译前 → 编译后"的差异；
让**全局编译尺**也吃到这 4 个模板，需要 Lead 的合并动作（二选一，均只动一行）：
  · 把文件重命名为 `effects_templates_compile_batch.py`（`discover()` 自动发现，零共享文件改动）；或
  · 在某处显式 import 本模块（例如 `effect_lang` 的层加载处）。

## 覆盖的 5 张真实卡（= 审计脚本 ③ 段 unmatched 最短列表里的 5 个形状）

  · `mobilization`「抽 2 张单位。回合结束时弃掉。」
        → `draw_units_then_discard_at_turn_end`（①抽 N 张单位 ＋ ④回合结束时弃掉）
  · `m36_jackson`「因敌方弃掉时，改为加入战场。」／`35th_mountain_rifles`「被从卡组中移除时，改为加入战场。」
        → `replace_removal_with_battlefield`（②改为加入战场）
  · `red_bull`「友方回合开始时，攻击力翻倍。」
        → `self_attack_double`（③攻击力翻倍）
  · `on_the_ascent`「消灭并收缴所有攻击力最低的单位。」
        → `destroy_and_seize_lowest_attack`（⑤消灭并收缴）

## 复用既有实现（不写第二份口径/写点）

  · 「抽 N 张单位」：`build('draw_filtered', …)`（筛选抽牌的既有模板，按牌库顺序取前 N 张单位）。
  · 「回合结束时弃掉」：`delayed_destroy.schedule_discard` 登记 + `TurnFlow.end` 里
    既有的 `delayed_destroy.resolve` 回收点（弃牌写点唯一）。到期口径＝**本回合末**：
    复用同一账本时把 `scheduled_turn` 前移一格并另记 `declared_turn`（未改共享文件，见 assumption）。
  · 「加入战场」：置位写法与 `effects_hand_consequence.select_hand_into_play` 同形
    （`player.place` ＋ `deployed_turn` ＋ Mutation ＋ log）；未写阵线时沿用
    `effects_copy_landing` 的"先支援阵线、满则前线"口径；战场全满按 PLAYER-043 不加入并**回滚**。
  · 「攻击力翻倍」：与 `effects_aura.panel_double` **同一公式**
    （`set_attack_delta(base + 2×attack_delta)` ⇒ 当前攻击力 ×2），不另写一套翻倍口径。
  · 「收缴」：复用 R44 的唯一写点 `event_hooks.on_seize`（1/1 复制加入手牌、费用至多 3、
    只在本方回合生效）；「消灭并收缴」由**效果本身**充当收缴来源（轻量 proxy）。

## 掩码形态（硬要求 ①）

`effect_lang._matches` 会把句首触发/条件从句掩成 `〇+` 后再跑一次同一模板：**原文命中 ⇒ 掩码后也必须命中**。
本层四条正则都显式接受 `〇+[，,]` 掩码头（`m36_jackson`／`35th_mountain_rifles`／`red_bull`
三张的掩码形态由测试逐一钉住）。
"""
import re

from actions import Mutation
from effect_registry import PATTERNS, build, declare_priority, pattern
from facts import FRONTLINE, ON_BOARD, SUPPORT

PRIORITY = ('draw_units_then_discard_at_turn_end', 'replace_removal_with_battlefield',
            'self_attack_double', 'destroy_and_seize_lowest_attack')
declare_priority(PRIORITY)

MINE = frozenset(PRIORITY)
# 句首掩码头（`effect_lang.mask_trigger_clauses` 的产物）
MASK_HEAD = r'〇+[，,]'

# ── 模板 1：抽 N 张单位。回合结束时弃掉。────────────────────────────────────
DRAW_UNITS_DISCARD_RE = re.compile(
    r'^(?:' + MASK_HEAD + r'\s*)?抽\s*(?P<count>\d+)\s*张单位[。；]\s*'
    r'(?:' + MASK_HEAD + r'\s*)?回合结束时弃掉。?$')

DRAW_DISCARD_ASSUMPTION = (
    '「抽 N 张单位」复用 draw_filtered（按牌库顺序取前 N 张单位、取牌后不洗切，与既有抽牌同口径）；'
    '「回合结束时弃掉」复用 delayed_destroy 的账本与 TurnFlow.end 回收点，到期＝**本回合末**'
    '（把该账本项的 scheduled_turn 前移一格、另记 declared_turn，未改共享文件）；'
    '只弃**本次抽到**的那些牌，中途离手则跳过（不补触发）')


@pattern('draw_units_then_discard_at_turn_end')
def _draw_units_then_discard(actions, side, text, card_id):
    """「抽 N 张单位。回合结束时弃掉。」→ 真抽牌 ＋ 登记本回合末弃掉。"""
    match = DRAW_UNITS_DISCARD_RE.match((text or '').strip())
    if match is None:
        return None
    count = int(match.group('count'))
    if count < 1:
        return None
    draw_plan = build('draw_filtered', None, None, '抽 %d 张单位。' % count)
    if draw_plan is None:
        return None                                  # 既有筛选抽牌模板不可用 ⇒ 整条拒绝（不猜）

    def run(actions_, side_, target=None, **_ignored):
        gs = getattr(actions_, 'gs', None)
        if gs is None:
            return {'ok': False, 'reason': '缺少对局上下文，无法抽牌',
                    'assumption': DRAW_DISCARD_ASSUMPTION}
        result = draw_plan['run'](actions_, side_)
        drawn_ids = list(result.get('drawn') or [])
        drawn = [inst for inst in (gs.find(i) for i in drawn_ids) if inst is not None]
        scheduled = None
        if drawn:
            import delayed_destroy
            entry = delayed_destroy.schedule_discard(actions_, side_, drawn)
            if entry is not None:
                entry['scheduled_turn'] = gs.turn - 1        # 「回合结束时」＝本回合末
                entry['declared_turn'] = gs.turn
                entry['timing'] = 'this_turn_end'
                entry['assumption'] = DRAW_DISCARD_ASSUMPTION
                scheduled = dict(entry, instances=list(entry.get('instances') or []))
        return {'ok': bool(result.get('ok', True)), 'count': count, 'drawn': drawn_ids,
                'scheduled': scheduled is not None,
                'ledger_entry': scheduled,
                'assumption': DRAW_DISCARD_ASSUMPTION}

    return {'name': 'draw_units_then_discard_at_turn_end', 'count': count, 'run': run,
            'requires_target': False, 'assumption': DRAW_DISCARD_ASSUMPTION}


# ── 模板 2：<触发>，改为加入战场。────────────────────────────────────────
REPLACE_INTO_PLAY_RE = re.compile(
    r'^(?:因敌方弃掉时\s*[，,]|被从卡组中移除时\s*[，,]|' + MASK_HEAD + r')\s*改为加入战场。?$')

REPLACE_ASSUMPTION = (
    '「改为加入战场」＝把该牌从**当前区**（弃牌堆／牌库／手牌）取出并置入战场；牌文未写阵线 ⇒ '
    '沿用"加入战场"的既有口径：先支援阵线、满则前线（且前线需可加入）；战场全满 ⇒ 按 PLAYER-043 '
    '不加入并把牌**放回原区**；不发 deploy 事件、不扣指挥点（与 effects_hand_consequence／'
    'effects_copy_landing 同口径）；触发派发（"因敌方弃掉时"／"被从卡组中移除时"的事件观察点）'
    '不在本层，属 Lead 接线事项')


def _detach(player, inst):
    """从当前区取出实例；返回 (区名, 该区列表, 原下标) 供失败回滚，取不到返回 None。"""
    for name, seq in (('discard', player.discard), ('deck', player.deck), ('hand', player.hand)):
        if inst in seq:
            index = seq.index(inst)
            seq.remove(inst)
            return name, seq, index
    return None


@pattern('replace_removal_with_battlefield')
def _replace_removal_with_battlefield(actions, side, text, card_id):
    """「因敌方弃掉时／被从卡组中移除时，改为加入战场。」→ 该牌直接进战场。"""
    if REPLACE_INTO_PLAY_RE.match((text or '').strip()) is None:
        return None

    def run(actions_, side_, target=None, **_ignored):
        gs = getattr(actions_, 'gs', None)
        if gs is None:
            return {'ok': False, 'reason': '缺少对局上下文', 'assumption': REPLACE_ASSUMPTION}
        if target is None:
            return {'ok': False, 'reason': '该效果需要自身实例（被移除的那张牌）',
                    'assumption': REPLACE_ASSUMPTION}
        facts = gs.facts
        if not facts.is_unit(target.card_id):
            return {'ok': False, 'reason': '“%s”不是单位，无法加入战场' % target.card_id,
                    'assumption': REPLACE_ASSUMPTION}
        if getattr(target, 'zone', None) in ON_BOARD:
            return {'ok': False, 'reason': '该牌已经在战场上，不需要再加入',
                    'assumption': REPLACE_ASSUMPTION}
        owner = getattr(target, 'owner', None)
        if owner is not None and owner != side_:
            return {'ok': False, 'reason': '该牌不属于本方，拒绝加入',
                    'assumption': REPLACE_ASSUMPTION}
        player = gs.players[side_]
        origin = _detach(player, target)
        if origin is None:
            return {'ok': False, 'reason': '该牌既不在手牌/牌库/弃牌堆，无法加入战场',
                    'assumption': REPLACE_ASSUMPTION}
        slot = player.place(target, SUPPORT)
        zone = SUPPORT
        if slot is None:
            from state import frontline_joinable
            if frontline_joinable(gs, side_) and player.free_slots(FRONTLINE) > 0:
                slot = player.place(target, FRONTLINE)
                zone = FRONTLINE
                if slot is not None:
                    player.occupied_frontline = True
        if slot is None:
            # 战场全满：按 PLAYER-043 不加入，并把牌放回原区（失败不得吞牌）
            origin[1].insert(origin[2], target)
            return {'ok': True, 'placed': None, 'not_added': 1, 'zone': None,
                    'from_zone': origin[0],
                    'reason': '战场已满，按 PLAYER-043 不加入', 'assumption': REPLACE_ASSUMPTION}
        target.deployed_turn = gs.turn
        actions_.mutations.append(Mutation('replace_into_play', target,
                                           by=side_, zone=zone, slot=slot,
                                           from_zone=origin[0]))
        gs.log.append(('replace_into_play', side_, target.inst, target.card_id,
                       origin[0], zone, slot))
        return {'ok': True, 'placed': target.inst, 'zone': zone, 'slot': slot,
                'from_zone': origin[0], 'assumption': REPLACE_ASSUMPTION}

    return {'name': 'replace_removal_with_battlefield', 'run': run,
            'requires_target': True, 'self_instance': True,
            'assumption': REPLACE_ASSUMPTION}


# ── 模板 3：友方回合开始时，攻击力翻倍。─────────────────────────────────
ATTACK_DOUBLE_RE = re.compile(
    r'^(?:友方回合开始时\s*[，,]|' + MASK_HEAD + r')\s*攻击力翻倍。?$')

ATTACK_DOUBLE_ASSUMPTION = (
    '翻倍口径与 effects_aura.panel_double **同一公式**（新 attack_delta＝base＋2×旧 attack_delta'
    ' ⇒ 当前攻击力 ×2），因此**不含**静态光环部分（与 panel_double 同口径）；'
    '读的是 current_stats(facts)（不传 gs）；每次结算都把当前攻击力翻倍（连续两个回合开始 ⇒ ×4）')


@pattern('self_attack_double')
def _self_attack_double(actions, side, text, card_id):
    """「友方回合开始时，攻击力翻倍。」→ 本单位当前攻击力 ×2（防御力不动）。"""
    if ATTACK_DOUBLE_RE.match((text or '').strip()) is None:
        return None

    def run(actions_, side_, target=None, **_ignored):
        gs = getattr(actions_, 'gs', None)
        if gs is None:
            return {'ok': False, 'reason': '缺少对局上下文，无法改写面板',
                    'assumption': ATTACK_DOUBLE_ASSUMPTION}
        if target is None:
            return {'ok': False, 'reason': '该效果需要自身实例（回合开始的那张牌）',
                    'assumption': ATTACK_DOUBLE_ASSUMPTION}
        if getattr(target, 'zone', None) not in ON_BOARD:
            return {'ok': False, 'reason': '该效果只对**在场**的来源生效',
                    'assumption': ATTACK_DOUBLE_ASSUMPTION}
        stats = target.current_stats(gs.facts)
        if type(stats.get('base_attack')) is not int:
            return {'ok': False, 'reason': '该牌没有数值攻击力，无法翻倍',
                    'assumption': ATTACK_DOUBLE_ASSUMPTION}
        before = stats['attack']
        target.set_attack_delta(stats['base_attack'] + 2 * stats['attack_delta'])
        after = target.current_stats(gs.facts)['attack']
        actions_.mutations.append(Mutation('attack_double', target, before=before, after=after))
        gs.log.append(('attack_double', side_, target.inst, before, after))
        return {'ok': True, 'before': before, 'after': after, 'target': target.inst,
                'assumption': ATTACK_DOUBLE_ASSUMPTION}

    return {'name': 'self_attack_double', 'run': run, 'requires_target': True,
            'self_instance': True, 'assumption': ATTACK_DOUBLE_ASSUMPTION}


# ── 模板 4：消灭并收缴所有攻击力最低的单位。───────────────────────────────
DESTROY_SEIZE_LOWEST_RE = re.compile(
    r'^(?:' + MASK_HEAD + r'\s*)?消灭并收缴所有攻击力最低的单位。?$')

SEIZE_ASSUMPTION = (
    '「所有」按所有者裁定 R3＝**双方**单位（未核实本卡是否只打敌方）；「攻击力最低」取结算时'
    'current_stats(含光环) 的最小值，并列者全部消灭；「收缴」复用 R44 唯一写点 '
    'event_hooks.on_seize（被消灭单位的 1/1 复制加入施放方手牌、费用至多 3、只在本方回合生效），'
    '「消灭并收缴」由**效果本身**充当收缴来源')


class _SeizeSource:
    """`on_seize` 需要"收缴来源"；本卡是效果（无在场来源）⇒ 用轻量 proxy 复用同一写点。

    `on_seize` 只从来源读两样东西：`owner`（复制进谁的手牌）与"是否具有收缴"
    （`granted_keywords` ∪ `effective_attributes`）。`card_id` 仅用于后者的卡池查询，
    这里用**效果牌自己的卡号**（该模板的正则就是 `on_the_ascent` 的牌文）；
    `inst` 用 `effect:<卡号>` 便于日志区分"效果收缴"与"单位收缴"。
    """

    def __init__(self, owner):
        self.inst = 'effect:on_the_ascent'
        self.card_id = 'on_the_ascent'
        self.owner = owner
        self.granted_keywords = {'seize'}
        self.inhibited = False


@pattern('destroy_and_seize_lowest_attack')
def _destroy_and_seize_lowest(actions, side, text, card_id):
    """「消灭并收缴所有攻击力最低的单位。」→ 先锁定最低攻击力，再群体消灭并逐个收缴。"""
    if DESTROY_SEIZE_LOWEST_RE.match((text or '').strip()) is None:
        return None

    def run(actions_, side_, target=None, **_ignored):
        gs = getattr(actions_, 'gs', None)
        if gs is None:
            return {'ok': False, 'reason': '缺少对局上下文', 'assumption': SEIZE_ASSUMPTION}
        units = [inst for one in ('self', 'opp')
                 for inst in gs.players[one].units_on_board()]
        if not units:
            return {'ok': True, 'lowest': None, 'destroyed': [], 'seized': [],
                    'reason': '场上没有单位 ⇒ 零改动', 'assumption': SEIZE_ASSUMPTION}
        attack = {inst.inst: inst.current_stats(gs.facts, gs)['attack'] for inst in units}
        lowest = min(attack.values())
        victims = [inst for inst in units if attack[inst.inst] == lowest]
        from damage import destroy_unit
        import death_rules as _death
        _death.begin_death_batch(gs)
        destroyed = []
        try:
            for inst in list(victims):
                if getattr(inst, 'zone', None) not in ON_BOARD:
                    continue
                if destroy_unit(actions_, inst, reason='效果:消灭并收缴'):
                    destroyed.append(inst.inst)
        finally:
            _death.end_death_batch(gs)
        from event_hooks import on_seize
        source = _SeizeSource(side_)
        seized = []
        for inst in victims:
            row = on_seize(actions_, source, inst)
            if row is not None:
                seized.append(row)
        return {'ok': True, 'lowest': lowest, 'destroyed': destroyed,
                'seized': seized, 'sides': ['self', 'opp'],
                'assumption': SEIZE_ASSUMPTION}

    return {'name': 'destroy_and_seize_lowest_attack', 'run': run,
            'requires_target': False, 'assumption': SEIZE_ASSUMPTION}
