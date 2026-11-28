"""静态/条件面板光环第三批（task-26）：5 张卡的**消费端**独立层。

本文件**不是** `effects_` 前缀层 ⇒ 不会被 `effect_registry.discover()` 加载；只**暴露函数**给
生产派发点接线，测试直接调函数。**不改任何既有文件**、不 play 牌。

## 五张卡与必暴露函数（牌文从 `facts.CardFacts().get(cid)['effect']` 读）

| 卡号 | 牌文 | 函数 |
|---|---|---|
| `m2a4` | 若攻击力不小于 3，具有闪击。 | `grants_blitz(gs, inst) -> bool`（**纯函数**） |
| `sd_kfz_2509` | 抽 1 张牌时，具有 +2 攻击力，直到回合结束。 | `on_friendly_draw(actions, side)`（事件钩子） |
| `sd_kfz_10_pak_38` | 因其他卡牌增加攻击力时，具有 +1 攻击力，直到回合结束。 | `on_attack_gained(actions, side, inst)`（事件钩子） |
| `type_98_keni` | 本回合，此前若有其他友方单位攻击过，具有 +1 攻击力。 | `attack_bonus(gs, inst) -> int`（**纯函数**） |
| `panzer_iiil` | 友方单位每有一种非坦克类型，具有 +1 攻击力。 | `attack_bonus(gs, inst) -> int`（**纯函数**，与本行共用入口、按卡号分派） |

`type_98_keni` 与 `panzer_iiil` 的对外函数名都是 `attack_bonus(gs, inst) -> int`，因此本层只暴露
**一个** `attack_bonus`，按 `inst.card_id` 分派到各自的私有实现（另给出具名别名
`keni_attack_bonus`／`panzer_iiil_attack_bonus` 便于阅读与单测）。生产者侧（`auras.attack_delta`）
只需在**卡号便宜门控**之后调 `attack_bonus(gs, inst)`。

## 纪律（前几批的教训）

  1. **纯函数只读**：`grants_blitz`／`attack_bonus` 不写 `attack_delta`／`temporary_buffs`／
     `gs.log`／`actions.mutations`，未命中返回 `False`／`0`。
  2. **事件钩子**：写临时加成走既有口径 —— `inst.attack_delta += N` ＋
     `inst.temporary_buffs.append((gs.turn, attack, defense))`（与 `effect_lang.temporary_buff`
     同一写点与同一到期回收 `Instance.expire_temporary_buffs`，本层不另写到期逻辑）。
  3. **本体/观察者自行判定**：真实格位（扫 `player.lane(support/frontline)`，**不读 `inst.zone`**）
     ＋ 印刷牌文形状 ＋ 未抑制；`side` 必须存在。不满足 ⇒ `None`（钩子）／`False`·`0`（纯函数），
     且**零改动**、不写 log。
  4. **幂等**：抽牌钩子按「抽牌事件号」`gs.deck.drawn[side]` 去重（同一抽牌事件重复调用不叠加）；
     加攻钩子按「当前攻击力是否仍等于上次结算后的值」去重（同一增益重复调用不叠加，攻击力再次
     变化才算新事件）。见 `ASSUMPTIONS`。
  5. **性能**：**不**构造 `CardFacts()`；牌文形状用 `gs.facts` 惰性缓存（`_SHAPE_CACHE`，按卡号），
     纯函数先做 `card_id` 便宜门控再进格位/形状判定。
  6. 命中才写**一行** `gs.log`（纯函数不写）。

## 未核实口径（`ASSUMPTIONS`）

  · `m2a4` 的「攻击力不小于 3」用 `inst.current_stats(gs.facts, gs)['attack']`（含实例修正、
    静态光环、钳击加成 —— 与 R51「当前值」同口径）；闪击的**消费**由生产侧做（本层只回答 bool）。
  · 抽牌钩子的「抽 1 张牌时」＝**每次**友方抽牌事件各触发一次（多份本体各自触发），加成为
    临时攻击力（防御 0），到期沿用 `temporary_buffs` 的回合结束回收。
  · 加攻钩子：调用方在「把攻击力加给本体」的写点之后调用；本层按「结算后攻击力」去重。
  · `type_98_keni` 读既有账本 `gs.attacked_by_turn[turn][attacker_inst]`（`combat._record_attacked`
    写入）；攻击者若已不在任何区（`gs.find` 解析不到）⇒ **不计**（不猜阵营）。
  · `panzer_iiil` 的「非坦克类型」＝`facts.get(card_id)['type'] != 'tank'` 的**种类数**（去重；
    兵种取值见卡池 `type` 字段）；只数该方**场上**单位（本体自己是坦克，不计）。
"""
from facts import DECK, DISCARD, FRONTLINE, HAND, ON_BOARD, REMOVED, SUPPORT

CARD_M2A4 = 'm2a4'
CARD_2509 = 'sd_kfz_2509'
CARD_PAK38 = 'sd_kfz_10_pak_38'
CARD_KENI = 'type_98_keni'
CARD_PANZER = 'panzer_iiil'

CARD_IDS = frozenset((CARD_M2A4, CARD_2509, CARD_PAK38, CARD_KENI, CARD_PANZER))

LOG_KIND = 'static_aura_round3'
DRAW_MARKS_ATTR = 'static_aura_round3_draw_marks'          # 抽牌事件号去重（gs 上）
GAIN_MARKS_ATTR = 'static_aura_round3_gain_marks'          # 加攻结算去重（gs 上）
BLITZ_ATTACK_THRESHOLD = 3
DRAW_ATTACK_BONUS = 2
GAIN_ATTACK_BONUS = 1
TANK_TYPE = 'tank'

ASSUMPTIONS = (
    'm2a4 的「攻击力不小于 3」＝inst.current_stats(gs.facts, gs)[「attack」]（含实例修正/静态光环/钳击，'
    'R51「当前值」同口径）；闪击的消费由生产侧做；',
    '抽牌钩子：每次友方抽牌事件各触发一次（多份本体各自触发），加成＝临时攻击力（防御 0），'
    '到期沿用 temporary_buffs 回收；去重键＝(回合, 方, gs.deck.drawn[side])；',
    '加攻钩子：调用方在把攻击力加给本体的写点之后调用；去重键＝当前攻击力是否仍等于上次结算后的值；',
    'type_98_keni 读既有账本 gs.attacked_by_turn[turn][attacker_inst]（combat._record_attacked 写入）；'
    '攻击者已解析不到（gs.find 为 None）⇒ 不计；',
    'panzer_iiil 的「非坦克类型」＝卡池 type 字段 != 「tank」 的种类数（去重），只数该方场上单位；',
    '本体/观察者用真实格位判定（扫 player.lane），不读 inst.zone；不构造 CardFacts()，形状用 gs.facts 惰性缓存。')

_SHAPE_CACHE = {}


# ── 内部工具 ────────────────────────────────────────────────────────────
def _norm(text):
    """牌文归一化：去掉全部空白（含 \\r\\n）。"""
    return ''.join(str(text or '').split())


def _gs(actions_or_gs):
    return getattr(actions_or_gs, 'gs', actions_or_gs)


def _shape(gs, card_id):
    """该卡号的印刷牌文（归一化）；**惰性缓存**，不构造 CardFacts()。"""
    cached = _SHAPE_CACHE.get(card_id)
    if cached is None:
        row = (gs.facts.get(card_id) if gs is not None else None) or {}
        cached = _norm(row.get('effect') or '')
        if cached:
            _SHAPE_CACHE[card_id] = cached
    return cached


def _real_location(gs, inst):
    """实例的**真实位置**：board／hand／deck／discard／removed／None（不信 `inst.zone`）。"""
    if gs is None or inst is None or getattr(inst, 'inst', None) is None:
        return None
    players = getattr(gs, 'players', None) or {}
    for player in players.values():
        for zone in (SUPPORT, FRONTLINE):
            if any(unit is inst for unit in player.lane(zone) if unit is not None):
                return 'board'
    for player in players.values():
        for attr_name in (HAND, DECK, DISCARD):
            if any(unit is inst for unit in (getattr(player, attr_name, ()) or ())):
                return attr_name
    try:
        import removal_rules
        for record in removal_rules.removals(gs):
            if getattr(record, 'inst', None) is inst:
                return REMOVED
    except Exception:                                   # noqa: BLE001
        pass
    return None


def _is_shape(gs, inst, card_id):
    """本体判定：真实在场 ＋ 未抑制 ＋ 印刷牌文（归一化）命中该卡形状。"""
    if gs is None or inst is None or getattr(inst, 'card_id', None) != card_id:
        return False
    expected = _shape(gs, card_id)
    if not expected:
        return False
    if _real_location(gs, inst) != 'board':
        return False
    if getattr(inst, 'inhibited', False):
        return False
    try:
        text = gs.facts.effective_text(inst)
    except Exception:                                   # noqa: BLE001
        return False
    return _norm(text) == expected


def _observer(gs, side, inst, card_id):
    """本体解析：传入实例优先（须同阵营且形状命中）；否则取该方场上**唯一**的对应卡。"""
    players = getattr(gs, 'players', None) or {}
    if side not in players:
        return None
    if inst is not None and getattr(inst, 'owner', None) == side and _is_shape(gs, inst, card_id):
        return inst
    found = [unit for unit in players[side].units_on_board() if _is_shape(gs, unit, card_id)]
    if len(found) != 1:
        return None
    return found[0]


def _observers(gs, side, card_id):
    """该方场上**全部**本体（按实例号排序；多份各触发一次）。"""
    players = getattr(gs, 'players', None) or {}
    if side not in players:
        return []
    found = [unit for unit in players[side].units_on_board() if _is_shape(gs, unit, card_id)]
    return sorted(found, key=lambda item: item.inst)


def _log(gs, tag, inst, detail):
    gs.log.append((LOG_KIND, tag, getattr(inst, 'inst', None), detail))


def _temp_attack(inst, turn, attack, defense=0):
    """既有临时加成口径：写面板 ＋ `temporary_buffs`（到期由 `expire_temporary_buffs` 回收）。"""
    inst.attack_delta += attack
    if defense:
        inst.defense_delta += defense
    inst.temporary_buffs.append((turn, attack, defense))


# ── ① m2a4：攻击力不小于 3 ⇒ 具有闪击（纯函数）──────────────────────────
def grants_blitz(gs, inst):
    """该实例是 `m2a4` 本体且**当前**攻击力 ≥ 3 时返回 True，否则 False。**只读**。"""
    if getattr(inst, 'card_id', None) != CARD_M2A4:
        return False                                    # 便宜门控
    if not _is_shape(gs, inst, CARD_M2A4):
        return False
    try:
        stats = inst.current_stats(gs.facts, gs)
    except Exception:                                   # noqa: BLE001
        return False
    return int(stats.get('attack') or 0) >= BLITZ_ATTACK_THRESHOLD


# ── ② sd_kfz_2509：友方抽 1 张牌 ⇒ 本体 +2 攻直到回合结束（事件钩子）──────
def on_friendly_draw(actions, side):
    """**每次**友方抽牌事件：该方场上每张 `sd_kfz_2509` 获得 +2 攻击力（直到回合结束）。"""
    gs = _gs(actions)
    if gs is None or side not in (getattr(gs, 'players', None) or {}):
        return None
    watched = _observers(gs, side, CARD_2509)
    if not watched:
        return None
    deck = getattr(actions, 'deck', None) or getattr(gs, 'deck', None)
    drawn = getattr(deck, 'drawn', None) if deck is not None else None
    if isinstance(drawn, dict):
        event_no = (gs.turn, side, int(drawn.get(side, 0) or 0))
        marks = getattr(gs, DRAW_MARKS_ATTR, None)
        if marks is None:
            marks = set()
            setattr(gs, DRAW_MARKS_ATTR, marks)
        if event_no in marks:
            return None                                 # 同一抽牌事件重复调用 ⇒ 幂等
        marks.add(event_no)
    else:                                               # 没有 deck 账本时退化为「每次调用一次事件」
        event_no = None
    buffed = []
    for watcher in watched:
        _temp_attack(watcher, gs.turn, DRAW_ATTACK_BONUS)
        buffed.append({'inst': watcher.inst, 'card': watcher.card_id,
                       'attack': DRAW_ATTACK_BONUS})
    _log(gs, 'friendly_draw', watched[0],
         {'side': side, 'buffed': [row['inst'] for row in buffed],
          'attack': DRAW_ATTACK_BONUS, 'event': event_no})
    return {'ok': True, 'side': side, 'attack': DRAW_ATTACK_BONUS, 'temporary': True,
            'buffed': buffed, 'observers': [item.inst for item in watched],
            'assumption': ASSUMPTIONS[1]}


# ── ③ sd_kfz_10_pak_38：因其它卡加攻 ⇒ 本体 +1 攻直到回合结束（事件钩子）──
def on_attack_gained(actions, side, inst=None):
    """本体**因其它卡牌增加攻击力**后：获得 +1 攻击力（直到回合结束）。"""
    gs = _gs(actions)
    unit = _observer(gs, side, inst, CARD_PAK38)
    if unit is None:
        return None
    marks = getattr(gs, GAIN_MARKS_ATTR, None)
    if marks is None:
        marks = {}
        setattr(gs, GAIN_MARKS_ATTR, marks)
    key = unit.inst
    record = marks.get(key)
    if record is not None and record[0] == gs.turn and record[1] == unit.attack_delta:
        return None                                     # 同一增益重复调用 ⇒ 幂等
    _temp_attack(unit, gs.turn, GAIN_ATTACK_BONUS)
    marks[key] = (gs.turn, unit.attack_delta)
    _log(gs, 'attack_gained', unit,
         {'side': side, 'attack': GAIN_ATTACK_BONUS, 'attack_delta': unit.attack_delta})
    return {'ok': True, 'side': side, 'inst': unit.inst, 'attack': GAIN_ATTACK_BONUS,
            'temporary': True, 'attack_delta': unit.attack_delta,
            'assumption': ASSUMPTIONS[2]}


# ── ④⑤ 条件攻击力光环（纯函数，按卡号分派）──────────────────────────────
def keni_attack_bonus(gs, inst):
    """`type_98_keni`：本回合此前有**其他友方单位**攻击过 ⇒ +1，否则 0。**只读**。"""
    if getattr(inst, 'card_id', None) != CARD_KENI:
        return 0
    if not _is_shape(gs, inst, CARD_KENI):
        return 0
    ledger = getattr(gs, 'attacked_by_turn', None) or {}
    attackers = ledger.get(getattr(gs, 'turn', None)) or {}
    for attacker_id in attackers:
        if attacker_id == inst.inst:
            continue                                    # 「其他」友方单位
        other = gs.find(attacker_id)
        if other is None:
            continue                                    # 解析不到 ⇒ 不猜阵营
        if getattr(other, 'owner', None) != getattr(inst, 'owner', None):
            continue
        return 1
    return 0


def panzer_iiil_attack_bonus(gs, inst):
    """`panzer_iiil`：该方场上**非坦克兵种**的种类数（去重），每类 +1。**只读**。"""
    if getattr(inst, 'card_id', None) != CARD_PANZER:
        return 0
    if not _is_shape(gs, inst, CARD_PANZER):
        return 0
    player = (getattr(gs, 'players', None) or {}).get(getattr(inst, 'owner', None))
    if player is None:
        return 0
    types = set()
    for unit in player.units_on_board():
        if unit is None:
            continue
        row = gs.facts.get(unit.card_id) or {}
        unit_type = row.get('type')
        if not unit_type or unit_type == TANK_TYPE:
            continue
        types.add(unit_type)
    return len(types)


def attack_bonus(gs, inst):
    """条件面板光环的统一入口：按卡号分派；非本层卡／未命中 ⇒ **0**。**只读**。"""
    card_id = getattr(inst, 'card_id', None)
    if card_id == CARD_KENI:
        return keni_attack_bonus(gs, inst)
    if card_id == CARD_PANZER:
        return panzer_iiil_attack_bonus(gs, inst)
    return 0


__all__ = ('grants_blitz', 'on_friendly_draw', 'on_attack_gained', 'attack_bonus',
           'keni_attack_bonus', 'panzer_iiil_attack_bonus',
           'CARD_IDS', 'LOG_KIND', 'ASSUMPTIONS',
           'DRAW_ATTACK_BONUS', 'GAIN_ATTACK_BONUS', 'BLITZ_ATTACK_THRESHOLD')
