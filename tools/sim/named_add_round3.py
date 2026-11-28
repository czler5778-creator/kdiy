# -*- coding: utf-8 -*-
"""**具名入场／流亡／海军族**（共享任务 task-29；轮 280）。

四张卡各一个入口，Lead 按名挂钩：

  | 卡号 | 牌文 | 入口 |
  | ---- | ---- | ---- |
  | `uss_yorktown` | 将 4 个“F2A 水牛”加入战场，若可能，加入前线。 | `run_uss_yorktown(actions, side, choice=None)` |
  | `semper_fi` | 将卡组顶的前 8 张牌中的 4 张转换为“第 22 陆战团”。使其算作是海军。 | `run_semper_fi(actions, side, choice=None)` |
  | `pzl_p_11` | 使手牌中所有流亡牌获得 -1 花费。 | `run_pzl_p_11(actions, side)` |
  | `pzl_37_o` | 友方波兰空军被消灭时，随机将 1 张波兰流亡牌加入手牌。 | `on_friendly_polish_air_destroyed(actions, side, victim)` |

## 既有口径复用（不改它们）

  · **具名入场落点**：`named_add_and_veteran`（`NAMED`／`_add_to_board`）同法——"若可能加入前线"＝
    优先 `frontline`、满了转 `support`；本层额外做**原子容量预检**（总数不足 ⇒ 整卡拒绝、零改动，
    不等价于既有 `_add_to_board` 的"塞手牌"兜底）；
  · **「流亡」** ＝ `card_word_filters.matches_word(facts, inst, '流亡')`（R23：卡池原始记录 `exile` 非空）；
  · **「算作是海军」**（R58 只加判据）＝ `inst.granted_keywords.add('naval')`——既有消费者
    `naval_rules.is_naval_instance()` 正是读这个集合，因此**有消费点、不需要另立标记**；
  · **`pzl_p_11` 已由既有层完整实现**：`auras.word_hand_cost_aura`（docstring 就点名这张卡）→
    `auras.cost_delta` → `Instance.current_cost(gs=…)` 的动态口径。本层**不重复写 `cost_delta`**（否则会双扣），
    只做"本体在场"门控 + 读数回执（`mode='aura_already_consumed'`）；
  · 随机：`random_ops.effect_rng(actions)`（引擎可复现 RNG）。

## 纪律

  · 目标/本体自行判定（真实格位、阵营/兵种）；未命中/容量不足 ⇒ `{'ok': False, 'reason': …}`
    且**零改动**（`uss_yorktown` 在动手前预检总容量，不做部分加入）；
  · 命中才动状态 + 写一行 `('named_add_round3', …)`；不 play 牌；
  · **性能**：代码里绝不构造 `CardFacts()`；卡名→卡号、兵种、阵营、流亡池一律模块级缓存。

## assumption（未核实）

  · `uss_yorktown`：「若可能，加入前线」＝先填前线空格、再填支援阵线；**不做前线独占预检**
    （与既有 `named_add_and_veteran._add_to_board` 同口径）；加入的单位写 `deployed_turn = gs.turn`；
    前线+支援总空格 <4 ⇒ 整卡拒绝（不塞手牌）；
  · `semper_fi`：「前 8 张中的 4 张」按**随机抽 4**（`effect_rng`，可复现）；卡组不足 4 张 ⇒ 拒绝；
    "转换为"＝**原地改 `card_id`**（保留该实例已有的 damage/面板修正/词条账），随后 `granted_keywords`
    加 `naval`；「第 22 陆战团」卡池有两个同名版本 ⇒ 取**非老兵**版 `22nd_marines`；
  · `pzl_p_11`：本层不写费用（既有 aura 已扣），回执给出每张流亡手牌的基础费/当前费供核对；
  · `pzl_37_o`：观察者必须在本方场上（真实格位）；`victim` 必须是**本方**（`owner==side`）、
    阵营 Poland、兵种 fighter/bomber 的单位（死亡后已离场，**不再要求在场**）；
    随机池＝卡池里 Poland 且 `流亡` 为真的所有卡；手牌满 ⇒ 拒绝零改动。
"""
import card_word_filters as _words
import naval_rules as _naval
import random_ops
from facts import FRONTLINE, HAND, HAND_LIMIT, ON_BOARD, SUPPORT

CARD_YORKTOWN = 'uss_yorktown'
CARD_SEMPER = 'semper_fi'
CARD_PZL_P11 = 'pzl_p_11'
CARD_PZL_37 = 'pzl_37_o'

BUFFALO_NAME = 'F2A 水牛'
MARINES_NAME = '第 22 陆战团'
MARINES_PREFERRED = '22nd_marines'
YORKTOWN_SQUAD = 4
SEMPER_WINDOW = 8
SEMPER_CONVERT = 4
EXILE_WORD = '流亡'
NAVAL_KEYWORD = 'naval'
POLAND = 'Poland'
AIR_TYPES = ('fighter', 'bomber')
HAND_LIMIT_VALUE = int(HAND_LIMIT.value)

LOG_KIND = 'named_add_round3'

_CARD_ID_CACHE = {}         # 卡名 -> 卡号 | None
_TYPE_CACHE = {}            # 卡号 -> 兵种
_FACTION_CACHE = {}         # 卡号 -> 阵营
_EXILE_POOL_CACHE = {}      # 'poland_exile' -> tuple（卡池静态）

ASSUMPTION = ('uss_yorktown「若可能加入前线」＝先前线后支援、不做前线独占预检（与 named_add_and_veteran 同口径）、'
              '总空格不足整卡拒绝；semper_fi 从卡组顶 8 张里随机抽 4（effect_rng）、卡组不足 4 张拒绝、'
              '"转换为"＝原地改 card_id（保留实例既有 damage/修正/词条账）并给 granted_keywords 加 naval'
              '（既有 naval_rules.is_naval_instance 消费）、「第 22 陆战团」取非老兵版 22nd_marines；'
              'pzl_p_11 已由 auras.word_hand_cost_aura 完整实现，本层只做本体门控＋读数回执、不重复扣费；'
              'pzl_37_o 的 victim 必须是本方 Poland fighter/bomber（死亡后已离场不再要求在场）、随机池＝'
              'Poland 且流亡为真的卡池卡、手牌满拒绝；拒绝路径零改动且不写 log；代码里零 CardFacts()')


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


def card_id_by_name(facts, name):
    """卡名 → 卡号（模块级缓存；不构造 `CardFacts`；判不出返回 None，不猜）。"""
    if name in _CARD_ID_CACHE:
        return _CARD_ID_CACHE[name]
    found = None
    for card_id, raw in facts.catalog.cards.items():
        if (raw.get('name') or '') == name:
            found = card_id
            break
    _CARD_ID_CACHE[name] = found
    return found


def unit_type(facts, card_id):
    if card_id in _TYPE_CACHE:
        return _TYPE_CACHE[card_id]
    try:
        value = facts.get(card_id).get('type')
    except Exception:                                        # noqa: BLE001
        value = None
    _TYPE_CACHE[card_id] = value
    return value


def faction(facts, card_id):
    if card_id in _FACTION_CACHE:
        return _FACTION_CACHE[card_id]
    try:
        value = facts.get(card_id).get('faction')
    except Exception:                                        # noqa: BLE001
        value = None
    _FACTION_CACHE[card_id] = value
    return value


def polish_exile_pool(facts):
    """卡池里 **Poland 且「流亡」为真** 的卡号元组（模块级缓存，一次扫描）。"""
    if 'poland_exile' in _EXILE_POOL_CACHE:
        return _EXILE_POOL_CACHE['poland_exile']
    pool = []
    for card_id in facts.catalog.cards:
        if faction(facts, card_id) != POLAND:
            continue
        if _words.matches_word(facts, card_id, EXILE_WORD, context={}) is True:
            pool.append(card_id)
    _EXILE_POOL_CACHE['poland_exile'] = tuple(pool)
    return _EXILE_POOL_CACHE['poland_exile']


def _observer(gs, side, card_id):
    """该方场上**真在格位里**的该卡实例（按 inst 排序，确定性）。"""
    player = gs.players.get(side) if gs is not None else None
    if player is None:
        return []
    found = [inst for inst in player.units_on_board()
             if inst is not None and inst.card_id == card_id and on_board(gs, inst)]
    return sorted(found, key=lambda item: item.inst)


# ── 1. uss_yorktown ─────────────────────────────────────────────────────
def run_uss_yorktown(actions, side, choice=None):
    """`uss_yorktown`：将 4 个「F2A 水牛」加入战场（尽量前线，满则支援；容量不足整卡拒绝）。"""
    gs = _gs(actions)
    if gs is None or side not in gs.players:
        return _fail('invalid_side_or_state')
    card_id = card_id_by_name(gs.facts, BUFFALO_NAME)
    if card_id is None:
        return _fail('missing_card', name=BUFFALO_NAME)
    player = gs.players[side]
    free_front = player.free_slots(FRONTLINE)
    free_support = player.free_slots(SUPPORT)
    needed = YORKTOWN_SQUAD
    if free_front + free_support < needed:
        return _fail('capacity_insufficient', needed=needed,
                     free_frontline=free_front, free_support=free_support)
    added = []
    remaining_front = free_front
    remaining_support = free_support
    for _ in range(needed):
        if remaining_front > 0:
            zone = FRONTLINE
            remaining_front -= 1
        else:
            zone = SUPPORT
            remaining_support -= 1
        inst = gs.new_instance(card_id, side, zone)
        slot = player.place(inst, zone)
        if slot is None:                       # 预检后不可达；真出现就如实报错
            raise AssertionError('预检过的 %s 空格位已被占用' % zone)
        inst.deployed_turn = getattr(gs, 'turn', 0)
        added.append({'inst': getattr(inst, 'inst', None), 'card_id': card_id,
                      'where': zone, 'slot': slot})
    _log(gs, CARD_YORKTOWN, 'uss_yorktown', side=side, card=card_id,
         added=[row['inst'] for row in added],
         frontline=sum(1 for row in added if row['where'] == FRONTLINE),
         support=sum(1 for row in added if row['where'] == SUPPORT))
    return {'ok': True, 'card_id': CARD_YORKTOWN, 'side': side, 'card': card_id,
            'added': added, 'count': len(added),
            'frontline': sum(1 for row in added if row['where'] == FRONTLINE),
            'support': sum(1 for row in added if row['where'] == SUPPORT),
            'deployed_turn': getattr(gs, 'turn', 0), 'assumption': ASSUMPTION}


# ── 2. semper_fi ────────────────────────────────────────────────────────
def _marines_card_id(facts):
    """「第 22 陆战团」：优先非老兵版 `22nd_marines`，否则按卡名取第一张。"""
    try:
        if facts.get(MARINES_PREFERRED).get('name') == MARINES_NAME:
            return MARINES_PREFERRED
    except Exception:                                        # noqa: BLE001
        pass
    return card_id_by_name(facts, MARINES_NAME)


def run_semper_fi(actions, side, choice=None):
    """`semper_fi`：卡组顶 8 张里随机 4 张原地转换为「第 22 陆战团」，并"算作是海军"。"""
    gs = _gs(actions)
    if gs is None or side not in gs.players:
        return _fail('invalid_side_or_state')
    marines = _marines_card_id(gs.facts)
    if marines is None:
        return _fail('missing_card', name=MARINES_NAME)
    player = gs.players[side]
    window = list(player.deck[:SEMPER_WINDOW])
    if len(window) < SEMPER_CONVERT:
        return _fail('deck_too_small', need=SEMPER_CONVERT, have=len(window))
    rng = random_ops.effect_rng(actions)
    picked = list(rng.pick(window, min(SEMPER_CONVERT, len(window))))
    converted = []
    for inst in picked:
        before = getattr(inst, 'card_id', None)
        inst.card_id = marines
        granted = getattr(inst, 'granted_keywords', None)
        if granted is None:
            granted = set()
            inst.granted_keywords = granted
        granted.add(NAVAL_KEYWORD)
        converted.append({'inst': getattr(inst, 'inst', None), 'from': before,
                          'to': marines, 'naval': True,
                          'is_naval': bool(_naval.is_naval_instance(gs, inst))})
    _log(gs, CARD_SEMPER, 'semper_fi', side=side, window=len(window),
         converted=[row['inst'] for row in converted], to=marines)
    return {'ok': True, 'card_id': CARD_SEMPER, 'side': side, 'window': len(window),
            'to': marines, 'converted': converted, 'count': len(converted),
            'naval_keyword': NAVAL_KEYWORD, 'assumption': ASSUMPTION}


# ── 3. pzl_p_11（既有 aura 已实现，本层只门控＋读数）───────────────────
def run_pzl_p_11(actions, side):
    """`pzl_p_11`：本体在场时给出「手牌中流亡牌 -1 花费」的动态读数（**不重复扣费**）。"""
    gs = _gs(actions)
    if gs is None or side not in gs.players:
        return _fail('invalid_side_or_state')
    watched = _observer(gs, side, CARD_PZL_P11)
    if not watched:
        return _fail('observer_not_on_board')
    rows = []
    for inst in gs.players[side].hand:
        if _words.matches_word(gs.facts, inst, EXILE_WORD, context={}) is not True:
            continue
        base = gs.facts.get(inst.card_id).get('cost')
        rows.append({'inst': getattr(inst, 'inst', None), 'card_id': inst.card_id,
                     'base_cost': base,
                     'current_cost': inst.current_cost(gs.facts, gs=gs),
                     'cost_delta': inst.cost_delta})
    _log(gs, CARD_PZL_P11, 'pzl_p_11', side=side, observers=[item.inst for item in watched],
         exile_cards=[row['inst'] for row in rows])
    return {'ok': True, 'card_id': CARD_PZL_P11, 'side': side,
            'observers': [item.inst for item in watched],
            'affected': rows, 'count': len(rows),
            'mode': 'aura_already_consumed',
            'skipped': 'handled_by_auras_word_hand_cost_aura',
            'assumption': ASSUMPTION}


# ── 4. pzl_37_o ─────────────────────────────────────────────────────────
def on_friendly_polish_air_destroyed(actions, side, victim):
    """`pzl_37_o`：友方波兰空军被消灭 ⇒ 随机将 1 张波兰流亡牌加入手牌。"""
    gs = _gs(actions)
    if gs is None or side not in gs.players or victim is None:
        return None
    watched = _observer(gs, side, CARD_PZL_37)
    if not watched:
        return None
    if getattr(victim, 'owner', None) != side:
        return None
    if faction(gs.facts, victim.card_id) != POLAND:
        return None
    if unit_type(gs.facts, victim.card_id) not in AIR_TYPES:
        return None
    if len(gs.players[side].hand) >= HAND_LIMIT_VALUE:
        return _fail('hand_full', hand=len(gs.players[side].hand))
    pool = polish_exile_pool(gs.facts)
    if not pool:
        return _fail('missing_polish_exile_pool')
    rng = random_ops.effect_rng(actions)
    picked = rng.choose(list(pool))
    inst = gs.new_instance(picked, side, HAND)
    gs.players[side].hand.append(inst)
    _log(gs, CARD_PZL_37, 'polish_air_destroyed', side=side,
         victim=getattr(victim, 'inst', None), added=picked,
         inst=getattr(inst, 'inst', None))
    return {'ok': True, 'card_id': CARD_PZL_37, 'side': side,
            'victim': getattr(victim, 'inst', None), 'added': picked,
            'inst': getattr(inst, 'inst', None), 'pool_size': len(pool),
            'hand': len(gs.players[side].hand), 'assumption': ASSUMPTION}
