r"""**伤害结算修正**（ITEM-0091，goal 轮 185）：三张静态被动/改写，全部由 `damage.damage_unit` 单钩子消费。

  · `110_panzergrenadier`「攻击力不小于 4 的友方陆军造成的伤害 +3。」——来源单位属于该被动拥有方、
    是陆军（infantry/tank/artillery）、**当前攻击力 ≥4** ⇒ 该次伤害 +3。
  · `the_rangers`「友方单位造成的非对战、非攻击伤害 +1。」——来源单位属于被动拥有方、且伤害**不是对战/攻击类**
    （`COMBAT_SOURCES` 之外）⇒ +1。
  · `kv2`「友方单位的重甲也降低指令伤害。」——**指令结算期间**（`gs.resolving_order_side`）对拥有方单位造成的伤害，
    按该单位的重甲值扣减（重甲值读 `Combat.heavy_armor`，与对战同源）。

三张都是**静态规则**（无触发面、无模板）⇒ 由 `card_rule_channels` 通道认账；消费证据＝`damage.py` 的钩子调用。
"""
ASSUMPTION = ('`110_panzergrenadier`：加成按"最终伤害＋3"（与重甲/减伤的先后未核实，沿用现有单钩子顺序）；'
              '`the_rangers`：对战类来源（对战/总部攻击/友军误伤/反制）不算"非对战、非攻击"；'
              '`kv2`："指令伤害"以 `Actions.play_order` 结算期间的伤害为准（期间对拥有方单位的伤害按重甲扣减，下限 0）')

PANZER_TEXT = '攻击力不小于 4 的友方陆军造成的伤害 +3。'
RANGERS_TEXT = '友方单位造成的非对战、非攻击伤害 +1。'
KV2_TEXT = '友方单位的重甲也降低指令伤害。'
KNOWN_TEXTS = (PANZER_TEXT, RANGERS_TEXT, KV2_TEXT)
GROUND_TYPES = ('infantry', 'tank', 'artillery')
COMBAT_SOURCES = ('对战', '总部攻击', '反制:友军误伤')


def _board_rules(gs, side):
    rules = {'panzer': False, 'rangers': False, 'kv2': False}
    for inst in gs.players[side].units_on_board():
        text = (gs.facts.effective_text(inst) or '').strip()
        if text == PANZER_TEXT:
            rules['panzer'] = True
        elif text == RANGERS_TEXT:
            rules['rangers'] = True
        elif text == KV2_TEXT:
            rules['kv2'] = True
    return rules


def apply(actions, victim, amount, source='效果', source_inst=None):
    """把三张修正作用到一次结算上；返回修正后的伤害量（≥0）。"""
    gs = actions.gs
    amount = int(amount or 0)
    if amount <= 0 or victim is None:
        return amount
    for side in ('self', 'opp'):
        rules = _board_rules(gs, side)
        if not (rules['panzer'] or rules['rangers']):
            continue
        if source_inst is None or getattr(source_inst, 'owner', None) != side:
            continue
        if rules['panzer']:
            card_type = gs.facts.get(source_inst.card_id).get('type')
            attack = int(source_inst.current_stats(gs.facts, gs)['attack'])
            if card_type in GROUND_TYPES and attack >= 4:
                amount += 3
        if rules['rangers'] and source not in COMBAT_SOURCES:
            amount += 1
    resolving_side = getattr(gs, 'resolving_order_side', None)
    # 轮 186（`imperial_decree`）：**下一个友方伤害指令造成的伤害 +1**——指令结算期间一次性加算并清账。
    if resolving_side and getattr(victim, 'owner', None) != resolving_side:
        ledger = getattr(gs, 'next_order_damage_bonus', None) or {}
        bonus = int(ledger.get(resolving_side, 0) or 0)
        if bonus:
            amount += bonus
            ledger[resolving_side] = 0
            gs.next_order_damage_bonus = ledger
    if resolving_side and getattr(victim, 'owner', None) == resolving_side:
        if _board_rules(gs, resolving_side)['kv2']:
            try:
                from combat import Combat
                armor = Combat(actions).heavy_armor(victim)
            except Exception:                                    # noqa: BLE001
                armor = 0
            amount = max(0, amount - int(armor or 0))
    return amount


def recognized(text):
    stripped = (text or '').strip()
    if stripped in KNOWN_TEXTS:
        return {'channel': 'damage_modifier',
                'planner': 'damage.damage_unit（钩子：damage_modifiers.apply）',
                'assumption': ASSUMPTION}
    return None
