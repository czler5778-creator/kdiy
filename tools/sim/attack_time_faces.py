"""攻击时三类「伤害修正／追加」静态面（W-05 第三批，轮 126）。

三张真实卡（牌文逐字，`compile_effect` 此前均 None）：
  · `katyusha`「本单位攻击时，额外造成 0-1 点伤害。」
  · `panther_d`「本单位攻击时，造成的伤害也会施加到敌方总部。」
  · `3_7_inch_mountain_howitzer`「本单位攻击时，也对被攻击目标左侧所有敌方目标造成伤害。」

消费点：`combat.Combat.attack`（攻击伤害结算处）——三类都是"本次攻击伤害的一部分"：
  ① `extra_attack_damage`：在**基础攻击力**上加 rng 0/1（可复现：`random_ops.effect_rng`，裁定 R2）；
  ② `hq_splash`：对目标伤害结算后，把**实际造成的伤害**追加到敌方总部；
  ③ `left_splash`：对目标伤害结算后，对**同阵线、索引更小**的敌方单位各造成**等量实际伤害**。

assumption（未核实、写进返回值）：
  · 0-1 的分布按均匀二选一；额外伤害计入本次攻击（与基础伤害同源）；
  · panther_d／3_7_inch 的"造成的伤害"＝对**主目标实际造成的伤害**（不是面板攻击力）；
  · 追加伤害在**主目标伤害结算后、反击前**执行；反击仍按原攻击者/目标结算。
"""
import random_ops

EXTRA_MARKERS = ('本单位攻击时', '额外造成', '0-1')
HQ_MARKERS = ('本单位攻击时', '造成的伤害也会施加到敌方总部')
LEFT_MARKERS = ('本单位攻击时', '被攻击目标左侧所有敌方目标')

ASSUMPTION = ('0-1 均匀二选一（种子化 RNG，裁定 R2）；"造成的伤害"＝对主目标实际伤害；'
              '追加伤害在目标伤害结算后、反击前执行；友军误伤路径不触发')


def _text(gs, inst):
    return (gs.facts.effective_text(inst) or '') if inst is not None else ''


def has_extra_damage(gs, inst):
    text = _text(gs, inst)
    return all(marker in text for marker in EXTRA_MARKERS)


def has_hq_splash(gs, inst):
    text = _text(gs, inst)
    return all(marker in text for marker in HQ_MARKERS)


def has_left_splash(gs, inst):
    text = _text(gs, inst)
    return all(marker in text for marker in LEFT_MARKERS)


def extra_attack_damage(actions, attacker):
    """`katyusha`：返回 0/1 的额外伤害（并记录 rng 读数）；不适用返回 None。"""
    gs = actions.gs
    if not has_extra_damage(gs, attacker):
        return None
    rng = random_ops.effect_rng(actions)
    rolled = rng.pick([0, 1], 1)[0]
    actions.gs.log.append(('attack_extra_damage_roll', getattr(attacker, 'inst', None), rolled))
    return {'rolled': int(rolled), 'assumption': ASSUMPTION}


def hq_splash(actions, side, attacker, dealt):
    """`panther_d`：把对主目标实际造成的伤害追加到敌方总部。"""
    gs = actions.gs
    if not has_hq_splash(gs, attacker) or not dealt:
        return None
    from damage import damage_hq
    victim_side = 'opp' if side == 'self' else 'self'
    actual = damage_hq(actions, victim_side, int(dealt), source='攻击时追加')
    gs.log.append(('attack_hq_splash', getattr(attacker, 'inst', None), victim_side,
                   int(dealt), actual))
    return {'hq_side': victim_side, 'requested': int(dealt), 'hq_damage': actual,
            'assumption': ASSUMPTION}


def left_splash(actions, side, attacker, target, dealt):
    """`3_7_inch`：对被攻击目标**同阵线、索引更小**的敌方单位各造成等量伤害。"""
    gs = actions.gs
    if not has_left_splash(gs, attacker) or not dealt or target is None:
        return None
    from damage import damage_unit
    from facts import SUPPORT, FRONTLINE
    zone = getattr(target, 'zone', None)
    if zone not in (SUPPORT, FRONTLINE):
        return None
    owner_side = getattr(target, 'owner', None)
    if owner_side is None:
        return None
    lane = gs.players[owner_side].lane(zone)
    indices = [i for i, unit in enumerate(lane) if unit is not None]
    try:
        target_index = lane.index(target)
    except ValueError:
        return None
    victims = [lane[i] for i in indices if i < target_index]
    hits = []
    for victim in victims:
        actual = damage_unit(actions, victim, int(dealt), source='攻击时左侧波及')
        hits.append({'target': victim.inst, 'requested': int(dealt), 'damage': actual})
    gs.log.append(('attack_left_splash', getattr(attacker, 'inst', None),
                   [hit['target'] for hit in hits], int(dealt)))
    return {'zone': zone, 'index': target_index, 'hits': hits,
            'assumption': ASSUMPTION}
