"""**带时限的限制通道**（goal 轮 68，`km_admiral_hipper`）。

牌文形状：「下个敌方回合开始时，敌方无法增加指挥点槽或抽牌。」——限制**有明确时限**：
从**下个敌方回合开始**生效，到该敌方回合结束为止。本层建立可复用的账本：

  · `plan(text)` 识别该从句 ⇒ `{'no_slot_gain': bool, 'no_draw': bool}`；
  · `add(actions, owner_side, flags)` 登记到 `gs.timed_restrictions`（目标＝对手）；
  · `active(gs, side, flag)` 判定某一方此刻是否被限（执行侧由 `draw`／`grant_cp_slot` 调用）；
  · `resolve_turn_end(actions, side)` 在目标方回合结束时**到期清除**（不泄漏到更后面的回合）。

未核实（写进 assumption）：同时多条限制的合并（本实现按"任一命中即受限"）、
以及"限制生效期间被限方若再次尝试"是否需要额外提示（本实现：执行侧返回 ok=False 并记日志）。
"""
import re

ASSUMPTION = ('生效窗口＝**登记回合之后的那个目标方回合**，在其回合结束时到期；'
              '多条限制按"任一命中即受限"合并；被限动作在执行侧返回 ok=False 并记日志')

CLAUSE_RE = re.compile(
    r'^(?:(?:移至前线|进入前线|部署|亡计|钳击|揭示)时?[，,]\s*)?'
    r'(?:下个)?(?:敌方|友方)回合开始时[，,]\s*(?:敌方|友方)无法'
    r'(?P<what>(?:增加指挥点槽(?:或抽牌)?|抽牌))。?$')


def plan(text):
    """从句 → `{'no_slot_gain': bool, 'no_draw': bool}`；不在原文里（逐句、句尾形状）则返回 None。"""
    if not text:
        return None
    for sentence in [s.strip() for s in text.split('。') if s.strip()]:
        match = CLAUSE_RE.match(sentence + '。')
        if match is None:
            continue
        what = match.group('what')
        return {'no_slot_gain': '指挥点槽' in what, 'no_draw': '抽牌' in what}
    return None


def add(actions, owner_side, flags):
    """登记限制：作用于 `owner_side` 的**对手**，窗口＝登记回合之后的那一个对手回合。"""
    gs = actions.gs
    target = 'opp' if owner_side == 'self' else 'self'
    store = getattr(gs, 'timed_restrictions', None)
    if store is None:
        store = []
        gs.timed_restrictions = store
    entry = {'target_side': target, 'owner_side': owner_side,
             'no_slot_gain': bool(flags.get('no_slot_gain')),
             'no_draw': bool(flags.get('no_draw')),
             'scheduled_turn': gs.turn, 'assumption': ASSUMPTION}
    # 轮 178：任意限制标志（`no_orders`／`no_ground_attack` 等）按通用字典存；
    # `active(gs, side, flag)` 只按键判定，新标志无需改求值函数。
    for key, value in (flags or {}).items():
        entry.setdefault(key, bool(value))
    store.append(entry)
    gs.log.append(('timed_restriction_added', target, flags.get('no_slot_gain'),
                   flags.get('no_draw'), gs.turn))
    return entry


def add_to(actions, target_side, flags, amounts=None):
    """登记限制到**指定目标方**（`add()` 固定给对手；本函数供「下个友方回合」型自限）。

    轮 205：`raid`「敌方手牌具有 +2 花费」需要**数值型** flag ⇒ `amounts` 存数值，
    布尔 flag 仍走 `flags`（消费侧用 `active()` + `amount()` 组合）。
    """
    gs = actions.gs
    store = getattr(gs, 'timed_restrictions', None)
    if store is None:
        store = []
        gs.timed_restrictions = store
    entry = {'target_side': target_side, 'owner_side': target_side,
             'scheduled_turn': gs.turn, 'amounts': dict(amounts or {}),
             'assumption': ASSUMPTION}
    for key, value in (flags or {}).items():
        entry.setdefault(key, bool(value))
    store.append(entry)
    gs.log.append(('timed_restriction_added', target_side, None, None, gs.turn))
    return entry


def amount(gs, side, key):
    """`side` 此刻生效的**数值型** flag（多条目取最大值；无则 0）。"""
    total = 0
    for entry in (getattr(gs, 'timed_restrictions', None) or []):
        if entry.get(key) and _in_window(gs, entry, side):
            total = max(total, int((entry.get('amounts') or {}).get(key, 0)))
    return total


def _in_window(gs, entry, side):
    """生效窗口：目标是 `side`，且当前回合严格晚于登记回合（＝"下个"目标方回合）。"""
    return entry['target_side'] == side and gs.turn > entry['scheduled_turn']


def active(gs, side, flag):
    """`side` 此刻是否被 `flag`（`no_slot_gain`／`no_draw`）限制。"""
    for entry in (getattr(gs, 'timed_restrictions', None) or []):
        if entry.get(flag) and _in_window(gs, entry, side):
            return True
    return False


def resolve_turn_end(actions, side):
    """目标方回合结束时**到期清除**；返回被清除的条目（供回执/日志）。"""
    gs = actions.gs
    store = getattr(gs, 'timed_restrictions', None)
    if not store:
        return []
    expired = [e for e in store if _in_window(gs, e, side)]
    if expired:
        gs.timed_restrictions = [e for e in store if e not in expired]
        gs.log.append(('timed_restriction_expired', side, len(expired)))
    return expired
