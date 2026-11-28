# -*- coding: utf-8 -*-
"""**非本国卡牌加费光环 / 友方回合无敌方空军加攻**（轮 312）。

· `layforce`「友方非英国卡牌具有 +1 花费。被敌方指向或攻击时，获得 +1+1。」
· `raf_mustang`「友方非英国卡牌具有 +2 花费。被敌方指向或攻击时，抽 1 张牌。」
  ⇒ 手牌里**非 Britain 阵营**的牌费用 +N（来源在该方场上时）。
  第二句「被敌方指向或攻击时」由既有 `targeted_passives` 触发面处理（本层不重复）。
· `ki43iib_otsu`「友方回合中，若没有敌方空军，具有 +2 攻击力。」
  ⇒ 该方回合中且敌方场上**没有战斗机/轰炸机**时，本单位 **+2 攻**。
"""
NON_UK_COST = {
    '友方非英国卡牌具有 +1 花费。': 1,
    '友方非英国卡牌具有 +2 花费。': 2,
}
KI43_TEXT = '友方回合中，若没有敌方空军，具有 +2 攻击力。'

ASSUMPTION = ('"非英国"按 `faction != Britain` 判定（含流亡牌按印刷阵营）；'
              '"敌方空军"＝敌方场上的战斗机或轰炸机；时机按该方回合（`gs.active == owner`）。')


def non_uk_cost_delta(gs, inst):
    """手牌里非 Britain 阵营的牌：该方场上每有一个对应来源 +N（同文本不叠加，取最大）。"""
    owner = getattr(inst, 'owner', None)
    if owner is None or inst.zone != 'hand':
        return 0
    faction = gs.facts.get(inst.card_id).get('faction')
    if faction == 'Britain':
        return 0
    best = 0
    for unit in gs.players[owner].units_on_board():
        if unit is None:
            continue
        text = (gs.facts.effective_text(unit) or '').strip()
        for snippet, value in NON_UK_COST.items():
            if text.startswith(snippet.rstrip('。')):
                best = max(best, value)
    return best


def ki43_attack_delta(gs, inst):
    """`ki43iib_otsu`：该方回合中、敌方没有空军 ⇒ +2 攻。"""
    if inst is None or inst.zone not in ('support', 'frontline'):
        return 0
    if (gs.facts.effective_text(inst) or '').strip() != KI43_TEXT:
        return 0
    owner = getattr(inst, 'owner', None)
    if owner is None or gs.active != owner:
        return 0
    enemy = 'opp' if owner == 'self' else 'self'
    for unit in gs.players[enemy].units_on_board():
        if unit is not None and gs.facts.get(unit.card_id).get('type') in ('fighter', 'bomber'):
            return 0
    return 2


RIGHTMOST_SELF_TEXT = '若是最右侧手牌，具有 -1 花费。'


def rightmost_self_cost(gs, inst):
    """`guerilla_warfare_school`：在手牌最右侧时自身费用 -1（只对牌文首句即此规则的牌）。"""
    owner = getattr(inst, 'owner', None)
    if owner is None or getattr(inst, 'zone', None) != 'hand':
        return 0
    text = (gs.facts.effective_text(inst) or '').strip()
    if not text.startswith(RIGHTMOST_SELF_TEXT.rstrip('。')):
        return 0
    hand = gs.players[owner].hand
    if not hand or hand[-1] is not inst:
        return 0
    return -1
