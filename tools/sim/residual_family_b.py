# -*- coding: utf-8 -*-
"""**残余指令／抉择批次 B**（共享任务 task-34；轮 282）。

五张卡各一个入口，Lead 按名挂钩：

  | 卡号 | 牌文 | 入口 |
  | ---- | ---- | ---- |
  | `cruiser_scouts` | 压制 1 个单位并预报。若指挥点数为 0，具有情报 3。 | `run_cruiser_scouts(actions, side, target=None, choice=None)` |
  | `frappe` | 若有友方动员单位，消灭 1 个防御力不大于 3 的单位。 | `run_frappe(actions, side, target=None)` |
  | `harass` | 将 1 个单位返回手牌。若有友方空军，随机将其转换为 1 个花费相同的单位。 | `run_harass(actions, side, target=None)` |
  | `hasty_reinforcements` | 本回合，友方单位部署或加入时，随机使其获得 +1+1、闪击或伏击。 | `run_hasty_reinforcements(actions, side)` ＋ `on_unit_deployed(actions, side, deployed)` |
  | `on_the_horizon` | 本回合，使所有友方单位具有免疫，且：“无法攻击敌方总部。” | `run_on_the_horizon(actions, side)` ＋ `expire_turn_marks(gs)`（本回合标记回收） |

## 既有口径复用（不改它们）

  · **压制**：`Instance.pin(gs)`（唯一归档词条写点；自带钳击/「无法被压制」免疫判定）；
  · **预报**：`weather_forecast.forecast(actions, side)`（既有预报入口，天气方向随机走引擎 RNG）；
  · **情报 3**：既有消费点＝`revealed_state`（明牌账）＋ `revealed_intel_bridge` 的同口岸；
    本层按 bridge 同口径把 `min(3, 未明牌数)` 张敌方手牌标记为明牌（`revealed_state.reveal`），
    可被 `revealed_state.is_revealed`／`revealed_intel_bridge.count` 读到；
  · **动员**：`card_word_filters.matches_word(facts, inst, '动员')`（委托 `keywords.has_word` →
    实例属性 `mobilize`；效果语义未建模，但**词条判定**可用）；
  · **返回手牌**：`effect_lang._bounce(actions, inst, 'hand')`（手牌上限 9 拒绝、派发
    `returned_to_hand` 事件）；
  · **随机同费转换**：R49「换新实例」＋ R59 转换口径——把被返回的手牌实例 `move_to('removed')`，
    再 `gs.new_instance(同费单位, 其所有者, 'hand')`；随机走 `random_ops.effect_rng`；
  · **免疫**：`immunity.grant_unit(inst, turn=gs.turn)`（`unit_immune` 按 `gs.turn <= immunity_until`
    自动过期，`damage.py` 是消费者）；
  · **无法攻击敌方总部**：`inst.protect_flags.add('无法攻击敌方总部')`（消费者
    `effects_restriction_conjunction.has_restriction`／`Combat.attack` face 分支）。

## 纪律

  · 命中才动状态 + 写一行 `('residual_family_b', …)`；未命中/非法目标 ⇒ `{'ok': False, 'reason': …}`
    且**零改动**；不 play 牌；
  · **性能**：代码里绝不构造 `CardFacts()`；兵种/花费/同费池一律模块级缓存。

## assumption（未核实）

  · `cruiser_scouts`：「压制 1 个单位」目标可为**任意一方**单位；压制被免疫 ⇒ 整卡拒绝（不做"只预报"的部分结算）；
    「若指挥点数为 0」读的是**结算时**对面/自己的 `command_points == 0`（指令已付费之后）；
    「具有情报 3」按 `revealed_intel_bridge` 口径把 `min(3, 敌方未明牌数)` 张随机标记为明牌（不猜"看哪 3 张"）；
  · `frappe`：目标可为任意一方单位（牌文只写"1 个单位"）；「防御力」读**当前**防御力（含修正/光环）；
    「动员」只认词条（`mobilize` 属性），不建模其效果语义；
  · `harass`：先返回手牌（走 `_bounce`，手牌满即拒绝、零改动），再判「有友方空军」；转换对象＝**被返回的那张**
    （已在其所有者手牌里），随机池＝卡池里**同印刷花费**的单位（排除原卡号，避免"转换"成同一张）；
    转换后原实例 `move_to('removed')`、新实例进其所有者手牌（R49 换新实例）；
  · `hasty_reinforcements`：「本回合」＝登记 `(side, gs.turn)`；`on_unit_deployed` 只对**本回合且该方**的
    **友方在场**部署/加入生效；三选一＝`+1+1`／`blitz`／`ambush`（`effect_rng` 均匀）；
  · `on_the_horizon`：登记 `(side, turn)`，并把免疫与限制**真写到实例上**（既有消费者可读）；「本回合」到期由
    `expire_turn_marks(gs)` 回收 `protect_flags`（免疫靠 `immunity_until` 自动过期）——**需 Lead 在回合结束/开始调**；
"""
import damage
import effect_lang as _effect_lang
import immunity
import random_ops
import revealed_state
import weather_forecast
from card_word_filters import matches_word
from facts import HAND, HAND_LIMIT, ON_BOARD, SUPPORT

CARD_CRUISER = 'cruiser_scouts'
CARD_FRAPPE = 'frappe'
CARD_HARASS = 'harass'
CARD_HASTY = 'hasty_reinforcements'
CARD_HORIZON = 'on_the_horizon'

LOG_KIND = 'residual_family_b'
STATE_KEY = 'residual_family_b_state'
MARKS_KEY = 'residual_family_b_marks'

INTEL_AMOUNT = 3
FRAPPE_DEFENSE_MAX = 3
MOBILIZE_WORD = '动员'
HASTY_CHOICES = ('stats', 'blitz', 'ambush')
HQ_ATTACK_FLAG = '无法攻击敌方总部'
AIR_TYPES = ('fighter', 'bomber')
UNIT_TYPES = ('infantry', 'tank', 'artillery', 'fighter', 'bomber')

_TYPE_CACHE = {}
_COST_CACHE = {}
_COST_POOL_CACHE = {}          # cost -> tuple(unit card ids)

ASSUMPTION = ('cruiser_scouts 的目标可为任意一方单位、压制被免疫则整卡拒绝（不做部分结算），CP==0 判定读结算时的'
              'command_points，「情报 3」按 revealed_intel_bridge 口径把 min(3, 敌方未明牌数) 张随机标记为明牌；'
              'frappe 目标可为任意一方、按当前防御力 ≤3 判定、「动员」只认词条 mobilize；harass 先 _bounce 返回手牌'
              '（手牌满拒绝零改动）、有友方空军时把被返回那张随机换成卡池里同印刷花费的单位（排除原卡号，R49 换新实例、'
              '原实例 move_to removed）；hasty_reinforcements 登记 (side,turn)，on_unit_deployed 只对本回合该方友方在场'
              '部署生效、三选一由 effect_rng 均匀抽取；on_the_horizon 登记 (side,turn) 并把 immunity.grant_unit(turn=gs.turn)'
              ' 与 protect_flags 的「无法攻击敌方总部」真写到实例（既有消费者可读），到期由 expire_turn_marks 回收 flag'
              '（免疫靠 immunity_until 自动过期），需 Lead 在回合结束/开始调用；拒绝路径零改动且不写 log；零 CardFacts()')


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
    if card_id in _TYPE_CACHE:
        return _TYPE_CACHE[card_id]
    try:
        value = facts.get(card_id).get('type')
    except Exception:                                        # noqa: BLE001
        value = None
    _TYPE_CACHE[card_id] = value
    return value


def printed_cost(facts, card_id):
    if card_id in _COST_CACHE:
        return _COST_CACHE[card_id]
    try:
        value = facts.get(card_id).get('cost')
    except Exception:                                        # noqa: BLE001
        value = None
    value = value if type(value) is int else None
    _COST_CACHE[card_id] = value
    return value


def same_cost_unit_pool(facts, cost):
    """卡池里**印刷花费 == cost** 的单位卡号（模块级缓存）。"""
    if cost in _COST_POOL_CACHE:
        return _COST_POOL_CACHE[cost]
    pool = []
    for card_id in facts.catalog.cards:
        if unit_type(facts, card_id) not in UNIT_TYPES:
            continue
        if printed_cost(facts, card_id) != cost:
            continue
        pool.append(card_id)
    _COST_POOL_CACHE[cost] = tuple(pool)
    return _COST_POOL_CACHE[cost]


def _state(gs):
    store = getattr(gs, STATE_KEY, None)
    if store is None:
        store = {'hasty': [], 'horizon': []}
        setattr(gs, STATE_KEY, store)
    store.setdefault('hasty', [])
    store.setdefault('horizon', [])
    return store


def _friendly_units(gs, side):
    player = gs.players.get(side) if gs is not None else None
    if player is None:
        return []
    return sorted([inst for inst in player.units_on_board() if inst is not None],
                  key=lambda item: item.inst)


def _unit_target(actions, target):
    gs = actions.gs
    if target is None:
        return None, _fail('target_missing')
    if not hasattr(target, 'card_id'):
        return None, _fail('target_not_unit', actual=type(target).__name__)
    if not on_board(gs, target):
        return None, _fail('target_not_on_board')
    return target, None


def _defense(gs, inst):
    stats = inst.current_stats(gs.facts, gs)
    return stats['defense'] if isinstance(stats, dict) else stats[1]


def _draw(actions, side, count=1):
    deck = getattr(actions, 'deck', None)
    if deck is not None and hasattr(deck, 'draw'):
        return deck.draw(side, count, actions=actions)
    return {'side': side, 'drawn': []}


# ── 1. cruiser_scouts ───────────────────────────────────────────────────
def run_cruiser_scouts(actions, side, target=None, choice=None):
    """`cruiser_scouts`：压制目标 + 预报；CP==0 时把至多 3 张敌方手牌标为明牌（情报 3）。"""
    gs = _gs(actions)
    if gs is None or side not in gs.players:
        return _fail('invalid_side_or_state')
    victim, failure = _unit_target(actions, target)
    if failure is not None:
        return failure
    before = bool(getattr(victim, 'suppressed', False))
    victim.pin(gs)
    if not getattr(victim, 'suppressed', False):
        return _fail('pin_immune_or_failed', target=victim.inst,
                     already_suppressed=before)
    forecast_result = None
    try:
        forecast_result = weather_forecast.forecast(actions, side)
    except Exception as exc:                                 # noqa: BLE001
        forecast_result = {'error': '%s: %s' % (type(exc).__name__, exc)}
    cp = gs.players[side].command_points
    intel = {'skipped': 'cp_not_zero', 'command_points': cp}
    if cp == 0:
        enemy = 'opp' if side == 'self' else 'self'
        unseen = [card for card in gs.players[enemy].hand
                  if not revealed_state.is_revealed(gs, card)]
        rng = random_ops.effect_rng(actions)
        picked = list(rng.pick(unseen, min(INTEL_AMOUNT, len(unseen))))
        for card in picked:
            revealed_state.reveal(gs, card)
        intel = {'amount': INTEL_AMOUNT, 'revealed': [getattr(c, 'inst', None) for c in picked],
                 'revealed_count': len(picked), 'unseen': len(unseen)}
    _log(gs, CARD_CRUISER, 'cruiser_scouts', side=side, target=victim.inst,
         suppressed=True, command_points=cp,
         intel=intel.get('revealed_count', 0))
    return {'ok': True, 'card_id': CARD_CRUISER, 'side': side, 'target': victim.inst,
            'suppressed': True, 'forecast': forecast_result,
            'command_points': cp, 'intel': intel, 'assumption': ASSUMPTION}


# ── 2. frappe ───────────────────────────────────────────────────────────
def run_frappe(actions, side, target=None):
    """`frappe`：有友方动员单位时，消灭 1 个防御力 ≤3 的单位。"""
    gs = _gs(actions)
    if gs is None or side not in gs.players:
        return _fail('invalid_side_or_state')
    mobilize = [unit for unit in _friendly_units(gs, side)
                if matches_word(gs.facts, unit, MOBILIZE_WORD) is True]
    if not mobilize:
        return _fail('no_friendly_mobilize_unit')
    victim, failure = _unit_target(actions, target)
    if failure is not None:
        return failure
    defense = _defense(gs, victim)
    if defense > FRAPPE_DEFENSE_MAX:
        return _fail('target_defense_too_high', defense=defense,
                     limit=FRAPPE_DEFENSE_MAX)
    damage.destroy_unit(actions, victim, reason=CARD_FRAPPE)
    _log(gs, CARD_FRAPPE, 'frappe', side=side, target=victim.inst,
         defense=defense, mobilize=[unit.inst for unit in mobilize])
    return {'ok': True, 'card_id': CARD_FRAPPE, 'side': side, 'target': victim.inst,
            'defense': defense, 'destroyed': True,
            'mobilize_sources': [unit.inst for unit in mobilize],
            'assumption': ASSUMPTION}


# ── 3. harass ───────────────────────────────────────────────────────────
def run_harass(actions, side, target=None):
    """`harass`：把目标返回手牌；有友方空军时，随机把它换成同印刷花费的单位。"""
    gs = _gs(actions)
    if gs is None or side not in gs.players:
        return _fail('invalid_side_or_state')
    victim, failure = _unit_target(actions, target)
    if failure is not None:
        return failure
    owner = victim.owner
    card_before = victim.card_id
    cost = printed_cost(gs.facts, card_before)
    bounce = _effect_lang._bounce(actions, victim, 'hand')
    if not bounce.get('ok'):
        return _fail('bounce_failed', detail=bounce.get('reason'))
    air = [unit for unit in _friendly_units(gs, side)
           if unit_type(gs.facts, unit.card_id) in AIR_TYPES]
    transform = {'skipped': 'no_friendly_air'}
    if air:
        pool = [card_id for card_id in same_cost_unit_pool(gs.facts, cost)
                if card_id != card_before]
        if not pool:
            transform = {'skipped': 'no_same_cost_unit', 'cost': cost}
        else:
            rng = random_ops.effect_rng(actions)
            picked = rng.choose(list(pool))
            player = gs.players[owner]
            if victim in player.hand:
                player.hand.remove(victim)
            victim.move_to('removed')
            fresh = gs.new_instance(picked, owner, HAND)
            player.hand.append(fresh)
            transform = {'from': card_before, 'to': picked, 'cost': cost,
                         'inst': getattr(fresh, 'inst', None),
                         'removed_inst': getattr(victim, 'inst', None)}
    _log(gs, CARD_HARASS, 'harass', side=side, target=card_before, owner=owner,
         bounced=True, transformed=bool(transform.get('to')),
         to=transform.get('to'))
    return {'ok': True, 'card_id': CARD_HARASS, 'side': side,
            'target': getattr(victim, 'inst', None), 'card': card_before,
            'owner': owner, 'bounce': bounce, 'aircraft': [unit.inst for unit in air],
            'transform': transform, 'assumption': ASSUMPTION}


# ── 4. hasty_reinforcements ─────────────────────────────────────────────
def run_hasty_reinforcements(actions, side):
    """`hasty_reinforcements`：登记「本回合友方部署/加入 ⇒ 随机 +1+1／闪击／伏击」的标记。"""
    gs = _gs(actions)
    if gs is None or side not in gs.players:
        return _fail('invalid_side_or_state')
    marks = _state(gs)['hasty']
    key = (side, gs.turn)
    if any((mark['side'], mark['turn']) == key for mark in marks):
        return {'ok': True, 'card_id': CARD_HASTY, 'side': side,
                'registered': False, 'already': True, 'turn': gs.turn,
                'choices': list(HASTY_CHOICES), 'assumption': ASSUMPTION}
    marks.append({'side': side, 'turn': gs.turn})
    _log(gs, CARD_HASTY, 'hasty_registered', side=side, turn=gs.turn,
         choices=list(HASTY_CHOICES))
    return {'ok': True, 'card_id': CARD_HASTY, 'side': side, 'registered': True,
            'turn': gs.turn, 'choices': list(HASTY_CHOICES),
            'assumption': ASSUMPTION}


def _hasty_active(gs, side):
    return any(mark['side'] == side and mark['turn'] == getattr(gs, 'turn', None)
               for mark in _state(gs)['hasty'])


def on_unit_deployed(actions, side, deployed):
    """`hasty_reinforcements` 部署钩子：本回合该方友方在场部署/加入 ⇒ 随机三选一。"""
    gs = _gs(actions)
    if gs is None or side not in gs.players or deployed is None:
        return None
    if not _hasty_active(gs, side):
        return None
    if getattr(deployed, 'owner', None) != side:
        return None
    if not on_board(gs, deployed):
        return None
    rng = random_ops.effect_rng(actions)
    choice = rng.choose(list(HASTY_CHOICES))
    if choice == 'stats':
        deployed.attack_delta += 1
        deployed.defense_delta += 1
        applied = {'attack_delta': 1, 'defense_delta': 1}
    elif choice == 'blitz':
        deployed.granted_keywords.add('blitz')
        applied = {'keyword': 'blitz'}
    else:
        deployed.granted_keywords.add('ambush')
        applied = {'keyword': 'ambush'}
    _log(gs, CARD_HASTY, 'hasty_applied', side=side, unit=deployed.inst,
         choice=choice)
    return {'ok': True, 'card_id': CARD_HASTY, 'side': side, 'unit': deployed.inst,
            'choice': choice, 'applied': applied, 'turn': gs.turn,
            'assumption': ASSUMPTION}


# ── 5. on_the_horizon ───────────────────────────────────────────────────
def run_on_the_horizon(actions, side):
    """`on_the_horizon`：本回合所有友方单位具有免疫且「无法攻击敌方总部」。"""
    gs = _gs(actions)
    if gs is None or side not in gs.players:
        return _fail('invalid_side_or_state')
    units = _friendly_units(gs, side)
    granted = []
    for unit in units:
        immunity.grant_unit(unit, turn=gs.turn)
        flags = getattr(unit, 'protect_flags', None)
        if flags is None:
            flags = set()
            unit.protect_flags = flags
        flags.add(HQ_ATTACK_FLAG)
        granted.append(unit.inst)
    _state(gs)['horizon'] = [row for row in _state(gs)['horizon']
                             if row['turn'] == gs.turn and row['side'] != side]
    _state(gs)['horizon'].append({'side': side, 'turn': gs.turn,
                                  'units': list(granted)})
    _log(gs, CARD_HORIZON, 'on_the_horizon', side=side, turn=gs.turn,
         units=len(granted))
    return {'ok': True, 'card_id': CARD_HORIZON, 'side': side, 'turn': gs.turn,
            'units': granted, 'count': len(granted),
            'immunity': True, 'flag': HQ_ATTACK_FLAG, 'assumption': ASSUMPTION}


def on_the_horizon_active(gs, side):
    """本回合该方是否仍持有 on_the_horizon 的标记（纯函数）。"""
    if gs is None:
        return False
    for row in _state(gs)['horizon']:
        if row['side'] == side and row['turn'] == getattr(gs, 'turn', None):
            return True
    return False


def expire_turn_marks(gs):
    """回收过期的 `on_the_horizon` 限制标记（免疫靠 `immunity_until` 自动过期）。

    只撤本层写过的 `protect_flags`；返回回收明细；没有过期项 ⇒ 空列表。
    """
    if gs is None:
        return []
    state = _state(gs)
    current = getattr(gs, 'turn', 0)
    expired = [row for row in state['horizon'] if row['turn'] < current]
    reverted = []
    for row in expired:
        state['horizon'].remove(row)
        for inst_id in row['units']:
            unit = None
            for player in gs.players.values():
                for candidate in player.units_on_board():
                    if candidate is not None and candidate.inst == inst_id:
                        unit = candidate
                        break
                if unit is not None:
                    break
            if unit is not None:
                flags = getattr(unit, 'protect_flags', None) or set()
                flags.discard(HQ_ATTACK_FLAG)
                unit.protect_flags = flags
            reverted.append({'inst': inst_id, 'side': row['side'],
                             'turn': row['turn']})
    if reverted:
        _log(gs, CARD_HORIZON, 'horizon_expired', count=len(reverted), turn=current)
    return reverted


def on_turn_end(actions):
    """回合结束入口（等价于 `expire_turn_marks(actions.gs)`；方便 Lead 挂钩）。"""
    gs = _gs(actions)
    if gs is None:
        return []
    return expire_turn_marks(gs)
