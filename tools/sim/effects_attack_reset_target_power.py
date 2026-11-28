"""「本单位攻击时，重置**被攻击单位**的攻击力」（W-01 余量，轮 152）：`37mm_m1_aa_gun`。

修复的半执行：此前该卡在 `event_hooks.on_unit_attacks` 编译成 `reset_attack_power` 后**无 target** 调用 ⇒
`该效果需要指定目标`，运行时零效果而 receipt 记「攻击时已接线」。本层在 `combat.attack` 的攻击时结算点
以**被攻击单位**为 target 执行（语义与 `reset_attack_power` 一致：把攻击力修正清零、回到官方基础值）。
"""
import re

RE = re.compile(r'^本单位攻击时\s*[，,]\s*重置被攻击单位的攻击力。?$')

ASSUMPTION = ('「重置被攻击单位的攻击力」＝把该单位的 attack_delta 清零（回到官方基础攻击力），'
              '战斗中已结算的攻击力/加成不回溯；结算点＝攻击时（伤害结算前的同一时机）')


def plan(text):
    return {'kind': 'attack_reset_target_power', 'assumption': ASSUMPTION} \
        if RE.match((text or '').strip()) else None


def apply(actions, attacker, target):
    gs = actions.gs
    plan_ = plan(gs.facts.effective_text(attacker))
    if plan_ is None or target is None or getattr(target, 'zone', None) not in ('support', 'frontline'):
        return None
    before = target.attack_delta
    target.set_attack_delta(0)
    from actions import Mutation
    actions.mutations.append(Mutation('reset_attack', target, cleared=before,
                                      source='37mm_m1_aa_gun 攻击时'))
    gs.log.append(('attack_reset_target_power', getattr(attacker, 'inst', None),
                   getattr(target, 'inst', None), before))
    return {'ok': True, 'target': target.inst, 'cleared': before, 'assumption': ASSUMPTION}
