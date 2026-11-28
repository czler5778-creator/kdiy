# -*- coding: utf-8 -*-
"""**构筑之外族**（轮 297，R55）：卡号不在初始 39 张（含手牌/场上）。

真实卡：
  · `93rd_messina`「构筑之外的友方单位具有 -2 花费。」→ 场上来宾光环：对**构筑之外**的友方单位减费；
  · `the_tigers`「友方使用构筑之外的牌时，获得 +1+1。」→ 使用牌观察者：打出/部署构筑之外的牌时自身 +1+1。

口径（**R55 原文**）：构筑之外＝卡号不在该方**初始 39 张**（`gs.initial_deck_ids[side]`）；
  判定按**卡号**（同一卡号的所有实例都算/都不算），手牌与场上一致。
"""
MESSINA_TEXT = '构筑之外的友方单位具有 -2 花费。'
TIGERS_TEXT = '友方使用构筑之外的牌时，获得 +1+1。'

ASSUMPTION = ('R55：构筑之外＝卡号不在该方初始 39 张（gs.initial_deck_ids），按卡号判定、手牌与场上一视同仁；'
              '减费走既有 `auras.cost_delta`，+1+1 为永久修正（牌文没有"直到回合结束"）。')


def outside_build(gs, inst):
    owner = getattr(inst, 'owner', None)
    roster = (getattr(gs, 'initial_deck_ids', None) or {}).get(owner) or []
    return getattr(inst, 'card_id', None) not in roster


def _messina_sources(gs, side):
    out = []
    for unit in gs.players[side].units_on_board():
        if unit is None:
            continue
        if (gs.facts.effective_text(unit) or '').strip() == MESSINA_TEXT:
            out.append(unit)
    return out


def cost_delta(gs, inst):
    """`93rd_messina`：构筑之外的友方单位具有 -2 花费（每条来源一次，不叠加同名牌以外的东西）。"""
    owner = getattr(inst, 'owner', None)
    if owner is None or not outside_build(gs, inst):
        return 0
    sources = _messina_sources(gs, owner)
    return -2 * len(sources)


def note_card_used(gs, side, played):
    """`the_tigers`：友方使用构筑之外的牌时，观察者 +1+1。"""
    if played is None or not outside_build(gs, played):
        return []
    touched = []
    for unit in gs.players[side].units_on_board():
        if unit is None:
            continue
        if (gs.facts.effective_text(unit) or '').strip() != TIGERS_TEXT:
            continue
        unit.attack_delta = (getattr(unit, 'attack_delta', 0) or 0) + 1
        unit.defense_delta = (getattr(unit, 'defense_delta', 0) or 0) + 1
        gs.log.append(('the_tigers_buff', getattr(unit, 'inst', None), 1, 1))
        touched.append(getattr(unit, 'inst', None))
    return touched
