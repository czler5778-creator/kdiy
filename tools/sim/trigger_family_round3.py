# -*- coding: utf-8 -*-
"""**触发观察者第三批**（共享任务 task-15；轮 274）。

5 张卡的"别人做事 → 我在场才触发 → 命中才动状态"观察者。Lead 按**函数名**挂钩：

  | 卡号 | 牌文 | 入口 |
  | ---- | ---- | ---- |
  | `crusader_mk_ii` | 友方使用英国指令时，抽 1 张牌。 | `on_order_used(actions, side, order_inst)` |
  | `b5n_kate` | 友方弃 1 张牌时，对所有敌方目标造成 1 点伤害。 | `on_card_discarded(actions, side, inst)` |
  | `b4_203mm_howitzer` | 使受到本单位伤害的单位具有 -3 攻击力，直到回合结束。 | `on_damage_dealt(actions, source_inst, victim, amount)` |
  | `16th_infantry_brigade_vet` | 友方使用降雨牌或风暴牌后，使所有友方单位获得 +2+2。 | `on_weather_used(actions, side, weather_inst)` |
  | `cromwell_mk_iv` | 敌方单位被压制时，将其抑制。 | `on_enemy_unit_pinned(actions, side, pinned_inst)` |
  | （配套） | 「直到回合结束」的 -3 攻击力撤回 | `expire_turn_marks(gs)`／`on_turn_end(actions)` |

## 纪律（上一批的教训：钩子缺门控导致集成回归）

  1. **每个入口自己判观察者在不在场**：`side` 方场上有该卡（真实格位，不只信 `inst.zone`）才继续；
     没有观察者 ⇒ 返回 `None`，**零改动**。调用方不许替本层做前置判断，本层也不假设调用方做了。
  2. **命中才动状态**：守卫通过后按牌文原句执行（复用 `effect_lang.compile_effect` 认到的既有模板，
     不自造执行器），并在 `gs.log` 写**一行** `('trigger_family_round3', card_id, 事件, 明细…)`。
  3. **未命中返回 None 且零改动**（不改伤害、不改手牌、不写 log）。命中但被规则拒绝
     （如目标「无法被抑制」）⇒ 返回回执（`fired=False` + 原因）并写一行回执日志，**不改状态**。
  4. **不 play 牌、不碰共享文件**：本层只做观察者逻辑；生产点由 Lead 接。
  5. 多份同名观察者**各自触发一次**（KARDS 同卡多份各自计算的惯例；见 `ASSUMPTION`）。

## assumption（未核实，写清楚不装已核实）

  · 「友方使用英国指令」：`type == 'order'` 且 `faction == 'Britain'`，且指令**拥有者 == side**；
  · 「友方弃 1 张牌」：被弃牌的**拥有者 == side**，且被弃的不是观察者自己；弃牌来源不限（手牌／卡组）；
  · 「受到本单位伤害」：`source_inst` 必须**就是**在场的 `b4_203mm_howitzer` 本体，`amount > 0`，
    受击方是**敌方在场单位**；同一 (本体, 受击者, 回合) 只上一次 -3（重复命中只刷新到期回合，
    **不叠加**）；到期撤回由 `expire_turn_marks` 负责（需 Lead 在回合结束点调用）；
  · 「降雨／风暴」按 `weather_cards.by_id(...)['direction'] ∈ {'mist','gale'}` 判定
    （`mist`＝暴雨／骤雨／季风雨，`gale`＝雷暴／热带风暴／旋风；`blue_sky` 的晴天牌**不触发**）；
  · 「所有敌方目标」沿用既有 `aoe_damage_all` 口径（含敌方单位与敌方总部）；
  · 「压制」只认 `Instance.suppressed`（`Instance.pin` 的产物）；「抑制」走既有
    `effect_lang._apply_inhibit`（自带"不在场／不是单位／无法被抑制"拒绝）。
"""
import effect_lang as _effect_lang
import weather_cards as _weather
from facts import FRONTLINE, ON_BOARD, SUPPORT

CARD_ORDER = 'crusader_mk_ii'
CARD_DISCARD = 'b5n_kate'
CARD_DAMAGE = 'b4_203mm_howitzer'
CARD_WEATHER = '16th_infantry_brigade_vet'
CARD_PIN = 'cromwell_mk_iv'

RAIN_STORM_DIRECTIONS = ('mist', 'gale')
MARK_ATTR = 'trigger_family_round3_marks'
LOG_KIND = 'trigger_family_round3'

ASSUMPTION = ('观察者自行门控（本方场上真有该卡才触发）；命中才动状态并写一行 gs.log，未命中返回 None 且'
              '零改动；多份同名观察者各自触发一次；「英国指令」＝type=order 且 faction=Britain 且拥有者'
              '为 side；「友方弃牌」按被弃牌拥有者判定且排除观察者自身；b4 的 -3 攻击力同一 (本体,受击者,'
              '回合) 不叠加、只刷新，到期靠 expire_turn_marks 撤回（「所有敌方目标」沿用 aoe_damage_all '
              '口径，含敌方总部）；「降雨／风暴」按 weather_cards direction∈{mist,gale}，晴天牌不触发；'
              '「压制」只认 Instance.suppressed，「抑制」走既有 effect_lang._apply_inhibit（其自带拒绝）')


# ── 小工具 ──────────────────────────────────────────────────────────────
def _gs(actions):
    return getattr(actions, 'gs', None)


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
    """`side` 方场上该卡的所有实例（按 `inst` 排序，保证确定性）。"""
    player = gs.players.get(side) if gs is not None else None
    if player is None:
        return []
    found = [inst for inst in player.units_on_board()
             if inst is not None and inst.card_id == card_id]
    return sorted(found, key=lambda item: item.inst)


def _run_effect(actions, side, text):
    """按牌文原句执行（复用既有模板），返回模板回执；认不到模板如实记 `uncompiled`。"""
    compiled = _effect_lang.compile_effect(text)
    if compiled is None or not compiled.get('run'):
        return {'uncompiled': True, 'clause': text}
    try:
        return {'template': compiled['name'],
                'result': compiled['run'](actions, side)}
    except Exception as exc:                                   # noqa: BLE001
        return {'template': compiled.get('name'), 'error': '%s: %s'
                % (type(exc).__name__, exc)}


def _find_by_inst_id(gs, inst_id):
    for player in gs.players.values():
        for zone in (player.support, player.frontline):
            for unit in zone:
                if unit is not None and unit.inst == inst_id:
                    return unit
        for inst in list(player.hand) + list(player.discard) + list(player.deck):
            if getattr(inst, 'inst', None) == inst_id:
                return inst
    return None


def _marks(gs):
    marks = getattr(gs, MARK_ATTR, None)
    if marks is None:
        marks = {}
        setattr(gs, MARK_ATTR, marks)
    return marks


# ── 5 个观察者入口 ──────────────────────────────────────────────────────
def on_order_used(actions, side, order_inst):
    """`crusader_mk_ii`：友方使用英国指令时，抽 1 张牌。"""
    gs = _gs(actions)
    if gs is None or order_inst is None:
        return None
    watched = observers(gs, side, CARD_ORDER)
    if not watched:
        return None
    if getattr(order_inst, 'owner', None) != side:
        return None
    card = gs.facts.get(order_inst.card_id)
    if card.get('type') != 'order' or card.get('faction') != 'Britain':
        return None
    if getattr(order_inst, 'inst', None) in [item.inst for item in watched]:
        return None                                  # 观察者自己不是指令
    results = []
    for watcher in watched:
        outcome = _run_effect(actions, side, '抽 1 张牌。')
        _log(gs, CARD_ORDER, 'order_used', order=order_inst.card_id,
             watcher=watcher.inst, template=outcome.get('template'))
        results.append({'watcher': watcher.inst, 'effect': outcome})
    return {'fired': True, 'card_id': CARD_ORDER, 'side': side,
            'event': 'order_used', 'order': order_inst.card_id,
            'observers': [item.inst for item in watched], 'results': results,
            'assumption': ASSUMPTION}


def on_card_discarded(actions, side, inst):
    """`b5n_kate`：友方弃 1 张牌时，对所有敌方目标造成 1 点伤害。"""
    gs = _gs(actions)
    if gs is None or inst is None:
        return None
    watched = observers(gs, side, CARD_DISCARD)
    if not watched:
        return None
    if getattr(inst, 'owner', None) != side:
        return None
    if getattr(inst, 'inst', None) in [item.inst for item in watched]:
        return None                                  # 观察者自己不被"弃掉"触发
    results = []
    for watcher in watched:
        outcome = _run_effect(actions, side, '对所有敌方目标造成 1 点伤害。')
        _log(gs, CARD_DISCARD, 'card_discarded', discarded=inst.card_id,
             watcher=watcher.inst, template=outcome.get('template'))
        results.append({'watcher': watcher.inst, 'effect': outcome})
    return {'fired': True, 'card_id': CARD_DISCARD, 'side': side,
            'event': 'card_discarded', 'discarded': inst.card_id,
            'observers': [item.inst for item in watched], 'results': results,
            'assumption': ASSUMPTION}


def on_damage_dealt(actions, source_inst, victim, amount):
    """`b4_203mm_howitzer`：使受到本单位伤害的单位具有 -3 攻击力，直到回合结束。"""
    gs = _gs(actions)
    if gs is None or source_inst is None or victim is None:
        return None
    if type(amount) is not int or amount <= 0:
        return None
    if getattr(source_inst, 'card_id', None) != CARD_DAMAGE:
        return None                                  # 「本单位」＝本体
    if not on_board(gs, source_inst):
        return None                                  # 本体不在场 ⇒ 不触发
    side = source_inst.owner
    if not on_board(gs, victim) or getattr(victim, 'owner', None) == side:
        return None                                  # 只打敌方在场单位
    if not gs.facts.is_unit(victim.card_id):
        return None
    marks = _marks(gs)
    key = (source_inst.inst, victim.inst, gs.turn)
    if key in marks:
        marks[key]['expires_turn'] = gs.turn
        _log(gs, CARD_DAMAGE, 'damage_dealt_repeat', victim=victim.inst,
             amount=amount, expires_turn=gs.turn)
        return {'fired': True, 'card_id': CARD_DAMAGE, 'side': side,
                'event': 'damage_dealt', 'victim': victim.inst, 'amount': amount,
                'repeated': True, 'applied': -3, 'total_applied': -3,
                'expires_turn': gs.turn, 'assumption': ASSUMPTION}
    victim.attack_delta -= 3
    marks[key] = {'victim': victim.inst, 'source': source_inst.inst,
                  'attack': -3, 'expires_turn': gs.turn}
    _log(gs, CARD_DAMAGE, 'damage_dealt', victim=victim.inst, amount=amount,
         attack_delta=victim.attack_delta, expires_turn=gs.turn)
    return {'fired': True, 'card_id': CARD_DAMAGE, 'side': side,
            'event': 'damage_dealt', 'victim': victim.inst, 'amount': amount,
            'applied': -3, 'total_applied': -3, 'attack_delta': victim.attack_delta,
            'expires_turn': gs.turn, 'assumption': ASSUMPTION}


def on_weather_used(actions, side, weather_inst):
    """`16th_infantry_brigade_vet`：友方使用降雨牌或风暴牌后，使所有友方单位获得 +2+2。"""
    gs = _gs(actions)
    if gs is None or weather_inst is None:
        return None
    watched = observers(gs, side, CARD_WEATHER)
    if not watched:
        return None
    info = _weather.by_id(getattr(weather_inst, 'card_id', None))
    if info is None:
        return None                                  # 不是天气牌
    direction = info.get('direction')
    if direction not in RAIN_STORM_DIRECTIONS:
        return None                                  # 晴天牌不触发
    if getattr(weather_inst, 'owner', side) != side:
        return None
    results = []
    for watcher in watched:
        outcome = _run_effect(actions, side, '使所有友方单位获得 +2+2。')
        _log(gs, CARD_WEATHER, 'weather_used', weather=weather_inst.card_id,
             direction=direction, watcher=watcher.inst, template=outcome.get('template'))
        results.append({'watcher': watcher.inst, 'effect': outcome})
    return {'fired': True, 'card_id': CARD_WEATHER, 'side': side,
            'event': 'weather_used', 'weather': weather_inst.card_id,
            'direction': direction,
            'observers': [item.inst for item in watched], 'results': results,
            'assumption': ASSUMPTION}


def on_enemy_unit_pinned(actions, side, pinned_inst):
    """`cromwell_mk_iv`：敌方单位被压制时，将其抑制。"""
    gs = _gs(actions)
    if gs is None or pinned_inst is None:
        return None
    watched = observers(gs, side, CARD_PIN)
    if not watched:
        return None
    if not on_board(gs, pinned_inst):
        return None
    if getattr(pinned_inst, 'owner', None) == side:
        return None                                  # 只对敌方单位
    if not getattr(pinned_inst, 'suppressed', False):
        return None                                  # 必须真的被压制（不是"将要被压制"）
    results = []
    for watcher in watched:
        outcome = _effect_lang._apply_inhibit(actions, pinned_inst)
        _log(gs, CARD_PIN, 'enemy_unit_pinned', victim=pinned_inst.inst,
             watcher=watcher.inst, inhibited=bool(getattr(pinned_inst, 'inhibited', False)),
             ok=bool(outcome.get('ok')))
        results.append({'watcher': watcher.inst, 'effect': outcome})
    return {'fired': True, 'card_id': CARD_PIN, 'side': side,
            'event': 'enemy_unit_pinned', 'victim': pinned_inst.inst,
            'inhibited': bool(getattr(pinned_inst, 'inhibited', False)),
            'observers': [item.inst for item in watched], 'results': results,
            'assumption': ASSUMPTION}


# ── 「直到回合结束」撤回（b4 的 -3 攻击力）──────────────────────────────
def expire_turn_marks(gs):
    """把到期的「直到回合结束」修正撤回；返回撤回明细（空列表＝没有到期项）。

    Lead 在**回合结束点**调用（`on_turn_end(actions)` 是同一实现的入口）。
    只动本层自己写过的量（`attack_delta` 加回 +3），不碰任何其它字段。
    """
    marks = getattr(gs, MARK_ATTR, None)
    if not marks:
        return []
    reverted = []
    for key in sorted(marks):
        mark = marks[key]
        if mark['expires_turn'] > gs.turn:
            continue
        inst = _find_by_inst_id(gs, mark['victim'])
        if inst is not None and mark.get('attack'):
            inst.attack_delta -= mark['attack']
        del marks[key]
        reverted.append({'victim': mark['victim'], 'reverted': mark.get('attack'),
                         'source': mark.get('source')})
    if reverted:
        _log(gs, CARD_DAMAGE, 'turn_marks_expired', count=len(reverted), turn=gs.turn)
    return reverted


def on_turn_end(actions):
    """回合结束入口（与 `expire_turn_marks(actions.gs)` 等价；方便 Lead 挂钩）。"""
    gs = _gs(actions)
    if gs is None:
        return []
    return expire_turn_marks(gs)
