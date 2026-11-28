# -*- coding: utf-8 -*-
"""轮 339（Lead）：`t19_howitzer`「被本单位攻击的单位失去守护，直到回合结束。」

执行：本单位攻击后，被攻击单位移除 `guard` 词条并登记；该方回合结束时恢复（"直到回合结束"）。
编译：`card_rule_channels` 给了窄通道认账（攻击后观察者 + 已实现消费点）。
"""
CARD = 't19_howitzer'
LEDGER = 't19_guard_strip'

ASSUMPTION = ('"直到回合结束"按**攻击方**回合结束恢复（与既有 temporary_buffs 同时限口径）；'
              '只移除 `guard` 一个词条；对被攻击单位不要求存活（离场则不恢复）。')


def on_attack(actions, attacker, target):
    """攻击结算后：t19 攻击的单位失去守护（登记到回合末恢复）。"""
    gs = actions.gs
    if attacker is None or target is None:
        return None
    if getattr(attacker, 'card_id', None) != CARD:
        return None
    if getattr(target, 'zone', None) not in ('support', 'frontline'):
        return None
    removed = getattr(target, 'removed_keywords', None)
    if removed is None:
        removed = set()
        target.removed_keywords = removed
    granted = getattr(target, 'granted_keywords', None)
    if granted is not None:
        granted.discard('guard')
    already = 'guard' in removed
    removed.add('guard')
    ledger = getattr(gs, LEDGER, None)
    if ledger is None:
        ledger = []
        setattr(gs, LEDGER, ledger)
    if not any(entry['inst'] == getattr(target, 'inst', None) for entry in ledger):
        ledger.append({'side': getattr(attacker, 'owner', None),
                       'inst': getattr(target, 'inst', None),
                       'turn': getattr(gs, 'turn', 0)})
    gs.log.append(('t19_guard_stripped', getattr(attacker, 'owner', None),
                   getattr(target, 'inst', None), already))
    return {'ok': True, 'target': getattr(target, 'inst', None),
            'already_stripped': already, 'assumption': ASSUMPTION}


def restore_turn_end(actions, side):
    """该方回合结束：恢复其攻击造成的"失去守护"。"""
    gs = actions.gs
    ledger = getattr(gs, LEDGER, None) or []
    keep = []
    restored = []
    for entry in ledger:
        if entry['side'] != side:
            keep.append(entry)
            continue
        inst = gs.find(entry['inst'])
        if inst is None:
            continue
        removed = getattr(inst, 'removed_keywords', None)
        if removed is not None:
            removed.discard('guard')
        restored.append(entry['inst'])
    setattr(gs, LEDGER, keep)
    if restored:
        gs.log.append(('t19_guard_restored', side, restored))
        return {'ok': True, 'restored': restored, 'assumption': ASSUMPTION}
    return None


CHANNEL_TEXT = '被本单位攻击的单位失去守护，直到回合结束。'


def recognized(text):
    """编译通道认账：该牌文由「攻击后观察者」通道实现（消费点＝combat.attack → t19.on_attack）。"""
    if (text or '').strip() != CHANNEL_TEXT:
        return None
    return {'channel': 'attack_after_observer',
            'planner': 't19_guard_strip.on_attack（消费者：combat.attack / turn_flow.end 恢复）',
            'assumption': '「失去守护，直到回合结束」＝攻击后剥词条、攻击方回合末恢复；编译走通道认账'}
