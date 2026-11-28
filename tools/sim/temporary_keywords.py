"""**临时词条账本**（ITEM-0091，goal 轮 170；W-08 的一部分；依据 R42「奋战＝fury」）。

现状：`granted_keywords` 永久有效，只有 `inhibit` 会清空——"直到回合结束"的**词条**没有到期机制
（`effects_trigger_timing_batch` 里 `hudson_mk_iii` 被记为"缺到期账本"）。

本层：`inst.temporary_keywords = [(turn, keyword), ...]`，与既有 `temporary_buffs`（`(turn, atk, def)`）**同口径**：
  · 授予时同时写 `granted_keywords`（使所有既有读取方立即生效，无需改读取点）；
  · 到期由 `Instance.expire_temporary_buffs(turn)` **同一处**回收（turn_flow 的回合切换已经调用它），
    回收时把该词条从 `granted_keywords` 移除；
  · 因此不需要在热文件 `turn_flow` 新增调用点。

ASSUMPTION：「直到回合结束」＝本次回合结束时到期（`turn` 记为授予时的 `gs.turn`，`<= turn` 即回收）。
"""

ASSUMPTION = ('临时词条与 temporary_buffs 同口径：记 (授予回合, keyword)，回合切换时经 expire_temporary_buffs 回收；'
              '「直到回合结束」＝本回合结束时到期')


def grant(gs, inst, keyword):
    """授予临时词条（同时写 granted_keywords 使既有读取方立即生效）。"""
    if inst is None or not keyword:
        return False
    store = getattr(inst, 'temporary_keywords', None)
    if store is None:
        store = []
        inst.temporary_keywords = store
    store.append((gs.turn, keyword))
    granted = getattr(inst, 'granted_keywords', None)
    if granted is None:
        granted = set()
        inst.granted_keywords = granted
    granted.add(keyword)
    gs.log.append(('temporary_keyword', getattr(inst, 'inst', None), keyword, gs.turn))
    return True


def expire(inst, turn):
    """回收 `<= turn` 的临时词条；返回是否有回收。由 `expire_temporary_buffs` 调用。"""
    store = getattr(inst, 'temporary_keywords', None) or []
    expired = [entry for entry in store if entry[0] <= turn]
    if not expired:
        return False
    granted = getattr(inst, 'granted_keywords', None)
    if granted is not None:
        for _turn, keyword in expired:
            granted.discard(keyword)
    inst.temporary_keywords = [entry for entry in store if entry[0] > turn]
    return True


def active(inst):
    """当前仍挂着的临时词条列表（到期由回合切换回收 ⇒ 这里不再按回合过滤）。"""
    return list(getattr(inst, 'temporary_keywords', None) or [])
