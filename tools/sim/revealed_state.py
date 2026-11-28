"""**明牌状态**（ITEM-0091，goal 轮 163；依据所有者裁定 R42「明牌按状态建模」）。

「明牌」＝**手牌中身份已知（对对手可见）的牌**。既有 `randomness.visible_hand` 只是"情报可见性模型"
（按 intel 数推演可见张数），**没有持久账本**；本层补一个**实例级明牌集合**：

  · `gs.revealed_cards`：被公开（揭示）的**实例 id** 集合；
  · `reveal(gs, inst)` / `is_revealed(gs, inst)` / `revealed_in_hand(gs, side)` / `count(gs, side)`；
  · 语义（写进 ASSUMPTION）：揭示后**持续到该实例离开手牌**（查询时按 `zone == 'hand'` 过滤），
    无到期依据；与 `visible_hand` 的分工：本层是"哪些牌已公开"的事实账本，`visible_hand` 是"情报带来的可见性"推演。
"""
HAND = 'hand'

ASSUMPTION = ('明牌按实例集合建模：揭示后持续到离开手牌（查询时按 zone==hand 过滤）；'
              '不覆盖"情报可见性"（那是 randomness.visible_hand 的推演）')


def reveal(gs, inst):
    """把该实例标记为明牌；返回是否为新增。"""
    if inst is None:
        return False
    store = getattr(gs, 'revealed_cards', None)
    if store is None:
        store = set()
        gs.revealed_cards = store
    key = getattr(inst, 'inst', inst)
    before = key in store
    store.add(key)
    gs.log.append(('reveal_card', getattr(inst, 'owner', None), key, not before))
    return not before


def unreveal(gs, inst):
    store = getattr(gs, 'revealed_cards', None) or set()
    store.discard(getattr(inst, 'inst', inst))
    return True


def is_revealed(gs, inst):
    """R47：明牌只对**手牌中的实例**成立；离开手牌（含放回卡组顶）即不再明牌。"""
    if inst is None:
        return False
    if getattr(inst, 'zone', None) != HAND:
        return False
    store = getattr(gs, 'revealed_cards', None) or set()
    return getattr(inst, 'inst', inst) in store


def to_deck_top(gs, inst):
    """R47：把**手牌**放回其所有者卡组顶——同时清除明牌状态（唯一写点）。

    返回是否成功；不在手牌/无所有者时零改动拒绝。
    """
    if inst is None:
        return False
    player = gs.players.get(getattr(inst, 'owner', None))
    if player is None or getattr(inst, 'zone', None) != HAND:
        return False
    try:
        player.hand.remove(inst)
    except ValueError:
        return False
    unreveal(gs, inst)
    player.deck.insert(0, inst)
    inst.move_to('deck')
    gs.log.append(('returned_to_deck_top', inst.owner, inst.inst))
    return True


def revealed_in_hand(gs, side):
    """该方**手牌中**已公开的实例列表（按手牌顺序，稳定）。"""
    player = gs.players.get(side)
    if player is None:
        return []
    out = []
    for inst in player.hand:
        if getattr(inst, 'zone', None) != HAND:
            continue
        if is_revealed(gs, inst):
            out.append(inst)
    return out


def count(gs, side):
    """该方明牌数量。"""
    return len(revealed_in_hand(gs, side))
