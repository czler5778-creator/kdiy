# -*- coding: utf-8 -*-
"""**揭示／隐蔽第三批**（共享任务 task-23；轮 277）。

四张卡各一个入口，Lead 按名挂钩：

  | 卡号 | 牌文 | 入口 |
  | ---- | ---- | ---- |
  | `grumman_goose` | 揭示：本回合，敌方总部被攻击时，抽 1 张牌。 | `on_revealed(actions, side, inst)` ＋ `on_enemy_hq_attacked(actions, side)` |
  | `hidden_plans` | 抉择：抽 1 张隐蔽单位 或 揭示 1 个隐蔽单位，使其获得 +1+1。 | `run_hidden_plans(actions, side, choice)` |
  | `lublin_rxiii` | 友方使用的卡牌具有情报 1。部署：揭示 1 个隐蔽单位。 | `run_deploy(actions, side, inst)` |
  | `spars` | 抉择：抽取卡组顶的单位 或 使其获得伏击和冲击。 | `run_spars(actions, side, choice, target=None)` |

## 既有口径复用（不改 `reveal_covert.py` / `reveal_effects_round2.py`）

  · 隐蔽判定／揭示动作一律走 `reveal_covert.is_covert(gs, inst)` 与 `reveal_covert.reveal(actions, inst,
    reason=…, by_side=…)`（它负责移出 `covert`、记 `revealed_turn`、发 `revealed` 事件、调既有揭示结算）；
    本层**不另写**揭示路径，也不二次结算「揭示：」；
  · 判定按 **`inst.card_id`**（不按牌文文本，避免 `effective_text` 形态漂移）；
  · `reveal_effects_round2` 的 `_state(gs)`（gs 级账本，`Instance` 是 `__slots__`）与 `place`+`deployed_turn`
    的加单位写法同法。

## 纪律（前几批的教训）

  1. **每个入口自己判定本体/在场（真实格位）**：`on_board()` 逐个查 `player.lane(zone)`（不只信
     `inst.zone`）；不满足 ⇒ `None`／`{'ok': False, 'reason': …}` 且**零改动**、不写 log。
  2. 命中才动状态 + 写**一行** `('reveal_round3', …)`。
  3. 抽牌走既有口径：普通抽牌 `actions.deck.draw`（这里三张卡都是"抽指定单位"，按既有
     `promotion_and_kill_draw.draw_unit` 的搬牌口径：从卡组按顺序取第一张符合条件的单位；手牌上限 9
     ⇒ 进弃牌堆）；找不到符合条件的卡 ⇒ **如实拒绝**（不抽顶牌兜底，见 assumption）。
  4. **性能**：本层绝不构造 `CardFacts()`；兵种判定用模块级缓存 `_UNIT_TYPE_CACHE`（卡池是静态的），
     实例词条判定仍走 `reveal_covert`／`facts.effective_attributes` 既有口径。
  5. 不 play 牌、不改共享文件。

## assumption（未核实，写清楚）

  · `grumman_goose`：`on_revealed` 在**揭示时**登记「本回合」标记（每次揭示只登记一次，同一实例同回合幂等）；
    `on_enemy_hq_attacked(actions, side)` 里 **`side` ＝持有标记的受益方**（发起攻击的一方；若你的事件拿的是
    "被攻击总部的 owner"，请传 `opposite(owner)`）；牌文「被攻击时」按**每次事件**各结算（不是每回合一次），
    份数＝本回合该方标记数（多份本体各自结算）；
  · `hidden_plans` choice=0「抽 1 张隐蔽单位」＝按卡组顺序取**第一张隐蔽单位**（`reveal_covert.is_covert`
    对卡组里的实例同样按卡面属性判定）；没有则如实拒绝、**不抽顶牌兜底**（既有 `draw_unit` 的兜底口径不采用）；
    choice=1 的目标＝**本方场上第一个隐蔽单位**（按 `inst` 排序，确定性），先 `reveal_covert.reveal` 再 +1+1；
    敌方隐蔽单位不作为目标（+1+1 的受益语义指向自己）；
  · `lublin_rxiii` 部署面揭示的目标＝**敌方场上第一个隐蔽单位**（情报/侦察语义；若要改成友方，改一行）；
    「友方使用的卡牌具有情报 1」**没有消费点**（既有 `revealed_intel_bridge.intel_value` 只累加
    **场上单位自身**的情报 N，不读"打出的牌获得情报 1"这种光环）⇒ 回执 `intel_skipped='intel_not_modeled'`；
  · `spars` choice=0「抽取卡组顶的单位」＝按既有"抽单位"口径取卡组顺序第一张**单位**（找不到⇒拒绝）；
    choice=1 的目标：优先用传入的 `target`（须在本方场上），未传则取**本方场上第一个单位**（按 `inst` 排序），
    授予 `ambush` + `shock`（`keywords.KEYWORD_NAMES` 的 伏击/冲击）；
  · 非法 choice ⇒ `invalid_choice`；所有拒绝路径都零改动、不写 log。
"""
import reveal_covert as rc
from facts import HAND, ON_BOARD, SUPPORT

CARD_GOOSE = 'grumman_goose'
CARD_HIDDEN = 'hidden_plans'
CARD_LUBLIN = 'lublin_rxiii'
CARD_SPARS = 'spars'
CARD_IDS = (CARD_GOOSE, CARD_HIDDEN, CARD_LUBLIN, CARD_SPARS)

LOG_KIND = 'reveal_round3'
STATE_KEY = 'reveal_round3_state'
HAND_LIMIT = 9                       # 与 `promotion_and_kill_draw.draw_unit` 同口径

# 伏击 / 冲击（`keywords.KEYWORD_NAMES` 的既有映射，不另写词表）
AMBUSH = 'ambush'
SHOCK = 'shock'

_UNIT_TYPE_CACHE = {}                # card_id -> bool（卡池静态；避免热路径反复查 facts）
_UNIT_TYPES = ('infantry', 'tank', 'artillery', 'fighter', 'bomber')

ASSUMPTION = ('揭示判定/动作复用 reveal_covert（is_covert/reveal），本层不另写揭示路径、不二次结算「揭示：」；'
              'grumman_goose 的标记按"揭示时登记、本回合有效、每次敌方总部被攻击事件各结算"（份数＝标记数），'
              'on_enemy_hq_attacked 的 side＝持有标记的受益方；hidden_plans choice=0 按卡组顺序取第一张隐蔽单位、'
              '无则拒绝（不采用 draw_unit 的"抽顶牌"兜底），choice=1 目标是本方第一个隐蔽单位、先揭示再 +1+1；'
              'lublin_rxiii 部署面揭示敌方第一个隐蔽单位，「友方使用的卡牌具有情报 1」无消费点 ⇒ intel_not_modeled；'
              'spars choice=0 按既有"抽单位"口径取卡组顺序第一张单位、无则拒绝，choice=1 目标优先传入 target，'
              '缺省取本方第一个单位，授予 ambush+shock；拒绝路径一律零改动且不写 log；不 play 牌')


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


def is_unit_card(facts, card_id):
    """兵种判定（模块级缓存；**不构造 CardFacts**，不重复打开官方卡资料库）。"""
    if card_id in _UNIT_TYPE_CACHE:
        return _UNIT_TYPE_CACHE[card_id]
    try:
        result = facts.get(card_id).get('type') in _UNIT_TYPES
    except Exception:                                        # noqa: BLE001
        result = False
    _UNIT_TYPE_CACHE[card_id] = result
    return result


def _state(gs):
    """本层账本（gs 级；`Instance` 是 `__slots__` 类，不往实例上挂）。"""
    store = getattr(gs, STATE_KEY, None)
    if store is None:
        store = {'goose_marks': []}
        setattr(gs, STATE_KEY, store)
    store.setdefault('goose_marks', [])
    return store


def _covert_on_board(gs, side):
    player = gs.players.get(side) if gs is not None else None
    if player is None:
        return []
    found = [inst for inst in player.units_on_board()
             if inst is not None and rc.is_covert(gs, inst)]
    return sorted(found, key=lambda item: item.inst)


def _first_unit_on_board(gs, side):
    player = gs.players.get(side) if gs is not None else None
    if player is None:
        return None
    units = sorted(player.units_on_board(), key=lambda item: item.inst)
    return units[0] if units else None


def _take_from_deck(actions, side, predicate):
    """按卡组顺序取第一张满足 `predicate(inst)` 的牌进手牌（口径同 `draw_unit`）。

    找不到 ⇒ `None`（**不抽顶牌兜底**）；手牌已满 9 张 ⇒ 进弃牌堆（与 `draw_unit` 同口径）。
    """
    gs = actions.gs
    player = gs.players[side]
    for inst in list(player.deck):
        if not predicate(inst):
            continue
        player.deck.remove(inst)
        if len(player.hand) >= HAND_LIMIT:
            player.discard.append(inst)
            inst.move_to('discard')
            return {'ok': True, 'drawn': [], 'card_id': inst.card_id,
                    'inst': getattr(inst, 'inst', None), 'to': 'discard',
                    'skipped': 'hand_full'}
        player.hand.append(inst)
        inst.move_to(HAND)
        return {'ok': True, 'drawn': [getattr(inst, 'inst', None)],
                'card_id': inst.card_id, 'inst': getattr(inst, 'inst', None),
                'to': 'hand'}
    return None


# ── 1. grumman_goose ────────────────────────────────────────────────────
def on_revealed(actions, side, inst):
    """`grumman_goose`：揭示时登记「本回合敌方总部被攻击 ⇒ 抽 1」的标记（同一实例同回合幂等）。"""
    gs = _gs(actions)
    if gs is None:
        return None
    if inst is not None:
        if getattr(inst, 'card_id', None) != CARD_GOOSE:
            return None                                       # 不是本层卡 ⇒ 零改动、不写 log
        side = getattr(inst, 'owner', side)
        if side not in gs.players or not on_board(gs, inst):
            return _fail('not_on_board')
        targets = [inst]
    else:
        player = gs.players.get(side)
        if player is None:
            return None
        targets = [unit for unit in sorted(player.units_on_board(),
                                          key=lambda item: item.inst)
                   if getattr(unit, 'card_id', None) == CARD_GOOSE]
        if not targets:
            return None
    marks = _state(gs)['goose_marks']
    registered = []
    for unit in targets:
        key = (side, getattr(unit, 'inst', None), gs.turn)
        if any((mark['side'], mark['inst'], mark['turn']) == key for mark in marks):
            continue
        marks.append({'side': side, 'inst': getattr(unit, 'inst', None),
                      'turn': gs.turn})
        registered.append(getattr(unit, 'inst', None))
    if not registered:
        return {'ok': True, 'card_id': CARD_GOOSE, 'side': side, 'registered': [],
                'already_registered': True, 'turn': gs.turn, 'assumption': ASSUMPTION}
    _log(gs, CARD_GOOSE, 'revealed_mark', side=side, turn=gs.turn, units=registered)
    return {'ok': True, 'card_id': CARD_GOOSE, 'side': side, 'registered': registered,
            'turn': gs.turn, 'marks': len(marks), 'assumption': ASSUMPTION}


def on_enemy_hq_attacked(actions, side):
    """`grumman_goose`：本回合该方有揭示标记时，敌方总部被攻击 ⇒ 抽 1（每个标记/每个事件一次）。"""
    gs = _gs(actions)
    if gs is None or side not in gs.players:
        return None
    state = _state(gs)
    state['goose_marks'] = [mark for mark in state['goose_marks'] if mark['turn'] == gs.turn]
    marks = [mark for mark in state['goose_marks'] if mark['side'] == side]
    if not marks:
        return None
    drawn = _take_from_hand(actions, side, len(marks))
    _log(gs, CARD_GOOSE, 'enemy_hq_attacked', side=side, marks=len(marks),
         drawn=len(drawn.get('drawn') or []), turn=gs.turn)
    return {'ok': True, 'card_id': CARD_GOOSE, 'side': side, 'turn': gs.turn,
            'marks': [mark['inst'] for mark in marks],
            'drawn': drawn.get('drawn') or [], 'drew': len(drawn.get('drawn') or []),
            'assumption': ASSUMPTION}


def _take_from_hand(actions, side, count):
    """普通抽牌（走既有 `Deck.draw`）。"""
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


# ── 2. hidden_plans ─────────────────────────────────────────────────────
def run_hidden_plans(actions, side, choice):
    """`hidden_plans`：choice=0 抽 1 张隐蔽单位；choice=1 揭示本方 1 个隐蔽单位并 +1+1。"""
    gs = _gs(actions)
    if gs is None or side not in gs.players:
        return _fail('invalid_side_or_state')
    if choice not in (0, 1):
        return _fail('invalid_choice', choice=choice)
    if choice == 0:
        taken = _take_from_deck(
            actions, side,
            lambda inst: is_unit_card(gs.facts, inst.card_id) and rc.is_covert(gs, inst))
        if taken is None:
            return _fail('no_covert_unit_in_deck')
        _log(gs, CARD_HIDDEN, 'hidden_plans_draw', side=side, drawn_card=taken['card_id'],
             inst=taken['inst'], to=taken['to'])
        return {'ok': True, 'card_id': CARD_HIDDEN, 'side': side, 'choice': 0,
                'drawn': taken['drawn'], 'card': taken['card_id'], 'to': taken['to'],
                'skipped': taken.get('skipped'), 'assumption': ASSUMPTION}
    targets = _covert_on_board(gs, side)
    if not targets:
        return _fail('no_covert_unit_on_board')
    unit = targets[0]
    revealed = rc.reveal(actions, unit, reason='hidden_plans', by_side=side)
    unit.attack_delta += 1
    unit.defense_delta += 1
    _log(gs, CARD_HIDDEN, 'hidden_plans_reveal', side=side, unit=unit.inst,
         revealed=bool(revealed), attack_delta=unit.attack_delta,
         defense_delta=unit.defense_delta)
    return {'ok': True, 'card_id': CARD_HIDDEN, 'side': side, 'choice': 1,
            'unit': unit.inst, 'revealed': bool(revealed),
            'attack_delta': unit.attack_delta, 'defense_delta': unit.defense_delta,
            'assumption': ASSUMPTION}


# ── 3. lublin_rxiii ─────────────────────────────────────────────────────
INTEL_SKIP = {'skipped': 'intel_not_modeled',
              'reason': '「友方使用的卡牌具有情报 1」需要一个"每张打出的牌获得情报 1"的消费点；'
                        '既有 revealed_intel_bridge.intel_value 只累加场上单位自身的情报 N，不读该光环'}


def run_deploy(actions, side, inst):
    """`lublin_rxiii` 部署面：揭示 1 个敌方隐蔽单位（「情报 1」无消费点 ⇒ 如实 skipped）。"""
    gs = _gs(actions)
    if gs is None or side not in gs.players:
        return _fail('invalid_side_or_state')
    if inst is None:
        return _fail('missing_instance')
    if getattr(inst, 'card_id', None) != CARD_LUBLIN:
        return _fail('wrong_card', expected=CARD_LUBLIN,
                     actual=getattr(inst, 'card_id', None))
    if getattr(inst, 'owner', None) != side:
        return _fail('wrong_owner', expected=side, actual=getattr(inst, 'owner', None))
    if not on_board(gs, inst):
        return _fail('not_on_board')
    enemy = 'opp' if side == 'self' else 'self'
    targets = _covert_on_board(gs, enemy)
    if not targets:
        return dict(_fail('no_enemy_covert_unit', intel=INTEL_SKIP), intel_skipped='intel_not_modeled')
    unit = targets[0]
    revealed = rc.reveal(actions, unit, reason='lublin_rxiii_deploy', by_side=side)
    _log(gs, CARD_LUBLIN, 'deploy_reveal', side=side, unit=unit.inst,
         revealed=bool(revealed), intel='intel_not_modeled')
    return {'ok': True, 'card_id': CARD_LUBLIN, 'side': side, 'unit': unit.inst,
            'revealed': bool(revealed), 'intel': INTEL_SKIP,
            'intel_skipped': 'intel_not_modeled', 'assumption': ASSUMPTION}


# ── 4. spars ────────────────────────────────────────────────────────────
def run_spars(actions, side, choice, target=None):
    """`spars`：choice=0 抽取卡组顶的单位；choice=1 使 1 个友方单位获得伏击 + 冲击。"""
    gs = _gs(actions)
    if gs is None or side not in gs.players:
        return _fail('invalid_side_or_state')
    if choice not in (0, 1):
        return _fail('invalid_choice', choice=choice)
    if choice == 0:
        taken = _take_from_deck(actions, side,
                                lambda inst: is_unit_card(gs.facts, inst.card_id))
        if taken is None:
            return _fail('no_unit_in_deck')
        _log(gs, CARD_SPARS, 'spars_draw_unit', side=side, drawn_card=taken['card_id'],
             inst=taken['inst'], to=taken['to'])
        return {'ok': True, 'card_id': CARD_SPARS, 'side': side, 'choice': 0,
                'drawn': taken['drawn'], 'card': taken['card_id'], 'to': taken['to'],
                'skipped': taken.get('skipped'), 'assumption': ASSUMPTION}
    if target is None:
        target = _first_unit_on_board(gs, side)
        if target is None:
            return _fail('no_friendly_unit')
    else:
        if getattr(target, 'owner', None) != side:
            return _fail('target_not_friendly', owner=getattr(target, 'owner', None))
        if not on_board(gs, target):
            return _fail('target_not_on_board')
    target.granted_keywords.add(AMBUSH)
    target.granted_keywords.add(SHOCK)
    _log(gs, CARD_SPARS, 'spars_keywords', side=side, unit=target.inst,
         keywords=[AMBUSH, SHOCK])
    return {'ok': True, 'card_id': CARD_SPARS, 'side': side, 'choice': 1,
            'unit': target.inst, 'keywords': [AMBUSH, SHOCK],
            'assumption': ASSUMPTION}
