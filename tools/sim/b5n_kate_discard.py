# -*- coding: utf-8 -*-
"""轮 334（Lead）：`b5n_kate`「友方弃 1 张牌时，对所有敌方目标造成 1 点伤害。」

消费入口 `on_friendly_discard(actions, discard_side, inst)`：
  · 观察者 `b5n_kate` 必须在**弃牌方**场上（真实格位）；
  · R54 口径：敌方目标 = 敌方所有单位 + 敌方总部；每个目标 1 点伤害（总部只伤害不压制）。
生产点：本轮先接 `token_upgrade_round3._discard`（`scrap_metal` 弃手牌单位）这一条真实路径，
其余弃牌写点按同一入口逐步接（见 assumption）。
"""
CARD = 'b5n_kate'
ASSUMPTION = ('「友方弃 1 张牌时」按"该方主动弃掉自己手牌/场上牌"的事件口径；本轮已接的写入点＝'
              '`token_upgrade_round3._discard`（scrap_metal 等），其余弃牌写点按同一入口逐步接；'
              '伤害目标按 R54＝敌方全部单位 + 敌方总部，各 1 点。')


def on_board(gs, side, card_id):
    player = gs.players.get(side)
    if player is None:
        return None
    for zone in ('support', 'frontline'):
        for inst in player.lane(zone):
            if inst is not None and inst.card_id == card_id:
                return inst
    return None


def on_friendly_discard(actions, discard_side, inst=None):
    gs = actions.gs
    observer = on_board(gs, discard_side, CARD)
    if observer is None:
        return None
    enemy = 'opp' if discard_side == 'self' else 'self'
    from damage import damage_hq, damage_unit
    hits = []
    for unit in list(gs.players[enemy].units_on_board()):
        damage_unit(actions, unit, 1, source='b5n_kate', source_inst=observer)
        hits.append(getattr(unit, 'inst', None))
    damage_hq(actions, enemy, 1, source='b5n_kate')
    gs.log.append(('b5n_kate_discard_damage', discard_side, enemy, hits,
                   getattr(inst, 'inst', None)))
    return {'ok': True, 'side': discard_side, 'damaged_units': hits, 'hq_damage': 1,
            'assumption': ASSUMPTION}
