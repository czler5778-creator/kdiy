# -*- coding: utf-8 -*-
"""轮 326（Lead）：`green_howards`（单位升为老兵时抽 1）与 `marder_iii_h`（友方单位消灭敌方单位时抽 1 张单位）。

两张都是「他方事件 → 观察者抽牌」形状：
· `green_howards`：任何单位升为老兵时，其所有者的**对手**场上有 green_howards 则抽 1（牌文未限友敌）。
· `marder_iii_h`：友方单位消灭 1 个敌方单位时（观察者为击杀方同侧），从卡组抽 1 张**单位**。

assumption：
  · "抽 1 张单位"按"从卡组顶按顺序找第 1 张单位牌抽出"实现（引擎无'按类型检索'原语；不洗切卡组）。
  · green_howards 的观察者＝升老兵单位的**对手**（牌文写"单位升为老兵时"，不写友方）。
"""
GREEN_HOWARDS = 'green_howards'
MARDER = 'marder_iii_h'

ASSUMPTION = ('观察者各自在场才触发；"抽 1 张单位"按卡组顺序找到第 1 张单位牌（不洗切、无检索原语）；'
              'green_howards 的受益方＝升老兵单位的对手（牌文未限友敌）。')


def _on_board(gs, side, card_id):
    player = gs.players.get(side)
    if player is None:
        return None
    for zone in ('support', 'frontline'):
        for inst in player.lane(zone):
            if inst is not None and inst.card_id == card_id:
                return inst
    return None


def on_unit_promoted(actions, inst):
    """单位升为老兵 ⇒ 其对手场上若有 green_howards，抽 1。"""
    gs = actions.gs
    if inst is None:
        return None
    side = getattr(inst, 'owner', None)
    observer_side = 'opp' if side == 'self' else 'self'
    observer = _on_board(gs, observer_side, GREEN_HOWARDS)
    if observer is None:
        return None
    drawn = actions.deck.draw(observer_side, 1, actions)
    gs.log.append(('green_howards_draw', observer_side, getattr(inst, 'inst', None),
                   list(drawn['drawn'])))
    return {'ok': True, 'drawn': list(drawn['drawn']), 'assumption': ASSUMPTION}


def draw_unit(actions, side):
    """从卡组按顺序抽出第 1 张单位牌（找不到就抽顶牌）。"""
    player = actions.gs.players[side]
    for index, inst in enumerate(list(player.deck)):
        if actions.gs.facts.get(inst.card_id).get('type') in ('infantry', 'tank', 'artillery',
                                                              'fighter', 'bomber'):
            player.deck.remove(inst)
            from facts import HAND
            if len(player.hand) >= 9:
                player.discard.append(inst)
                inst.move_to('discard')
                return {'ok': True, 'drawn': [], 'skipped': 'hand_full',
                        'assumption': ASSUMPTION}
            player.hand.append(inst)
            inst.move_to(HAND)
            return {'ok': True, 'drawn': [inst.inst], 'card_id': inst.card_id,
                    'assumption': ASSUMPTION}
    drawn = actions.deck.draw(side, 1, actions)
    return {'ok': True, 'drawn': list(drawn['drawn']), 'fallback': 'top_card',
            'assumption': ASSUMPTION}


def on_friendly_kill(actions, killer, victim):
    """友方单位消灭敌方单位 ⇒ 该方场上若有 marder_iii_h，抽 1 张单位。"""
    gs = actions.gs
    if killer is None or victim is None:
        return None
    side = getattr(killer, 'owner', None)
    if getattr(victim, 'owner', None) == side:
        return None
    observer = _on_board(gs, side, MARDER)
    if observer is None:
        return None
    out = draw_unit(actions, side)
    gs.log.append(('marder_iii_h_draw', side, getattr(killer, 'inst', None),
                   getattr(victim, 'inst', None), out.get('drawn')))
    return dict(out, ok=True)
