"""触发器面第二批（ITEM-0091）：亡计「友方具名消灭」＋「攻击后移除自身」的编译侧，
外加 `463rd_battalion` 打总部缺口的**只读结论**。本文件**不改任何既有文件**。

## 1. `destroy_all_friendly_named` —— `wakamatsu_regiment`
「亡计：消灭所有友方“马坦尼考守备队”。」
  · 整句锚定：可吃**整卡牌文**（带 `亡计：`）与**亡计正文**（`death_clause.self_death_body` 给出的
    「消灭所有友方“马坦尼考守备队”。」），掩码形态也吃（本牌无触发从句，掩码等于原文）。
  · 「友方」＝**本次死亡方的** `event.side`（死亡路径 `run(actions, event.side, None)`），不是「我方视角」。
  · 具名解析＝卡池 `name` 精确相等（同名多卡号时**全部**纳入：「所有友方 X」按全部同名实例读）；
    名字不在池里／不是单位 ⇒ **零改动拒绝**（不猜）。
  · 写点＝`damage.destroy_unit`（唯一消灭写点），先收集再逐个消灭（死亡链会改盘面）。
  · **仍缺一行（共享文件）**：亡计正文要过 `death_clause.DEATH_TEMPLATE_GUARDS` **白名单**，
    本层模板名不在其中 ⇒ 真实死亡路径当前仍停在 `template_not_allowed_in_death`。
    Lead 一行（`death_clause.py`，与既有 21 条同形）：
        'destroy_all_friendly_named': lambda text: '友方' in text and ('“' in text or '「' in text),
    落地后 `death_plan('wakamatsu_regiment', …)['supported']` 即为 True（测试的两个分支都已写好）。

## 2. `remove_self_until_next_friendly_turn` —— `salamander`
「本单位攻击后，移除本单位，直到下个友方回合开始。」
  · 归还机制**已存在**（先读确认）：`removal_rules.RETURN_NEXT_FRIENDLY_TURN` 由
    `GameState.start_turn(side)` 里的 `removal_rules.on_turn_start(...)` 消费（`state.py:142-145`）
    ⇒ 副作用本身可用：`remove_unit(..., return_rule=RETURN_NEXT_FRIENDLY_TURN)` 后，下一次
    `gs.start_turn(side)` 会把**新建同名实例**放回支援阵线最右侧（R27／R28／R30 口径）。
  · **现有派发拿不到「本单位」**：`event_hooks.on_unit_attacked`（攻击后）目前只用**句首动词正则**
    `self_ref`（`升为|本单位|获得|具有|得到`）；本句逗号后是「移除本单位」⇒ `self_ref` 为假 ⇒
    执行器 `run(actions, side)` **不传实例**。（「攻击时」那条已在 goal 第 38 批改成按模板自描述取
    实例 —— `on_unit_attacks` 的 `self_instance`／`requires_source`；「攻击后」这条**没有同步**。）
  · 因此本模板**如实声明 `not_wired=True`** 并给出 Lead 一行（`event_hooks.py`，与 `on_unit_attacks` 同形）：
        needs_self = bool(self_ref) or bool(compiled.get('self_instance')) or bool(compiled.get('requires_source'))
    落地前：真实攻击路径下 `run` 拿到 `target=None` ⇒ 如实拒绝、**零改动**（`state.attack_after_triggers`
    里能看到这条拒绝）；落地后同一路径即生效（测试对两种状态都做了断言）。

## 3. `463rd_battalion`「打总部时不触发」——只读分析结论（不改 `combat.py`）
  · **face 路径里那处既有派发**＝`combat.py:323` 的 `event_hooks.on_unit_attacks(self.actions, attacker)`。
    它位于 `if face:`（`combat.py:337`）**之前**，因此**打单位与打总部都会派发**「本单位攻击时」——
    face 路径**不缺**派发点，缺的是「打总部时不要触发」的**区分**（该信息不在 `on_unit_attacks` 的
    签名里：`(actions, attacker)` 没有 `target_hq`）。
  · **为什么会双触发**：正因为在 `if face:` 分支里再加一个 `on_unit_attacks` 调用，会让**同一次攻击**
    跑两遍同一钩子（323 一次 ＋ 新调用一次）。钩子本身**没有「每次攻击只跑一次」的幂等护栏**，
    于是所有命中 `ATTACK_CLAUSE_RE` 的牌各执行两次 —— `f6f3_hellcat`（+1+1 → 实际 +2+2）、
    `a36_apache`（群体 +1+1 两次）、`ki30_ann`（总部 2 → 4 点）、`155mm_1918_model`（随机 1 点两次）；
    `test_sim_dispatch_mutex` 的执行计数安全网会读到 `exec=2`（`combat.py:378-381` 的 goal 第 38 批
    回退注释记的正是这件事）。
  · 最小复现（`test_sim_event_face_hooks_batch.py::FacePathAnalysisTests`，只包装 `compile_effect`
    与 `event_hooks.on_unit_attacks`，**不动源码**）：打总部时 `on_unit_attacks` **恰好 1 次**
    （来自 323）且 `463rd_battalion` 的「同一阵线随机 1 点」**真的结算**（＝缺口的实证）；
    再手动调一次同一钩子（模拟「在 face 分支加一行」）⇒ 同一张牌的执行次数变成 **2**。
  · 结论一句话：**要修「打总部不触发」，只能在该钩子/模板层引入 `target_hq`（第 4 个参数），
    不能在 face 分支重复调用钩子** —— 后者必被 `test_sim_dispatch_mutex` 判红。

## 4. 模块加载（Lead 一行，二选一）
本文件名**不是** `effects_` 前缀 ⇒ `effect_registry.discover()` 不会 import 它（注册表只发现
`effects_*.py`），本层模板在**未被 import 的进程里不存在**。二选一：
  · 把文件纳入发现规则（改名 `effects_event_face_hooks_batch.py`／或在 `discover()` 的加载集合里加一条）；
  · 或在共享文件里 `import event_face_hooks_batch` 一次（与 `suppress_passives`／`repaired_observers`
    这类「消费/钩子模块」同做法）。
本层测试**显式 import** 本模块来注册模板（见测试头部注释）。
"""
import re

from effect_registry import declare_priority, pattern
from facts import FRONTLINE, SUPPORT

TEMPLATES = ('destroy_all_friendly_named', 'remove_self_until_next_friendly_turn')
declare_priority(TEMPLATES)

# 需要 Lead 在**共享文件**里加的行（本层只声明，不改）——测试逐条断言它们在这里可查。
NEEDS_LEAD = (
    ('module_load', 'tools/sim/effect_registry.py',
     'discover() 只加载 effects_*.py ⇒ 本模块需改名成 effects_event_face_hooks_batch.py，'
     '或在共享文件 import 一次'),
    ('death_whitelist', 'tools/sim/death_clause.py',
     'death_clause.DEATH_TEMPLATE_GUARDS 加一条：destroy_all_friendly_named 守门'
     '（正文写「友方」且卡名带引号；不含敌方／复制）'),
    ('attack_after_self', 'tools/sim/event_hooks.py',
     'event_hooks 的判据加 needs_self（self_ref | self_instance | requires_source），'
     '与 on_unit_attacks 同形'),
    ('face_path', 'tools/sim/combat.py',
     '不要在 if face: 分支再加 on_unit_attacks（combat.py:323 已覆盖 face）⇒ 双触发；'
     '要修「打总部不触发」须引入 target_hq 参数'),
)

ASSUMPTION_NAMED = ('「友方」＝本次死亡方（死亡路径传 event.side）；具名解析＝卡池 name 精确相等，'
                    '同名多卡号全部纳入；名字不在池里或不是单位 ⇒ 零改动拒绝；'
                    '先收集再逐个消灭（写点 damage.destroy_unit）')
ASSUMPTION_SALAMANDER = ('归还口径＝既有 owner_ruling_official R27／R28／R30（最右侧支援阵线、'
                         '新建同名实例、未行动）；本模板声明 not_wired=True —— '
                         'event_hooks.on_unit_attacked 尚未按 self_instance 传实例')

# ── ① 亡计：消灭所有友方“X”（`wakamatsu_regiment`）──────────────────
DESTROY_FRIENDLY_NAMED_RE = re.compile(
    r'^(?:亡计：|〇+[，,]\s*)?消灭 *(?:所有|全体)友方 *'
    r'[“「](?P<name>[^”」]+)[”」]。?$')


@pattern('destroy_all_friendly_named')
def _destroy_all_friendly_named(actions, side, text, card_id):
    match = DESTROY_FRIENDLY_NAMED_RE.match((text or '').strip())
    if match is None:
        return None
    card_name = match.group('name').strip()

    def run(actions_, side_, target=None, **_ignored):
        from damage import destroy_unit
        gs = _gs(actions_)
        if gs is None:
            return {'ok': False, 'reason': '缺少对局上下文，无法结算'}
        if side_ not in gs.players:
            return {'ok': False, 'reason': '未知阵营：%r' % (side_,)}
        ids = _named_ids(gs.facts, card_name)
        if not ids:
            return {'ok': False, 'reason': '卡池里没有「%s」' % card_name,
                    'named': card_name, 'assumption': ASSUMPTION_NAMED}
        unit_ids = [cid for cid in ids if gs.facts.is_unit(cid)]
        if not unit_ids:
            return {'ok': False, 'reason': '「%s」不是单位' % card_name,
                    'named': card_name, 'candidate_ids': ids,
                    'assumption': ASSUMPTION_NAMED}
        victims = [inst for inst in list(gs.players[side_].units_on_board())
                   if inst.card_id in unit_ids and inst.zone in (SUPPORT, FRONTLINE)]
        hits = []
        for inst in victims:                      # 先收集再消灭：死亡链会改盘面
            if inst.zone not in (SUPPORT, FRONTLINE):
                continue
            hits.append({'target': inst.inst, 'card': inst.card_id,
                         'destroyed': destroy_unit(actions_, inst,
                                                   reason='效果:消灭所有友方具名单位')})
        gs.log.append(('destroy_all_friendly_named', side_, card_name, sorted(unit_ids),
                       [row['target'] for row in hits]))
        return {'ok': True, 'named': card_name, 'named_ids': sorted(unit_ids),
                'destroyed': hits, 'count': len(hits), 'assumption': ASSUMPTION_NAMED}

    return {'name': 'destroy_all_friendly_named', 'named': card_name, 'run': run,
            'requires_target': False, 'side_relative': '友方',
            'assumption': ASSUMPTION_NAMED}


def _named_ids(facts, card_name):
    """卡池里 `name` 精确相等的**全部**卡号（同名多卡号按全部读，不取"第一个"）。"""
    return sorted(cid for cid, raw in facts.catalog.cards.items()
                  if raw.get('name') == card_name)


# ── ② 本单位攻击后，移除本单位，直到下个友方回合开始（`salamander`）──────
REMOVE_SELF_AFTER_ATTACK_RE = re.compile(
    r'^(?:本单位攻击后[，,]\s*|〇+[，,]\s*)移除本单位，直到下个友方回合开始。?$')


@pattern('remove_self_until_next_friendly_turn')
def _remove_self_until_next_friendly_turn(actions, side, text, card_id):
    match = REMOVE_SELF_AFTER_ATTACK_RE.match((text or '').strip())
    if match is None:
        return None

    def run(actions_, side_, target=None, **_ignored):
        import removal_rules
        gs = _gs(actions_)
        if gs is None:
            return {'ok': False, 'reason': '缺少对局上下文，无法结算'}
        if target is None or getattr(target, 'inst', None) is None:
            # 现有派发（event_hooks.on_unit_attacked）不传实例 ⇒ 如实拒绝、零改动。
            # 见 NEEDS_LEAD['attack_after_self']：加一行 needs_self 后本分支不再走到。
            return {'ok': False, 'state_changed': False,
                    'reason': '该效果需要本单位实例（攻击者）；'
                              '现有「攻击后」派发只对自指文本传 target',
                    'needs_lead': 'event_hooks.on_unit_attacked: needs_self = self_ref | '
                                  'self_instance | requires_source（与 on_unit_attacks 同形）',
                    'assumption': ASSUMPTION_SALAMANDER}
        if target.zone not in (SUPPORT, FRONTLINE):
            return {'ok': False, 'reason': '本单位不在场上，无法移除',
                    'assumption': ASSUMPTION_SALAMANDER}
        result = removal_rules.remove_unit(
            actions_, target, return_rule=removal_rules.RETURN_NEXT_FRIENDLY_TURN,
            reason='效果:攻击后移除本单位')
        return dict(result, basis='owner_ruling_official R27／R28／R30',
                    return_at='下个友方回合开始', assumption=ASSUMPTION_SALAMANDER)

    return {'name': 'remove_self_until_next_friendly_turn', 'run': run,
            'requires_target': False, 'self_instance': True, 'requires_source': True,
            'trigger': '本单位攻击后',
            # **未接线**：现有「攻击后」派发不按模板自描述传实例（见模块 docstring 第 2 节）。
            'not_wired': True,
            'needs_lead': 'event_hooks.on_unit_attacked: needs_self = self_ref | '
                          'self_instance | requires_source',
            'assumption': ASSUMPTION_SALAMANDER}


def _gs(actions_):
    return getattr(actions_, 'gs', None)
