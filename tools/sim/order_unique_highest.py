# -*- coding: utf-8 -*-
"""**唯一最高攻击力**（轮 297，R56）：「压制 1 个单位，若其具有唯一最高的攻击力，将其消灭。」

口径（**R56 原文**）：唯一＝在**全场所有单位**（含双方）里攻击力**严格最高**；遇到**并列 ⇒ 不满足**。
实现：先压制目标，再对唯一最高判定为真时消灭（`damage.destroy_unit`）；并列/不最高 ⇒ 只压制。
"""
import damage

TEXT = '压制 1 个单位，若其具有唯一最高的攻击力，将其消灭。'

ASSUMPTION = ('R56：唯一最高＝全场所有单位中攻击力严格最高（并列⇒不满足）；先压制、判定为真才消灭。')


def plan(text):
    return {'text': TEXT} if (text or '').strip() == TEXT else None


def highest_attack(gs):
    values = []
    for player in gs.players.values():
        for unit in player.units_on_board():
            if unit is None:
                continue
            values.append(unit.current_stats(gs.facts, gs)['attack'])
    return max(values) if values else None


def unique_highest(gs, target):
    if target is None:
        return False
    top = highest_attack(gs)
    if top is None:
        return False
    mine = target.current_stats(gs.facts, gs)['attack']
    if mine != top:
        return False
    ties = 0
    for player in gs.players.values():
        for unit in player.units_on_board():
            if unit is None:
                continue
            if unit.current_stats(gs.facts, gs)['attack'] == top:
                ties += 1
    return ties == 1


def run(actions, side, text, target=None):
    if plan(text) is None:
        return None
    gs = actions.gs
    if target is None or target not in gs.players[target.owner].units_on_board():
        return {'ok': False, 'reason': '需要指定场上单位'}
    target.pin(gs) if hasattr(target, 'pin') else setattr(target, 'suppressed', True)
    actions.mutations.append(__import__('actions').Mutation('pin', target, source='唯一最高'))
    killed = False
    if unique_highest(gs, target):
        damage.destroy_unit(actions, target, reason='唯一最高')
        killed = True
    gs.log.append(('unique_highest_attack', side, getattr(target, 'inst', None), killed))
    return {'ok': True, 'target': getattr(target, 'inst', None), 'killed': killed,
            'assumption': ASSUMPTION}
