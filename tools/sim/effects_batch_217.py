r"""**轮 217 批：`kurume_regiment` 亡计结束回合**（ITEM-0091）。

牌文：「亡计：结束回合。」

实现口径（嵌套安全）：
  · 死亡结算途中**不直接**调用 `TurnFlow.end`（会把外层的死亡批次/事件队列搞乱）；
  · 改为写 `gs.pending_end_turn = side`，由 `Actions.drain_events` 在**外层队列排空后**消费
    （`pending_end_turn_consuming` 防重入）；非死亡路径（无批次）则立即结束回合；
  · 假设（写入回执）：官方"结束回合"的结算顺序（死亡批次内 vs 批次后）未核实；
    采用"当前效果批次结算完再结束回合"，与既有 `effects_batch_182`（指令路径直接 end）区分。
"""
import re

from effect_registry import declare_combined, declare_priority, pattern

declare_combined(('deathrattle_end_turn',))
declare_priority(('deathrattle_end_turn',))

END_TURN_RE = re.compile(r'^(?:亡计 *[：:] *)?结束回合 *。?$')

ASSUMPTION = ('亡计「结束回合」在死亡批次内**排队**（`gs.pending_end_turn`），由外层事件队列排空后消费；'
              '非死亡路径立即结束回合；官方结算顺序未核实')


@pattern('deathrattle_end_turn')
def _deathrattle_end_turn(actions, side, text, card_id):
    if END_TURN_RE.match((text or '').replace('\r', ' ').strip()) is None:
        return None

    def run(actions_, side_, target=None, **_ignored):
        gs = actions_.gs
        if getattr(gs, 'death_batch_open', False) or getattr(gs, 'death_batch_depth', 0):
            gs.pending_end_turn = side_
            gs.log.append(('deathrattle_end_turn_queued', side_))
            return {'ok': True, 'queued': True, 'assumption': ASSUMPTION}
        if getattr(gs, 'pending_end_turn_consuming', False):
            gs.pending_end_turn = side_
            return {'ok': True, 'queued': True, 'reason': '消费中，继续排队', 'assumption': ASSUMPTION}
        import turn_flow
        turn_flow.TurnFlow(gs, actions_).end(side_)
        gs.log.append(('deathrattle_end_turn_now', side_))
        return {'ok': True, 'queued': False, 'assumption': ASSUMPTION}

    return {'name': 'deathrattle_end_turn', 'run': run,
            'requires_target': False, 'assumption': ASSUMPTION}
