# -*- coding: utf-8 -*-
"""**对战伤害数值改写**（轮 304）：`6th_airlanding_brigade`「友方单位造成 1 点对战伤害时，改为造成 3 点。」

口径：只改**对战伤害**（combat damage）且原值恰为 **1**；观察者在造成伤害方场上；多条来源不叠乘（改为 3 即止）。
"""
TEXT = '友方单位造成 1 点对战伤害时，改为造成 3 点。'
ASSUMPTION = '只改对战伤害且原值为 1；观察者在造成伤害方场上；改成 3 后不再继续叠加。'


def apply(actions, side, attacker, damage):
    gs = getattr(actions, 'gs', None)
    if gs is None or attacker is None or damage != 1:
        return damage
    for unit in gs.players[side].units_on_board():
        if unit is None:
            continue
        if (gs.facts.effective_text(unit) or '').strip() == TEXT:
            gs.log.append(('combat_damage_boost', getattr(attacker, 'inst', None),
                           getattr(unit, 'inst', None), 1, 3))
            return 3
    return damage
