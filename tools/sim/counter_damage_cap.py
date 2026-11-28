# -*- coding: utf-8 -*-
"""`national_fire_service`「本回合，每次友方总部受到的伤害至多为 1。」的通道认账。

实现：`damage.damage_hq` 读 `gs.national_fire_service_active`（set[side]）把单次伤害压到 1；
生命周：`turn_flow`（激活/到期清除）。本模块只提供编译/回执通道证据，不改结算。
"""
TEXT = '本回合，每次友方总部受到的伤害至多为 1。'

ASSUMPTION = ('「本回合」＝到回合号增加为止；只压**单次**总部伤害到 1（累计/连击仍各自计）；'
              '激活账 `gs.national_fire_service_active` 由 turn_flow 维护。')


def recognized(text):
    if (text or '').replace('\r', ' ').replace('\n', ' ').strip() != TEXT:
        return None
    return {'channel': 'countermeasure_damage_cap',
            'planner': 'damage.damage_hq（读 gs.national_fire_service_active）',
            'assumption': ASSUMPTION}
