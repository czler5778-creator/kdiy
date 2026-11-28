# -*- coding: utf-8 -*-
"""轮 333（Lead）：`34th_guards`「若在手中，每次友方总部受到友方伤害时，获得 -2 花费。」

生产点：`effect_lang._damage_own_hq`（自伤型代价）结算后 → 通知该方**手牌**里的 34th_guards。
assumption：「受到友方伤害」＝该方自己对自己总部造成的伤害（自伤型代价）；每次事件 -2 花费（可叠加），
只在手牌里生效；离开手牌后不再触发。
"""
TEXT = '若在手中，每次友方总部受到友方伤害时，获得 -2 花费。'
ASSUMPTION = ('「友方总部受到友方伤害」按自伤型代价（damage_own_hq）口径；每次事件 -2 花费可叠加；'
              '只在手牌生效；不重复读 CardFacts（卡号直判）。')


def on_friendly_hq_damage(actions, side, amount):
    """该方总部受到友方伤害后，手牌里的 `34th_guards` 各 -2 花费。"""
    gs = actions.gs
    player = gs.players.get(side)
    if player is None or not amount:
        return None
    hits = [inst for inst in player.hand if inst.card_id == '34th_guards']
    if not hits:
        return None
    for inst in hits:
        inst.cost_delta -= 2
    gs.log.append(('34th_guards_cost_down', side, [inst.inst for inst in hits], amount))
    return {'ok': True, 'side': side, 'amount': amount,
            'instances': [inst.inst for inst in hits], 'assumption': ASSUMPTION}
