# -*- coding: utf-8 -*-
"""「权限／限制位」族批 第 2 片（ITEM-0091，2026-10-16；族批 sweep-permission-batch2）。

本片先做 Lead 要求的**消费者普查**，再只接「形状唯一、消费者已存在」的句。结论实测如下
（`tools/sim/grant_consumer_audit.CONTRACTS` 是源码 AST 自检的唯一真源，外加
`effects_restriction_conjunction.has_restriction` 的牌文回退形）：

## 已接通的 flag → 消费点（**只读复用，本层不改消费者**）

  | flag | 消费点 | 读取入口 |
  | --- | --- | --- |
  | `无法撤退` | `actions.Actions.retreat`（挡一切撤退，含山地分支之后） | `has_restriction` |
  | `无法被抑制` | `effect_lang._apply_inhibit` | `has_restriction` |
  | `无法被压制` | `facts.Instance.pin` | `has_restriction` |
  | `无法攻击敌方总部` | `combat.Combat.attack` 的 face 分支 | `has_restriction` |
  | `无法被敌方指令指向` | `actions.Actions.play_order` 的目标预检 | `has_restriction` |

**没有消费者的 flag**（写入标志就是"假装实现" ⇒ 本层一个都不碰）：
`无法攻击`／`无法移动`／`无法被部署`／`无法被修复`／`无法被弃掉`／`无法被陆军攻击`／
`无法获得防御力`／`无法使用指令`／`无法部署单位`／`无法抽牌`／`无法触发反制`／
`无法失去冲击`；以及玩家级 `AddGameplayRestriction`（`u48`／`elusive_force`／`panther_a`／
`km_tirpitz`／`reichsbank`）与"至多／只能／可以行动／能在同一回合移动并攻击"这类
**权限位**（`movement.can_act` 与 `actions.play_order` 都不读任何权限标志）。

## 本片接通的形状（2 条模板、2 张真实卡）

  1. `temp_all_attack_then_suppress_unattacked` ——「本回合，使所有单位获得 +N 攻击力。
     压制**未攻击的**友方单位。」
       · `jungle_fever`（指令；改前整卡 `unmatched`，一句都没执行）
     落点①＝**双方**场上单位都获得临时攻击力（「所有」含友方与敌方，所有者裁定 R3），
     写点＝既有 `attack_delta` ＋ `temporary_buffs` 账（与 `scatter_tactics` 同一口径，
     到期由 `Instance.expire_temporary_buffs`／`turn_flow` 回收）；
     落点②＝**筛选词＝状态**：`attack_used == 0`（未攻击，`turn_flow` 每回合清零）的**友方**
     单位被压制，写点＝既有 `Instance.pin(gs)`（消费方＝`movement.can_act` 的压制门、
     `facts.Instance.pin` 的期限回收）。
  2. `suppress_target_and_extend_pinned` ——「压制 1 个单位。所有**被压制的敌方单位**额外压制一回合。」
       · `forced_surrender`（指令；改前胜出模板＝`suppress` ⇒ 第二句被静默丢掉）
     落点①＝玩家选定的 1 个单位被压制（既有 `pin`）；
     落点②＝筛选词＝状态＋归属：`suppressed` 为真、且 `pin_expires_turn` 非空的**敌方**单位，
     `pin_expires_turn += 1`（引擎里"压制到什么时候"的唯一字段，读取方＝`turn_flow` 的
     `Instance.expire_pin`；`unpin` 是"立即解除"的另一条原语，与本句无关）。

## 明确**不接**（逐条给原因；测试逐条钉住）

  · **引号授予句**（`maginot_line`／`on_the_horizon`／`hel`）：限制写在「…，且：“…”」里，
    `effect_lang.strip_granted_abilities` 在编译第一步就把引号内容整段剥掉，**模板永远收不到**；
    而既有授予通道 `grant_ability.plan_grant` 只认「使 1 个单位获得：“…”」整句，
    且只在 `compile_effect` 返回 None 时由 `actions.play_order` 调用 ⇒ 这三张的授予半句
    既不被我的模板看到、也走不到授予通道。**恢复条件＝改共享文件**（见报告第 1 项）。
  · `nara_regiment`「所有友方单位忽略“无法攻击敌方总部”。」——群体"忽略"要压过
    `has_restriction` 的**牌文回退**（`28cm` 等单位的限制印在自己牌文上），
    需要 `combat.attack` 按在场来源豁免（共享文件）。
  · `rally`「…移除其压制。抽 1 张牌。」／`desert_push`／`recuperation`：`rally` 的选中模板
    被既有测试**冻结为历史 `draw`**（`test_sim_effects_group_temporary` 明确断言"不抢历史优先级"）
    ⇒ 本层不抢；后两张含「若其被压制」，而含 若/如果/否则 的指令在 `actions.play_order`
    由 `_UNMODELED_COND_RE` ＋ `actions._CONDITION_AWARE_TEMPLATES` fail-closed，模板名不在那张
    共享白名单里就永远执行不到（共享文件）。
  · `sally`「指向 1 个单位。若是坦克，将其压制；…」——兵种分支形状本身可做（四个动作都有消费者），
    但同样被 `_UNMODELED_COND_RE`（「若是」含"若"）挡在 `play_order` 门口 ⇒ 需先改共享白名单。
  · `79th_infantry_regiment`（触发＝「友方使用晴天牌时」，`played_card_program` 明确把"晴天"
    列为 unsupported_filter）／`creeping_barrage`（「压制移除时」没有派生事件）／
    `exhaust_all_options`（「压制下回合部署或加入的敌方单位」缺部署钩子）／
    `wirbelwind`（缺"进入战场"事件消费点）——都要共享文件，本层不做。
  · `14_panzergrenadier_vet`／`59_panzergrenadier`／`obice_da_7513`（"可以行动／能在同一回合
    移动并攻击"要改 `movement.can_act` 的压制门与行动额度）／`tottori_regiment`（禁疗）／
    `f1m2_pete`／`c6n_saiun`（无法被陆军攻击）／`mud`／`no_3_commando`（无法攻击）／
    `black_prince`（阵线动态上限）／`national_fire_service`／`m26_pershing`（总部伤害下限）
    ——**引擎里没有消费者**，写入标志就是假实现。

## 口径与未核实项（写进每条返回值的 `assumption`）

  · 「所有单位」＝**双方**场上单位（所有者裁定 R3：「所有」含友方与敌方）；
  · 「未攻击的」＝`attack_used == 0`（`turn_flow.begin` 每回合清零）——**未核实**官方是否按
    "本回合未攻击"还是"本局未攻击"；
  · 「额外压制一回合」＝把 `pin_expires_turn` 加 1（引擎的压制期限字段）；**未核实**官方是
    "+1 回合"还是"重设为另一定长"；`pin_expires_turn` 为空的异常实例**跳过并如实回报**；
  · 第 2 条的"所有被压制的敌方单位"取**打出时（落点①之前）**已经处于压制状态的集合——
    新被压制的那个目标是否也吃这一回合未核实，故不放进去；
  · 随机：本层不涉及随机，不消耗 `actions.rng`。

约束：本层不修改任何既有文件；`declare_priority`／`declare_combined` 只声明本层自己的
两条模板（`declare_combined`＝整句形态：命中即丢弃同文本的其它子句命中，避免"只结算半句"），
**不用** `declare_priority_head`。
"""
import re

from effect_registry import declare_combined, declare_priority, pattern
from facts import ON_BOARD

TEMPLATES = ('temp_all_attack_then_suppress_unattacked',
             'suppress_target_and_extend_pinned')
declare_priority(TEMPLATES)
# 两条都**整句锚定**（^…$），命中即"整段牌文已被本层完整解释" ⇒ 声明整句形态，
# 让 `effect_lang._matches` 丢弃同文本上的子句命中（否则历史头模板会只结算前半句）。
declare_combined(TEMPLATES)

# ── 消费者普查（本层只读复用；表里每个 flag 都必须能在引擎里找到读取方）──────────
FLAG_CONSUMERS = (
    ('无法撤退', 'actions.Actions.retreat', '挡一切撤退（含山地分支之后）'),
    ('无法被抑制', 'effect_lang._apply_inhibit', '抑制执行时拒绝'),
    ('无法被压制', 'facts.Instance.pin', '压制判定时拒绝'),
    ('无法攻击敌方总部', 'combat.Combat.attack', 'face 分支拒绝'),
    ('无法被敌方指令指向', 'actions.Actions.play_order', '目标预检拒绝'),
)
# 族内出现、但**引擎里没有任何读取方**的限制词（写入标志＝假实现，本层一律拒绝）。
UNCONSUMED_FLAGS = ('无法攻击', '无法移动', '无法被部署', '无法被修复', '无法被弃掉',
                    '无法被陆军攻击', '无法获得防御力', '无法使用指令', '无法部署单位',
                    '无法抽牌', '无法触发反制', '无法失去冲击')

TEMP_ASSUMPTION = (
    '「本回合」＝临时攻击力：attack_delta ＋ temporary_buffs 记 (当前回合, +N, 0)，'
    '到期由 Instance.expire_temporary_buffs／turn_flow 回收（与 scatter_tactics 同口径）；'
    '「所有单位」＝**双方**场上单位（所有者裁定 R3：「所有」含友方与敌方）；'
    '「未攻击的」＝attack_used == 0（turn_flow.begin 每回合清零）——未核实官方是按"本回合未攻击"'
    '还是"本局未攻击"；压制写点＝既有 Instance.pin（消费方 movement.can_act 的压制门），'
    '钳击免疫／山地等既有豁免由 pin 自己判；本层不新建判定通道'
)
EXTEND_ASSUMPTION = (
    '落点①＝玩家选定的 1 个单位被压制（既有 Instance.pin）；'
    '落点②＝筛选词＝状态＋归属：suppressed 为真且 pin_expires_turn 非空的敌方单位，'
    'pin_expires_turn += 1（引擎里"压制到什么时候"的唯一字段；读取方＝turn_flow 的 '
    'Instance.expire_pin）；「额外」未核实是"+1 回合"还是"重设为另一定长"；'
    '被取集合＝**打出时（落点①之前）**已经处于压制状态的敌方单位——新被压制的那个目标'
    '是否也吃这一回合未核实，故不放进去；pin_expires_turn 为空的异常实例跳过并如实回报；'
    '本层不调用 unpin（那是"立即解除压制"的另一条原语）'
)

# ①「本回合，使所有单位获得 +N 攻击力。压制未攻击的友方单位。」
# 句首「本回合，」既不是触发从句（不以 时/后 收尾）也不是条件从句（若/如果），
# 因此 `mask_trigger_clauses` 不改写它，掩码形态＝原文，天然满足 `_matches` 的"掩码后仍命中"。
TEMP_THEN_SUPPRESS_RE = re.compile(
    r'^本回合，使所有单位获得 *\+(?P<attack>\d+) *攻击力。'
    r'压制 *(?P<who>未攻击的)(?P<side>友方|敌方)单位。\s*$')
# ②「压制 1 个单位。所有被压制的敌方单位额外压制一回合。」
SUPPRESS_THEN_EXTEND_RE = re.compile(
    r'^压制 *(?P<count>1) *个单位。'
    r'所有被压制的(?P<side>友方|敌方)单位额外压制一回合。\s*$')


def _units_on_board(gs, side):
    return list(gs.players[side].units_on_board())


def _add_mutation(actions_, kind, inst, **detail):
    from actions import Mutation
    if actions_ is not None and hasattr(actions_, 'mutations'):
        actions_.mutations.append(Mutation(kind, inst, **detail))


@pattern('temp_all_attack_then_suppress_unattacked')
def _temp_all_attack_then_suppress_unattacked(actions, side, text, card_id):
    """「本回合，使所有单位获得 +N 攻击力。压制未攻击的<友方|敌方>单位。」（整句）。"""
    match = TEMP_THEN_SUPPRESS_RE.match((text or '').strip())
    if match is None:
        return None
    attack = int(match.group('attack'))
    suppress_side_word = match.group('side')
    assumption = TEMP_ASSUMPTION + '；筛选词＝「%s」（状态＋归属）' % match.group('who')

    def run(actions_, side_, target=None, **_ignored):
        gs = actions_.gs
        base = {'name': 'temp_all_attack_then_suppress_unattacked', 'attack': attack,
                'until': 'this_turn', 'suppress_side': suppress_side_word,
                'assumption': assumption}
        # 落点①：双方场上单位都获得临时攻击力（先按文本顺序做）
        buffed = []
        for each in ('self', 'opp'):
            for inst in _units_on_board(gs, each):
                inst.attack_delta += attack
                inst.temporary_buffs.append((gs.turn, attack, 0))
                buffed.append(inst.inst)
                _add_mutation(actions_, 'attack_delta', inst, value=attack,
                              source='temp_all_attack_then_suppress_unattacked',
                              until_turn_end=gs.turn)
                gs.log.append(('temp_all_attack_then_suppress_unattacked', each, inst.inst,
                               'attack', attack, gs.turn))
        # 落点②：状态筛选（未攻击＝attack_used == 0）＋归属筛选
        owner = side_ if suppress_side_word == '友方' else ('opp' if side_ == 'self' else 'self')
        suppressed, skipped = [], []
        for inst in _units_on_board(gs, owner):
            if inst.attack_used:
                skipped.append(inst.inst)
                continue
            inst.pin(gs)
            suppressed.append(inst.inst)
            _add_mutation(actions_, 'suppress', inst,
                          source='temp_all_attack_then_suppress_unattacked',
                          filter='未攻击的%s单位' % suppress_side_word)
            gs.log.append(('suppress', inst.inst))
        return dict(base, ok=True, buffed=buffed, suppressed=suppressed,
                    skipped_attacked=skipped, buffed_count=len(buffed),
                    suppressed_count=len(suppressed))

    return {'name': 'temp_all_attack_then_suppress_unattacked', 'run': run,
            'requires_target': False, 'attack': attack,
            'suppress_side': suppress_side_word, 'state_filter': '未攻击的',
            'assumption': assumption}


@pattern('suppress_target_and_extend_pinned')
def _suppress_target_and_extend_pinned(actions, side, text, card_id):
    """「压制 1 个单位。所有被压制的<友方|敌方>单位额外压制一回合。」（整句）。"""
    match = SUPPRESS_THEN_EXTEND_RE.match((text or '').strip())
    if match is None:
        return None
    side_word = match.group('side')
    assumption = EXTEND_ASSUMPTION + '；筛选词＝「被压制的%s单位」（状态＋归属）' % side_word

    def run(actions_, side_, target=None, **_ignored):
        gs = actions_.gs
        base = {'name': 'suppress_target_and_extend_pinned', 'side_relative': side_word,
                'assumption': assumption}
        if target is None:
            return dict(base, ok=False, reason='该效果需要指定目标（牌文写"压制 1 个单位"）',
                        suppressed=[], extended=[])
        if getattr(target, 'zone', None) not in ON_BOARD:
            return dict(base, ok=False, reason='目标不在场上（zone=%r）' % (target.zone,),
                        suppressed=[], extended=[])
        owner = side_ if side_word == '友方' else ('opp' if side_ == 'self' else 'self')
        # 被取集合＝打出时（落点①之前）已经处于压制状态的单位（见 assumption）
        pinned = [inst for inst in _units_on_board(gs, owner) if inst.suppressed]
        # 落点①
        target.pin(gs)
        _add_mutation(actions_, 'suppress', target,
                      source='suppress_target_and_extend_pinned')
        gs.log.append(('suppress', target.inst))
        # 落点②：期限字段 +1（跳过没有期限字段的异常实例）
        extended, skipped = [], []
        for inst in pinned:
            if inst.pin_expires_turn is None:
                skipped.append(inst.inst)
                continue
            inst.pin_expires_turn += 1
            extended.append(inst.inst)
            _add_mutation(actions_, 'extend_pin', inst,
                          until=inst.pin_expires_turn,
                          source='suppress_target_and_extend_pinned')
            gs.log.append(('extend_pin', inst.inst, inst.pin_expires_turn))
        return dict(base, ok=True, suppressed=[target.inst], extended=extended,
                    skipped_no_expiry=skipped, extended_count=len(extended),
                    pinned_before=len(pinned))

    return {'name': 'suppress_target_and_extend_pinned', 'run': run,
            'requires_target': True,
            'player_target': True,      # 目标由玩家选（既有约定：随 deploy／指令调用传来）
            'side_relative': side_word, 'state_filter': '被压制的',
            'assumption': assumption}
