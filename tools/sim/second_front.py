"""第二战线的可执行实现：移除 1 个德国陆军 → 下个敌方回合结束时返回并复制（1→2）。

要点（所有者 2026-10-06 确认）：
- **"返回并复制"不算部署** → 不触发部署类效果（虎王的部署回蓝）；
- 结果是**两张**在场（返回 1 ＋ 复制 1）；
- OTK 发生在**复制回来的那个回合**：那个回合场上有 2 张虎王，行动回蓝翻倍、行动费被压低。
"""
from actions import CANNOT_RETREAT, Actions, Event, Mutation
from facts import HAND, SUPPORT

from sources import CARD_TEXT, OWNER, Sourced, Undecidable
from turns import TurnEngine

SECOND_FRONT_CARD = 'second_front'
SECOND_FRONT_TEXT = '移除 1 个德国陆军'
RETURN_COPY_TEXT = '将其返回并复制'

SOURCE_SECOND_FRONT = Sourced(
    '移除 1 个德国陆军；下个敌方回合结束时，将其返回并复制（1 张 → 2 张，且**不算部署**）',
    OWNER, '所有者 2026-10-06 确认：「A对」（1→2）；「他无法触发部署的回蓝」')


class SecondFront:
    """第二战线：把一个德国陆军移出战场，并在下个敌方回合结束时返回＋复制。"""

    def __init__(self, actions, turns):
        self.actions = actions
        self.turns = turns
        self.removed = []          # [{'card_id','side','scheduled'}]

    def resolve(self, side, target_inst):
        """施放第二战线：target_inst 必须是场上的德国陆军。"""
        gs = self.actions.gs
        card = gs.facts.get(target_inst.card_id)
        if card['type'] not in ('infantry', 'tank', 'artillery'):
            raise Undecidable('第二战线只能移除"德国陆军"（步兵／坦克／炮兵）', 'missing:german-army')
        if card['faction'] != 'Germany':
            raise Undecidable('第二战线的目标必须是德国单位', 'missing:german-army')
        player = gs.players[side]
        player.remove_from_board(target_inst)
        target_inst.move_to(HAND)   # 暂存"被移除"状态；返回时再放回场上
        self.actions.mutations.append(Mutation('second_front_remove', target_inst,
                                               card_id=target_inst.card_id))
        gs.log.append(('second_front_remove', side, target_inst.inst))

        card_id = target_inst.card_id

        def _return_and_copy():
            """下个敌方回合结束时结算：返回 1 张 ＋ 复制 1 张，**不走 deploy 事件**。"""
            player_local = gs.players[side]
            returned = target_inst
            # TurnEngine.advance先加回合号；当前真正结束的是上一回合。
            returned.expire_temporary_buffs(gs.turn - 1)
            returned.expire_pin(gs.turn - 1)
            if returned.immunity_until is not None and returned.immunity_until <= gs.turn - 1:
                returned.immunity_until = None
            if player_local.place(returned, SUPPORT) is None:
                returned.move_to(HAND)
            # 复制体归属：**返回给原拥有者**（官方"控制不改变所有者"）
            copy = gs.new_instance(card_id, returned.owner, HAND)
            copy_owner = returned.owner
            placed = player_local.place(copy, SUPPORT)
            if placed is None:
                player_local.hand.append(copy)
            self.actions.mutations.append(Mutation('second_front_return_copy', returned,
                                                   card_id=card_id, copy=copy.inst,
                                                   copy_placed=placed is not None))
            gs.log.append(('second_front_return_copy', side, returned.inst, copy.inst))
            # 明确记录：这是"效果进场"，不触发部署类效果（所有者口径）
            return {'returned': returned.inst, 'copy': copy.inst,
                    'copy_owner': returned.owner, 'deploy_triggered': False,
                    'note': '效果进场不触发部署类效果（所有者 2026-10-06）'}

        scheduled = self.turns.schedule(2, 'end', _return_and_copy,
                                        '第二战线：返回并复制 %s' % card_id)
        self.removed.append({'card_id': card_id, 'side': side, 'scheduled': scheduled})
        return {'ok': True, 'removed': target_inst.inst, 'card_id': card_id,
                'fire_turn': scheduled.fire_turn, 'source': SOURCE_SECOND_FRONT.as_dict(),
                'note': '下个敌方回合结束时返回并复制（1 张 → 2 张），且不算部署'}
