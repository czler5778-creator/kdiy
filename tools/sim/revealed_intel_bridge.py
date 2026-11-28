"""**情报 → 明牌账本**（ITEM-0091，goal 轮 167 建、轮 168 按所有者裁定 **R44** 改写）。

所有者裁定 R44（2026-10-18 原文）：
  「a。情报可以叠加，取合计，情报1+情报2=情报3，随机看3张未看见的敌方手牌，标记为明牌
    b.带有明牌的卡使用即为使用明牌」

⇒ 本层实现（取代轮 167 的"按手牌前 N 张"位置推演）：
  · 情报值＝该方**场上单位 `intelN` 合计**（情报可叠加）；
  · 每回合（每个"看牌方"）最多补一次：随机取**尚未看见**的 N 张敌方手牌，**写入明牌账本**（`revealed_state`，持久）；
  · 因此"明牌"是**持久标记**：带标记的牌被使用即算"使用明牌"（R44b），`lysander_pl` 观察者据此判定。
  · 补牌时机口径（ASSUMPTION）：在每个需要读取明牌状态的入口**惰性补一次/回合**（`gs.intel_synced` 记录），
    未核实官方是"回合开始"还是"情报获得时"；随机源用 `gs.effect_rng`（同种子可复现）。
"""
from randomness import Rng, intel_count

import revealed_state

ASSUMPTION = ('情报可叠加（合计）；每回合每个看牌方**随机**补看 N 张**未看见**的敌方手牌并**标记为明牌**；'
              '补看时机为"读取明牌状态时惰性补一次/回合"（官方确切时机未核实）；'
              '带明牌标记的牌被使用即算使用明牌（R44b）')


def _rng(gs):
    rng = getattr(gs, 'effect_rng', None)
    if rng is None:
        rng = Rng(0)
        gs.effect_rng = rng
    return rng


def intel_value(gs, viewer_side):
    """该方场上单位的**情报合计**（R44a：可叠加）。"""
    player = gs.players.get(viewer_side)
    if player is None:
        return 0
    total = 0
    for inst in player.units_on_board():
        total += intel_count(gs.facts, inst)
    return total


def _synced(gs, viewer_side):
    store = getattr(gs, 'intel_synced', None)
    if store is None:
        store = {}
        gs.intel_synced = store
    return store.get((gs.turn, viewer_side)) is not None


def sync_intel(gs, viewer_side, actions=None):
    """按 R44a 补看：每回合最多一次，随机取未看见的 N 张敌方手牌标记为明牌。返回本次新标记数。

    轮 209（所有者裁定 A＋补充）：「情报溢出」＝ Intel 揭示数**超过敌方尚未明牌卡数**的余量，
    补看后若溢出>0，由 `effects_batch_209.apply_overflow` 对每个「每溢出 1 情报…」来源结算伤害。
    """
    store = getattr(gs, 'intel_synced', None)
    if store is None:
        store = {}
        gs.intel_synced = store
    key = (gs.turn, viewer_side)
    if key in store:
        return 0
    value = intel_value(gs, viewer_side)
    enemy = 'opp' if viewer_side == 'self' else 'self'
    player = gs.players.get(enemy)
    if player is None or value <= 0:
        store[key] = 0
        return 0
    unseen = [inst for inst in player.hand if not revealed_state.is_revealed(gs, inst)]
    picked = _rng(gs).pick(unseen, min(value, len(unseen)))
    for inst in picked:
        revealed_state.reveal(gs, inst)
    store[key] = len(picked)
    gs.log.append(('intel_reveal', viewer_side, value, [inst.inst for inst in picked]))
    overflow = max(0, value - len(unseen))
    if overflow:
        store[key] = {'revealed': len(picked), 'overflow': overflow}
        try:
            import effects_batch_209 as _b209
            _b209.apply_overflow(gs, viewer_side, overflow, actions=actions)
        except Exception:                            # noqa: BLE001
            pass
    else:
        store[key] = len(picked)
    return len(picked)


def revealed_in_hand(gs, side):
    """`side` 手牌中的明牌（先按需补看 R44）。"""
    other = 'opp' if side == 'self' else 'self'
    sync_intel(gs, other)
    return revealed_state.revealed_in_hand(gs, side)


def count(gs, side):
    """`side` 手牌中的明牌数。"""
    return len(revealed_in_hand(gs, side))


def was_revealed_when_played(gs, side, played):
    """R44b：**带明牌标记的牌被使用即算"使用明牌"**（账本判定，与出牌后位置无关）。"""
    return revealed_state.is_revealed(gs, played)
