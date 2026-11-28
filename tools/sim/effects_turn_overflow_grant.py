"""「本回合，使所有友方 <X> 的行动花费为 0／+3 攻击力，其攻击造成的溢出伤害转移到敌方总部」
两名指令的整句模板（W-03 溢出伤害族余量第二批，轮 133）。

  · `turning_point`「本回合，使所有友方 T-34 的行动花费为 0，其攻击造成的溢出伤害转移到敌方总部。」
  · `ura`「本回合，使所有友方苏联单位具有 +3 攻击力，溢出的伤害会转移到敌方总部。」

口径（assumption，未核实项不猜）：
  · 「所有友方 T-34」＝名称以 `T-34` 开头的**己方场上单位**（含 `T-34-76 PL`；不含 `OT-34`）；
  · 「所有友方苏联单位」＝`faction == 'Soviet'` 的己方场上单位；
  · 行动花费为 0＝既有 `action_cost_auras.mark_action_cost_zero`（回合号自键，回合结束自然失效）；
  · +3 攻击力＝`attack_delta` ＋ 临时增益账本（回合结束由 `expire_temporary_buffs` 归还）；
  · 溢出能力＝`overkill_rule.grant_overflow`（`gs.turn_overflow_to_hq` 按回合自键），与印刷溢出牌文
    共用 `combat.attack` 的同一派发点。
"""
import re

from effect_registry import declare_combined, declare_priority, pattern

TEMPLATES = ('turn_cost_zero_and_overflow_grant', 'turn_soviet_attack_and_overflow_grant')
declare_priority(TEMPLATES)
declare_combined(TEMPLATES)

T34_RE = re.compile(r'^本回合\s*[，,]\s*使所有友方 T-34 的行动花费为 0\s*[，,]\s*'
                    r'其攻击造成的溢出伤害转移到敌方总部。?$')
SOVIET_RE = re.compile(r'^本回合\s*[，,]\s*使所有友方苏联单位具有 \+(?P<atk>\d+) 攻击力\s*[，,]\s*'
                       r'溢出的伤害会转移到敌方总部。?$')

ASSUMPTION = ('"所有友方 T-34"＝名称以 T-34 开头的己方场上单位（含 T-34-76 PL、不含 OT-34）；'
              '"所有友方苏联单位"＝faction==Soviet；费用归零/攻击加成均按回合号自键到期；'
              '溢出能力经 gs.turn_overflow_to_hq 授予、由 combat.attack 的既有派发点消费')


def _t34(gs, unit):
    name = gs.facts.get(unit.card_id).get('name') or ''
    return name.startswith('T-34')


def _soviet(gs, unit):
    return gs.facts.get(unit.card_id).get('faction') == 'Soviet'


@pattern('turn_cost_zero_and_overflow_grant')
def _turn_cost_zero_and_overflow_grant(actions, side, text, card_id):
    if T34_RE.match((text or '').strip()) is None:
        return None

    def run(actions_, side_, **_ignored):
        gs = actions_.gs
        import action_cost_auras
        import overkill_rule
        units = [unit for unit in gs.players[side_].units_on_board() if _t34(gs, unit)]
        for unit in units:
            action_cost_auras.mark_action_cost_zero(gs, unit, expires_turn=gs.turn)
            overkill_rule.grant_overflow(gs, unit)
        return {'ok': True, 'units': [unit.inst for unit in units],
                'action_cost_zero': True, 'overflow_granted': True,
                'assumption': ASSUMPTION}
    return {'name': 'turn_cost_zero_and_overflow_grant', 'run': run,
            'requires_target': False, 'assumption': ASSUMPTION}


@pattern('turn_soviet_attack_and_overflow_grant')
def _turn_soviet_attack_and_overflow_grant(actions, side, text, card_id):
    match = SOVIET_RE.match((text or '').strip())
    if match is None:
        return None
    attack = int(match.group('atk'))

    def run(actions_, side_, **_ignored):
        gs = actions_.gs
        import overkill_rule
        promoted = []
        for unit in gs.players[side_].units_on_board():
            if not _soviet(gs, unit):
                continue
            unit.attack_delta += attack
            unit.temporary_buffs.append((gs.turn, attack, 0))
            overkill_rule.grant_overflow(gs, unit)
            promoted.append(unit.inst)
        return {'ok': True, 'units': promoted, 'attack': attack,
                'overflow_granted': True, 'assumption': ASSUMPTION}
    return {'name': 'turn_soviet_attack_and_overflow_grant', 'run': run,
            'requires_target': False, 'assumption': ASSUMPTION}
