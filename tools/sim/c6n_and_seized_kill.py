# -*- coding: utf-8 -*-
"""轮 340（Lead）：`infantry_regiment_2` + `c6n_saiun` 实现（owner 口径 + 静态限制）。

① `infantry_regiment_2`「友方被收缴单位消灭受到其伤害的单位」——owner 2026-10-22 口径：
   友方**被收缴的 1/1 复制单位**造成伤害后，可消灭"受到该单位伤害的单位"。
   实现：`damage.damage_unit` 在伤害写入后调用 `on_seized_copy_damage`：来源实例在
   `gs.seized_copies` 里、受害者为敌方单位且存活 ⇒ 立即消灭该受害者（记 log + assumption）。
② `c6n_saiun`「在支援阵线时，无法被陆军攻击。双方反制无法触发。」：
   · `cannot_be_attacked(gs, target, attacker=None)`：本体在**支援阵线**时，陆军（步兵/坦克/炮兵）不可攻击它；
   · `counters_blocked(gs)`：本体在场时，反制触发被封印（由 `combat.attack` / `actions` 的反制点读取）。
"""
INF2 = 'infantry_regiment_2'
C6N = 'c6n_saiun'
LAND_TYPES = ('infantry', 'tank', 'artillery')

ASSUMPTION = ('infantry_regiment_2：owner 口径＝"被收缴的 1/1 复制单位"造成伤害后可消灭该受害者（一次伤害即触发，'
              '受害者存活才消灭，离场/已死不再处理）；c6n_saiun：支援阵线时陆军不可攻击（陆军＝步兵/坦克/炮兵），'
              '双方反制封印只作用于"反制触发"（不影响已激活状态本身）。')


def _on_board(gs, side, card_id):
    player = gs.players.get(side)
    if player is None:
        return None
    for zone in ('support', 'frontline'):
        for inst in player.lane(zone):
            if inst is not None and inst.card_id == card_id:
                return inst
    return None


def is_seized_copy(gs, inst):
    seized = getattr(gs, 'seized_copies', None) or ()
    return getattr(inst, 'inst', None) in seized


def on_seized_copy_damage(actions, source_inst, victim, amount):
    """被收缴单位造成伤害后：可消灭"受到该单位伤害的单位"（owner 口径）。"""
    if source_inst is None or victim is None or not amount:
        return None
    gs = actions.gs
    owner = getattr(source_inst, 'owner', None)
    if _on_board(gs, owner, INF2) is None:
        return None
    if not is_seized_copy(gs, source_inst):
        return None
    if getattr(victim, 'owner', None) == owner:
        return None
    if getattr(victim, 'zone', None) not in ('support', 'frontline'):
        return None
    from damage import destroy_unit
    destroy_unit(actions, victim, reason='infantry_regiment_2',
                 killer=getattr(source_inst, 'inst', None))
    gs.log.append(('infantry_regiment_2_kill', owner,
                   getattr(source_inst, 'inst', None), getattr(victim, 'inst', None)))
    return {'ok': True, 'killed': getattr(victim, 'inst', None),
            'by': getattr(source_inst, 'inst', None), 'assumption': ASSUMPTION}


def cannot_be_attacked(gs, target, attacker=None):
    """c6n_saiun：本体在支援阵线时，陆军不可攻击它。"""
    if target is None or gs is None:
        return False
    owner = getattr(target, 'owner', None)
    if owner is None:
        return False
    # R67-2（2026-10-22 所有者）：只有**本卡**受限，不得扩散到同阵线其他单位。
    if getattr(target, 'card_id', None) != C6N:
        return False
    if _on_board(gs, owner, C6N) is None:
        return False
    if getattr(target, 'zone', None) != 'support':
        return False
    if attacker is None:
        return True
    attacker_type = gs.facts.get(getattr(attacker, 'card_id', None)).get('type')
    return attacker_type in LAND_TYPES


def counters_blocked(gs):
    """c6n_saiun：本体在场时，双方反制无法触发。"""
    if gs is None:
        return False
    return (_on_board(gs, 'self', C6N) is not None or
            _on_board(gs, 'opp', C6N) is not None)


# ── 编译通道认账 ──────────────────────────────────────────────────
INF2_TEXT = '友方被收缴单位消灭受到其伤害的单位。'
C6N_TEXT = '在支援阵线时，无法被陆军攻击。双方反制无法触发。'


def recognized(text):
    value = (text or '').strip()
    if value == INF2_TEXT:
        return {'channel': 'seized_copy_damage_kill',
                'planner': 'infantry_regiment_2.on_seized_copy_damage（消费者：damage.damage_unit）',
                'assumption': ASSUMPTION}
    if value == C6N_TEXT:
        return {'channel': 'static_restriction_and_counter_block',
                'planner': 'c6n_saiun：cannot_be_attacked（消费者：combat.attack）/counters_blocked（反制触发点）',
                'assumption': ASSUMPTION}
    return None
