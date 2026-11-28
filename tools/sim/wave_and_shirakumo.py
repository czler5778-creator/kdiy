# -*- coding: utf-8 -*-
"""轮 328（Lead）：`wave_after_wave`（AoE 2；本回合第二张指令 ⇒ 4）与 `ijn_shirakumo`（压制；已压制则移除；总部 +2 防）。

assumption：
  · "本回合使用的第二张指令"＝按 `static_rule_faces.cards_played_this_turn` 的"本次打出前已打出数"判定；
    若引擎无该 helper，退回读 `gs.log` 的 `order_played` 行数。
  · `ijn_shirakumo` 的"压制 1 个单位"目标不限敌我（牌文未写敌方）；"若其已被压制，将其移除"＝压制**前**已处于压制状态。
  · 总部 +2 防御力走既有 `hq_defense` 模板口径（含「双方总部无法获得防御力」静态拦截）。
"""
WAVE_TEXT = '对所有敌方单位造成 2 点伤害。若是本回合使用的第二张指令，改为造成 4 点伤害。'
SHIRAKUMO_TEXT = '压制 1 个单位。若其已被压制，将其移除。使友方总部获得 +2 防御力。'

ASSUMPTION = ('"第二张指令"按本次打出前该方本回合已打出指令数＝1 判定（引擎无公共 helper 时读 order_played 日志）；'
              'shirakumo 目标不限敌我、"已被压制"按压制前状态判；总部 +2 走 hq_defense 既有口径。')


def _facts():
    global _FACTS
    if _FACTS is None:
        from facts import CardFacts
        _FACTS = CardFacts()
    return _FACTS


_FACTS = None


def plan_kind(text):
    body = (text or '').strip()
    if body == WAVE_TEXT:
        return 'wave_after_wave'
    if body == SHIRAKUMO_TEXT:
        return 'ijn_shirakumo'
    return None


def _orders_played_this_turn(gs, side):
    try:
        import static_rule_faces as srf
        return int(srf.cards_played_this_turn(gs, side))
    except Exception:                                        # noqa: BLE001
        return sum(1 for row in gs.log
                   if isinstance(row, tuple) and row[0] == 'order_played' and row[1] == side)


def run_wave(actions, side, target=None, choice=None, card_inst=None):
    gs = actions.gs
    enemy = 'opp' if side == 'self' else 'self'
    second = _orders_played_this_turn(gs, side) == 1
    amount = 4 if second else 2
    from damage import damage_unit
    victims = list(gs.players[enemy].units_on_board())
    dealt = []
    for unit in victims:
        if unit.zone not in ('support', 'frontline'):
            continue
        actual = damage_unit(actions, unit, amount, source='wave_after_wave')
        dealt.append((getattr(unit, 'inst', None), actual))
    gs.log.append(('wave_after_wave', side, amount, dealt))
    return {'ok': True, 'amount': amount, 'second_order': second, 'dealt': dealt,
            'assumption': ASSUMPTION}


def run_shirakumo(actions, side, target=None, choice=None, card_inst=None):
    gs = actions.gs
    if target is None:
        return {'ok': False, 'reason': '需要指定 1 个单位', 'assumption': ASSUMPTION}
    from actions import Mutation
    from damage import destroy_unit
    was_suppressed = bool(getattr(target, 'suppressed', False))
    removed = None
    if was_suppressed:
        destroy_unit(actions, target, reason='ijn_shirakumo')
        removed = getattr(target, 'inst', None)
    else:
        target.pin(gs)
        actions.mutations.append(Mutation('pin', target, source='ijn_shirakumo'))
    hq_ok = False
    try:
        import static_rule_faces as _srf_hq
        blocked, sources = _srf_hq.hq_defense_blocked(gs)
        if blocked:
            gs.log.append(('hq_defense_blocked', side, sources, 2))
        else:
            gs.players[side].hq += 2
            from actions import Event
            actions.queue_event(Event('hq_defense_gained', side=side, amount=2))
            actions.drain_events()
            hq_ok = True
    except Exception:                                        # noqa: BLE001
        pass
    gs.log.append(('ijn_shirakumo', side, getattr(target, 'inst', None),
                   was_suppressed, removed, hq_ok))
    return {'ok': True, 'target': getattr(target, 'inst', None),
            'was_suppressed': was_suppressed, 'removed': removed,
            'hq_defense_gain': 2 if hq_ok else 0, 'hq_ok': hq_ok,
            'assumption': ASSUMPTION}
