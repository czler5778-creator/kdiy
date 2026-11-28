r"""**静态战斗保护/反制**（ITEM-0091，goal 轮 188）：两条静态规则，各有单消费者。

  · `f1m2_pete`「在支援阵线时，无法被陆军攻击。」——消费者＝`combat.Combat.attack` 的入口守卫：
    目标在**支援阵线**、持有该规则、且攻击者是**陆军**（infantry/tank/artillery）⇒ 拒绝攻击（零状态改动）。
  · `1st_grenadier_regiment`「消灭对本单位以外的目标造成伤害的敌方单位。」——消费者＝`damage.damage_unit`
    结算后的钩子：若受害方属于规则拥有方、伤害来源是该方的**敌方单位**、且来源不是规则单位本身 ⇒ 消灭来源。
    两条均为**静态规则**（无触发面、无模板）⇒ 由 `card_rule_channels` 通道认账。
"""
ASSUMPTION = ('`f1m2_pete`：只拦"陆军攻击"（infantry/tank/artillery）；空军/指令伤害不受影响；'
              '`1st_grenadier_regiment`："造成伤害"含对战与效果伤害；来源被消灭的时点在本次伤害结算**之后**（未核实）；'
              '同一次伤害只罚一次（来源即将离场，不重复）')

SUPPORT_IMMUNE_TEXT = '在支援阵线时，无法被陆军攻击。'
PUNISH_TEXT = '消灭对本单位以外的目标造成伤害的敌方单位。'
KNOWN_TEXTS = (SUPPORT_IMMUNE_TEXT, PUNISH_TEXT)
GROUND_TYPES = ('infantry', 'tank', 'artillery')


def _board_rules(gs, side, text):
    return [inst for inst in gs.players[side].units_on_board()
            if (gs.facts.effective_text(inst) or '').strip() == text]


def blocks_ground_attack(gs, target):
    """`target` 是否因"支援阵线保护"不能被陆军攻击。"""
    if target is None:
        return False
    if getattr(target, 'zone', None) != 'support':
        return False
    owner = getattr(target, 'owner', None)
    if owner not in gs.players:
        return False
    return bool(_board_rules(gs, owner, SUPPORT_IMMUNE_TEXT))


def punish_damager(actions, source_inst, victim):
    """受害方持有"惩罚"规则时，消灭造成伤害的敌方单位；返回被消灭的来源 id 或 None。"""
    if source_inst is None or victim is None:
        return None
    gs = actions.gs
    victim_side = getattr(victim, 'owner', None)
    source_side = getattr(source_inst, 'owner', None)
    if victim_side not in gs.players or source_side is None or source_side == victim_side:
        return None
    rules = _board_rules(gs, victim_side, PUNISH_TEXT)
    if not rules:
        return None
    # 「对**本单位以外**的目标造成伤害」：受击者若是规则单位本身 ⇒ 不惩罚（反例口径）。
    if any(getattr(rule, 'inst', None) == getattr(victim, 'inst', None) for rule in rules):
        return None
    if any(getattr(rule, 'inst', None) == getattr(source_inst, 'inst', None) for rule in rules):
        return None
    from damage import destroy_unit
    if destroy_unit(actions, source_inst, '被动:消灭对本单位以外的目标造成伤害的敌方单位'):
        gs.log.append(('punish_damager', victim_side, source_inst.inst, victim.inst))
        return getattr(source_inst, 'inst', None)
    return None


def recognized(text):
    stripped = (text or '').strip()
    if stripped in KNOWN_TEXTS:
        return {'channel': 'static_combat_rule',
                'planner': 'static_protection.blocks_ground_attack／punish_damager（消费点：combat.attack／damage.damage_unit）',
                'assumption': ASSUMPTION}
    return None
