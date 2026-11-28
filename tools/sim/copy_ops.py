"""「复制」原语：把一个**已存在的实例**复制到手牌／相邻格（ITEM-0091，2026-10-16；goal 第 3 批）。

背景：卡池里「将 X 的复制加入手牌／相邻处」的写法此前没有共用原语（只有反制 `rescue_mission`
在 `actions.py` 里就地写过一份"两张复制入手"）。本模块把这段逻辑收成**唯一写点**：

  · `copy_to_hand(gs, card_id, side, ...)`：手牌上限按 `facts.HAND_LIMIT`（官方 9）判定，
    超出则**不复制**并如实报 `shortfall`（不静默丢弃）；
  · `copy_to_adjacent(gs, source_inst, ...)`：落点复用 `spawn_ops.adjacent_free_index`
    （相邻口径的唯一来源＝`position_rules`，所有者裁定 R11），没有相邻空格则拒绝、零改动；
  · `dead_this_turn(gs, side=None, faction=None, turn=None)`：**本回合被消灭**的单位（读取
    `gs.dead_by_turn`，写入点是 `damage.py` 的销毁处）——按回合号自键，不需要"回合开始清零"。

所有写点都留 `gs.log` 记录（`copy_to_hand` / `copy_to_adjacent`），便于逐批核对。
"""
from __future__ import annotations

from actions import Mutation
from facts import HAND, HAND_LIMIT


def dead_this_turn(gs, side=None, faction=None, turn=None):
    """本回合被消灭的记录（[{owner, card_id, inst}]），可按方／阵营过滤。"""
    store = getattr(gs, 'dead_by_turn', None) or {}
    rows = list(store.get(turn if turn is not None else gs.turn) or [])
    out = []
    for row in rows:
        if side is not None and row.get('owner') != side:
            continue
        if faction is not None and gs.facts.get(row['card_id'])['faction'] != faction:
            continue
        out.append(row)
    return out


def copy_to_hand(gs, card_id, side, mutations=None, reason='copy'):
    """把 `card_id` 的一张复制加入 `side` 的手牌（含上限判定与日志）。"""
    owner = gs.players[side]
    limit = HAND_LIMIT.value if hasattr(HAND_LIMIT, 'value') else 9
    if len(owner.hand) >= limit:
        gs.log.append(('copy_to_hand', side, card_id, [], 1))
        return {'made': [], 'shortfall': 1, 'reason': '手牌已达上限 %d' % limit}
    copy = gs.new_instance(card_id, side, HAND)
    owner.hand.append(copy)
    if mutations is not None:
        mutations.append(Mutation('copy_to_hand', copy, source=reason))
    gs.log.append(('copy_to_hand', side, card_id, [copy.inst], 0))
    return {'made': [copy.inst], 'shortfall': 0, 'instance': copy.inst}


def copy_to_adjacent(gs, source_inst, mutations=None, reason='copy'):
    """把 `source_inst` 的一张复制放到它的**相邻空格**（无空格即拒绝、零改动）。"""
    import spawn_ops
    if source_inst is None:
        return {'ok': False, 'reason': '缺少来源实例'}
    index = spawn_ops.adjacent_free_index(gs, source_inst)
    if index is None:
        return {'ok': False, 'reason': '相邻没有空格'}
    owner = gs.players[source_inst.owner]
    copy = gs.new_instance(source_inst.card_id, source_inst.owner, source_inst.zone)
    placed = owner.place(copy, source_inst.zone, index)
    if placed is None:
        return {'ok': False, 'reason': '相邻格写入失败'}
    if mutations is not None:
        mutations.append(Mutation('copy_to_adjacent', copy, source=reason, index=index))
    gs.log.append(('copy_to_adjacent', source_inst.owner, source_inst.card_id, [copy.inst], index))
    return {'ok': True, 'instance': copy.inst, 'index': index, 'zone': source_inst.zone}
