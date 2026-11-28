"""相邻关系族（ITEM-0091 族批）：位置限定词修饰的**既有形状** ＋ 未编译的相邻卡。

写域：本文件 ＋ `test_sim_adjacent_batch.py`；**不改** `position_rules.py`／`effect_lang.py`／
其它 `effects_*.py`／`receipt_*`／既有测试／任何 pin。相邻口径**只读** `position_rules`
（所有者裁定 R11：同阵线紧邻格、不跨空位）。本层不写第二份"左右邻居"。

## 普查（`artifacts/sim/full-pool-20261016/analysis.json` ＋ 卡池全文 `effect` 字段）

含「相邻／同一阵线」的牌 52 张，其中**整卡不可编译**（`compile_class == unmatched`）9 张：

  · `66th_independent`「部署：消灭 1 个与 2 单位相邻的敌方单位。」                  → 本层 ①
  · `under_fire`「对 1 个敌方单位和其相邻目标造成 1 点伤害。压制受到此伤害的单位。」  → 本层 ②
  · `urban_fighting`「使 1 个单位的行动花费为 4。消灭其相邻受伤单位。」               → 本层 ③
  · `spearhead`「消灭 1 个友方单位和其相邻单位。使友方单位获得等同于被消灭单位数的攻击力和防御力。」
                                                                                → 本层 ④
  · `calliope`「部署：指向 1 个敌方目标，造成 2 点伤害，随机分配至此目标和相邻目标。」 → 本层 ⑤

本层**拒绝**的 4 张（理由逐条写在测试的 REFUSED 里，可核对）：

  · `75th_rifle_regiment`／`decisive_defense`：落点是「加入**总部相邻处**」。HQ 在本模型里是
    标量 `player.hq`，没有位置 ⇒ 无相邻可算。与 `effects_copy_batch`／`effects_spawn` 的既有
    拒绝同一条（那里写的就是"总部相邻处未建模"），要先由共享层定口径。
  · `orp_general_haller`：主体是「转换为"溃军"」＝变形机制（改卡号），不是召唤/伤害/加成
    （`effects_spawn` 第 32 行同一纪律）；`ConvertCard` 没有消费者。
  · `support_column`：是**授予他方**的引号能力（`strip_granted_abilities` 会把引号内容剥掉），
    且要求 `isBuffedByThisCard`／`getCardsBuffedByThisCard` 账本——不存在。
  · `463rd_battalion`：「随机对**同一阵线** 1 个敌方目标造成 1 点伤害」＝跨方位置口径
    （每个玩家的阵线是各自一份列表，"同战线"的敌方单位在本模型里没有取数函数）。
    本层不许往 `position_rules` 加函数 ⇒ 交报告，由 Lead 决定口径。

同族里**已被历史模板吃掉、相邻小句被静默丢弃**的 7 张（本层**无权**改：`effect_order()`
把历史 `PRIORITY` 放在所有层声明之前，层模板永远选不上）：`bombing_raid`（`damage_any_unit`
只做首句 3 点、丢「对其相邻目标造成 2 点伤害」）、`aerosani`（`adjacent_damage` 只做相邻、
丢「对敌方陆军或总部造成 2 点伤害」）、`surazh_gate`／`monty`／`exhaust_all_options`
（`suppress` 只压目标本身）、`vicious_salvo`（`damage_any_unit` 丢「抑制其相邻单位」）、
`8th_marines`（`attack_delta`）。这 7 张的修法**在共享文件**（扩既有模板或改历史顺序）⇒ 报告。

## 交接（本层写域之外，**必须**由 Lead 处理的既有 pin／共享文件）

本层落地后（同一进程内把本层模板摘掉再算一遍的对照读数）：

  · 编译读数：`complete` 1228→1233、`partial` 11→11、`unmatched` 314→309（缺口 325→320）；
  · 执行回执：这 5 张从"无行"变成 `打出即结算` 336→339、`部署已接线` 202→204——覆盖它们的是
    **既有通用消费点**（指令：`Actions.play_order(..., target=)`；部署：`DeployEffectRule` 按
    `player_target` 传目标），本层不需要新派发点；该回执状态只表示"触发依据已知／通用规则在场"，
    逐卡端到端执行由本层测试的 `WiringTests`（真的走 play_order／deploy＋drain_events）另行验证；
  · **两处既有 pin 会被本层打破**（不在本层写域，未改）：
      1. `test_sim_suppress_heal_batch.HARD_PIN['under_fire'] = None` —— 现编译为
         `damage_unit_and_adjacent_then_pin`；
      2. `receipt_effect_coverage.REFUSED` 里「消灭 1 个与 2 单位相邻的敌方单位。」期望 None
         —— 现编译为 `destroy_adjacent_to_units`，于是 `refusals_all_honest` 为 False ⇒
         `receipt_effect_coverage.main()` 返回 1 ⇒ `batch_close.run_receipts` 会抛 `CloseError`。
  · 冻结读数需一并更新：`test_sim_final_claims_audit.EXPECTED['compile_complete']／['compile_unmatched']`、
    `artifacts/sim/effect-coverage.json` 的 `PREVIOUS`，以及
    `gap_cost_ranking` 的 `summary.cards` 325→320／`buckets`（缺模板 170→169、有意拒绝 144→140）／
    `tiers`（B 150→149、D 135→131）／`greedy_curve_at` 等（其测试只做内部一致性断言，
    `refusal_downgraded_to_A` 仍为 23）。

## 与既有相邻件的分工（不抢形状）

  · `effect_lang.adjacent_damage`（「对（其）相邻目标造成 N 点伤害」）继续由它承担；本层 ② 要求
    牌文写成「对 1 个X单位**和其**相邻目标造成 N 点伤害」——既有那条正则没有「和」，两者不重叠。
  · `effect_lang.suppress_with_adjacent`（「压制 1 个**敌方**单位和其相邻单位」）、
    `spawn_ops.adjacent_free_index`／`copy_ops.copy_to_adjacent`（"加入相邻处"）都不动。
  · 伤害写入＝`damage.damage_unit`；消灭＝`damage.destroy_unit`；压制＝`inst.pin`；
    面板加成＝`inst.attack_delta`／`defense_delta`；行动费＝`action_cost_delta`（与 `set_cost_zero`
    同一口径：绝对置值记成对官方 `operation_cost` 的差量）；随机源＝`random_ops.effect_rng`
    （裁定 R2：引擎种子化 RNG）。**不新开第二条路径。**

## 未核实项（逐模板写进返回值的 `assumption`）

  · 「与 2 单位相邻」＝左右两格都有单位（同阵线一格最多 2 个相邻单位 ⇒"恰好/至少"同义）。
  · 多目标伤害/消灭的**顺序**：先牌文点名的目标、再 `position_rules.neighbor_instances`
    返回的相邻（左→右）；官方是否另有顺序未核实。
  · 「压制受到此伤害的单位」＝本次**实际**受伤（`damage_unit` 返回值 > 0）且结算时仍在场的单位。
  · 「受伤单位」＝`inst.damage > 0`，复用 `effect_lang._qualifier_ok(..., {'qualifier': 'damaged'})`
    这一份既有口径。
  · 「使友方单位获得…」（无「所有」）按**场上友方单位全体**读（与 `aoe_buff_friendly` 的群体口径
    一致，由 `effect_lang.GROUP_SCOPE_TEXT_RE` 守卫）；数量＝**实际**被消灭的单位数；先消灭后加成。
  · ⑤ 的随机分配沿用 `random_ops.ASSUMPTION` 的**逐点均匀随机**（候选集＝目标及其相邻；
    候选清空后剩余点数不生效）；"分配算法"由裁定 R2 之外未核实，与既有随机层同一读法。
"""
import re

from actions import Mutation
from effect_registry import declare_priority, pattern
from facts import FRONTLINE, SUPPORT
import random_ops

# 本层模板的择优顺序（＝定义顺序）。正例在加入本层前**全部是 unmatched**（逐卡 pin 在测试里），
# 且与既有模板不共现 ⇒ 声明顺序不影响任何既有牌的选中模板（层声明本来就排在历史 PRIORITY 之后）。
PRIORITY = ('destroy_adjacent_to_units',
            'damage_unit_and_adjacent_then_pin',
            'set_action_cost_and_destroy_adjacent_hurt',
            'destroy_side_unit_and_adjacent_buff_by_count',
            'damage_split_target_and_adjacent')

declare_priority(PRIORITY)

# 触发前缀容忍：原文可能有「部署：」（命名归类前缀）或句首触发/条件从句（被
# `effect_lang.mask_trigger_clauses` 掩成「〇〇〇…，」）——`_matches` 要求**掩码形态仍命中**，
# 因此前两支都要吃。与 `effects_random_target.MASKED_PREFIX` 同一写法。
MASKED_PREFIX = r'^(?:〇+[，,]\s*|[^，。]{0,20}[，,]\s*|部署：|亡计：|指令：|抉择：)?'

# 相邻计数的必需值：同阵线一格最多左右两个相邻单位 ⇒ 只有 2 是"确定值"；
# 「与 1 单位相邻」的"恰好 1 / 至少 1"两种读法数值不同（空位两侧的情形）⇒ 拒绝编译。
REQUIRED_ADJACENT = 2

# ① 正例 66th_independent「部署：消灭 1 个与 2 单位相邻的敌方单位。」
DESTROY_ADJACENT_RE = re.compile(
    MASKED_PREFIX + r'消灭 *(?P<count>\d+) *个与 *(?P<neighbors>\d+) *单位相邻的'
                    r'(?P<side>敌方|友方)?单位。?$')
# ② 正例 under_fire「对 1 个敌方单位和其相邻目标造成 1 点伤害。压制受到此伤害的单位。」
DAMAGE_ADJACENT_PIN_RE = re.compile(
    MASKED_PREFIX + r'对 *(?P<count>\d+) *个(?P<side>敌方|友方)?单位和其相邻'
                    r'(?:目标|单位)造成 *(?P<amount>\d+) *点伤害[。.]\s*'
                    r'压制受到此伤害的单位。?$')
# ③ 正例 urban_fighting「使 1 个单位的行动花费为 4。消灭其相邻受伤单位。」
SET_ACTION_COST_ADJACENT_RE = re.compile(
    MASKED_PREFIX + r'使 *(?P<count>\d+) *个单位(?:的)?行动花费为 *(?P<cost>\d+)[。.]\s*'
                    r'消灭其相邻受伤单位。?$')
# ④ 正例 spearhead「消灭 1 个友方单位和其相邻单位。使友方单位获得等同于被消灭单位数的攻击力和防御力。」
DESTROY_ADJACENT_BUFF_BY_COUNT_RE = re.compile(
    MASKED_PREFIX + r'消灭 *(?P<count>\d+) *个友方单位和其相邻单位[。.]\s*'
                    r'使友方单位获得等同于被消灭单位数的攻击力和防御力。?$')
# ⑤ 正例 calliope「部署：指向 1 个敌方目标，造成 2 点伤害，随机分配至此目标和相邻目标。」
DAMAGE_SPLIT_ADJACENT_RE = re.compile(
    MASKED_PREFIX + r'指向 *(?P<count>\d+) *个敌方目标[，,]\s*造成 *(?P<amount>\d+) *点伤害[，,]\s*'
                    r'随机分配至此目标和相邻目标。?$')

ASSUMPTION_ADJACENT = ('相邻＝同一阵线紧邻格、不跨空位（`position_rules.neighbor_instances`，'
                       '所有者裁定 R11）；「与 2 单位相邻」＝左右两格都有单位'
                       '（同阵线一格最多 2 个相邻单位 ⇒ "恰好/至少"同义）')
ASSUMPTION_ORDER = ('多目标结算顺序＝先牌文点名的目标、再相邻（`position_rules.neighbor_instances` '
                    '的左→右返回序）；官方顺序未核实')
ASSUMPTION_PIN = ('「压制受到此伤害的单位」＝本次**实际**受伤（`damage.damage_unit` 返回值 > 0）'
                  '且在压制时仍在场的单位；被本次伤害消灭的单位不再压制')
ASSUMPTION_HURT = ('「受伤单位」＝`inst.damage > 0`，复用既有 '
                   '`effect_lang._qualifier_ok(..., {\'qualifier\': \'damaged\'})` 口径')
ASSUMPTION_ACTION_COST = ('「行动花费为 N」按**绝对置值**读，记成对官方 `operation_cost` 的差量'
                          '（`action_cost_delta = N - operation_cost`，与 `set_cost_zero` 同一口径）；'
                          '该单位没有官方行动费记录时拒绝执行；光环/钳击的行动费修正未计入')
ASSUMPTION_GROUP = ('「使友方单位获得…」（无「所有」）按**场上友方单位全体**读'
                    '（与 `aoe_buff_friendly` 的群体口径一致）；数量＝**实际**被消灭的单位数；'
                    '先消灭、后加成（牌文句序）；加成写入 `attack_delta`／`defense_delta`')
ASSUMPTION_SPLIT = ('随机分配沿用 `random_ops.ASSUMPTION`（逐点均匀随机，候选清空后剩余点数不生效）；'
                    '**候选集限定为"目标及其相邻"**（`position_rules.neighbor_instances`）')


def _other(side):
    return 'opp' if side == 'self' else 'self'


def _on_board(inst):
    return inst is not None and getattr(inst, 'zone', None) in (SUPPORT, FRONTLINE)


def _neighbors(gs, inst):
    """相邻单位列表——**唯一口径**来自 `position_rules`（R11），本层不写第二份左右邻居。"""
    import position_rules
    return list(position_rules.neighbor_instances(gs, inst))


def _side_refusal(target, side_, relative):
    """阵营词的运行时校验；通过返回 None。"""
    if not relative:
        return None
    wanted = side_ if relative == '友方' else _other(side_)
    if target.owner != wanted:
        return '目标阵营不符（需要%s）' % relative
    return None


def _hurt(actions_, inst):
    """「受伤」判据——复用 `effect_lang._qualifier_ok` 的既有口径（不写第二份）。"""
    import effect_lang
    return effect_lang._qualifier_ok(actions_, inst, {'qualifier': 'damaged'})


# ── ① 消灭 1 个「与 2 单位相邻」的单位（66th_independent）───────────
@pattern('destroy_adjacent_to_units')
def _destroy_adjacent_to_units(actions, side, text, card_id):
    """「（部署：）消灭 1 个与 N 单位相邻的〈阵营〉单位。」——目标自选、位置条件在结算时校验。

    为什么需要另一条：`destroy_by_filter` 对「与其他/和其…」这类**未建模的额外范围**明确拒绝
    （第 1488 行），而"与 2 单位相邻"是**限定条件**（不是额外范围），它的口径已经有了
    （`position_rules.adjacent_count` ＝ `neighbor_instances` 的长度，R11），只是没有模板承接。
    """
    match = DESTROY_ADJACENT_RE.match((text or '').strip())
    if match is None:
        return None
    if int(match.group('count')) != 1:
        return None                     # 「消灭 N 个」的复数挑选未建模
    neighbors = int(match.group('neighbors'))
    if neighbors != REQUIRED_ADJACENT:
        return None                     # 「与 1 单位相邻」的"恰好/至少"口径未核实
    relative = match.group('side')

    def run(actions_, side_, target=None, **_ignored):
        if target is None:
            return {'ok': False, 'reason': '该效果需要指定目标'}
        reason = _side_refusal(target, side_, relative)
        if reason:
            return {'ok': False, 'reason': reason}
        if not _on_board(target):
            return {'ok': False, 'reason': '目标不在场上'}
        gs = actions_.gs
        count = len(_neighbors(gs, target))
        if count != neighbors:
            return {'ok': False, 'reason': '目标只有 %d 个相邻单位，不满足「与 %d 单位相邻」'
                    % (count, neighbors), 'adjacent_count': count,
                    'required_adjacent': neighbors, 'assumption': ASSUMPTION_ADJACENT}
        from damage import destroy_unit
        if not destroy_unit(actions_, target, reason='adjacent_condition_destroy'):
            return {'ok': False, 'reason': '目标不在场上'}
        return {'ok': True, 'target': target.inst, 'adjacent_count': count,
                'required_adjacent': neighbors, 'assumption': ASSUMPTION_ADJACENT,
                'basis': 'owner_ruling_official R11（相邻＝同阵线紧邻格）'}

    return {'name': 'destroy_adjacent_to_units', 'required_adjacent': neighbors,
            'target_side': relative, 'run': run, 'requires_target': True,
            'player_target': True, 'assumption': ASSUMPTION_ADJACENT}


# ── ② 对 1 个单位及其相邻造成 N 点伤害，再压制受伤者（under_fire）────
@pattern('damage_unit_and_adjacent_then_pin')
def _damage_unit_and_adjacent_then_pin(actions, side, text, card_id):
    """「对 1 个〈阵营〉单位**和其**相邻目标造成 N 点伤害。压制受到此伤害的单位。」

    与 `effect_lang.adjacent_damage` 的区别：那条只打**相邻**（不含目标本身），且牌文写成
    「对（其）相邻目标造成 N 点伤害」；本条要求「对 1 个X单位**和其**相邻目标造成 N 点伤害」，
    两者正则不重叠。第二句的「此伤害」**同句绑定**在同一个模板里（整句锚定，不做半编译）。
    """
    match = DAMAGE_ADJACENT_PIN_RE.match((text or '').strip())
    if match is None:
        return None
    if int(match.group('count')) != 1:
        return None
    amount = int(match.group('amount'))
    relative = match.group('side')

    def run(actions_, side_, target=None, **_ignored):
        if target is None:
            return {'ok': False, 'reason': '该效果需要指定目标'}
        reason = _side_refusal(target, side_, relative)
        if reason:
            return {'ok': False, 'reason': reason}
        if not _on_board(target):
            return {'ok': False, 'reason': '目标不在场上'}
        gs = actions_.gs
        from damage import damage_unit
        victims = [target] + _neighbors(gs, target)
        victims = [inst for index, inst in enumerate(victims)
                   if inst not in victims[:index]]          # 去重（理论上去不掉，防御性）
        dealt, pinned, pin_attempts = {}, [], []
        for inst in victims:
            if not _on_board(inst):
                continue
            actual = damage_unit(actions_, inst, amount, source='效果伤害')
            dealt[inst.inst] = actual
            if actual > 0 and _on_board(inst):
                pin_attempts.append(inst.inst)
                inst.pin(gs)
                actions_.mutations.append(Mutation('suppress', inst, adjacent=True))
                if inst.suppressed:
                    pinned.append(inst.inst)
        return {'ok': True, 'amount': amount, 'damage': dealt, 'pinned': pinned,
                'pin_attempts': pin_attempts, 'victims': [inst.inst for inst in victims],
                'assumption': '%s；%s' % (ASSUMPTION_ORDER, ASSUMPTION_PIN),
                'basis': 'owner_ruling_official R11（相邻）'}

    return {'name': 'damage_unit_and_adjacent_then_pin', 'amount': amount,
            'target_side': relative, 'run': run, 'requires_target': True,
            'assumption': '%s；%s' % (ASSUMPTION_ORDER, ASSUMPTION_PIN)}


# ── ③ 使 1 个单位行动花费为 N，再消灭其相邻受伤单位（urban_fighting）──
@pattern('set_action_cost_and_destroy_adjacent_hurt')
def _set_action_cost_and_destroy_adjacent_hurt(actions, side, text, card_id):
    """「使 1 个单位的行动花费为 N。消灭其相邻受伤单位。」

    两句是**一个**效果的先置与后果（"其"＝被指定的那个单位）⇒ 整句锚定，不做半编译。
    「行动花费为 N」是绝对置值：没有官方 `operation_cost` 记录时拒绝执行（与
    `set_cost_zero` 的拒绝同一条），不猜一个基线。
    """
    match = SET_ACTION_COST_ADJACENT_RE.match((text or '').strip())
    if match is None:
        return None
    if int(match.group('count')) != 1:
        return None
    cost = int(match.group('cost'))
    if cost == 0:
        # 「行动花费为 0」由既有 `set_cost_zero` 承担（本层不重复承接同一句的同一个数值）。
        return None

    def run(actions_, side_, target=None, **_ignored):
        if target is None:
            return {'ok': False, 'reason': '该效果需要指定目标'}
        if not _on_board(target):
            return {'ok': False, 'reason': '目标不在场上'}
        gs = actions_.gs
        if not gs.facts.is_unit(target.card_id):
            return {'ok': False, 'reason': '目标不是单位'}
        base = gs.facts.get(target.card_id)['operation_cost']
        if type(base) is not int:
            return {'ok': False,
                    'reason': '该单位没有官方行动费记录，无法把行动花费置为 %d（不猜）' % cost}
        # 先记相邻受伤者（消灭会让格子空出来，必须先取列表再动手）
        victims = [inst for inst in _neighbors(gs, target) if _hurt(actions_, inst)]
        target.action_cost_delta = cost - base
        actions_.mutations.append(Mutation('set_action_cost', target, cost=cost, base=base))
        from damage import destroy_unit
        destroyed = []
        for inst in victims:
            if _on_board(inst) and destroy_unit(actions_, inst, reason='adjacent_hurt_destroy'):
                destroyed.append(inst.inst)
        return {'ok': True, 'target': target.inst,
                'action_cost': max(0, base + target.action_cost_delta),
                'action_cost_base': base, 'action_cost_delta': target.action_cost_delta,
                'hurt_neighbours': [inst.inst for inst in victims], 'destroyed': destroyed,
                'assumption': '%s；%s' % (ASSUMPTION_ACTION_COST, ASSUMPTION_HURT)}

    return {'name': 'set_action_cost_and_destroy_adjacent_hurt', 'cost': cost, 'run': run,
            'requires_target': True,
            'assumption': '%s；%s' % (ASSUMPTION_ACTION_COST, ASSUMPTION_HURT)}


# ── ④ 消灭 1 个友方单位及其相邻，按被消灭数群体加成（spearhead）────
@pattern('destroy_side_unit_and_adjacent_buff_by_count')
def _destroy_side_unit_and_adjacent_buff_by_count(actions, side, text, card_id):
    """「消灭 1 个友方单位和其相邻单位。使友方单位获得等同于被消灭单位数的攻击力和防御力。」

    「和其相邻单位」是 `destroy_by_filter` 明确拒绝的额外范围（第 1488 行）⇒ 另立一条。
    同阵线的相邻必然是**同一方**（每个玩家的阵线各一份列表），无需再判阵营。
    """
    match = DESTROY_ADJACENT_BUFF_BY_COUNT_RE.match((text or '').strip())
    if match is None:
        return None
    if int(match.group('count')) != 1:
        return None

    def run(actions_, side_, target=None, **_ignored):
        if target is None:
            return {'ok': False, 'reason': '该效果需要指定目标'}
        if target.owner != side_:
            return {'ok': False, 'reason': '目标阵营不符（需要友方）'}
        if not _on_board(target):
            return {'ok': False, 'reason': '目标不在场上'}
        gs = actions_.gs
        victims = [target] + _neighbors(gs, target)
        from damage import destroy_unit
        destroyed = []
        for inst in victims:
            if _on_board(inst) and destroy_unit(actions_, inst, reason='destroy_friendly_group'):
                destroyed.append(inst.inst)
        value = len(destroyed)
        hits = []
        for inst in list(gs.players[side_].units_on_board()):
            if not _on_board(inst):
                continue
            inst.attack_delta += value
            inst.defense_delta += value
            hits.append(inst.inst)
        return {'ok': True, 'destroyed': destroyed, 'value': value, 'attack': value,
                'defense': value, 'hits': hits,
                'assumption': '%s；%s' % (ASSUMPTION_ORDER, ASSUMPTION_GROUP)}

    return {'name': 'destroy_side_unit_and_adjacent_buff_by_count', 'run': run,
            'requires_target': True,
            'assumption': '%s；%s' % (ASSUMPTION_ORDER, ASSUMPTION_GROUP)}


# ── ⑤ 指向 1 个敌方目标，伤害随机分配至其与相邻目标（calliope）──────
@pattern('damage_split_target_and_adjacent')
def _damage_split_target_and_adjacent(actions, side, text, card_id):
    """「（部署：）指向 1 个敌方目标，造成 N 点伤害，随机分配至此目标和相邻目标。」

    候选集＝指定目标 ＋ `position_rules.neighbor_instances`（不是 `random_ops` 的"全敌方目标"），
    因此分配循环在本层；**随机源**仍只用 `random_ops.effect_rng`（裁定 R2，种子化可复现），
    **伤害写入**仍只用 `damage.damage_unit`——不新开第二条路径。
    """
    match = DAMAGE_SPLIT_ADJACENT_RE.match((text or '').strip())
    if match is None:
        return None
    if int(match.group('count')) != 1:
        return None
    amount = int(match.group('amount'))

    def run(actions_, side_, target=None, **_ignored):
        if target is None:
            return {'ok': False, 'reason': '该效果需要指定目标'}
        if target.owner != _other(side_):
            return {'ok': False, 'reason': '目标阵营不符（需要敌方）'}
        if not _on_board(target):
            return {'ok': False, 'reason': '目标不在场上'}
        gs = actions_.gs
        from damage import damage_unit
        pool = [target] + _neighbors(gs, target)
        rng = random_ops.effect_rng(actions_)
        remaining = amount
        landed, sequence = {}, []
        while remaining > 0:
            alive = [inst for inst in pool if _on_board(inst)]
            if not alive:
                break
            picked = rng.choose(alive)
            damage_unit(actions_, picked, 1, source='随机分配')
            landed[picked.inst] = landed.get(picked.inst, 0) + 1
            sequence.append(picked.inst)
            remaining -= 1
        return {'ok': True, 'damage': amount, 'assigned': amount - remaining,
                'unassigned': remaining, 'landed': landed, 'sequence': sequence,
                'candidates': [inst.inst for inst in pool],
                'assumption': ASSUMPTION_SPLIT,
                'basis': 'owner_ruling_official R2（随机＝引擎种子化 RNG）'}

    return {'name': 'damage_split_target_and_adjacent', 'amount': amount, 'run': run,
            'requires_target': True, 'player_target': True, 'target_side': '敌方',
            'assumption': ASSUMPTION_SPLIT}
