# -*- coding: utf-8 -*-
"""「身份改写／转化（transform）」族批（ITEM-0091，2026-10-16；族批 sweep-transform）。

本层只接**转化对象、转化后的卡名、落点都写在牌文里**的「转换为“X”」句，五条模板：

  1. `convert_unit_to_named`「（部署：）将 1 个<限定>单位转换为“X”。」
       · `3rd_carpathian`「部署：将 1 个友方单位转换为“第 24 乌兰骑兵团”。」→ 限定＝友方
       · `rout`「将 1 个花费不大于 2 的单位转换为“溃军”。」→ 限定＝花费不大于 2（复用
         `effect_lang._parse_qualifier`／`_qualifier_ok`，**不另写一份**限定词表）
      目标由使用者指定（`requires_target`）；限定词解析不出即整条拒绝。
  2. `convert_all_units_to_named`「将所有<友方|敌方>单位转换为“X”。」
       · `capitulation`「将所有敌方单位转换为“溃军”。」
      牌文写死了"友方/敌方"——缺这个字样就拒绝（"谁的单位"说不清，见测试反例）。
  3. `convert_unit_and_adjacent_to_named`「将 1 个单位和其相邻单位转换为“X”。」
       · `orp_general_haller`「将 1 个单位和其相邻单位转换为“溃军”。」
      相邻口径**复用** `position_rules.neighbor_instances`（所有者裁定 R11：同阵线紧邻格、
      不跨空位），本层不另写一套相邻定义。
  4. `convert_self_to_named`「<触发从句>，转换为“X”。」（句首触发从句被掩码成 `〇` 同样命中）
       · `mosquito_b_mk_iv`「回合结束时，转换为“蚊式 F Mk II”。」
       · `mosquito_f_mk_ii`「回合结束时，转换为“蚊式 B Mk IV”。」
      自指（`self_instance`）：`run` 需要调用方把**本单位实例**当 `target` 传入。
      **诚实项**：`turn_flow.end` 的 ④ 段（`needs_turn_end_hook` 执行器）按 `run(actions, owner)`
      调用、**不传实例**，所以这两张的"回合结束时"触发**尚未接线**（本层不声明
      `needs_turn_end_hook`，避免登记成"已接线"）；卡片读数为「触发已归类但未接线」。
  5. `convert_unit_to_last_dead_friendly`「将 1 个友方单位转换为上 1 个被消灭的友方单位。」
       · `honorifics`（指令，打出即结算 ⇒ 本层编译＋执行都可复现）
      转化结果＝死亡账本里**最近一笔**友方死亡记录的卡号；读取口径复用
      `copy_ops.dead_this_turn`（死亡账本 `gs.dead_by_turn` 的唯一读取器），按回合号从当前
      回合回溯（与 `effects_copy_batch` 的"上 1 个被消灭的"同一口径）。没有记录 ⇒ 拒绝、零改动。

## 「转化」口径依据（**不是自创**；三处既有依据合起来唯一确定）

  ① `data/mechanics/player-reports.json` **PLAYER-038**（mechanisms 含 `convert`）：
     「单位转换后是新单位，计数重新开始」——"其本质为一个新单位"。
  ② 同库 **PLAYER-045**（mechanisms 含 `conversion`）：「先按新单位重新计算光环，再判断后续触发」。
  ③ `docs/tasks/2026-10-04-ITEM-0017-百科截图差异审阅.md` 记录的官方百科原文：
     「转换会把一张牌换成新的一张卡牌。伤害、花费和其他效果都将重置。」
     （同页另记官方 Naval Warfare 页：「对局中可转化战场、手牌、牌库的卡，收藏不受影响。」）

  由此得**唯一实现**：同卡位换成 `gs.new_instance` 的**全新实例**（owner／zone／格位不变），
  旧实例移入 `removed` 区——与 `actions.py` 里两条**既有**转换路径完全同口径
  （`hms_sceptre`「转换为“计划”」→ `inst.move_to('removed')` ＋ `gs.new_instance`；
  `km_prinz_eugen`「转换为“生产”」→ `remove_from_board` ＋ `move_to('removed')` ＋ `new_instance`，
  其注释即写明 "The transformed card is a fresh instance: deployed unit state
  (damage, buffs, action use) must not leak"）。
  伤害／增益／授予或剥夺的关键词／行动·移动计数／压制·抑制等**逐实例状态一律不继承**
  （＝"伤害、花费和其他效果都将重置"）；新实例记 `deployed_turn`＝当前回合
  （＝召唤失调，由"其本质为一个新单位"＋引擎既有的"新入场实例记 deployed_turn"口径推出；
  牌文未写明这一点，**属推定**，写进每条返回值的 `assumption`）。

  **不做的事（说不清 ⇒ 宁可不做，不猜）**：
   · 不发 `deploy`／`leave_board`／`promoted` 事件，也不触发旧卡的亡计——"换成新牌"是否算
     离场或入场，既有依据都没写；派发离场事件会误触发「单位不因消灭离开战场时…」这类收益。
     只写 `gs.log` 的 `convert` 记录，供后续观察者接线（见下）。
   · 目标**已经是**目标卡时**跳过**该实例（"转化为自身"是否重置换新说不清），如实记 `skipped`；
     其余目标照常转化（不因一个同卡目标把整条效果拒掉）。
   · 转化后的光环重算／后续触发重判（PLAYER-045）需要触发层配合，本层不假装已做。

## 明确**不接**（列名，宁可拒绝也不半编译）

  · `15th_wolves_regiment`「部署：将 1 个单位转换为“溃军”。**若是友方，抽 2 张牌。**」
    —— 尾随条件从句；且它**已被既有守卫钉住**（`test_sim_deploy_condition_guard` 要求该卡
    fail-closed、`test_sim_condition_drop_adjudication` 要求"友敌两支都抽 2 张"），本层不得改选模板。
  · `108_panzergrenadier`「部署：将 1 个花费不大于 4 的敌方单位转换为“溃军”，**使其撤退**。」
    —— 尾随"使其撤退"必须一起做，否则是半编译（该卡当前已由 `retreat_target` 命中）。
  · `5th_wilno_brigade`「部署：将本单位转换为**1 个单位**。」／`surveil`「…将其转换为 1 个单位。」
    —— 转化后的卡名没写在牌文里（"1 个单位"指哪张说不清）。
  · `123s`「友方单位部署时，将本单位转换为**此单位并使其获得此效果**。」——"此单位"回指触发主体
    且要**继承其效果**，与"重置其他效果"的依据冲突。
  · `kv85`「部署：将 1 张**手牌**转换为上 1 个被消灭的友方单位。下个友方回合开始时，失去 2 个指挥点。」
    —— 手牌区的转化 ＋ 尾随子句，两条都不在本层范围。
  · `6th_motor_rifles`「…将卡组中的 **2 张牌**转换为本单位。」／`semper_fi`「将卡组顶的前 8 张牌中的
    **4 张**转换为“第 22 陆战团”。使其算作是海军。」——"哪几张"说不清（要选牌），且后者还有未建模的
    "算作海军"。
  · `the_american_guard`「部署：选择 1 张手牌。将卡组顶的牌转换为此牌。」／`happy_time`
    「…将两者转换为“计划”。」——属"选择＋后果"通道族（`effects_hand_consequence` 已列其后果未建模），
    改选模板会动既有通道层 ⇒ 不接。
  · `harass`「…随机将其转换为 1 个**花费相同**的单位。」——候选池要按花费匹配且随机，抽签细则未核实。
  · `jagdpanzer_iv`（随机敌方手牌 ＋ 触发未接线）／`out_with_the_old`（要先触发亡计）／
    `engage_at_range`（"若被返回卡组"的延迟条件未建模）／`victory_banners`（「将其所有者的所有单位
    转换为此单位」，目标自身是否也重置换新说不清 ⇒ 待规则核实）。
  · `sniped`「将其变为 2/2。」／`savoia_cavalleria`「也算作是坦克。」——面板数值／兵种归属，
    **不是**换成另一张牌，属别的族。
  · `hms_sceptre`／`km_prinz_eugen`——已由 `actions.py` 的反制路径接线，本层不重复接。

## 上报 Lead 的接线欠账（本层不改既有文件）

  · 三张「**友方转换卡牌时**」收益观察者：`312th_novgorod`（加入 1 个"摩托化步兵第 6 团"）、
    `51st_rifle_brigade`（获得 +1+2）、`bergmann_battalion`（一回合一次，抽 1 张牌）。
    它们需要 `convert` 事件的生产派发点 ＋ 观察者规则，两处都是**既有共享文件**
    （`event_hooks`／`deploy_observers`／`triggers`），不在本层写域内。本层只写 `gs.log` 的
    `('convert', …)` 记录，供后续接线直接消费。
  · `mosquito_b_mk_iv`／`mosquito_f_mk_ii` 的"回合结束时"触发：`turn_flow.end` ④ 段的
    `needs_turn_end_hook` 执行器不传实例（`run(self.actions, inst.owner)`），自指模板拿不到本单位；
    需要 ④ 段改成传实例（既有文件）。

约束：本层**不修改任何既有文件**；`declare_priority` 只声明本层自己的五条模板，
**不用** `declare_priority_head`（那会改动既有层的上位顺序）。
"""
import re

import position_rules
import spawn_ops
from actions import Mutation
from copy_ops import dead_this_turn
from effect_lang import _parse_qualifier, _qualifier_ok
from effect_registry import declare_priority, pattern
from facts import ON_BOARD, REMOVED

declare_priority(('convert_unit_and_adjacent_to_named',
                  'convert_all_units_to_named',
                  'convert_unit_to_last_dead_friendly',
                  'convert_self_to_named',
                  'convert_unit_to_named'))

# 结算时机／触发头的前缀（可选）。两种形态：
#   · 句首**标记型**标记（`部署：`／`亡计：`／`指令：`／`揭示：`／`战吼：`）——后面**没有**逗号；
#   · 句首**触发从句**（以 时/后 收尾）＋逗号，或掩码形态（整段被 `mask_trigger_clauses` 换成 `〇`）＋逗号。
# 刻意**不**接受「若/如果…，」这类条件从句头：条件未建模时无条件执行转化是语义错误
# （掩码后 `〇…，` 会被第三种形态吃掉，但那说明原文是触发从句而不是条件从句）。
_MARKER_PREFIX = r'(?:部署：|亡计：|指令：|揭示：|战吼：)\s*'
_CLAUSE_PREFIX = r'(?:(?:[^，。]{0,20}[时后])|(?:〇+))[，,]\s*'
_PREFIX = r'^(?:' + _MARKER_PREFIX + r'|' + _CLAUSE_PREFIX + r')?'

# 引号卡名：同一条正则同时吃中文引号与 ASCII 引号（卡池实测中文引号）。
# `name` 组只含**引号内**的卡名（引号本身在组外），避免调用方拿到带引号的串。
_NAME = r'[“"](?P<name>[^”"]{1,20})[”"]'
# 「<限定>单位」里的限定串：不接受逗号／句号／冒号／引号，长度封顶（防跨句吞掉别的子句）。
_SPEC = r'(?P<spec>[^，。：“”]{0,24}?)'

CONVERT_ONE_RE = re.compile(
    _PREFIX + r'将 *(?P<count>1) *个 *' + _SPEC + r'单位转换为 *' + _NAME + r'。?\s*$')
CONVERT_ALL_RE = re.compile(
    _PREFIX + r'将所有 *(?P<side>友方|敌方)单位转换为 *' + _NAME + r'。?\s*$')
CONVERT_ADJACENT_RE = re.compile(
    _PREFIX + r'将 *(?P<count>1) *个单位和 *(?:其|该单位的)相邻单位转换为 *' + _NAME + r'。?\s*$')
# 自指形态**必须**带触发头（标记型 `部署：`／`亡计：`… 或 `…时/后，`／掩码 `〇…，`）：
# 没有触发头时"什么时候转化"说不清，不接（见测试反例）。
CONVERT_SELF_RE = re.compile(
    r'^(?:' + _MARKER_PREFIX + r'|' + _CLAUSE_PREFIX + r')(?:将本单位)?转换为 *' + _NAME
    + r'。?\s*$')
CONVERT_LAST_DEAD_RE = re.compile(
    _PREFIX + r'将 *1 *个友方单位转换为 *上 *1 *个被消灭的友方单位。?\s*$')

ASSUMPTION = (
    '转化＝同卡位换成一张**新牌**（PLAYER-038「单位转换后是新单位，计数重新开始」＋'
    'PLAYER-045「先按新单位重算光环」＋官方百科「转换会把一张牌换成新的一张卡牌。'
    '伤害、花费和其他效果都将重置。」）：用 gs.new_instance 造全新实例，owner/zone/格位不变；'
    '旧实例移入 removed 区（与 actions.py 的 hms_sceptre／km_prinz_eugen 同口径）；'
    '伤害/增益/关键词/行动·移动计数/压制抑制一概不继承；'
    '新实例 deployed_turn＝当前回合（＝召唤失调，牌文未写明，属推定）；'
    '转化不发 deploy／离场／亡计／晋升事件（说不清，宁可不触发），只写 gs.log 的 convert 记录；'
    '目标已经是目标卡时跳过该实例（"转化为自身"是否重置换新说不清）'
)
NAME_AMBIGUITY_NOTE = spawn_ops.NAME_AMBIGUITY_NOTE


def _side_ok(target, side_, word):
    """牌文限定的"友方/敌方"是否成立（相对**施放方**；无字样＝不作限制）。"""
    if word == '友方':
        return target.owner == side_
    if word == '敌方':
        return target.owner != side_
    return True


def _last_dead_row(gs, owner):
    """该方**最近一次**被消灭的记录（`dead_by_turn` 按回合自键 ⇒ 从当前回合向回合 1 回溯）。"""
    for turn in range(int(getattr(gs, 'turn', 1)), 0, -1):
        rows = dead_this_turn(gs, side=owner, turn=turn)
        if rows:
            return rows[-1], turn
    return None, None


def _convert(actions_, target, new_card_id, source=None):
    """把一个**在场**实例原地换成 `new_card_id` 的全新实例（同 zone、同格位）。

    返回 dict；任何预检失败**零状态改动**。成功时旧实例已离开场上并进入 `removed` 区。
    """
    gs = actions_.gs
    facts = gs.facts
    if target is None:
        return {'ok': False, 'reason': '缺少被转化的实例（不猜）'}
    if getattr(target, 'zone', None) not in ON_BOARD:
        return {'ok': False, 'reason': '目标不在场上（zone=%r），无法原地替换' % (target.zone,)}
    if new_card_id not in getattr(facts.catalog, 'cards', {}):
        return {'ok': False, 'reason': '卡池里没有 %r' % (new_card_id,)}
    if not facts.is_unit(new_card_id):
        return {'ok': False, 'reason': '“%s”不是单位，无法替代场上单位'
                % facts.get(new_card_id).get('name')}
    owner = target.owner
    player = gs.players[owner]
    zone = target.zone
    cells = player.lane(zone)
    if target not in cells:
        return {'ok': False, 'reason': '目标不在 %s 的格位里（盘面不一致，拒绝）' % zone}
    slot = cells.index(target)
    old_card_id = target.card_id
    old = target
    # ── 写：摘掉旧实例 → 移入 removed 区 → 同格位放新实例 ──
    if player.remove_from_board(old) is None:                       # 上面刚确认在格位里
        return {'ok': False, 'reason': '旧实例摘除失败（盘面不一致，拒绝）'}
    old.move_to(REMOVED)
    new = gs.new_instance(new_card_id, owner, zone)
    placed = player.place(new, zone, slot)
    if placed is None:
        # 复核后不可达；真出现就把旧实例放回原格位，保证"拒绝＝零改动"
        player.place(old, zone, slot)
        return {'ok': False, 'reason': '%s 的第 %s 格在写入时不可用，已回滚' % (zone, slot)}
    new.deployed_turn = gs.turn
    actions_.mutations.append(Mutation('convert', new, by=owner, source=source,
                                       old_inst=old.inst, from_card_id=old_card_id,
                                       card_id=new_card_id, zone=zone, slot=slot))
    gs.log.append(('convert', owner, old.inst, old_card_id, new.inst, new_card_id,
                   zone, slot))
    # goal 第 26 批（Lead 集成）：**转换事件**——「友方转换卡牌时，…」观察者的唯一派发点
    # （`312th_novgorod`／`51st_rifle_brigade`／`bergmann_battalion`）。
    if getattr(actions_, 'gs', None) is not None:
        from actions import Event
        actions_.drain_events(Event('convert', side=owner, inst=new,
                                    data={'old': old.inst, 'old_card_id': old_card_id,
                                          'new_card_id': new_card_id}))
    return {'ok': True, 'old': old.inst, 'new': new.inst, 'from_card_id': old_card_id,
            'card_id': new_card_id, 'zone': zone, 'slot': slot, 'owner': owner,
            'deployed_turn': new.deployed_turn, 'assumption': ASSUMPTION}


def _resolved_unit(facts, name):
    """卡名 → 卡号（复用 `spawn_ops.resolve_named_unit`：找不到／不是单位都拒绝，不猜）。"""
    return spawn_ops.resolve_named_unit(facts, name)


@pattern('convert_unit_to_named')
def _convert_unit_to_named(actions, side, text, card_id):
    """「（部署：）将 1 个<限定>单位转换为“X”。」→ 把指定目标原地换成 X（限定在编译期判定）。"""
    match = CONVERT_ONE_RE.match((text or '').strip())
    if match is None:
        return None
    raw_spec = (match.group('spec') or '').strip()
    side_word = None
    # 侧别字样可以出现在限定词**前**（「敌方花费不大于 4 的」）或**后**（「花费不大于 4 的敌方」）；
    # 限定词本身保留尾部"的"——`_parse_qualifier` 的 QUALIFIERS 正则要求整串含"的"。
    for _ in (0, 1):
        if raw_spec.endswith('友方') or raw_spec.endswith('敌方'):
            side_word = raw_spec[-2:]
            raw_spec = raw_spec[:-2].strip()
        elif raw_spec.startswith('友方') or raw_spec.startswith('敌方'):
            side_word = raw_spec[:2]
            raw_spec = raw_spec[2:].strip()
    qualifier = _parse_qualifier(raw_spec)
    if qualifier is None:            # 限定词不认识 ⇒ 整条拒绝（不静默放过）
        return None
    card_name = match.group('name')
    assumption = ASSUMPTION + '；' + NAME_AMBIGUITY_NOTE

    def run(actions_, side_, target=None, **_ignored):
        base = {'name': 'convert_unit_to_named', 'card_name': card_name,
                'side_relative': side_word, 'qualifier': qualifier,
                'assumption': assumption}
        if target is None:
            return dict(base, ok=False, reason='该效果需要指定目标（牌文写"1 个单位"）',
                        converted=[], skipped=[])
        if not _side_ok(target, side_, side_word):
            return dict(base, ok=False, reason='目标不属于%s（牌文限定）' % (side_word or '友方'),
                        converted=[], skipped=[])
        if qualifier and not _qualifier_ok(actions_, target, qualifier):
            return dict(base, ok=False, reason='目标不满足牌文限定（%r）' % (raw_spec,),
                        converted=[], skipped=[])
        if target.zone not in ON_BOARD:
            return dict(base, ok=False, reason='目标不在场上（zone=%r）' % (target.zone,),
                        converted=[], skipped=[])
        resolved = _resolved_unit(actions_.gs.facts, card_name)
        if not resolved.ok:
            return dict(base, ok=False, reason=resolved.reason, converted=[], skipped=[])
        if target.card_id == resolved.card_id:
            return dict(base, ok=True, converted=[], skipped=[target.inst],
                        reason='目标已经是“%s”：跳过（"转化为自身"是否重置换新说不清）' % card_name,
                        shortfall=1)
        outcome = _convert(actions_, target, resolved.card_id, source=card_id)
        if not outcome.get('ok'):
            return dict(base, ok=False, reason=outcome.get('reason'),
                        converted=[], skipped=[])
        return dict(base, ok=True, converted=[outcome['new']], skipped=[],
                    old=outcome['old'], new=outcome['new'],
                    card_id=outcome['card_id'], zone=outcome['zone'],
                    slot=outcome['slot'], owner=outcome['owner'],
                    shortfall=0, assumption=assumption)

    return {'name': 'convert_unit_to_named', 'run': run, 'requires_target': True,
            'player_target': True,      # 目标由玩家选（既有约定：随 deploy／指令调用传来）
            'card_name': card_name, 'side_relative': side_word, 'qualifier': qualifier,
            'assumption': assumption}


@pattern('convert_all_units_to_named')
def _convert_all_units_to_named(actions, side, text, card_id):
    """「将所有<友方|敌方>单位转换为“X”。」→ 该方**场上所有单位**逐个原地换成 X。"""
    match = CONVERT_ALL_RE.match((text or '').strip())
    if match is None:
        return None
    who = match.group('side')
    owner_side = 'self' if who == '友方' else 'opp'
    card_name = match.group('name')
    assumption = ASSUMPTION + '；' + NAME_AMBIGUITY_NOTE

    def run(actions_, side_, target=None, **_ignored):
        gs = actions_.gs
        target_side = side_ if owner_side == 'self' else ('opp' if side_ == 'self' else 'self')
        base = {'name': 'convert_all_units_to_named', 'card_name': card_name,
                'side_relative': who, 'target_side': target_side,
                'assumption': assumption}
        resolved = _resolved_unit(gs.facts, card_name)
        if not resolved.ok:
            return dict(base, ok=False, reason=resolved.reason, converted=[], skipped=[])
        units = list(gs.players[target_side].units_on_board())      # 先快照，边转化边遍历会漏
        if not units:
            return dict(base, ok=True, converted=[], skipped=[], count=0,
                        reason='%s场上没有单位（零改动）' % who)
        converted, skipped = [], []
        for unit in units:
            if unit.card_id == resolved.card_id:
                skipped.append(unit.inst)
                continue
            outcome = _convert(actions_, unit, resolved.card_id, source=card_id)
            if outcome.get('ok'):
                converted.append(outcome['new'])
            else:
                skipped.append(unit.inst)
        reason = '' if converted else '所有目标都已经是“%s”或无法转化（零改动）' % card_name
        return dict(base, ok=True, converted=converted, skipped=skipped,
                    count=len(converted), reason=reason, shortfall=len(skipped))

    return {'name': 'convert_all_units_to_named', 'run': run, 'requires_target': False,
            'side_relative': who, 'group': True, 'card_name': card_name,
            'assumption': assumption}


@pattern('convert_unit_and_adjacent_to_named')
def _convert_unit_and_adjacent_to_named(actions, side, text, card_id):
    """「将 1 个单位和其相邻单位转换为“X”。」→ 目标 ＋ 其**紧邻**单位（同阵线、不跨空位）。"""
    match = CONVERT_ADJACENT_RE.match((text or '').strip())
    if match is None:
        return None
    card_name = match.group('name')
    assumption = (ASSUMPTION + '；相邻口径复用 position_rules（所有者裁定 R11：同阵线紧邻格、'
                  '不跨空位）；' + NAME_AMBIGUITY_NOTE)

    def run(actions_, side_, target=None, **_ignored):
        gs = actions_.gs
        base = {'name': 'convert_unit_and_adjacent_to_named', 'card_name': card_name,
                'assumption': assumption}
        if target is None:
            return dict(base, ok=False, reason='该效果需要指定目标（牌文写"1 个单位"）',
                        converted=[], skipped=[])
        if target.zone not in ON_BOARD:
            return dict(base, ok=False, reason='目标不在场上（zone=%r）' % (target.zone,),
                        converted=[], skipped=[])
        resolved = _resolved_unit(gs.facts, card_name)
        if not resolved.ok:
            return dict(base, ok=False, reason=resolved.reason, converted=[], skipped=[])
        # 先快照"目标＋紧邻"，再逐个转化：原地替换不移动格位，所以快照里的邻居仍然有效
        targets = [target] + [inst for inst in position_rules.neighbor_instances(gs, target)
                              if inst is not target]
        converted, skipped = [], []
        for unit in targets:
            if unit.card_id == resolved.card_id:
                skipped.append(unit.inst)
                continue
            outcome = _convert(actions_, unit, resolved.card_id, source=card_id)
            if outcome.get('ok'):
                converted.append(outcome['new'])
            else:
                skipped.append(unit.inst)
        reason = '' if converted else '目标及其相邻单位都已经是“%s”（零改动）' % card_name
        return dict(base, ok=True, converted=converted, skipped=skipped,
                    count=len(converted), reason=reason, shortfall=len(skipped))

    return {'name': 'convert_unit_and_adjacent_to_named', 'run': run,
            'requires_target': True, 'player_target': True, 'adjacent': True,
            'card_name': card_name, 'assumption': assumption}


@pattern('convert_self_to_named')
def _convert_self_to_named(actions, side, text, card_id):
    """「<触发从句>，转换为“X”。」→ 自指：把**本单位**实例换成 X（实例由调用方当 target 传入）。"""
    match = CONVERT_SELF_RE.match((text or '').strip())
    if match is None:
        return None
    card_name = match.group('name')
    assumption = ASSUMPTION + '；自指（本单位）；' + NAME_AMBIGUITY_NOTE

    def run(actions_, side_, target=None, **_ignored):
        gs = actions_.gs
        base = {'name': 'convert_self_to_named', 'card_name': card_name,
                'assumption': assumption}
        if target is None:
            return dict(base, ok=False, reason='需要本单位实例（自指约定）',
                        converted=[], skipped=[])
        if target.zone not in ON_BOARD:
            return dict(base, ok=False, reason='本单位不在场上（zone=%r）' % (target.zone,),
                        converted=[], skipped=[])
        resolved = _resolved_unit(gs.facts, card_name)
        if not resolved.ok:
            return dict(base, ok=False, reason=resolved.reason, converted=[], skipped=[])
        if target.card_id == resolved.card_id:
            return dict(base, ok=True, converted=[], skipped=[target.inst], shortfall=1,
                        reason='本单位已经是“%s”：跳过（"转化为自身"是否重置换新说不清）'
                               % card_name)
        outcome = _convert(actions_, target, resolved.card_id, source=card_id)
        if not outcome.get('ok'):
            return dict(base, ok=False, reason=outcome.get('reason'),
                        converted=[], skipped=[])
        return dict(base, ok=True, converted=[outcome['new']], skipped=[],
                    old=outcome['old'], new=outcome['new'], card_id=outcome['card_id'],
                    zone=outcome['zone'], slot=outcome['slot'], owner=outcome['owner'],
                    shortfall=0)

    # goal 第 26 批（Lead 集成）：`mosquito_b_mk_iv`／`mosquito_f_mk_ii` 的牌文是
    # 「**回合结束时**，转换为“X”。」——此前没有任何执行器拿它（`turn_flow.end` ④段只收
    # `needs_turn_end_hook` 的模板），因此补两个声明让 ④段接住：
    #   · `needs_turn_end_hook=True`；`trigger_side='self'`＝**所有者回合结束**时结算
    #     （牌文没写阵营词 ⇒ 取更保守的"己方回合结束"，与「友方回合结束时」同口径；未核实项写进 assumption）；
    #   · `self_instance=True` 已在 ⇒ ④段按自指约定把 `target=本单位` 传进来。
    needs_hook = '回合结束时' in (text or '')
    return {'name': 'convert_self_to_named', 'run': run, 'requires_target': False,
            'self_instance': True, 'subject': '本单位', 'card_name': card_name,
            'needs_turn_end_hook': needs_hook,
            'trigger_side': 'self' if needs_hook else 'any',
            'assumption': assumption + ('；「回合结束时」未写阵营词 ⇒ 按**所有者回合结束**结算（保守读法，未核实）'
                                       if needs_hook else '')}


@pattern('convert_unit_to_last_dead_friendly')
def _convert_unit_to_last_dead_friendly(actions, side, text, card_id):
    """「将 1 个友方单位转换为上 1 个被消灭的友方单位。」→ 换成死亡账本里最近一笔友方卡号。"""
    if CONVERT_LAST_DEAD_RE.match((text or '').strip()) is None:
        return None
    assumption = ('"上 1 个被消灭的"＝死亡账本（copy_ops.dead_this_turn）里最近一笔，'
                  '按回合号从当前回合回溯（跨回合也成立，与 effects_copy_batch 同口径）；'
                  + ASSUMPTION)

    def run(actions_, side_, target=None, **_ignored):
        gs = actions_.gs
        base = {'name': 'convert_unit_to_last_dead_friendly', 'side_relative': '友方',
                'assumption': assumption}
        if target is None:
            return dict(base, ok=False, reason='该效果需要指定目标（牌文写"1 个友方单位"）',
                        converted=[], skipped=[])
        if target.owner != side_:
            return dict(base, ok=False, reason='目标不是友方单位（牌文限定）',
                        converted=[], skipped=[])
        if target.zone not in ON_BOARD:
            return dict(base, ok=False, reason='目标不在场上（zone=%r）' % (target.zone,),
                        converted=[], skipped=[])
        row, turn = _last_dead_row(gs, side_)
        if row is None:
            return dict(base, ok=False, converted=[], skipped=[], source_turn=None,
                        reason='本局还没有友方单位被消灭的记录（零改动）')
        if not gs.facts.is_unit(row['card_id']):
            return dict(base, ok=False, converted=[], skipped=[], source_turn=turn,
                        card_id=row['card_id'],
                        reason='死亡记录里的 %r 不是单位（不猜）' % row['card_id'])
        if target.card_id == row['card_id']:
            return dict(base, ok=True, converted=[], skipped=[target.inst], shortfall=1,
                        source=row['inst'], source_turn=turn, card_id=row['card_id'],
                        reason='目标已经是上 1 个被消灭的友方单位：跳过'
                               '（"转化为自身"是否重置换新说不清）')
        outcome = _convert(actions_, target, row['card_id'], source=card_id)
        if not outcome.get('ok'):
            return dict(base, ok=False, reason=outcome.get('reason'), converted=[],
                        skipped=[], source=row['inst'], source_turn=turn)
        return dict(base, ok=True, converted=[outcome['new']], skipped=[],
                    old=outcome['old'], new=outcome['new'], source=row['inst'],
                    source_turn=turn, card_id=outcome['card_id'], zone=outcome['zone'],
                    slot=outcome['slot'], owner=outcome['owner'], shortfall=0)

    return {'name': 'convert_unit_to_last_dead_friendly', 'run': run,
            'requires_target': True, 'player_target': True, 'side_relative': '友方',
            'count': 1, 'assumption': assumption}
