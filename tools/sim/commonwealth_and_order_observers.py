# -*- coding: utf-8 -*-
"""轮 329（Lead）：`the_commonwealth` / `the_biscuit_boys` / `no_10_commando`。

· `the_commonwealth`「若友方总部防御力不小于 30，对 1 个总部造成 20 点伤害。抽 4 张牌。」
  —— 默认目标是**敌方总部**（可用 target='self' 指定友方总部）；抽 4 无条件。
· `the_biscuit_boys`「友方使用中立牌时，使友方总部获得 +1 防御力。」——观察者在场才触发。
· `no_10_commando`「友方使用英国指令后，随机对 1 个敌方目标造成 1 点伤害。」
  —— R54：随机目标＝敌方单位 ∪ 敌方总部，抽到总部只伤害（本牌无压制）。
"""
COMMONWEALTH_TEXT = '若友方总部防御力不小于 30，对 1 个总部造成 20 点伤害。抽 4 张牌。'

ASSUMPTION = ('the_commonwealth 默认打敌方总部（target="self" 可打己方；牌文只写"1 个总部"）；'
              '"友方总部防御力"读当前 hq；抽 4 无条件。'
              'the_biscuit_boys 的"中立牌"=faction Neutral。'
              'no_10_commando 随机目标按 R54（单位∪总部、总部只伤害）。')


def _facts():
    global _FACTS
    if _FACTS is None:
        from facts import CardFacts
        _FACTS = CardFacts()
    return _FACTS


_FACTS = None


def plan_kind(text):
    body = (text or '').strip()
    return 'the_commonwealth' if body == COMMONWEALTH_TEXT else None


def on_board(gs, side, card_id):
    player = gs.players.get(side)
    if player is None:
        return None
    for zone in ('support', 'frontline'):
        for inst in player.lane(zone):
            if inst is not None and inst.card_id == card_id:
                return inst
    return None


def run_the_commonwealth(actions, side, target=None, choice=None, card_inst=None):
    gs = actions.gs
    enemy = 'opp' if side == 'self' else 'self'
    hq = gs.players[side].hq
    dealt = 0
    hit_side = None
    if hq >= 30:
        hit_side = side if target == 'self' else enemy
        from damage import damage_hq
        dealt = damage_hq(actions, hit_side, 20, source='the_commonwealth')
    drawn = actions.deck.draw(side, 4, actions)
    gs.log.append(('the_commonwealth', side, hq, hit_side, dealt, list(drawn.get('drawn') or [])))
    return {'ok': True, 'hq_before': hq, 'hit_side': hit_side, 'dealt': dealt,
            'drawn': list(drawn.get('drawn') or []), 'assumption': ASSUMPTION}


def on_friendly_neutral_card(actions, side, card_inst):
    """`the_biscuit_boys`：友方使用中立牌 ⇒ 该方总部 +1 防御。"""
    gs = actions.gs
    observer = on_board(gs, side, 'the_biscuit_boys')
    if observer is None:
        return None
    if _facts().get(getattr(card_inst, 'card_id', None) or '').get('faction') != 'Neutral':
        return None
    import static_rule_faces as srf
    blocked, sources = srf.hq_defense_blocked(gs)
    if blocked:
        gs.log.append(('hq_defense_blocked', side, sources, 1))
        return {'ok': False, 'blocked_by': sources}
    gs.players[side].hq += 1
    from actions import Event
    actions.queue_event(Event('hq_defense_gained', side=side, amount=1))
    actions.drain_events()
    gs.log.append(('the_biscuit_boys', side, getattr(card_inst, 'inst', None), gs.players[side].hq))
    return {'ok': True, 'hq_after': gs.players[side].hq, 'assumption': ASSUMPTION}


def on_friendly_british_order(actions, side, order_inst):
    """`no_10_commando`：友方使用英国指令后 ⇒ 随机 1 个敌方目标 1 伤（R54）。"""
    gs = actions.gs
    observer = on_board(gs, side, 'no_10_commando')
    row = _facts().get(getattr(order_inst, 'card_id', None) or '')
    if observer is None or row.get('type') != 'order' or row.get('faction') != 'Britain':
        return None
    import effects_random_target_hq as random_target
    from damage import damage_hq, damage_unit
    chosen = random_target.choose_random_target(actions, side)
    picked = chosen.get('picked')
    if picked is None:
        return None
    if picked.get('kind') == random_target.HQ:
        dealt = damage_hq(actions, picked['side'], 1, source='no_10_commando')
        target_id = None
    else:
        victim = gs.find(picked.get('inst')) if hasattr(gs, 'find') else None
        if victim is None:
            return None
        dealt = damage_unit(actions, victim, 1, source='no_10_commando')
        target_id = getattr(victim, 'inst', None)
    gs.log.append(('no_10_commando', side, target_id, dealt))
    return {'ok': True, 'dealt': dealt, 'target': target_id, 'assumption': ASSUMPTION}
