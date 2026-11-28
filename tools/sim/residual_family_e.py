"""残余条件/加攻批次 E（task-37）：4 张卡的**消费端**独立层。

本文件**不是** `effects_` 前缀层 ⇒ 不会被 `effect_registry.discover()` 加载；只**暴露函数**给
生产派发点接线，测试直接调函数。**不改任何既有文件**、不 play 牌。

## 四张卡与必暴露函数（牌文从 `facts.CardFacts().get(cid)['effect']` 读）

| 卡号 | 牌文 | 函数 |
|---|---|---|
| `raf_mitchell` | 若被守护，具有收缴。 | `granted_keywords(gs, inst) -> list`（纯函数） |
| `spitfire_mk_ii` | 若被守护，具有 +2 攻击力。 | `attack_bonus(gs, inst) -> int`（纯函数） |
| `royal_scots` | 本单位在手中或场上时，始终是随机效果的目标。 | `random_target_weight(gs, inst) -> int`（纯函数）＋ `on_random_target_pick(actions, side, candidates) -> list` |
| `sd_kfz_10_pak_38` | 因其他卡牌增加攻击力时，具有 +1 攻击力，直到回合结束。 | `on_attack_gained(actions, side, inst, source)` |

## 口径与纪律

  1. **「被守护」＝既有 `clause_chain._RE_TARGET_GUARD` 口径**：`'guard' in facts.effective_attributes(inst)`
     （`effective_attributes` 已含授予词条、并已按 `removed_keywords`/`shock_spent`/`lost_smokescreen`
     收拾过；被抑制时基础词条清空 ⇒ 自动不成立）。本层不另立判据。
  2. 纯函数（`granted_keywords`／`attack_bonus`／`random_target_weight`）：**只读**，未命中返回 `[]`／`0`，
     不写面板／日志／mutations。
  3. `royal_scots`「在手中或场上」：真实格位判定（扫 `player.hand` 与两条阵线，**不读 `inst.zone`**）；
     `on_random_target_pick` 把**目标方**的 `royal_scots` 强制并入候选（按实例号去重、顺序确定），
     目标方从 `candidates` 的 `owner` 推断；候选为空时取 `side` 的对手（`random_ops.enemy_targets` 同口径）。
  4. `on_attack_gained`：`source` 必须是**其它卡牌实例**（`source is not inst` 且非 None，否则不猜、零改动）；
     临时加成走既有口径 `attack_delta += N` ＋ `temporary_buffs.append((gs.turn, N, 0))`
     （到期由 `Instance.expire_temporary_buffs` 回收）；**幂等键＝(本体实例, 回合, 来源实例)**，
     同一来源同回合重复调用不叠加（可复现/防双计）。
  5. 命中写**一行** `gs.log`（`(LOG_KIND, 标签, inst, 详情)`）；observer 未命中一律 `None` 零改动。
  6. **性能**：**不**构造 `CardFacts()`；形状用 `gs.facts` 惰性缓存（`_SHAPE_CACHE`）＋ `card_id` 便宜门控。

## 未核实口径（`ASSUMPTIONS`）

  · 「被守护」按既有 clause_chain 口径（自身含 `guard` 词条）——**不是**「被守护单位保护」的相邻判定；
    牌文没写相邻，按「自身具有守护词条」读（与仓库既有 `_RE_TARGET_GUARD` 一致）。
  · `royal_scots` 的「始终是随机效果的目标」：本层只提供「权重 1」与「并入候选」两个钩子，真正的随机抽取
    仍由消费点用 `random_ops.effect_rng` 做；「在手中」按该实例真实位于**其所有者手牌**读。
  · `on_attack_gained` 的幂等按 (本体, 回合, 来源)：同一来源同回合只加一次；不同来源/新回合可再叠加。
  · 「增加攻击力」的**来源**由调用方给出（本层不推断）；`source` 为空或就是本体 ⇒ 未命中（不猜）。
"""
from actions import Mutation
from facts import DECK, DISCARD, FRONTLINE, HAND, ON_BOARD, REMOVED, SUPPORT

CARD_MITCHELL = 'raf_mitchell'
CARD_SPITFIRE = 'spitfire_mk_ii'
CARD_SCOTS = 'royal_scots'
CARD_PAK38 = 'sd_kfz_10_pak_38'

CARD_IDS = frozenset((CARD_MITCHELL, CARD_SPITFIRE, CARD_SCOTS, CARD_PAK38))

LOG_KIND = 'residual_family_e'

GUARD_KEYWORD = 'guard'
SEIZE_KEYWORD = 'seize'
SPITFIRE_BONUS = 2
PAK38_ATTACK_BONUS = 1
SCOTS_WEIGHT = 1
GAIN_MARKS_ATTR = 'residual_family_e_gain_marks'

ASSUMPTIONS = (
    '「被守护」＝既有 clause_chain._RE_TARGET_GUARD 口径（facts.effective_attributes 含 guard），'
    '不是「相邻守护单位保护」的判定；被抑制时基础词条清空 ⇒ 自动不成立；',
    'raf_mitchell 返回 [「seize」]（收缴关键字），消费点把它并入该实例的有效词条集合；纯函数不写状态；',
    'spitfire_mk_ii 被守护时 +2 攻击力（纯函数），消费点把它加进攻击力求值；',
    'royal_scots：真实格位在 hand 或 board ⇒ random_target_weight 返回 1；'
    'on_random_target_pick 把目标方的本体强制并入候选（去重、确定性顺序），目标方由 candidates 的 owner 推断，'
    '候选为空时取 side 的对手；真正的随机抽取仍由消费点用 random_ops.effect_rng 做；',
    'sd_kfz_10_pak_38：source 必须是其它卡牌实例（None/自身 ⇒ 未命中不猜）；临时加成走 temporary_buffs'
    '（到期由 expire_temporary_buffs 回收）；幂等键＝(本体实例, 回合, 来源实例)；',
    'observer 一律真实格位判定（不读 inst.zone）；不构造 CardFacts()（形状用 gs.facts 惰性缓存 + card_id 便宜门控）。')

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


def _has_guard(gs, inst):
    """「被守护」＝既有 clause_chain 口径：有效词条里有 `guard`。"""
    try:
        return GUARD_KEYWORD in (gs.facts.effective_attributes(inst) or ())
    except Exception:                                   # noqa: BLE001
        return False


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


def _log(gs, tag, inst, detail):
    gs.log.append((LOG_KIND, tag, getattr(inst, 'inst', None), detail))


def _temp_attack(inst, turn, attack):
    """既有临时加成口径：写面板 ＋ `temporary_buffs`（到期由 expire_temporary_buffs 回收）。"""
    inst.attack_delta += attack
    inst.temporary_buffs.append((turn, attack, 0))


def _scots_candidates(gs, owner):
    """某方**真实格位**在手中或场上的 `royal_scots` 全部实例（按实例号排序）。"""
    players = getattr(gs, 'players', None) or {}
    player = players.get(owner)
    if player is None:
        return []
    found = []
    for unit in player.units_on_board():
        if unit is not None and _is_shape(gs, unit, CARD_SCOTS):
            found.append(unit)
    for card in (getattr(player, HAND, ()) or ()):
        if card is not None and getattr(card, 'card_id', None) == CARD_SCOTS:
            found.append(card)
    return sorted(found, key=lambda item: item.inst)


# ── ① raf_mitchell：若被守护，具有收缴（纯函数）──────────────────────────
def granted_keywords(gs, inst):
    """本体**被守护**时返回 `['seize']`，否则 `[]`。**只读**。"""
    if getattr(inst, 'card_id', None) != CARD_MITCHELL:
        return []                                       # 便宜门控
    if not _is_shape(gs, inst, CARD_MITCHELL):
        return []
    if not _has_guard(gs, inst):
        return []
    return [SEIZE_KEYWORD]


# ── ② spitfire_mk_ii：若被守护，具有 +2 攻击力（纯函数）──────────────────
def attack_bonus(gs, inst):
    """本体**被守护**时返回 **2**，否则 **0**。**只读**。"""
    if getattr(inst, 'card_id', None) != CARD_SPITFIRE:
        return 0                                        # 便宜门控
    if not _is_shape(gs, inst, CARD_SPITFIRE):
        return 0
    if not _has_guard(gs, inst):
        return 0
    return SPITFIRE_BONUS


# ── ③ royal_scots：在手中或场上 ⇒ 随机效果的目标（纯函数＋候选并入）────────
def random_target_weight(gs, inst):
    """本体真实格位在**手牌或场上**时返回 **1**，否则 **0**。**只读**。"""
    if getattr(inst, 'card_id', None) != CARD_SCOTS:
        return 0                                        # 便宜门控
    location = _real_location(gs, inst)
    if location in ('board', HAND):
        return SCOTS_WEIGHT
    return 0


def on_random_target_pick(actions, side, candidates):
    """把**目标方**的 `royal_scots` 强制并入随机候选（去重、顺序确定）；返回新候选列表。"""
    gs = _gs(actions)
    result = list(candidates or ())
    if gs is None:
        return result
    seen = {getattr(item, 'inst', None) for item in result}
    owners = {getattr(item, 'owner', None) for item in result} - {None}
    players = getattr(gs, 'players', None) or {}
    if not owners and side in players:
        owners = {'opp' if side == 'self' else 'self'}   # 候选为空 ⇒ 按「敌方随机目标」口径
    added = []
    for owner in sorted(owners):
        for card in _scots_candidates(gs, owner):
            if card.inst in seen:
                continue
            result.append(card)
            seen.add(card.inst)
            added.append(card.inst)
    if added:
        _log(gs, 'random_target_pick', result[-1],
             {'side': side, 'owners': sorted(owners), 'added': added,
              'candidates': [getattr(item, 'inst', None) for item in result]})
    return result


# ── ④ sd_kfz_10_pak_38：因其它卡牌加攻 ⇒ 本体 +1 攻直到回合结束 ───────────
def on_attack_gained(actions, side, inst=None, source=None):
    """本体**因其它卡牌**增加攻击力后：获得 +1 攻击力（直到回合结束）；同来源同回合幂等。"""
    gs = _gs(actions)
    if gs is None:
        return None
    unit = _observer(gs, side, inst, CARD_PAK38)
    if unit is None:
        return None
    if source is None or getattr(source, 'inst', None) is None:
        return None                                     # 不知道来源 ⇒ 不猜、零改动
    if source is unit or getattr(source, 'inst', None) == unit.inst:
        return None                                     # 「其他卡牌」：自身加成不触发
    marks = getattr(gs, GAIN_MARKS_ATTR, None)
    if marks is None:
        marks = set()
        setattr(gs, GAIN_MARKS_ATTR, marks)
    key = (unit.inst, gs.turn, source.inst)
    if key in marks:
        return None                                     # 同一来源同回合重复调用 ⇒ 幂等
    marks.add(key)
    _temp_attack(unit, gs.turn, PAK38_ATTACK_BONUS)
    _log(gs, 'attack_gained', unit,
         {'side': side, 'source': source.inst, 'source_card': getattr(source, 'card_id', None),
          'attack': PAK38_ATTACK_BONUS, 'attack_delta': unit.attack_delta})
    return {'ok': True, 'side': side, 'inst': unit.inst, 'source': source.inst,
            'attack': PAK38_ATTACK_BONUS, 'temporary': True,
            'attack_delta': unit.attack_delta, 'assumption': ASSUMPTIONS[4]}


__all__ = ('granted_keywords', 'attack_bonus', 'random_target_weight',
           'on_random_target_pick', 'on_attack_gained', 'CARD_IDS', 'LOG_KIND',
           'ASSUMPTIONS', 'GUARD_KEYWORD', 'SEIZE_KEYWORD')
