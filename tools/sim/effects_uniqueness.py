"""**R56：「唯一」遇到并列 ⇒ 不满足**（轮 254，workerC；共享任务 task-3）。

所有者裁定 **R56**（2026-10-20）：「唯一最高/最低」出现**并列**时**不满足"唯一"**
（并列全取算不唯一；也不做"随机取 1 个"或"取最早"）。

三张真实卡（此前编译出的模板把"唯一"条件整段丢掉 ⇒ 会**过度生效**）：

  · `171_infantry_regiment`「若本单位是唯一友方单位，具有 +4 攻击力。」
      → 编译成 `attack_delta(+4)`，**没有**唯一条件 ⇒ 只要在场就 +4（错）。
      判据＝`is_unique_friendly(gs, side, inst)`（该方**场上**单位数恰为 1 且就是它）。
  · `18e_rgiment`「回合结束时，若本单位是本回合唯一部署的单位，使行动花费为 0。」
      → 编译成 `None`。判据＝`is_unique_deployed_this_turn(gs, side, inst)`，
      账本＝`gs.deployed_by_turn`（`Actions.deploy` 的唯一成功写入点，按回合号自键）。
  · `the_dagger_strikes`「压制 1 个单位，若其具有唯一最高的攻击力，将其消灭。」
      → 编译成 `destroy_target`，**没有**唯一条件 ⇒ 任何目标都被消灭（错）。
      判据＝`has_unique_max_attack(gs, side, inst)`／`unique_max_attack(gs, side)`。

## 本模块只提供**判定**（纯函数、只读、不注册模板）

  · `is_unique_friendly(gs, side, inst)` → bool
  · `is_unique_deployed_this_turn(gs, side, inst)` → bool
  · `unique_max_attack(gs, side)` → 攻击力**严格最高**的那个实例；并列/空 ⇒ `None`
  · `has_unique_max_attack(gs, side, inst)` → bool
  · `unique_min_attack(gs, side)`／`has_unique_min_attack(...)`（R56 的对称面；
    **暂无卡接线**，先提供纯函数，避免以后各自另写一份判据）

## 未核实（写进 assumption）

  · 「唯一友方单位」按**场上**单位数判定（手牌/弃牌不计）；
  · 「本回合唯一部署的单位」以 `gs.deployed_by_turn` 为准——只记 `Actions.deploy` 的成功部署，
    由**生成/召唤**上场的单位是否算"部署"未核实（不猜，见 `deployed_this_turn_scope`）；
  · 「唯一最高的攻击力」的比较范围＝**该实例所在的一方**（`unique_max_attack(gs, side)`），
    是否应跨双方比较未核实；比较用**当前**攻击力（含光环/加成后的 `current_stats`）。
"""
from facts import FRONTLINE, SUPPORT

RULING = ('owner_ruling R56（2026-10-20）：「唯一最高/最低」并列 ⇒ 不满足"唯一"'
          '（并列全取算不唯一，不随机取 1、不取最早）')
ASSUMPTION = ('「唯一友方单位」按场上单位数；「本回合唯一部署」读 gs.deployed_by_turn'
              '（Actions.deploy 唯一写入点）；「唯一最高攻击力」在该实例所在方内比较、用当前攻击力；'
              '并列一律 False')
# 部署账本的口径说明（供回执如实记录）
DEPLOYED_SCOPE = ('只有 `Actions.deploy` 的成功部署进账；生成/召唤上场是否算部署未核实（不猜）')


def _units_on_board(gs, side):
    """该方**场上**单位（含前线与支援阵线），按实例名排序。"""
    if gs is None:
        return []
    player = getattr(gs, 'players', {}).get(side)
    if player is None:
        return []
    return sorted([inst for inst in player.units_on_board()
                   if getattr(inst, 'zone', None) in (SUPPORT, FRONTLINE)],
                  key=lambda inst: inst.inst)


def attack_of(gs, inst):
    """当前攻击力（含光环/加成；读 `Instance.current_stats` 的既有口径）。"""
    return int(inst.current_stats(gs.facts, gs)['attack'])


def is_unique_friendly(gs, side, inst):
    """`inst` 是否为该方**唯一的场上单位**（0 个或 ≥2 个都 False）。"""
    if gs is None or inst is None:
        return False
    units = _units_on_board(gs, side)
    return len(units) == 1 and units[0] is inst


def deployed_this_turn(gs, side):
    """本回合该方**部署记录**（`gs.deployed_by_turn[gs.turn]` 里该方的条目）。"""
    if gs is None:
        return []
    ledger = getattr(gs, 'deployed_by_turn', None) or {}
    rows = ledger.get(getattr(gs, 'turn', None)) or []
    return [row for row in rows if row.get('side') == side]


def is_unique_deployed_this_turn(gs, side, inst):
    """`inst` 是否为本回合该方**唯一**部署的单位（并列/0 条/不是它 ⇒ False）。"""
    if gs is None or inst is None:
        return False
    rows = deployed_this_turn(gs, side)
    if len(rows) != 1:
        return False
    return rows[0].get('inst') == getattr(inst, 'inst', None)


def _extreme_attack(gs, side, pick_max=True):
    """严格最高/最低攻击力的实例；空场或**并列** ⇒ `None`（R56）。"""
    units = _units_on_board(gs, side)
    if not units:
        return None
    values = [(attack_of(gs, inst), inst) for inst in units]
    best = (max if pick_max else min)(value for value, _inst in values)
    top = [inst for value, inst in values if value == best]
    if len(top) != 1:
        return None                      # 并列 ⇒ 不满足"唯一"（R56）
    return top[0]


def unique_max_attack(gs, side):
    """该方**唯一**攻击力最高的实例；并列/空场 ⇒ `None`。"""
    return _extreme_attack(gs, side, pick_max=True)


def has_unique_max_attack(gs, side, inst):
    """`inst` 是否具有该方唯一最高的攻击力（并列 ⇒ False）。"""
    if inst is None:
        return False
    return unique_max_attack(gs, side) is inst


def unique_min_attack(gs, side):
    """该方**唯一**攻击力最低的实例；并列/空场 ⇒ `None`（R56 对称面，暂无卡接线）。"""
    return _extreme_attack(gs, side, pick_max=False)


def has_unique_min_attack(gs, side, inst):
    if inst is None:
        return False
    return unique_min_attack(gs, side) is inst


def describe(gs, side):
    """读数（供回执/测试断言）：三方判据的一次性快照。"""
    units = _units_on_board(gs, side)
    return {'side': side, 'unit_count': len(units),
            'attack_values': [{'inst': inst.inst, 'attack': attack_of(gs, inst)}
                              for inst in units],
            'unique_max': (unique_max_attack(gs, side).inst
                           if unique_max_attack(gs, side) is not None else None),
            'unique_min': (unique_min_attack(gs, side).inst
                           if unique_min_attack(gs, side) is not None else None),
            'deployed_this_turn': deployed_this_turn(gs, side),
            'deployed_scope': DEPLOYED_SCOPE, 'ruling': RULING, 'assumption': ASSUMPTION}
