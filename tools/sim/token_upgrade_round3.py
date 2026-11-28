# -*- coding: utf-8 -*-
"""**抽／弃／转换族**（共享任务 task-31；轮 281）。

四张卡各一个入口，Lead 按名挂钩：

  | 卡号 | 牌文 | 入口 |
  | ---- | ---- | ---- |
  | `pact_of_steel` | 双方玩家抽 1 张牌，弃掉花费更低的那张，再重复三次。 | `run_pact_of_steel(actions, side)` |
  | `scrap_metal` | 选择并弃 1 张单位以抽 1 张牌。若是被收缴单位，获得 4 个指挥点。 | `run_scrap_metal(actions, side, target=None)` |
  | `royal_sussex_regiment` | 友方“爆破”造成的伤害 +1。友方“计划”抽取的卡牌数 +1。友方“生产”增加的指挥点数 +1。 | `blast_damage_bonus(gs, side=None)` / `plan_draw_bonus(gs, side=None)` / `production_cp_bonus(gs, side=None)` |
  | `universal_carrier` | 友方“计划”具有 -1 花费。友方使用“计划”时，将 1 张“爆破”加入手中。 | `plan_cost_delta(gs, inst)` ＋ `on_plan_used(actions, side)` |

## 令牌（token）与既有口径

  · 令牌卡在卡池里是**真卡**：`plan`（指令 2 费「抽 1 张牌」）、`blast`（指令 0 费「对 1 个单位造成 1 点伤害」）、
    `production`（指令 0 费「获得 1 个指挥点」）、`from_the_people`（指令 3 费「对 1 个单位造成 3 点伤害」）；
    本层**不重写它们的结算**，只提供"加成查询"（三个纯函数）与"入手"入口，Lead 把纯函数接进各自结算点；
  · 抽牌走 `actions.deck.draw(side, n, actions=actions)`（`Deck.draw` 自带疲劳/溢出回执）；
  · 弃牌写点＝`player.hand.remove(inst)` → `inst.move_to('discard')` → `player.discard.append(inst)`
    （与 `group_buff_and_discard_draw.on_enemy_discard` 同法）；
  · 「被收缴」＝ **`inst.inst in gs.seized_copies`**（R44：`event_hooks.on_seize` 写入的复制实例 id，
    `cost_aura_round2._is_seized` 同口径）；本层按同一判据读，不另立标记；
  · 「加入手牌」＝ `develop_capture` 同口径：`facts.HAND_LIMIT` 预检 → `gs.new_instance(card_id, side, 'hand')`
    → `hand.append`；手牌满 ⇒ 拒绝且零改动。

## 纪律

  · **纯函数不写 log**（`blast_damage_bonus`/`plan_draw_bonus`/`production_cp_bonus`/`plan_cost_delta` 会被每帧调用，
    每次写日志会撑爆 `gs.log`；它们只返回值、零副作用）；只有**事件入口**（`run_*`/`on_plan_used`）命中才写一行；
  · 未命中/非法目标 ⇒ `{'ok': False, 'reason': …}` 且**零改动**；
  · 不 play 牌；**性能**：代码里绝不构造 `CardFacts()`，兵种/花费查询走模块级缓存。

## assumption（未核实）

  · `pact_of_steel`：「弃掉花费更低的那张」按**各自手牌里花费最低的那张**（不是"刚抽到的那张"）；
    同费时**优先弃刚抽到的那张**（仍同费则取手牌中最靠前的一张）；花费用**印刷 cost**（不吃减费光环）；
    双方各执行 4 轮；某方手牌为空 ⇒ 该轮跳过该方的弃牌（如实记 `skipped`）； decks 空由 `Deck.draw` 的疲劳口径处理；
  · `scrap_metal`：`target` 必须是 `side` 手牌里的**单位牌**（非单位⇒拒绝）；结算顺序＝先弃、再判收缴加 4 CP、最后抽 1；
  · `royal_sussex_regiment` 三个纯函数：按"该方场上有本体（真实格位）"返回 `1`，否则 `0`；
    可选 `side=` 精确到某方；**不传 `side` 时**返回"任一方在场即为 1"（同时在场也是 1；要消歧请传 side）；
    「+1 伤害／+1 抽牌数／+1 指挥点」的**结算点由 Lead 接**（本层不改令牌结算）；
  · `universal_carrier`：`plan_cost_delta(gs, inst)` 只在 `inst` 是**手牌里的「计划」**且其拥有者场上
    （真实格位）有本体时返回 `-1`，否则 `0`；`on_plan_used(actions, side)` 在"该方场上有本体"时把 1 张
    「爆破」加入该方手牌（手牌满则拒绝）。
"""
import random_ops                      # noqa: F401   （本层目前不用随机；保留给 Lead 后续扩展）
from facts import HAND, HAND_LIMIT, ON_BOARD, SUPPORT

CARD_PACT = 'pact_of_steel'
CARD_SCRAP = 'scrap_metal'
CARD_SUSSEX = 'royal_sussex_regiment'
CARD_CARRIER = 'universal_carrier'

TOKEN_PLAN = 'plan'
TOKEN_BLAST = 'blast'
TOKEN_PRODUCTION = 'production'

LOG_KIND = 'token_upgrade_round3'
STATE_KEY = 'token_upgrade_round3_state'

PACT_ROUNDS = 4
SCRAP_CP = 4
SUSSEX_BONUS = 1
CARRIER_PLAN_DELTA = -1
HAND_LIMIT_VALUE = int(HAND_LIMIT.value)
UNIT_TYPES = ('infantry', 'tank', 'artillery', 'fighter', 'bomber')

_TYPE_CACHE = {}          # card_id -> 兵种
_COST_CACHE = {}          # card_id -> 印刷花费 | None

ASSUMPTION = ('pact_of_steel 每轮双方各抽 1、各自弃"手牌里花费最低的那张"（同费优先刚抽到的那张、仍同费取最靠前），'
              '花费用印刷 cost，共 4 轮，手牌为空则跳过该方弃牌；scrap_metal 的 target 必须是本方手牌里的单位牌，'
              '结算顺序＝弃→判收缴(+4 CP)→抽 1；「被收缴」＝inst.inst in gs.seized_copies（R44 同口径）；'
              'royal_sussex_regiment 三个纯函数按"该方场上有本体（真实格位）"返回 1/0，可选 side= 精确到某方，'
              '不传 side 时任一方在场即为 1，加成结算点由 Lead 接；universal_carrier 的 plan_cost_delta 只对手牌里的'
              '「计划」生效（拥有者场上有本体才 -1），on_plan_used 在场上时把 1 张爆破加入该方手牌（手牌满拒绝）；'
              '纯函数零副作用不写 log；拒绝路径零改动；代码里零 CardFacts()')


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


def unit_type(facts, card_id):
    if card_id in _TYPE_CACHE:
        return _TYPE_CACHE[card_id]
    try:
        value = facts.get(card_id).get('type')
    except Exception:                                        # noqa: BLE001
        value = None
    _TYPE_CACHE[card_id] = value
    return value


def printed_cost(facts, inst_or_id):
    """印刷花费（模块级缓存；`inst` 或卡号都接受；非整数 ⇒ None）。"""
    card_id = getattr(inst_or_id, 'card_id', inst_or_id)
    if card_id in _COST_CACHE:
        return _COST_CACHE[card_id]
    try:
        value = facts.get(card_id).get('cost')
    except Exception:                                        # noqa: BLE001
        value = None
    value = value if type(value) is int else None
    _COST_CACHE[card_id] = value
    return value


def _draw(actions, side, count=1):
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
        card.zone = HAND
        player.hand.append(card)
        drawn.append(getattr(card, 'inst', None))
    return {'side': side, 'drawn': drawn}


def _discard(gs, side, inst):
    """弃牌写点（与 `group_buff_and_discard_draw` 同法）：手牌移除 → move_to('discard') → 弃牌堆。"""
    player = gs.players[side]
    if inst in player.hand:
        player.hand.remove(inst)
    inst.move_to('discard')
    player.discard.append(inst)
    return {'inst': getattr(inst, 'inst', None), 'card_id': getattr(inst, 'card_id', None)}


def _observers(gs, side, card_id):
    """该方场上**真在格位里**的该卡实例（按 inst 排序，确定性）。"""
    player = gs.players.get(side) if gs is not None else None
    if player is None:
        return []
    found = [inst for inst in player.units_on_board()
             if inst is not None and inst.card_id == card_id and on_board(gs, inst)]
    return sorted(found, key=lambda item: item.inst)


def is_seized(gs, inst):
    """「被收缴」（R44）：实例 id 在 `gs.seized_copies` 里。"""
    seized = getattr(gs, 'seized_copies', None)
    if not seized or inst is None:
        return False
    return getattr(inst, 'inst', None) in seized


def _bonus(gs, side, card_id):
    """观察者在场加成：`side` 指定则只看该方；缺省则"任一方在场即为 1"。纯函数。"""
    if gs is None:
        return 0
    sides = (side,) if side in gs.players else tuple(gs.players)
    for candidate in sides:
        if _observers(gs, candidate, card_id):
            return SUSSEX_BONUS
    return 0


# ── 1. pact_of_steel ────────────────────────────────────────────────────
def run_pact_of_steel(actions, side):
    """`pact_of_steel`：4 轮，双方各抽 1 张并各弃"手牌里花费最低的那张"。"""
    gs = _gs(actions)
    if gs is None or side not in gs.players:
        return _fail('invalid_side_or_state')
    enemy = _other(side)
    rounds = []
    for index in range(PACT_ROUNDS):
        drawn = {}
        for current in (side, enemy):
            result = _draw(actions, current, 1)
            drawn[current] = list(result.get('drawn') or [])
        row = {'round': index + 1, 'drawn': dict(drawn), 'discarded': {}}
        for current in (side, enemy):
            player = gs.players[current]
            if not player.hand:
                row['discarded'][current] = {'skipped': 'empty_hand'}
                continue
            just_drawn = set(drawn[current])

            def sort_key(inst):
                cost = printed_cost(gs.facts, inst)
                return (cost if cost is not None else 99,
                        0 if getattr(inst, 'inst', None) in just_drawn else 1)

            victim = min(player.hand, key=sort_key)
            cost = printed_cost(gs.facts, victim)
            row['discarded'][current] = dict(_discard(gs, current, victim),
                                             cost=cost,
                                             was_drawn=getattr(victim, 'inst', None) in just_drawn)
        rounds.append(row)
    _log(gs, CARD_PACT, 'pact_of_steel', side=side, rounds=PACT_ROUNDS,
         discarded={current: len([r for r in rounds
                                 if r['discarded'].get(current, {}).get('inst')])
                    for current in (side, enemy)})
    return {'ok': True, 'card_id': CARD_PACT, 'side': side, 'rounds': rounds,
            'round_count': PACT_ROUNDS, 'assumption': ASSUMPTION}


# ── 2. scrap_metal ──────────────────────────────────────────────────────
def run_scrap_metal(actions, side, target=None):
    """`scrap_metal`：弃 1 张手牌单位抽 1 张；若该单位是被收缴的 ⇒ +4 指挥点。"""
    gs = _gs(actions)
    if gs is None or side not in gs.players:
        return _fail('invalid_side_or_state')
    if target is None:
        return _fail('target_missing')
    player = gs.players[side]
    if getattr(target, 'owner', None) != side:
        return _fail('target_not_friendly', owner=getattr(target, 'owner', None))
    if target not in player.hand:
        return _fail('target_not_in_hand')
    if unit_type(gs.facts, getattr(target, 'card_id', None)) not in UNIT_TYPES:
        return _fail('target_not_unit', card_id=getattr(target, 'card_id', None))
    seized = is_seized(gs, target)
    discarded = _discard(gs, side, target)
    # 轮 334：`b5n_kate`「友方弃 1 张牌时，对所有敌方目标造成 1 点伤害」。
    if actions is not None:
        try:
            import b5n_kate_discard as _b5n
            _b5n.on_friendly_discard(actions, side, target)
        except Exception:                        # noqa: BLE001
            pass
    cp_gained = 0
    if seized:
        player.command_points += SCRAP_CP
        cp_gained = SCRAP_CP
    drawn = _draw(actions, side, 1)
    _log(gs, CARD_SCRAP, 'scrap_metal', side=side, discarded=discarded['inst'],
         card=discarded['card_id'], seized=seized, cp_gained=cp_gained,
         drawn=len(drawn.get('drawn') or []))
    return {'ok': True, 'card_id': CARD_SCRAP, 'side': side,
            'discarded': discarded, 'seized': seized, 'cp_gained': cp_gained,
            'command_points': player.command_points,
            'drawn': drawn.get('drawn') or [], 'drew': len(drawn.get('drawn') or []),
            'hand': len(player.hand), 'assumption': ASSUMPTION}


# ── 3. royal_sussex_regiment（三个纯函数）──────────────────────────────
def blast_damage_bonus(gs, side=None):
    """`royal_sussex_regiment`：友方「爆破」造成的伤害 +1（观察者在场 ⇒ 1，否则 0）。纯函数。"""
    return _bonus(gs, side, CARD_SUSSEX)


def plan_draw_bonus(gs, side=None):
    """`royal_sussex_regiment`：友方「计划」抽取的卡牌数 +1。纯函数。"""
    return _bonus(gs, side, CARD_SUSSEX)


def production_cp_bonus(gs, side=None):
    """`royal_sussex_regiment`：友方「生产」增加的指挥点数 +1。纯函数。"""
    return _bonus(gs, side, CARD_SUSSEX)


# ── 4. universal_carrier ────────────────────────────────────────────────
def plan_cost_delta(gs, inst):
    """`universal_carrier`：友方「计划」-1 花费（只对手牌里的计划；拥有者场上有本体 ⇒ -1）。纯函数。"""
    if gs is None or inst is None:
        return 0
    if getattr(inst, 'card_id', None) != TOKEN_PLAN:
        return 0
    if getattr(inst, 'zone', None) != HAND:
        return 0
    owner = getattr(inst, 'owner', None)
    if owner not in gs.players:
        return 0
    if not _observers(gs, owner, CARD_CARRIER):
        return 0
    return CARRIER_PLAN_DELTA


def on_plan_used(actions, side):
    """`universal_carrier`：友方使用「计划」时，将 1 张「爆破」加入手中（观察者自行判在场）。"""
    gs = _gs(actions)
    if gs is None or side not in gs.players:
        return None
    watched = _observers(gs, side, CARD_CARRIER)
    if not watched:
        return None
    player = gs.players[side]
    if len(player.hand) >= HAND_LIMIT_VALUE:
        return _fail('hand_full', hand=len(player.hand))
    inst = gs.new_instance(TOKEN_BLAST, side, HAND)
    player.hand.append(inst)
    _log(gs, CARD_CARRIER, 'plan_used', side=side, added=TOKEN_BLAST,
         inst=getattr(inst, 'inst', None),
         observers=[item.inst for item in watched])
    return {'ok': True, 'card_id': CARD_CARRIER, 'side': side, 'added': TOKEN_BLAST,
            'inst': getattr(inst, 'inst', None), 'hand': len(player.hand),
            'observers': [item.inst for item in watched], 'assumption': ASSUMPTION}
