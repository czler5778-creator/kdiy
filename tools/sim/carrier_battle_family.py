# -*- coding: utf-8 -*-
"""`carrier_battle`（轮 325）：「造成 3 点伤害。将“航母战”加入敌方手牌，使其所有数值 +1。」

· 目标：1 个敌方单位或敌方总部（"造成 3 点伤害"未限类型 ⇒ 单位∪总部）。
· 结算后把 1 张同名牌**加入敌方手牌**（R57：凭空造、算卡组外），并把该副本的
  cost/attack/defense 各 +1（"所有数值 +1"）。
"""
CARRIER_BATTLE_TEXT = '造成 3 点伤害。将“航母战”加入敌方手牌，使其所有数值 +1。'

ASSUMPTION = ('"造成 3 点伤害"目标为敌方单位或敌方总部；"所有数值 +1"按 cost/attack/defense 各 +1；'
              '加入敌方手牌按 R57 凭空造实例（算卡组外），敌方手牌满则如实拒绝。')


def plan(text):
    return {'kind': 'carrier_battle'} if (text or '').strip() == CARRIER_BATTLE_TEXT else None


def run(actions, side, text, target=None, choice=None, card_inst=None):
    if plan(text) is None:
        return None
    gs = actions.gs
    enemy = 'opp' if side == 'self' else 'self'
    from damage import damage_hq, damage_unit
    from facts import HAND
    dealt = 0
    if target is None:
        dealt = damage_hq(actions, enemy, 3, source='carrier_battle')
        where = 'hq'
    else:
        if getattr(target, 'owner', None) != enemy:
            return {'ok': False, 'reason': '目标必须是敌方单位或敌方总部', 'assumption': ASSUMPTION}
        dealt = damage_unit(actions, target, 3, source='carrier_battle')
        where = getattr(target, 'inst', None)
    player = gs.players[enemy]
    from deck import HAND_LIMIT
    if len(player.hand) >= HAND_LIMIT:
        gs.log.append(('carrier_battle_hand_full', side, enemy))
        return {'ok': True, 'dealt': dealt, 'where': where, 'added': None,
                'skipped': 'enemy_hand_full', 'assumption': ASSUMPTION}
    copy = gs.new_instance('carrier_battle', enemy, HAND)
    copy.cost_delta = getattr(copy, 'cost_delta', 0) + 1
    copy.attack_delta = getattr(copy, 'attack_delta', 0) + 1
    copy.defense_delta = getattr(copy, 'defense_delta', 0) + 1
    player.hand.append(copy)
    copy.move_to(HAND)
    gs.log.append(('carrier_battle', side, enemy, dealt, where, copy.inst))
    return {'ok': True, 'dealt': dealt, 'where': where, 'added': copy.inst,
            'deltas': {'cost': 1, 'attack': 1, 'defense': 1}, 'assumption': ASSUMPTION}
