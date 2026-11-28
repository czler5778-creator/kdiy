# -*- coding: utf-8 -*-
"""轮 331（Lead）：`asw_patrol`（+3 槽；美国是盟国 ⇒ 随机消灭 1 个敌方单位）与
`royal_fusiliers`（友方使用指令后，交换本单位攻击力与行动花费）。

assumption：
  · "美国是盟国"：该方**卡组+手牌**里存在 USA 卡，且 USA 不是主国（≈卡组多数阵营）——按 R41 的主国口径近似；
    若引擎另有 `ally` 账本则优先读它（先搜）。
  · royal_fusiliers 的交换是**永久的**（牌文未写"直到回合结束"），每次友方指令后各交换一次。
"""
ASW_TEXT = '额外获得 3 个指挥点槽。若美国是盟国，随机消灭 1 个敌方单位。'
FUSILIERS_TEXT = '友方使用指令后，将本单位的攻击力和行动花费交换。'

ASSUMPTION = ('"美国是盟国"按卡组+手牌存在 USA 卡且 USA 非主国近似（R41 主国口径）；'
              'royal_fusiliers 交换为永久（牌文未写时限）。')


def _facts():
    global _FACTS
    if _FACTS is None:
        from facts import CardFacts
        _FACTS = CardFacts()
    return _FACTS


_FACTS = None


def plan_kind(text):
    body = (text or '').strip()
    return 'asw_patrol' if body == ASW_TEXT else None


def on_board(gs, side, card_id):
    player = gs.players.get(side)
    if player is None:
        return None
    for zone in ('support', 'frontline'):
        for inst in player.lane(zone):
            if inst is not None and inst.card_id == card_id:
                return inst
    return None


def _faction_counts(gs, side):
    counts = {}
    player = gs.players[side]
    for inst in list(player.deck) + list(player.hand):
        faction = _facts().get(inst.card_id).get('faction')
        if faction:
            counts[faction] = counts.get(faction, 0) + 1
    return counts


def usa_is_ally(gs, side):
    counts = _faction_counts(gs, side)
    if counts.get('USA', 0) <= 0:
        return False
    main = max(counts, key=lambda k: counts[k]) if counts else None
    return main != 'USA'


def run_asw_patrol(actions, side, target=None, choice=None, card_inst=None):
    gs = actions.gs
    player = gs.players[side]
    player.slots += 3
    gs.log.append(('asw_patrol_slots', side, player.slots))
    killed = None
    ally = usa_is_ally(gs, side)
    if ally:
        enemy = 'opp' if side == 'self' else 'self'
        pool = [u for u in gs.players[enemy].units_on_board()]
        if pool:
            import random_ops
            rng = random_ops.effect_rng(actions)
            victim = rng.choose(pool)
            from damage import destroy_unit
            destroy_unit(actions, victim, reason='asw_patrol')
            killed = getattr(victim, 'inst', None)
            gs.log.append(('asw_patrol_kill', side, killed))
    return {'ok': True, 'slots': player.slots, 'usa_ally': ally, 'killed': killed,
            'assumption': ASSUMPTION}


def on_order_played(actions, side, order_inst):
    """`royal_fusiliers`：友方使用指令后交换本单位攻击力与行动花费（永久）。"""
    gs = actions.gs
    observer = on_board(gs, side, 'royal_fusiliers')
    if observer is None:
        return None
    stats = observer.current_stats(gs.facts, gs)
    attack = int(stats.get('attack') or 0)
    base_op = int(_facts().get(observer.card_id).get('operation_cost') or 0)
    op_cost = max(0, base_op + int(getattr(observer, 'action_cost_delta', 0) or 0))
    observer.attack_delta += op_cost - attack
    observer.action_cost_delta += attack - op_cost
    gs.log.append(('royal_fusiliers_swap', side, getattr(observer, 'inst', None),
                   attack, op_cost))
    return {'ok': True, 'attack_before': attack, 'action_cost_before': op_cost,
            'assumption': ASSUMPTION}
