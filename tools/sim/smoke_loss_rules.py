"""失去烟幕观察者：共用事件与逐卡收益。"""

from actions import Mutation
from sources import CARD_TEXT


OBSERVERS = {
    'hirosaki_brigade': ('友方单位失去烟幕时，使其获得 +1+1 和 -1 行动花费。', 1, 1, -1),
    'p1y1_model_11': ('友方单位失去烟幕时，使其获得 +2+2。', 2, 2, 0),
}


class SmokeLossObservers:
    kind = 'smokescreen_lost'
    basis = CARD_TEXT

    def matches(self, gs, event):
        return event.inst is not None and event.side in gs.players

    def apply(self, actions, event):
        gs = actions.gs
        target = event.inst
        if target not in gs.players[event.side].units_on_board():
            return []
        for source in list(gs.players[event.side].units_on_board()):
            row = OBSERVERS.get(source.card_id)
            if row is None or gs.facts.effective_text(source) != row[0]:
                continue
            _, attack, defense, cost = row
            target.attack_delta += attack
            target.defense_delta += defense
            target.action_cost_delta += cost
            actions.mutations.append(Mutation('smokescreen_lost_buff', target,
                                              source=source.inst, attack=attack,
                                              defense=defense, action_cost=cost))
            gs.log.append(('smokescreen_lost_buff', source.inst, target.inst,
                           attack, defense, cost))
        for source_id in gs.smoke_loss_orders[event.side]:
            target.attack_delta += 2
            target.defense_delta += 2
            # 轮 293：`shock_attack` 是「**本回合**」增益 ⇒ 登记 `temporary_buffs`（回合结束回收）。
            target.temporary_buffs.append((gs.turn, 2, 2))
            actions.mutations.append(Mutation('smokescreen_lost_buff', target,
                                              source=source_id, attack=2,
                                              defense=2, action_cost=0))
            gs.log.append(('smokescreen_lost_buff', source_id, target.inst, 2, 2, 0))
        return []
