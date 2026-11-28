# -*- coding: utf-8 -*-
"""「权限／限制位」族批（ITEM-0091，2026-10-16；族批 sweep-restriction-family）。

本族批的纪律＝**只接"已有消费者"的限制**。先把全池 55 张限制形状牌文普查一遍，再 grep 每个
子句的消费者；结论只有一条形状可接（其余逐卡拒绝，理由见下）：

  · `new_doctrine`「使 1 个单位忽略“无法攻击敌方总部”。」→ `restriction_lift_cannot_attack_hq`
    消费点＝`combat.attack` 的 face 分支（`'无法攻击敌方总部' in attacker.protect_flags`）。
    "忽略"＝把该限制从目标身上**移除**——引擎里这条限制的唯一表示法就是 `protect_flags`
    （写入方＝`grant_ability.plan`／`Actions.play_order`；见 `test_sim_grant_ability` 的端到端用例）。

拒绝（说不清／没有消费者，一律返回 None，不猜）：

  · `nara_regiment`「所有友方单位忽略“无法攻击敌方总部”。」——**群体光环型**"忽略"：需要
    `combat.attack` 在判定时读取**在场来源**，那是新消费点（在场来源式光环），本层不建。
    恢复条件：`combat.attack` 的 face 分支按在场来源豁免（同 `pincer_rules.immune_to_pin` 的读取方式）。
  · `maginot_line`／`on_the_horizon`／`hel`——限制写在**引号授予**里（「…，且：“无法撤退或被抑制。”」
    「…具有免疫，且：“无法攻击敌方总部。”」「…获得 +6 防御力，且：“友方总部具有免疫。”」）。
    `compile_effect` 第一步就 `strip_granted_abilities` 把引号内容整段剥掉，**模板永远收不到**该句；
    现有授予通道 `grant_ability.plan` 只认「使 1 个单位获得：“…”」整句。⇒ 需改共享文件（见报告）。
  · `t3485_1945`「无法被抑制或失去冲击。」——第二分句「无法失去冲击」没有消费者（冲击的"失去"未建模）；
    半个分句不许执行。
  · `tottori_regiment`「所有单位无法被修复。」——修复路径没有"禁疗"消费者。
  · `finnish_boys`「友方手牌无法被弃掉。」——弃牌路径不查任何标志。
  · `kagoshima_regiment`「双方总部无法获得防御力。」——总部获得防御力的写点不查禁令。
  · `m26_pershing`「本单位在前线时，友方总部的防御力无法降为 1 以下。」——`damage_hq` 无"下限"消费者。
  · `black_prince`「前线至多有 2 个单位。」——阵线容量是静态常量（`facts.LANE_CAPACITY`），无动态上限消费者。
  · `60th_cavalry_regiment`「每回合，双方只能使用至多 1 张指令。」——没有"每回合指令张数上限"消费者。
  · `u48`「下个敌方回合中，敌方无法部署单位。」／`elusive_force`「…敌方无法使用指令。」
    ／`panther_a`「…敌方无法抽牌。」／`mud`「…所有陆军无法攻击。」——四条"禁止某方动作"都没有消费者。
  · `13e_dragons`／`152e_rgiment`「…无法被部署。」——部署门不查任何标志。
  · `no_3_commando`「攻击力不小于 4 的单位无法攻击。」／`38th_independent`「无法攻击或移动。…」
    ／`c6n_saiun`／`f1m2_pete`「…无法被陆军攻击。」——攻击／移动禁制没有消费者
    （`movement.can_act` 只看压制／召唤失调／行动次数）。
  · `14_panzergrenadier_vet`「友方被压制的单位可以行动。」／`59_panzergrenadier`／`obice_da_7513`
    「…能在同一回合移动并攻击。」——要改 `movement.can_act` 的压制门／行动额度（共享）⇒ 报告。
  · `stug_iiig`「本单位的伤害无视重甲。」——重甲与伤害的交互未建模（另一族）。
  · `tiger_ih`／`252nd_rifles_vet`／`10th_guards_regiment`／`panzer_iiig`：已由既有
    `restriction_standing_marker`／`restriction_conjunction`／钳击门控承接，**本层不重复实现**。
    其中 `10th_guards_regiment` 的**执行**欠账（真实部署路径一个标志都不写）已用探针实证，写进报告。

约束：本层不修改任何既有文件；`declare_priority` 只声明本层自己的一条模板，**不用**
`declare_priority_head`（那会改动既有层的上位顺序，且被既有测试钉住）。
"""
import re

from actions import Mutation
from effect_registry import declare_priority, pattern
from facts import ON_BOARD

declare_priority(('restriction_lift_cannot_attack_hq',))

# 引擎里"无法攻击敌方总部"的唯一表示法（写入方 `grant_ability`／`Actions.play_order`，
# 消费方 `combat.attack` 的 face 分支）——本层不新建判定通道，只做同一标志的移除。
CANNOT_ATTACK_HQ = '无法攻击敌方总部'
LIFT_RE = re.compile(r'^使 *1 *个单位忽略 *[“"]' + re.escape(CANNOT_ATTACK_HQ) + r'[”"] *。?\s*$')
ASSUMPTION = (
    '「忽略」＝从目标 `protect_flags` 移除「无法攻击敌方总部」：引擎里这条限制的唯一表示法就是'
    '该标志（写入方 grant_ability.plan／Actions.play_order，消费方 combat.attack 的 face 分支）。'
    '未核实／边界：①目标**自身牌文**写着「无法攻击敌方总部。」时（28cm 等）本层**拒绝执行**——'
    '牌文级限制目前没有任何消费者（`Combat.attack` 只读 protect_flags，实测该限制不生效），'
    '此时"忽略"无法落地，宁可拒绝也不假装；②「所有友方单位忽略…」（nara_regiment）是群体光环型，'
    '需要新消费点，本层不做；③目标范围按牌文写作"1 个单位"（未写友方），由玩家选靶，本层不限定阵营。')


@pattern('restriction_lift_cannot_attack_hq')
def _restriction_lift_cannot_attack_hq(actions, side, text, card_id):
    """「使 1 个单位忽略“无法攻击敌方总部”。」→ 移除该标志（消费者＝`combat.attack`）。"""
    if LIFT_RE.match((text or '').strip()) is None:
        return None

    def run(actions_, side_, target=None, **_ignored):
        base = {'name': 'restriction_lift_cannot_attack_hq', 'flag': CANNOT_ATTACK_HQ,
                'consumer': 'combat.attack 的 face 分支（读 protect_flags）',
                'assumption': ASSUMPTION}
        if target is None:
            return dict(base, ok=False, reason='该效果需要指定 1 个单位')
        if getattr(target, 'zone', None) not in ON_BOARD:
            return dict(base, ok=False, reason='目标不在场上，忽略不了任何限制')
        gs = actions_.gs
        own_text = gs.facts.effective_text(target) or ''
        if CANNOT_ATTACK_HQ in own_text:
            return dict(base, ok=False, lifted=False,
                        reason='目标自身牌文写着「%s」，牌文级限制在本引擎里没有消费者 ⇒ '
                               '忽略无法落地（不猜、零改动）' % CANNOT_ATTACK_HQ)
        flags = getattr(target, 'protect_flags', None)
        if flags is None:
            return dict(base, ok=False, reason='目标实例没有 protect_flags（引擎里限制的唯一表示法）')
        lifted = CANNOT_ATTACK_HQ in flags
        if lifted:
            flags.discard(CANNOT_ATTACK_HQ)
            if actions_ is not None and hasattr(actions_, 'mutations'):
                actions_.mutations.append(Mutation('restriction_lift_cannot_attack_hq', target,
                                                   flag=CANNOT_ATTACK_HQ, lifted=True))
        return dict(base, ok=True, target=target.inst, lifted=lifted,
                    reason=None if lifted else '目标身上没有「%s」限制可忽略（零改动）' % CANNOT_ATTACK_HQ)

    return {'name': 'restriction_lift_cannot_attack_hq', 'flag': CANNOT_ATTACK_HQ,
            'run': run, 'requires_target': True, 'assumption': ASSUMPTION}
