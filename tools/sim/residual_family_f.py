# -*- coding: utf-8 -*-
"""**残余触发／封印批次 F**（共享任务 task-38；轮 283）。

四张卡各一个入口，Lead 按名挂钩：

  | 卡号 | 牌文 | 入口 |
  | ---- | ---- | ---- |
  | `b26_marauder` | 友方非指向部署触发两次。 | `deploy_trigger_multiplier(gs, side, trigger=None) -> int` ＋ `on_friendly_deploy_trigger(actions, side, deployed, trigger)` |
  | `petlyakov_pe2ft` | 双方部署无法触发。 | `deploy_triggers_blocked(gs, side) -> bool` ＋ `on_deploy_trigger(actions, side, deployed, trigger)` |
  | `35th_mountain_rifles` | 被从卡组中移除时，改为加入战场。 | `on_removed_from_deck(actions, side, inst)` |
  | `43e_rgiment_motoris` | 本单位失去动员时，完全修复所有友方单位。 | `on_mobilization_lost(actions, side, inst)` |

## 既有口径复用（不改它们）

  · **触发重放**：`effects_trigger_dispatch.fire_trigger(actions, side, event, kind=None)`（既有派发入口，
    按事件种类筛观察者）与 `run_trigger(actions, source, plan, event=None)`（单观察者派发）；
  · **压制/修复**：`Instance.damage` 是伤害字段，「完全修复」＝把它写回 0（既有伤害模型不需要额外入口）；
  · **入场落点**：与 `named_add_and_veteran._add_to_board` 同法（支援优先、满则拒绝——本层按 Lead 要求
    **不塞手牌**）；加入的单位写 `deployed_turn = gs.turn`；
  · **「动员」**：`card_word_filters.matches_word(facts, inst, '动员')`（委托 `keywords.has_word`）；
    本卡只处理"失去动员"事件本身（事件由 Lead 派发），不重建动员语义。

## 纪律

  · **observer 自判本体/在场（真实格位）**：本体不在场 ⇒ `None`／`{'ok': False, …}` 且零改动；
  · 命中才动状态 + 写一行 `('residual_family_f', …)`；**被封印**的部署触发也记一行（那是封印生效的观测点）；
  · 不 play 牌；**性能**：代码里绝不构造 `CardFacts()`（同类查询走模块级缓存）。

## assumption（未核实）

  · `b26_marauder`：纯函数 `deploy_trigger_multiplier(gs, side, trigger=None)`——本体在场且**判断不出指向**时
    返回 `2`（牌文本意＝非指向触发翻倍；`trigger` 显式带指向证据才返回 `1`）；「指向」证据＝
    `trigger` 里 `requires_target`/`targets`/`targeting` 为真，或 plan 的 params 里同名字段为真；
    重放一次由 `on_friendly_deploy_trigger` 负责：`trigger` 是事件（dict/带 `.kind`）⇒ `fire_trigger` 重放；
    `trigger` 带 `source`+`plan` ⇒ `run_trigger` 重放；重放期间置 `repeat` 标记，`on_friendly_deploy_trigger`
    在重放中再次被调 ⇒ 直接 `None`（**防无限递归**）；重放只做一次；
  · `petlyakov_pe2ft`：「双方部署无法触发」⇒ `deploy_triggers_blocked` 对**任一方**都返回 True
    （只要任一方场上真有本体）；`on_deploy_trigger` 返回 `{'blocked': True}` 供主派发处跳过；
  · `35th_mountain_rifles`：「改为加入战场」＝把**同一实例**放上支援阵线（`place`＋`move_to`），
    支援满 ⇒ 拒绝（不塞手牌）；每个实例只复活一次（`gs` 级一次性标记，防"再次从卡组移除"循环）；
    已在场上（真实格位）⇒ `None`（避免重复加入）；
  · `43e_rgiment_motoris`：只处理"本单位失去动员"事件（事件由 Lead 派发）；命中后把该方**所有场上**单位
    `damage = 0`；本体必须在场（真实格位）；
  · 所有拒绝路径零改动、不 play 牌；纯函数（`deploy_trigger_multiplier`/`deploy_triggers_blocked`）
    **零副作用、不写 log**。
"""
import effects_trigger_dispatch as _dispatch
from facts import FRONTLINE, HAND, ON_BOARD, SUPPORT

CARD_B26 = 'b26_marauder'
CARD_PE2FT = 'petlyakov_pe2ft'
CARD_MOUNTAIN = '35th_mountain_rifles'
CARD_43E = '43e_rgiment_motoris'

LOG_KIND = 'residual_family_f'
STATE_KEY = 'residual_family_f_state'

_REPEAT_FLAG = 'residual_family_f_repeating'

ASSUMPTION = ('b26_marauder 的 multiplier 在本体在场且 trigger 无指向证据时返回 2、显式指向证据才返回 1；重放一次'
              '（事件⇒fire_trigger／source+plan⇒run_trigger），重放期间置 repeat 标记防递归；petlyakov_pe2ft 只要任一方'
              '场上有本体就对双方封印（on_deploy_trigger 返回 blocked=True 由 Lead 主派发处跳过）；35th_mountain_rifles'
              ' 用同一实例上支援阵线（支援满拒绝、不塞手牌）、每实例只复活一次、已在场则 None；43e_rgiment_motoris 只处理'
              '失去动员事件、命中后该方所有场上单位 damage=0；observer 自判本体/在场（真实格位）；纯函数零副作用不写 log；'
              '拒绝路径零改动；代码里零 CardFacts()')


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


def _other(side):
    return 'opp' if side == 'self' else 'self'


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


def _state(gs):
    store = getattr(gs, STATE_KEY, None)
    if store is None:
        store = {'resurrected': set()}
        setattr(gs, STATE_KEY, store)
    store.setdefault('resurrected', set())
    return store


def _on_board_with_card(gs, side, card_id):
    """该方场上**真在格位里**的该卡实例（按 inst 排序，确定性）。"""
    player = gs.players.get(side) if gs is not None else None
    if player is None:
        return []
    found = [inst for inst in player.units_on_board()
             if inst is not None and inst.card_id == card_id and on_board(gs, inst)]
    return sorted(found, key=lambda item: item.inst)


def _trigger_targets(trigger):
    """`trigger` 是否带"指向"证据：dict／对象字段 requires_target|targets|targeting；
    或 `(head, kind, params)` 三元组的 params 里同名字段。判断不出 ⇒ False（按非指向）。"""
    if trigger is None:
        return False
    if isinstance(trigger, dict):
        for key in ('requires_target', 'targets', 'targeting'):
            if trigger.get(key):
                return True
        plan = trigger.get('plan')
        if plan is not None:
            return _trigger_targets(plan)
        return False
    if isinstance(trigger, (tuple, list)):
        for item in trigger:
            if isinstance(item, dict):
                for key in ('requires_target', 'targets', 'targeting'):
                    if item.get(key):
                        return True
        return False
    for key in ('requires_target', 'targets', 'targeting'):
        if getattr(trigger, key, None):
            return True
    return False


def _event_kind(trigger):
    if isinstance(trigger, dict):
        return trigger.get('kind')
    return getattr(trigger, 'kind', None)


# ── 1. b26_marauder ─────────────────────────────────────────────────────
def deploy_trigger_multiplier(gs, side, trigger=None):
    """`b26_marauder`：本体在场且触发**非指向** ⇒ 2；否则 1。纯函数（不写 log）。"""
    if gs is None or side not in gs.players:
        return 1
    if not _on_board_with_card(gs, side, CARD_B26):
        return 1
    if _trigger_targets(trigger):
        return 1
    return 2


def on_friendly_deploy_trigger(actions, side, deployed, trigger):
    """`b26_marauder`：把同一部署触发**再执行一次**（带 repeat 标记防递归）。"""
    gs = _gs(actions)
    if gs is None or side not in gs.players or trigger is None:
        return None
    watched = _on_board_with_card(gs, side, CARD_B26)
    if not watched:
        return None
    if deployed is not None:
        if getattr(deployed, 'owner', None) != side:
            return None
        if not on_board(gs, deployed):
            return None
    if getattr(gs, _REPEAT_FLAG, False):
        return None                                     # 重放进行中 ⇒ 防递归
    if _trigger_targets(trigger):
        return {'ok': True, 'card_id': CARD_B26, 'side': side,
                'replayed': False, 'skipped': 'targeted_trigger',
                'multiplier': 1, 'assumption': ASSUMPTION}
    replayed = None
    setattr(gs, _REPEAT_FLAG, True)
    try:
        if _event_kind(trigger) is not None:
            replayed = _dispatch.fire_trigger(actions, side, trigger,
                                              kind=_event_kind(trigger))
        elif isinstance(trigger, dict) and trigger.get('source') is not None \
                and trigger.get('plan') is not None:
            replayed = [_dispatch.run_trigger(actions, trigger['source'],
                                              trigger['plan'], trigger.get('event'))]
        else:
            return _fail('unsupported_trigger',
                         trigger_type=type(trigger).__name__)
    finally:
        setattr(gs, _REPEAT_FLAG, False)
    _log(gs, CARD_B26, 'deploy_trigger_replayed', side=side,
         deployed=getattr(deployed, 'inst', None),
         observers=[item.inst for item in watched],
         replayed=len(replayed or []))
    return {'ok': True, 'card_id': CARD_B26, 'side': side,
            'deployed': getattr(deployed, 'inst', None),
            'multiplier': 2, 'replayed': len(replayed or []),
            'results': replayed, 'observers': [item.inst for item in watched],
            'assumption': ASSUMPTION}


# ── 2. petlyakov_pe2ft ──────────────────────────────────────────────────
def deploy_triggers_blocked(gs, side=None):
    """`petlyakov_pe2ft`：任一方场上有本体 ⇒ 双方部署触发都被封印（True）。纯函数。"""
    if gs is None:
        return False
    sides = (side,) if side in gs.players else tuple(gs.players)
    for candidate in sides:
        if _on_board_with_card(gs, candidate, CARD_PE2FT):
            return True
    return False


def on_deploy_trigger(actions, side, deployed, trigger):
    """`petlyakov_pe2ft`：封印生效时返回 `{'blocked': True}`（主派发处据此跳过）。"""
    gs = _gs(actions)
    if gs is None or side not in gs.players:
        return None
    if not deploy_triggers_blocked(gs):
        return {'blocked': False}
    _log(gs, CARD_PE2FT, 'deploy_trigger_sealed', side=side,
         deployed=getattr(deployed, 'inst', None),
         kind=_event_kind(trigger))
    return {'ok': True, 'blocked': True, 'card_id': CARD_PE2FT, 'side': side,
            'deployed': getattr(deployed, 'inst', None),
            'reason': '「双方部署无法触发」封印生效，主派发处应跳过本次部署触发',
            'assumption': ASSUMPTION}


# ── 3. 35th_mountain_rifles ─────────────────────────────────────────────
def on_removed_from_deck(actions, side, inst):
    """`35th_mountain_rifles`：从卡组被移除 ⇒ 改为加入战场（支援优先，满则拒绝；每实例一次）。"""
    gs = _gs(actions)
    if gs is None or side not in gs.players or inst is None:
        return None
    if getattr(inst, 'card_id', None) != CARD_MOUNTAIN:
        return None
    if getattr(inst, 'owner', None) != side:
        return None
    state = _state(gs)
    inst_id = getattr(inst, 'inst', None)
    if inst_id in state['resurrected']:
        return None                                     # 已复活过一次 ⇒ 防循环
    if on_board(gs, inst):
        return None                                     # 已在场上 ⇒ 不重复加入
    player = gs.players[side]
    if player.free_slots(SUPPORT) <= 0:
        return _fail('support_full', free=player.free_slots(SUPPORT))
    if inst in player.deck:
        player.deck.remove(inst)
    slot = player.place(inst, SUPPORT)
    if slot is None:                                    # 预检后不可达
        return _fail('place_failed')
    inst.move_to(SUPPORT)
    inst.deployed_turn = getattr(gs, 'turn', 0)
    state['resurrected'].add(inst_id)
    _log(gs, CARD_MOUNTAIN, 'removed_from_deck_joined', side=side,
         inst=inst_id, slot=slot)
    return {'ok': True, 'card_id': CARD_MOUNTAIN, 'side': side, 'inst': inst_id,
            'where': SUPPORT, 'slot': slot,
            'deployed_turn': getattr(gs, 'turn', 0), 'assumption': ASSUMPTION}


# ── 4. 43e_rgiment_motoris ──────────────────────────────────────────────
def on_mobilization_lost(actions, side, inst):
    """`43e_rgiment_motoris`：本体失去动员 ⇒ 该方所有场上单位完全修复（damage=0）。"""
    gs = _gs(actions)
    if gs is None or side not in gs.players or inst is None:
        return None
    if getattr(inst, 'card_id', None) != CARD_43E:
        return None
    if not on_board(gs, inst):
        return None
    healed = []
    for unit in gs.players[side].units_on_board():
        if unit is None:
            continue
        before = getattr(unit, 'damage', 0)
        if before:
            unit.damage = 0
            healed.append({'inst': unit.inst, 'damage_before': before})
    _log(gs, CARD_43E, 'mobilization_lost', side=side,
         source=inst.inst, healed=[row['inst'] for row in healed])
    return {'ok': True, 'card_id': CARD_43E, 'side': side, 'source': inst.inst,
            'healed': healed, 'count': len(healed), 'assumption': ASSUMPTION}
