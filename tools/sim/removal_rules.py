"""移除区与延迟返回（依据＝**所有者裁定 R27／R28**，`basis_kind=owner_ruling_official`）。

R27（原话：「1）移除一个单位若无返回的描述，则永不返回；2）同1，来源失去则立即回，返回时加入
支援阵线（最右侧），满了则不加入；3）同2所解释的」）：
  · **无返回描述** ⇒ 永久离场（进移除区，永不返回）；
  · **「直到<来源>失去」** ⇒ 来源一失去**立即返回**；返回位置＝**支援阵线最右侧**；
    **支援阵线满员 ⇒ 不加入**（不排队、不替换）；
  · **「直到回合结束」** 一类 ⇒ 同一位置口径（最右侧支援阵线，满员不加入）。

R28（原话：「相当于一个新的同名字单位，未行动（相当于刚部署/加入，只有有闪击才能动）」）：
  · 返回的是**新建的同名实例**——不保留离场时的伤害／临时增益；
  · 记 `deployed_turn = 当前回合` ⇒ 召唤失调（只有具闪击才能当回合行动，判据见 `movement.py`）。

**满员口径（所有者 2026-10-08 确认，裁定 R30）**：R27 的「满了则不加入」＝**永不回来**——
即使日后支援阵线空出位置也不返回。实现＝把记录标记 `support_full` 并**关闭**（不再重试）。
"""
from facts import SUPPORT  # noqa: E402

REMOVED = 'removed'

RETURN_NEVER = None
RETURN_SOURCE_LOST = 'source_lost'
RETURN_TURN_END = 'turn_end'
# 第 28 轮：牌文自己写明「下个友方回合开始时，将其返回战场／手牌」——**时机来自牌文**；
# 位置与状态口径沿用 R27／R28（最右侧支援阵线；新建同名单位、未行动）。
RETURN_NEXT_FRIENDLY_TURN = 'next_friendly_turn'

DEST_SUPPORT = 'support'
DEST_HAND = 'hand'

BASIS = 'owner_ruling_official R27／R28'


def _gs_of(actions_or_gs):
    """允许传 `Actions` 或 `GameState`（回合开始钩子来自 `GameState.start_turn`）。"""
    return getattr(actions_or_gs, 'gs', actions_or_gs)


class RemovalRecord:
    """一条移除记录：谁被移出、何时能回来、由谁触发回来、回到哪里。"""

    __slots__ = ('inst', 'card_id', 'owner', 'source', 'return_rule', 'removed_turn',
                 'blocked_reason', 'destination')

    def __init__(self, inst, *, source=None, return_rule=RETURN_NEVER, removed_turn=0,
                 destination=DEST_SUPPORT):
        self.inst = inst
        self.card_id = inst.card_id
        self.owner = inst.owner
        self.source = getattr(source, 'inst', None) if source is not None else None
        self.return_rule = return_rule
        self.removed_turn = removed_turn
        self.destination = destination
        self.blocked_reason = None

    def as_dict(self):
        return {'inst': self.inst.inst, 'card_id': self.card_id, 'owner': self.owner,
                'source': self.source, 'return_rule': self.return_rule,
                'removed_turn': self.removed_turn, 'blocked_reason': self.blocked_reason,
                'destination': self.destination, 'basis': BASIS}


def removals(gs):
    """本局的移除区（懒初始化，避免改 `GameState.__init__` 的既有形状）。"""
    if not hasattr(gs, 'removals'):
        gs.removals = []
    return gs.removals


def pending(gs, *, owner=None, rule=None):
    out = [r for r in removals(gs) if r.blocked_reason is None]
    if owner is not None:
        out = [r for r in out if r.owner == owner]
    if rule is not None:
        out = [r for r in out if r.return_rule == rule]
    return out


def is_removed(inst):
    return inst.zone == REMOVED


def _rightmost_free_index(player):
    """支援阵线**最右侧**空位（R27）；满员返回 None。"""
    lane = player.lane(SUPPORT)
    for index in range(len(lane) - 1, -1, -1):
        if lane[index] is None:
            return index
    return None


def remove_unit(actions, inst, *, return_rule=RETURN_NEVER, source=None, reason='remove',
                destination=DEST_SUPPORT):
    """把 `inst` 移出对局（进移除区）。不修改 damage、不派发死亡事件（它不是"被消灭"）。"""
    gs = _gs_of(actions)
    if inst.zone not in (SUPPORT, 'frontline'):
        return {'ok': False, 'reason': '目标不在场上（无法移除）'}
    player = gs.players[inst.owner]
    lane = player.lane(inst.zone)
    if inst not in lane:
        return {'ok': False, 'reason': '目标不在其记录的阵线上'}
    lane[lane.index(inst)] = None
    inst.move_to(REMOVED)
    record = RemovalRecord(inst, source=source, return_rule=return_rule,
                           removed_turn=gs.turn, destination=destination)
    removals(gs).append(record)
    try:
        from actions import Mutation
        actions.mutations.append(Mutation('removed', inst, reason=reason,
                                          return_rule=return_rule))
    except Exception:                                          # noqa: BLE001
        pass
    gs.log.append(('removed', inst.owner, inst.inst, reason, return_rule))
    return {'ok': True, 'removed': inst.inst, 'card_id': inst.card_id,
            'return_rule': return_rule, 'destination': destination, 'basis': BASIS,
            'record': record.as_dict()}


def return_removed(actions, record, *, reason='return'):
    """按 R27／R28 让一条移除记录返回。

    目的地：`support`（默认）⇒ **支援阵线最右侧**，满员则**不加入**（R27＋R30：永不回来）；
    `hand` ⇒ 回手牌（牌文自己写明「返回手牌」的形态，不受阵线容量约束）。
    返回的永远是**新建同名实例**，且记 `deployed_turn`＝当前回合（R28：未行动）。
    """
    gs = _gs_of(actions)
    player = gs.players[record.owner]
    if record.destination == DEST_HAND:
        fresh = gs.new_instance(record.card_id, record.owner, zone='hand')
        player.hand.append(fresh)
        removals(gs).remove(record)
        gs.log.append(('returned_hand', record.owner, fresh.inst, record.card_id, reason))
        return {'ok': True, 'returned': fresh.inst, 'card_id': record.card_id,
                'destination': DEST_HAND, 'fresh_instance': True, 'basis': BASIS}
    index = _rightmost_free_index(player)
    if index is None:
        # R27＋R30（所有者确认）：满了则不加入，且**永不回来** ⇒ 关闭记录，不再重试。
        record.blocked_reason = 'support_full'
        gs.log.append(('return_blocked', record.owner, record.inst.inst, 'support_full',
                       reason))
        return {'ok': False, 'reason': '支援阵线满员，不加入（永不回来）',
                'card_id': record.card_id, 'basis': BASIS}
    fresh = gs.new_instance(record.card_id, record.owner, zone=SUPPORT)
    if player.place(fresh, SUPPORT, index) is None:
        raise AssertionError('最右侧空位应可放置（内部不一致）')
    fresh.deployed_turn = gs.turn          # R28：未行动（只有闪击可动）
    removals(gs).remove(record)
    gs.log.append(('returned', record.owner, fresh.inst, record.card_id, index, reason))
    return {'ok': True, 'returned': fresh.inst, 'card_id': record.card_id, 'index': index,
            'deployed_turn': fresh.deployed_turn, 'fresh_instance': True,
            'basis': BASIS}


def on_source_lost(actions, source_inst):
    """来源失去时触发（R27 第 2 条）：立即返回所有等待该来源的记录。"""
    gs = _gs_of(actions)
    out = []
    for record in list(removals(gs)):
        if record.blocked_reason is None and record.return_rule == RETURN_SOURCE_LOST \
                and record.source == source_inst.inst:
            out.append(return_removed(actions, record, reason='source_lost'))
    return out


def on_turn_end(actions, side):
    """回合结束时触发（R27 第 3 条）：返回该方「直到回合结束」的记录。"""
    gs = _gs_of(actions)
    out = []
    for record in list(removals(gs)):
        if record.blocked_reason is None and record.return_rule == RETURN_TURN_END \
                and record.owner == side:
            out.append(return_removed(actions, record, reason='turn_end'))
    return out


def on_turn_start(actions_or_gs, side):
    """回合开始时触发：返回该方「下个友方回合开始时」的记录（时机来自牌文本身）。

    由 `GameState.start_turn` 调用；位置与状态口径沿用 R27／R28。
    """
    gs = _gs_of(actions_or_gs)
    out = []
    for record in list(removals(gs)):
        if record.blocked_reason is None \
                and record.return_rule == RETURN_NEXT_FRIENDLY_TURN \
                and record.owner == side:
            out.append(return_removed(actions_or_gs, record, reason='next_friendly_turn'))
    return out
