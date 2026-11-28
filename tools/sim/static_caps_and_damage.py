# -*- coding: utf-8 -*-
"""**静态上限 / 反制加费 / 对战伤害上限**（轮 315）。

· `a6m3_zeke`「所有敌方反制具有 +2 花费。」⇒ 敌方手牌里的反制牌费用 **+2**（`auras.cost_delta`）。
· `desert_raid`「所有单位造成的对战伤害为 1，直到下个友方回合开始。」⇒ 设置"对战伤害上限 1"，
  在**下个该方回合开始**时到期（`turn_flow.begin` 清理）；`combat` 结算前钳制。
· `black_prince`「前线至多有 2 个单位。部署：使前线所有单位撤退。」⇒ 容量上限已由 `static_rule_faces`
  承接（既有）；本层补**部署效果**：双方前线所有单位撤退（支援阵线满则回手牌）。
· `15th_motor_rifles`「敌方回合中，友方总部具有免疫。」⇒ 既有 `immunity` 已承接（本轮实测认账）。
"""
A6M3_TEXT = '所有敌方反制具有 +2 花费。'
DESERT_RAID_TEXT = '所有单位造成的对战伤害为 1，直到下个友方回合开始。'
BLACK_PRINCE_TEXT = '前线至多有 2 个单位。部署：使前线所有单位撤退。'

ASSUMPTION = ('"敌方反制"按 `type == countermeasure` 且 `owner != 来源方`；'
              '"对战伤害为 1"＝**上限 1**（原伤害更低时不变），只作用于对战伤害，不含效果伤害；'
              '"下个友方回合开始"按施放方下一个回合开始时清除。')


def counter_cost_delta(gs, inst):
    """`a6m3_zeke`：敌方反制 +2 花费（只对手牌里的反制牌）。"""
    if gs.facts.get(inst.card_id).get('type') != 'countermeasure':
        return 0
    if getattr(inst, 'zone', None) != 'hand':
        return 0
    owner = getattr(inst, 'owner', None)
    if owner is None:
        return 0
    enemy = 'opp' if owner == 'self' else 'self'
    for unit in gs.players[enemy].units_on_board():
        if unit is not None and (gs.facts.effective_text(unit) or '').strip() == A6M3_TEXT:
            return 2
    return 0


def apply_desert_raid(actions, side):
    """`desert_raid`：记录"对战伤害上限 1，直到该方下个回合开始"。"""
    gs = actions.gs
    gs.combat_damage_cap = {'value': 1, 'side': side, 'turn': gs.turn}
    gs.log.append(('combat_damage_cap_set', side, gs.turn))
    return {'ok': True, 'cap': 1, 'until': '下个%s回合开始' % ('友方' if side == 'self' else '敌方')}


def capped_combat_damage(gs, damage):
    cap = getattr(gs, 'combat_damage_cap', None)
    if not cap:
        return damage
    value = cap.get('value')
    if value is None:
        return damage
    return min(damage, value)


def expire_on_turn_begin(gs, side):
    """该方回合开始时清除自己施放的伤害上限（`desert_raid` 的"直到下个友方回合开始"）。"""
    cap = getattr(gs, 'combat_damage_cap', None)
    if not cap or cap.get('side') != side:
        return None
    if cap.get('turn') == gs.turn:
        return None
    gs.combat_damage_cap = None
    gs.log.append(('combat_damage_cap_expired', side, gs.turn))
    return {'expired': True, 'side': side}


def plan_deploy_effect(text):
    body = (text or '').strip()
    if body == BLACK_PRINCE_TEXT:
        return {'kind': 'black_prince_retreat'}
    return None


def run_deploy_effect(actions, side, deployed):
    """`black_prince` 的「部署：使前线所有单位撤退」。"""
    gs = actions.gs
    moved = []
    for one in ('self', 'opp'):
        player = gs.players[one]
        for unit in list(player.units_on_board()):
            if unit is None or getattr(unit, 'zone', None) != 'frontline':
                continue
            player.remove_from_board(unit)
            if player.free_slots('support') > 0:
                player.place(unit, 'support')
                moved.append((getattr(unit, 'inst', None), 'support'))
            else:
                unit.move_to('hand')
                player.hand.append(unit)
                moved.append((getattr(unit, 'inst', None), 'hand'))
    gs.log.append(('black_prince_retreat', side, moved))
    return {'ok': True, 'moved': moved, 'assumption': ASSUMPTION}
