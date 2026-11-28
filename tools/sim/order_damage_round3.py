# -*- coding: utf-8 -*-
"""**指令伤害／消灭 第二批**（共享任务 task-27；轮 279）。

五张卡各一个入口，Lead 按名挂钩：

  | 卡号 | 牌文 | 入口 |
  | ---- | ---- | ---- |
  | `engage_at_range` | 对 1 个敌方目标造成 2 点伤害。若被返回卡组，转换为“近距离交战”。 | `run_engage_at_range(actions, side, target=None)` |
  | `glide_bombing` | 使 1 个单位的攻击力为 0，直到下个友方回合开始。若其本回合被消灭，抽 1 张牌。 | `run_glide_bombing(actions, side, target=None)` ＋ `on_unit_destroyed(actions, inst)`（死亡抽牌口） |
  | `juggernaut` | 使 1 个友方坦克或步兵获得 +2+1。回合结束时，若其当回合没有攻击，将其消灭。 | `run_juggernaut(actions, side, target=None)` ＋ `on_turn_end(actions, side)` |
  | `pontoon_bridge` | 使 1 个友方单位获得 +1+2。若此前其攻击力不小于 4，使其行动花费为 0。 | `run_pontoon_bridge(actions, side, target=None)` |
  | `orders_from_above` | 指向 1 个坦克或步兵。若是友方，每有 1 个受伤单位，使其获得一次 +1+1。若是敌方，对其造成 3 点伤害。 | `run_orders_from_above(actions, side, target=None)` |

## 既有口径复用（不改它们）

  · 伤害：`damage.damage_unit`（单位）／`damage.damage_hq`（总部）；消灭：`damage.destroy_unit`
    （死亡链交给既有层，含 `attacked_by_turn`/`killed` 等账本）；
  · 「攻击力为 0，直到下个友方回合开始」＝ **`Instance.temporary_buffs`** 机制：把 `-当前攻击力` 写进
    `attack_delta` 并登记 `(到期回合, delta, 0)`；到理由 `turn_flow.TurnFlow.end` 的
    `expire_temporary_buffs(gs.turn)` 自动回收（**不需要本层另写到期钩子**）；
  · 「行动花费为 0」＝ `action_cost_auras.mark_action_cost_zero(gs, inst)`（按实例、回合号自键，
    既有 `Actions.act`／`auras` 消费）；
  · 「当回合没有攻击」＝ `Instance.attack_used == 0`（`combat` 每次攻击 +1、`turn_flow.begin` 每回合清零；
    `effects_permission_batch2` 同口径）；
  · 「受伤单位」＝场上单位 `damage > 0`。

## 纪律

  · 目标/本体自行判定（真实格位、兵种/归属）；未命中/非法目标 ⇒ `{'ok': False, 'reason': …}`
    且**零改动**、不写 log；命中才动状态 + 写一行 `('order_damage_round3', …)`；
  · 不 play 牌；**性能**：代码里绝不构造 `CardFacts()`，兵种判定走模块级缓存 `_TYPE_CACHE`。

## assumption（未核实）

  · `engage_at_range`：「若被返回卡组，转换为近距离交战」**没有消费点**（引擎没有"返回卡组"事件/转换机制）
    ⇒ 伤害照常结算，回执带 `skipped='return_to_deck_not_modeled'`，不猜转换效果；「敌方目标」可为敌方单位
    或敌方总部（传 `target=True`／`'opp'`）；
  · `glide_bombing`：目标可为**任意一方**单位（牌文只写"1 个单位"）；到期回合按 `gs.turn + (2 if
    gs.active == target.owner else 1)`（与 `Instance.pin` 同公式）＝"下个友方回合开始"；
    当前攻击力已是 0 ⇒ `applied=0`、`skipped='attack_already_zero'`、零改动；
    「若其本回合被消灭，抽 1 张牌」＝登记 `gs.order_damage_round3_state['glide_death_draw']`
    （本回合内有效），由 `on_unit_destroyed(actions, inst)` 结算（Lead 接死亡事件即可；不接则只登记不抽）；
  · `juggernaut`：+2+1 是**永久**面板修正；防务登记 `(granted_turn, caster_side, inst)`，`on_turn_end(actions,
    side)` 只结算**本回合登记的、caster 是该 side 的**条目：`attack_used == 0` ⇒ 消灭，否则保留面板；
    条目结算后移除（同一单位再次被本卡指向会重新登记）；
  · `pontoon_bridge`：「此前其攻击力不小于 4」按**加 buff 之前**的当前攻击力（含既有光环/delta）判定；
    `+1+2` 永久；行动花费置 0 用既有 `mark_action_cost_zero`（到期＝当回合，与既有"本回合行动花费为 0"口径一致）；
  · `orders_from_above`：「每有 1 个受伤单位」按**友方场上** `damage > 0` 的单位数（**含目标自己**）；
    数目为 0 ⇒ `applied=0`、零改动、不写 log；敌方目标 3 点伤害走 `damage_unit`（目标必须在场）。
"""
import damage
from facts import HAND, ON_BOARD, SUPPORT

CARD_ENGAGE = 'engage_at_range'
CARD_GLIDE = 'glide_bombing'
CARD_JUGGERNAUT = 'juggernaut'
CARD_PONTOON = 'pontoon_bridge'
CARD_ORDERS = 'orders_from_above'
CARD_IDS = (CARD_ENGAGE, CARD_GLIDE, CARD_JUGGERNAUT, CARD_PONTOON, CARD_ORDERS)

LOG_KIND = 'order_damage_round3'
STATE_KEY = 'order_damage_round3_state'
ENGAGE_DAMAGE = 2
JUGGERNAUT_GAIN = (2, 1)
PONTOON_GAIN = (1, 2)
PONTOON_ATTACK_THRESHOLD = 4
ORDERS_DAMAGE = 3
TANK_INFANTRY = ('tank', 'infantry')

_TYPE_CACHE = {}            # card_id -> type str（卡池静态；避免热路径反复查 facts）

ASSUMPTION = ('engage_at_range 的"返回卡组→近距离交战"无消费点 ⇒ 伤害照常、回执 skipped=return_to_deck_not_modeled；'
              'glide_bombing 用 Instance.temporary_buffs 机制（-当前攻击力 + 到期账，turn_flow.end 的 '
              'expire_temporary_buffs 自动回收），到期回合＝gs.turn+(2 if gs.active==owner else 1)，'
              '死亡抽牌登记在本层账本并留 on_unit_destroyed 口子；juggernaut +2+1 永久、回合结束按 '
              'attack_used==0 判定消灭（本层 on_turn_end 只结算本回合登记且 caster==side 的条目）；'
              'pontoon_bridge 的"此前攻击力≥4"按加 buff 前判定、行动花费为 0 走 action_cost_auras.'
              'mark_action_cost_zero（到期＝当回合）；orders_from_above 的"每有 1 个受伤单位"按友方场上'
              ' damage>0 的单位数（含目标自己）；拒绝路径零改动且不写 log；代码里零 CardFacts()')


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


def unit_type(facts, card_id):
    """兵种（模块级缓存；不构造 `CardFacts`，避免热路径反复打开官方卡资料库）。"""
    if card_id in _TYPE_CACHE:
        return _TYPE_CACHE[card_id]
    try:
        value = facts.get(card_id).get('type')
    except Exception:                                        # noqa: BLE001
        value = None
    _TYPE_CACHE[card_id] = value
    return value


def _state(gs):
    """本层账本（gs 级；`Instance` 是 `__slots__` 类，不往实例上挂）。"""
    store = getattr(gs, STATE_KEY, None)
    if store is None:
        store = {'glide_death_draw': [], 'juggernaut': []}
        setattr(gs, STATE_KEY, store)
    store.setdefault('glide_death_draw', [])
    store.setdefault('juggernaut', [])
    return store


def current_attack(gs, inst):
    stats = inst.current_stats(gs.facts, gs)
    return stats['attack'] if isinstance(stats, dict) else stats[0]


def expires_turn_for(gs, owner):
    """「直到下个友方回合开始」的到期回合（与 `Instance.pin` 同公式）。"""
    return getattr(gs, 'turn', 0) + (2 if getattr(gs, 'active', None) == owner else 1)


def _hq_side(actions, side, target):
    """把 target 解析成"总部归谁"：`True`＝敌方总部、`'self'`/`'opp'`＝对应方；否则 None。"""
    if target is True:
        return 'opp' if side == 'self' else 'self'
    if isinstance(target, str) and target in ('self', 'opp'):
        return target
    return None


def _unit_target(actions, target, reason='target'):
    gs = actions.gs
    if target is None:
        return None, _fail(reason + '_missing')
    if not hasattr(target, 'card_id'):
        return None, _fail(reason + '_not_unit', actual=type(target).__name__)
    if not on_board(gs, target):
        return None, _fail(reason + '_not_on_board')
    return target, None


# ── 1. engage_at_range ──────────────────────────────────────────────────
def run_engage_at_range(actions, side, target=None):
    """`engage_at_range`：对 1 个敌方目标造成 2 点伤害（返回卡组→近距离交战＝未建模）。"""
    gs = _gs(actions)
    if gs is None or side not in gs.players:
        return _fail('invalid_side_or_state')
    if target is None:
        return _fail('target_missing')
    enemy = 'opp' if side == 'self' else 'self'
    hq_side = _hq_side(actions, side, target)
    if hq_side is not None:
        if hq_side == side:
            return _fail('target_not_enemy', target='hq')
        dealt = damage.damage_hq(actions, hq_side, ENGAGE_DAMAGE, source=CARD_ENGAGE)
        _log(gs, CARD_ENGAGE, 'engage_at_range', side=side, target='hq',
             damage=dealt, hq=gs.players[hq_side].hq)
        return {'ok': True, 'card_id': CARD_ENGAGE, 'side': side, 'target': 'hq',
                'damage': dealt, 'skipped': 'return_to_deck_not_modeled',
                'assumption': ASSUMPTION}
    unit, failure = _unit_target(actions, target)
    if failure is not None:
        return failure
    if getattr(unit, 'owner', None) != enemy:
        return _fail('target_not_enemy', owner=getattr(unit, 'owner', None))
    dealt = damage.damage_unit(actions, unit, ENGAGE_DAMAGE, source=CARD_ENGAGE)
    _log(gs, CARD_ENGAGE, 'engage_at_range', side=side, target=unit.inst,
         damage=dealt, damage_taken=unit.damage)
    return {'ok': True, 'card_id': CARD_ENGAGE, 'side': side, 'target': unit.inst,
            'damage': dealt, 'damage_taken': unit.damage,
            'skipped': 'return_to_deck_not_modeled', 'assumption': ASSUMPTION}


# ── 2. glide_bombing ────────────────────────────────────────────────────
def run_glide_bombing(actions, side, target=None):
    """`glide_bombing`：目标攻击力置 0 直到下个友方回合开始（`temporary_buffs` 机制）。"""
    gs = _gs(actions)
    if gs is None or side not in gs.players:
        return _fail('invalid_side_or_state')
    unit, failure = _unit_target(actions, target)
    if failure is not None:
        return failure
    attack_before = current_attack(gs, unit)
    if attack_before <= 0:
        return {'ok': True, 'card_id': CARD_GLIDE, 'side': side,
                'target': unit.inst, 'attack': 0, 'applied': 0,
                'skipped': 'attack_already_zero', 'assumption': ASSUMPTION}
    delta = -attack_before
    unit.attack_delta += delta
    expires_turn = expires_turn_for(gs, unit.owner)
    unit.temporary_buffs.append((expires_turn, delta, 0))
    state = _state(gs)
    state['glide_death_draw'].append({'inst': unit.inst, 'side': side,
                                      'turn': gs.turn, 'expires_turn': expires_turn})
    _log(gs, CARD_GLIDE, 'glide_bombing', side=side, target=unit.inst,
         attack_before=attack_before, attack=current_attack(gs, unit),
         expires_turn=expires_turn)
    return {'ok': True, 'card_id': CARD_GLIDE, 'side': side, 'target': unit.inst,
            'attack_before': attack_before, 'attack': current_attack(gs, unit),
            'attack_delta_applied': delta, 'expires_turn': expires_turn,
            'death_draw_registered': True, 'assumption': ASSUMPTION}


def on_unit_destroyed(actions, inst):
    """`glide_bombing` 死亡抽牌口：本回合被登记过且确实被消灭 ⇒ 该 side 抽 1。

    未登记/已过期/不是本回合 ⇒ `None` 且零改动；命中写一行 log。
    """
    gs = _gs(actions)
    if gs is None or inst is None:
        return None
    state = _state(gs)
    inst_id = getattr(inst, 'inst', None)
    hits = [row for row in state['glide_death_draw']
            if row['inst'] == inst_id and row['turn'] == gs.turn]
    if not hits:
        return None
    state['glide_death_draw'] = [row for row in state['glide_death_draw']
                                 if row not in hits]
    drawn = []
    entry = hits[0]
    deck = getattr(actions, 'deck', None)
    if deck is not None and hasattr(deck, 'draw'):
        result = deck.draw(entry['side'], 1, actions=actions)
        drawn = result.get('drawn') or []
    else:
        player = gs.players[entry['side']]
        if player.deck:
            card = player.deck.pop(0)
            card.zone = HAND
            player.hand.append(card)
            drawn = [getattr(card, 'inst', None)]
    _log(gs, CARD_GLIDE, 'glide_death_draw', side=entry['side'], unit=inst_id,
         drawn=len(drawn))
    return {'ok': True, 'card_id': CARD_GLIDE, 'side': entry['side'],
            'unit': inst_id, 'drawn': drawn, 'drew': len(drawn),
            'assumption': ASSUMPTION}


# ── 3. juggernaut ───────────────────────────────────────────────────────
def run_juggernaut(actions, side, target=None):
    """`juggernaut`：友方坦克/步兵 +2+1，并登记"回合结束若本回合没攻击则消灭"。"""
    gs = _gs(actions)
    if gs is None or side not in gs.players:
        return _fail('invalid_side_or_state')
    unit, failure = _unit_target(actions, target)
    if failure is not None:
        return failure
    if getattr(unit, 'owner', None) != side:
        return _fail('target_not_friendly', owner=getattr(unit, 'owner', None))
    card_type = unit_type(gs.facts, unit.card_id)
    if card_type not in TANK_INFANTRY:
        return _fail('target_wrong_type', actual=card_type,
                     allowed=list(TANK_INFANTRY))
    unit.attack_delta += JUGGERNAUT_GAIN[0]
    unit.defense_delta += JUGGERNAUT_GAIN[1]
    state = _state(gs)
    existing = [row for row in state['juggernaut']
                if row['inst'] == unit.inst and row['granted_turn'] == gs.turn]
    if existing:
        for row in existing:
            row['armed'] = True
    else:
        state['juggernaut'].append({'inst': unit.inst, 'side': side,
                                    'granted_turn': gs.turn, 'armed': True})
    _log(gs, CARD_JUGGERNAUT, 'juggernaut', side=side, target=unit.inst,
         attack_delta=unit.attack_delta, defense_delta=unit.defense_delta,
         granted_turn=gs.turn)
    return {'ok': True, 'card_id': CARD_JUGGERNAUT, 'side': side, 'target': unit.inst,
            'attack_delta': unit.attack_delta, 'defense_delta': unit.defense_delta,
            'registered_turn': gs.turn, 'assumption': ASSUMPTION}


def on_turn_end(actions, side):
    """`juggernaut` 回合结束判定：本回合登记且 caster==side 的条目，`attack_used==0` ⇒ 消灭。

    返回回执列表；没有可结算条目 ⇒ `None` 且零改动。
    """
    gs = _gs(actions)
    if gs is None or side not in gs.players:
        return None
    state = _state(gs)
    ready = [row for row in state['juggernaut']
             if row['side'] == side and row['granted_turn'] == gs.turn]
    if not ready:
        return None
    receipts = []
    for row in ready:
        state['juggernaut'].remove(row)
        unit = None
        for owner, player in gs.players.items():
            for candidate in player.units_on_board():
                if candidate is not None and candidate.inst == row['inst']:
                    unit = candidate
                    break
            if unit is not None:
                break
        if unit is None:
            receipts.append({'inst': row['inst'], 'ok': True, 'skipped': 'left_board'})
            continue
        attacked = getattr(unit, 'attack_used', 0) or 0
        if attacked:
            receipts.append({'inst': unit.inst, 'ok': True, 'destroyed': False,
                             'attack_used': attacked})
            continue
        damage.destroy_unit(actions, unit, reason=CARD_JUGGERNAUT)
        receipts.append({'inst': row['inst'], 'ok': True, 'destroyed': True,
                         'attack_used': 0})
    destroyed = [row['inst'] for row in receipts if row.get('destroyed')]
    _log(gs, CARD_JUGGERNAUT, 'juggernaut_turn_end', side=side,
         checked=len(receipts), destroyed=destroyed)
    return receipts


# ── 4. pontoon_bridge ───────────────────────────────────────────────────
def run_pontoon_bridge(actions, side, target=None):
    """`pontoon_bridge`：友方单位 +1+2；加 buff 前攻击力 ≥4 ⇒ 行动花费置 0。"""
    gs = _gs(actions)
    if gs is None or side not in gs.players:
        return _fail('invalid_side_or_state')
    unit, failure = _unit_target(actions, target)
    if failure is not None:
        return failure
    if getattr(unit, 'owner', None) != side:
        return _fail('target_not_friendly', owner=getattr(unit, 'owner', None))
    attack_before = current_attack(gs, unit)
    unit.attack_delta += PONTOON_GAIN[0]
    unit.defense_delta += PONTOON_GAIN[1]
    zeroed = False
    if attack_before >= PONTOON_ATTACK_THRESHOLD:
        import action_cost_auras as _aca
        _aca.mark_action_cost_zero(gs, unit)
        zeroed = True
    _log(gs, CARD_PONTOON, 'pontoon_bridge', side=side, target=unit.inst,
         attack_before=attack_before, attack_delta=unit.attack_delta,
         defense_delta=unit.defense_delta, action_cost_zero=zeroed)
    return {'ok': True, 'card_id': CARD_PONTOON, 'side': side, 'target': unit.inst,
            'attack_before': attack_before, 'attack': current_attack(gs, unit),
            'attack_delta': unit.attack_delta, 'defense_delta': unit.defense_delta,
            'action_cost_zero': zeroed, 'assumption': ASSUMPTION}


# ── 5. orders_from_above ────────────────────────────────────────────────
def run_orders_from_above(actions, side, target=None):
    """`orders_from_above`：指向坦克/步兵——友方按"每有 1 个受伤单位"叠 +1+1；敌方 3 伤。"""
    gs = _gs(actions)
    if gs is None or side not in gs.players:
        return _fail('invalid_side_or_state')
    target_inst, failure = _unit_target(actions, target)
    if failure is not None:
        return failure
    card_type = unit_type(gs.facts, target_inst.card_id)
    if card_type not in TANK_INFANTRY:
        return _fail('target_wrong_type', actual=card_type,
                     allowed=list(TANK_INFANTRY))
    if getattr(target_inst, 'owner', None) == side:
        damaged = [unit for unit in gs.players[side].units_on_board()
                   if unit is not None and (unit.damage or 0) > 0]
        applied = len(damaged)
        if applied == 0:
            return {'ok': True, 'card_id': CARD_ORDERS, 'side': side,
                    'target': target_inst.inst, 'applied': 0,
                    'skipped': 'no_damaged_units', 'assumption': ASSUMPTION}
        target_inst.attack_delta += applied
        target_inst.defense_delta += applied
        _log(gs, CARD_ORDERS, 'orders_from_above', side=side, target=target_inst.inst,
             damaged_units=[unit.inst for unit in damaged], applied=applied,
             attack_delta=target_inst.attack_delta,
             defense_delta=target_inst.defense_delta)
        return {'ok': True, 'card_id': CARD_ORDERS, 'side': side,
                'target': target_inst.inst, 'mode': 'friendly',
                'damaged_units': [unit.inst for unit in damaged],
                'applied': applied, 'attack_delta': target_inst.attack_delta,
                'defense_delta': target_inst.defense_delta,
                'assumption': ASSUMPTION}
    dealt = damage.damage_unit(actions, target_inst, ORDERS_DAMAGE, source=CARD_ORDERS)
    _log(gs, CARD_ORDERS, 'orders_from_above', side=side, target=target_inst.inst,
         mode='enemy', damage=dealt, damage_taken=target_inst.damage)
    return {'ok': True, 'card_id': CARD_ORDERS, 'side': side,
            'target': target_inst.inst, 'mode': 'enemy', 'damage': dealt,
            'damage_taken': target_inst.damage, 'assumption': ASSUMPTION}
