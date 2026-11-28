# -*- coding: utf-8 -*-
"""**抽牌触发族**（共享任务 task-21；轮 276）。

四张卡各一个入口，Lead 按名挂钩：

  | 卡号 | 牌文 | 入口 |
  | ---- | ---- | ---- |
  | `m3a3_honey` | 友方抽 1 张牌时，使友方总部获得 +1 防御力。 | `on_friendly_draw(actions, side)` |
  | `one_roof` | 抽 2 张牌。若本局对战友方失去的指挥点槽数不小于 2，获得 4 个指挥点。 | `run_one_roof(actions, side)` |
  | `stiff_upper_lip` | 抽 1 张牌。若有友方守护单位，额外抽 1 张牌。 | `run_stiff_upper_lip(actions, side)` |
  | `synthetic_oil` | 下个回合开始时，获得 10 个指挥点并抽 1 张牌。 | `run_synthetic_oil(actions, side)` ＋ `on_friendly_turn_begin(actions, side)` |

本层另提供（`one_roof` 的账本入口，也给 Lead 接槽损失消费点用）：

  · `record_slot_loss(actions, side, count=1)` — 累计"本局该方失去的指挥点槽数"；
  · `lost_slots(gs, side)` — 读账本（**先读既有字段**，没有才读本层账本）。

## 纪律（前几批的教训）

  1. **每个入口自己判定本体/在场**：观察者（`m3a3_honey`）必须在本方场上**真实格位**且该卡本体；
     `side` 必须存在；`gs` 必须有。不满足 ⇒ `None`（观察者类）或 `{'ok': False, 'reason': ...}`
     （结算类），**零改动**、不写 log。
  2. 命中才动状态 + 写**一行** `('draw_trigger_family', …)`。
  3. **抽牌一律走 `actions.deck.draw(side, n, actions=actions)`**（含疲劳/溢出/洗切回执）；
     没有 deck 对象时才退化为手动搬牌（测试夹具都有 deck）。
  4. **「获得 N 个指挥点」写 `player.command_points`**（不是 `player.slots`！两者是不同资源，
     `effects_cp_slot_loss` 的 docstring 已裁定）。
  5. `synthetic_oil` 的「下个回合开始」＝**登记待办**，由 `on_friendly_turn_begin` 在
     **严格更晚的 `gs.turn`** 结算一次（结算后从待办移除 ⇒ 幂等）；不猜"回合编号"的具体语义。
  6. 不 play 牌、不改共享文件。

## assumption（未核实，写清楚不装已核实）

  · `m3a3_honey`：**每次**友方抽牌事件各触发一次（多份本体各自触发）；总部 +1 防御力复用既有
    `hq_defense` 模板口径（含「双方总部无法获得防御力」静态拦截 ⇒ 被拦时回执 `ok=False` 且总部零改动）；
  · `one_roof` 的「本局对战友方失去的指挥点槽数」：仓库里**没有**现成的累计账本（只有
    `effects_cp_slot_loss` 局部 `lost` 变量与触发钩子），因此本层自带账本
    `gs.draw_trigger_family_lost_slots = {side: n}`，由 `record_slot_loss` 写入；
    读取时**优先**看既有可能的字段（`gs.slots_lost` / `gs.lost_slots` / `player.slots_lost`，
    将来若有人加了账本可直接接），都没有才用本层账本（回执里 `lost_slots_source` 标明来源）；
    「本局」＝整局累计（不按回合清零）；
  · `stiff_upper_lip` 的「守护」＝既有 `combat_keywords.has_keyword(facts, inst, 'guard')` 口径
    （卡面自带 ∪ 效果临时获得）；只数**场上友方单位**（指令本身不算）；
  · `synthetic_oil`：「下个回合开始」按 `armed_turn < gs.turn` 判定；登记的待办可多份（打几张登记几条）；
    结算顺序＝先 +10 指挥点再抽 1；**Lead 必须在 `start_turn` 重置 `command_points` 之后**调用
    `on_friendly_turn_begin`，否则 +10 会被回合开始的 CP 重置冲掉。
"""
import combat_keywords
import effect_lang as _effect_lang
from facts import FRONTLINE, ON_BOARD, SUPPORT

CARD_HONEY = 'm3a3_honey'
CARD_ONE_ROOF = 'one_roof'
CARD_STIFF = 'stiff_upper_lip'
CARD_OIL = 'synthetic_oil'

LOG_KIND = 'draw_trigger_family'
LOST_SLOTS_ATTR = 'draw_trigger_family_lost_slots'     # 本层账本（gs 上）
PENDING_ATTR = 'draw_trigger_family_pending'           # synthetic_oil 待办（gs 上）
ONE_ROOF_SLOT_THRESHOLD = 2
ONE_ROOF_CP = 4
OIL_CP = 10
OIL_DRAW = 1

# 将来若共享层加了账本，这两个名字会被优先读取（见 `lost_slots`）
EXTERNAL_LEDGER_ATTRS = ('slots_lost', 'lost_slots', 'cp_slots_lost')

ASSUMPTION = ('m3a3_honey 每次友方抽牌事件各触发一次、总部 +1 复用 hq_defense 口径（含静态拦截）；'
              'one_roof 的"本局失去槽数"仓库无现成账本 ⇒ 本层账本 gs.draw_trigger_family_lost_slots'
              '（由 record_slot_loss 写入，读取时优先看 gs.slots_lost/gs.lost_slots/player.slots_lost），'
              '「本局」=整局累计；stiff_upper_lip 的守护＝combat_keywords.has_keyword(guard) 口径、只数场上友方单位；'
              'synthetic_oil 的「下个回合开始」按 armed_turn < gs.turn 结算一次（幂等），先 +10 CP 再抽 1，'
              'Lead 须在 start_turn 重置 command_points 之后调用 on_friendly_turn_begin')


# ── 小工具 ──────────────────────────────────────────────────────────────
def _gs(actions):
    return getattr(actions, 'gs', None)


def _fail(reason, **extra):
    payload = {'ok': False, 'reason': reason}
    payload.update(extra)
    return payload


def _log(gs, card_id, event, **detail):
    if gs is None:
        return
    parts = [card_id, event]
    for key in sorted(detail):
        parts.append('%s=%s' % (key, detail[key]))
    gs.log.append(tuple([LOG_KIND] + parts))


def on_board(gs, inst):
    """该实例**此刻真在场上**（不只信 `inst.zone`；`Player.remove_from_board` 只清格位）。"""
    if inst is None or gs is None:
        return False
    owner = getattr(inst, 'owner', None)
    zone = getattr(inst, 'zone', None)
    if owner is None or zone not in ON_BOARD:
        return False
    player = gs.players.get(owner)
    if player is None:
        return False
    return inst in player.lane(zone)


def observers(gs, side, card_id):
    player = gs.players.get(side) if gs is not None else None
    if player is None:
        return []
    found = [inst for inst in player.units_on_board()
             if inst is not None and inst.card_id == card_id]
    return sorted(found, key=lambda item: item.inst)


def _draw(actions, side, count=1):
    """抽牌：优先 `actions.deck.draw`（FATIGUE/溢出/洗切都走既有口径）。"""
    gs = actions.gs
    deck = getattr(actions, 'deck', None)
    if deck is not None and hasattr(deck, 'draw'):
        return deck.draw(side, count, actions=actions)
    player = gs.players[side]
    drawn = []
    for _ in range(count):
        if not player.deck:
            break
        card = player.deck.pop(0)
        card.zone = 'hand'
        player.hand.append(card)
        drawn.append(getattr(card, 'inst', None))
    return {'side': side, 'drawn': drawn, 'fatigue_damage': 0, 'overflow': 0}


# ── 槽损失账本（one_roof）──────────────────────────────────────────────
def _ledger(gs):
    ledger = getattr(gs, LOST_SLOTS_ATTR, None)
    if ledger is None:
        ledger = {}
        setattr(gs, LOST_SLOTS_ATTR, ledger)
    return ledger


def record_slot_loss(actions, side, count=1):
    """累计"本局该方失去的指挥点槽数"（`one_roof` 的条件读它）。

    返回明细；`count <= 0` 记 0 并返回 `recorded=0`（不写账本外的任何状态）。
    """
    gs = _gs(actions)
    if gs is None or side not in gs.players:
        return {'ok': False, 'reason': 'invalid_side_or_state'}
    if type(count) is not int or count <= 0:
        return {'ok': False, 'reason': 'invalid_count', 'count': count,
                'lost_slots': lost_slots(gs, side)}
    ledger = _ledger(gs)
    ledger[side] = ledger.get(side, 0) + count
    _log(gs, CARD_ONE_ROOF, 'slot_loss_recorded', side=side, count=count,
         total=ledger[side])
    return {'ok': True, 'side': side, 'count': count, 'lost_slots': ledger[side]}


def lost_slots(gs, side):
    """读"本局该方失去的槽数"：优先既有字段（`gs.slots_lost` 等），否则本层账本，否则 0。

    返回 `(value, source)`；`source ∈ {'external','local','none'}`。
    """
    if gs is None:
        return 0, 'none'
    for attr in EXTERNAL_LEDGER_ATTRS:
        value = getattr(gs, attr, None)
        if isinstance(value, dict):
            if side in value:
                return int(value[side]), 'external'
        elif isinstance(value, int):
            return int(value), 'external'
    player = gs.players.get(side)
    value = getattr(player, 'slots_lost', None) if player is not None else None
    if isinstance(value, int):
        return int(value), 'external'
    ledger = getattr(gs, LOST_SLOTS_ATTR, None) or {}
    if side in ledger:
        return int(ledger[side]), 'local'
    return 0, 'none'


# ── 1. m3a3_honey（抽牌观察者）─────────────────────────────────────────
def on_friendly_draw(actions, side):
    """`m3a3_honey`：友方抽 1 张牌时，使友方总部获得 +1 防御力。"""
    gs = _gs(actions)
    if gs is None or side not in gs.players:
        return None
    watched = observers(gs, side, CARD_HONEY)
    if not watched:
        return None
    player = gs.players[side]
    hq_before = player.hq
    compiled = _effect_lang.compile_effect('使友方总部获得 +1 防御力。')
    if compiled is None or not compiled.get('run'):
        return _fail('uncompiled_hq_reference', clause='使友方总部获得 +1 防御力。')
    results = []
    for watcher in watched:
        outcome = compiled['run'](actions, side)
        _log(gs, CARD_HONEY, 'friendly_draw', hq=player.hq, watcher=watcher.inst,
             ok=bool(outcome.get('ok', True)))
        results.append({'watcher': watcher.inst, 'effect': outcome})
    return {'ok': True, 'card_id': CARD_HONEY, 'side': side, 'hq': player.hq,
            'hq_delta': player.hq - hq_before,
            'observers': [item.inst for item in watched], 'results': results,
            'assumption': ASSUMPTION}


# ── 2. one_roof ─────────────────────────────────────────────────────────
def run_one_roof(actions, side):
    """`one_roof`：抽 2 张；若本局该方失去的槽数 ≥2，再获得 4 个指挥点。"""
    gs = _gs(actions)
    if gs is None or side not in gs.players:
        return _fail('invalid_side_or_state')
    player = gs.players[side]
    drawn = _draw(actions, side, 2)
    lost, source = lost_slots(gs, side)
    cp_before = player.command_points
    cp_gained = 0
    if lost >= ONE_ROOF_SLOT_THRESHOLD:
        player.command_points += ONE_ROOF_CP
        cp_gained = ONE_ROOF_CP
    _log(gs, CARD_ONE_ROOF, 'one_roof', side=side, drawn=len(drawn.get('drawn') or []),
         lost_slots=lost, lost_slots_source=source, cp_gained=cp_gained,
         command_points=player.command_points)
    return {'ok': True, 'card_id': CARD_ONE_ROOF, 'side': side,
            'drawn': drawn.get('drawn') or [], 'drew': len(drawn.get('drawn') or []),
            'lost_slots': lost, 'lost_slots_source': source,
            'threshold': ONE_ROOF_SLOT_THRESHOLD, 'cp_gained': cp_gained,
            'command_points': player.command_points,
            'command_points_before': cp_before, 'assumption': ASSUMPTION}


# ── 3. stiff_upper_lip ──────────────────────────────────────────────────
def friendly_guard_units(gs, side):
    """该方场上**有守护词条**的单位（既有 `combat_keywords.has_keyword` 口径）。"""
    player = gs.players.get(side) if gs is not None else None
    if player is None:
        return []
    found = [inst for inst in player.units_on_board()
             if inst is not None and combat_keywords.has_keyword(gs.facts, inst, 'guard')]
    return sorted(found, key=lambda item: item.inst)


def run_stiff_upper_lip(actions, side):
    """`stiff_upper_lip`：抽 1 张；若有友方守护单位，额外抽 1 张。"""
    gs = _gs(actions)
    if gs is None or side not in gs.players:
        return _fail('invalid_side_or_state')
    guards = friendly_guard_units(gs, side)
    first = _draw(actions, side, 1)
    drawn = list(first.get('drawn') or [])
    extra = []
    if guards:
        second = _draw(actions, side, 1)
        extra = list(second.get('drawn') or [])
        drawn.extend(extra)
    _log(gs, CARD_STIFF, 'stiff_upper_lip', side=side, drawn=len(drawn),
         guards=[inst.inst for inst in guards], extra=len(extra))
    return {'ok': True, 'card_id': CARD_STIFF, 'side': side,
            'drawn': drawn, 'drew': len(drawn), 'guards': [inst.inst for inst in guards],
            'extra_drawn': len(extra), 'assumption': ASSUMPTION}


# ── 4. synthetic_oil（登记 + 下回合开始结算）───────────────────────────
def _pending(gs):
    pending = getattr(gs, PENDING_ATTR, None)
    if pending is None:
        pending = []
        setattr(gs, PENDING_ATTR, pending)
    return pending


def run_synthetic_oil(actions, side):
    """`synthetic_oil`：登记"下个回合开始 +10 指挥点并抽 1 张"的待办（本回合不结算）。"""
    gs = _gs(actions)
    if gs is None or side not in gs.players:
        return _fail('invalid_side_or_state')
    pending = _pending(gs)
    entry = {'side': side, 'card_id': CARD_OIL, 'armed_turn': gs.turn,
             'cp': OIL_CP, 'draw': OIL_DRAW}
    pending.append(entry)
    _log(gs, CARD_OIL, 'synthetic_oil_registered', side=side, armed_turn=gs.turn,
         cp=OIL_CP, draw=OIL_DRAW, pending=len(pending))
    return {'ok': True, 'card_id': CARD_OIL, 'side': side, 'registered': True,
            'armed_turn': gs.turn, 'cp': OIL_CP, 'draw': OIL_DRAW,
            'pending': len(pending), 'assumption': ASSUMPTION}


def on_friendly_turn_begin(actions, side):
    """结算 `synthetic_oil` 待办：+10 指挥点并抽 1（每个待办只结算一次 ⇒ 幂等）。

    只在 `armed_turn < gs.turn`（严格更晚的回合）结算；没有可结算项 ⇒ `None` 且零改动。
    """
    gs = _gs(actions)
    if gs is None or side not in gs.players:
        return None
    pending = getattr(gs, PENDING_ATTR, None) or []
    ready = [entry for entry in pending
             if entry['side'] == side and entry['armed_turn'] < gs.turn]
    if not ready:
        return None
    player = gs.players[side]
    cp_before = player.command_points
    drawn = []
    for entry in ready:
        player.command_points += entry['cp']
        result = _draw(actions, side, entry['draw'])
        drawn.extend(result.get('drawn') or [])
        pending.remove(entry)
    _log(gs, CARD_OIL, 'synthetic_oil_settled', side=side, settled=len(ready),
         cp_gained=player.command_points - cp_before, drawn=len(drawn), turn=gs.turn)
    return {'ok': True, 'card_id': CARD_OIL, 'side': side, 'settled': len(ready),
            'cp_gained': player.command_points - cp_before,
            'command_points': player.command_points, 'command_points_before': cp_before,
            'drawn': drawn, 'drew': len(drawn), 'turn': gs.turn,
            'pending_left': len(pending), 'assumption': ASSUMPTION}


_PLAN_FACTS = None


def plan_kind(text):
    """轮 326（Lead 集成）：按精确牌文分派 `one_roof` / `stiff_upper_lip` / `synthetic_oil`。"""
    body = (text or '').strip()
    if not body:
        return None
    from facts import CardFacts
    global _PLAN_FACTS
    if _PLAN_FACTS is None:
        _PLAN_FACTS = CardFacts()
    facts = _PLAN_FACTS
    for card_id, kind in (('one_roof', 'one_roof'),
                          ('stiff_upper_lip', 'stiff_upper_lip'),
                          ('synthetic_oil', 'synthetic_oil')):
        if body == (facts.get(card_id)['effect'] or '').strip():
            return kind
    return None
