"""R46 基础设施：**构筑之外＝本局初始卡组 39 张以外**（所有者原文：「给39张牌打个标记，除了这39张牌以外的都是构筑之外」）。

口径（assumption，来自 R46）：
  · 开局时把**双方初始卡组**的卡号记成多重集/列表快照（`gs.initial_deck_ids`）；
  · `is_outside_deck(gs, card_id)` = 该卡号**不在**本方初始卡组快照里；快照缺失 ⇒ 返回 None（fail-closed，不猜）。
"""


def mark_initial_deck(gs, side, deck_ids):
    """在开局（或补记）时登记该方初始卡组卡号序列。"""
    store = getattr(gs, 'initial_deck_ids', None)
    if store is None:
        store = {}
        gs.initial_deck_ids = store
    store[side] = list(deck_ids)
    return store[side]


def initial_deck(gs, side):
    return (getattr(gs, 'initial_deck_ids', None) or {}).get(side)


def is_outside_deck(gs, side, card_id):
    """该卡号是否属于「构筑之外」。快照缺失 ⇒ None（无法判定，调用方应 fail-closed）。"""
    deck = initial_deck(gs, side)
    if deck is None:
        return None
    return card_id not in deck


def is_outside_instance(gs, inst):
    """实例版判据：按实例 owner 的初始卡组判定。"""
    if inst is None:
        return None
    return is_outside_deck(gs, getattr(inst, 'owner', None), getattr(inst, 'card_id', None))
