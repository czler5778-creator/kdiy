"""**溢出伤害（overkill）通道** + 「攻击并消灭后溢出转移到敌方总部」族（W-03，轮 122）。

为什么先建通道：`damage.damage_unit` 只返回**实际伤害**，不记录"打了多少、目标还剩多少"；
`combat.attack` 也没有"攻击并消灭后"的溢出派发点。所以「溢出的伤害会转移到敌方总部」这类牌
此前只能停在未编译/未接线。本批把通道做成**共用能力**，本批消费者是 2 张单位：

  · `756th_regiment`「本单位攻击并消灭 1 个单位后，溢出的伤害会转移到敌方总部。」
  · `shturmovik_il2m`（同文）

口径（写进返回值 assumption，未核实项不猜）：
  · 溢出量＝**实际造成的伤害** − **目标受击前防御力**（实际伤害已扣重甲/被动减伤，不用面板攻击力）；
  · 只在"攻击并消灭"（目标离场到弃牌）时触发；**友军误伤（misfire）路径不触发**（语义不清，不猜）；
  · 目标受击前防御力由 `combat.attack` 的 `target_stats['defense']` 同源快照传入；
  · 攻击者被反击打死也照样结算（牌文没有"本单位存活"限定；属必要解释，未核实）。
"""
OVERKILL_TEMPLATES = frozenset({'attack_kill_overkill_to_hq'})
_MARKERS = ('攻击并消灭', '溢出的伤害', '敌方总部')


def granted_overflow(gs, inst):
    """轮 133（W-03 第二批）：**当回合授予**的溢出能力（`turning_point`／`ura` 等）。

    账本 `gs.turn_overflow_to_hq`：按**回合号自键**存实例号集合；回合号一变即自然失效（不需要清零）。
    """
    if gs is None or inst is None:
        return False
    store = getattr(gs, 'turn_overflow_to_hq', None) or {}
    return getattr(inst, 'inst', None) in store.get(gs.turn, set())


def grant_overflow(gs, inst):
    """把"攻击溢出转敌方总部"授予该实例直到本回合结束；返回登记的回合号。"""
    store = getattr(gs, 'turn_overflow_to_hq', None)
    if store is None:
        store = {}
        gs.turn_overflow_to_hq = store
    store.setdefault(gs.turn, set()).add(inst.inst)
    gs.log.append(('grant_overflow_to_hq', getattr(inst, 'owner', None), inst.inst, gs.turn))
    return gs.turn


def has_overkill(facts, inst, gs=None):
    """该实例是否拥有本通道的溢出规则。

    两条来源：①**印刷牌文**（`attack_kill_overkill_to_hq`，按有效牌文，被抑制 ⇒ 无）；
    ②**当回合授予**（`grant_overflow`，轮 133）——授予是临时能力，与印刷牌文同一消费点。
    """
    if inst is None:
        return False
    text = facts.effective_text(inst) or ''
    if text and all(marker in text for marker in _MARKERS):
        import effect_lang
        compiled = effect_lang.compile_effect(text, facts.get(inst.card_id).get('type'))
        if compiled and compiled.get('name') in OVERKILL_TEMPLATES:
            return True
    return granted_overflow(gs, inst)


def on_attack_kill(actions, attacker, defender, dealt, defense_before, side):
    """攻击伤害落定后调用：目标已离场到弃牌 ⇒ 按溢出规则把溢出量打向敌方总部。

    返回 None（不适用）或可核对的读数 dict；本函数是**唯一派发点**（`combat.attack` 调用）。
    """
    if attacker is None or defender is None:
        return None
    if getattr(defender, 'zone', None) != 'discard':
        return None
    if not has_overkill(actions.gs.facts, attacker, actions.gs):
        return None
    dealt = int(dealt or 0)
    defense_before = int(defense_before or 0)
    excess = max(0, dealt - defense_before)
    out = {'attacker': getattr(attacker, 'inst', None),
           'defender': getattr(defender, 'inst', None),
           'dealt': dealt, 'defense_before': defense_before, 'excess': excess,
           'assumption': '溢出量＝实际伤害−受击前防御力；仅攻击消灭路径（友军误伤不触发）'}
    if excess <= 0:
        return out
    victim_side = getattr(defender, 'owner', None) or ('opp' if side == 'self' else 'self')
    from damage import damage_hq
    actual = damage_hq(actions, victim_side, excess, source='溢出伤害')
    actions.gs.log.append(('overkill_to_hq', getattr(attacker, 'inst', None),
                           getattr(defender, 'inst', None), excess, actual))
    out['hq_side'] = victim_side
    out['hq_damage'] = actual
    return out
