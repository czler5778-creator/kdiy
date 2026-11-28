"""受伤/消灭/修复第二批（task-22）：4 张卡的**消费端**独立层。

本文件**不是** `effects_` 前缀层 ⇒ 不会被 `effect_registry.discover()` 加载；只**暴露函数**给
生产派发点接线，测试直接调函数。**不改任何既有文件**、不 play 牌。

## 四张卡与必暴露函数（牌文从 `facts.CardFacts().get(cid)['effect']` 读）

| 卡号 | 牌文 | 函数 |
|---|---|---|
| `su100` | 受伤时具有 +4 攻击力。 | `attack_bonus(gs, inst) -> int`（**纯函数**：每帧求值、无副作用） |
| `43e_rgiment_motoris` | 本单位失去动员时，完全修复所有友方单位。 | `on_mobilization_lost(actions, side, inst)` |
| `sapporo_regiment` | 单位不因消灭离开战场时，本单位获得 +1+1 和 1 个随机对战词条。 | `on_unit_left_without_destroy(actions, side, left_inst)` |
| `winter_regiment` | 本单位收缴单位时，完全修复本单位。 | `on_seize(actions, side, inst)` |

## 纪律

  · **真实格位**：在场/离场一律扫 `players[*].lane(support/frontline)`、`player.hand/deck/discard`
    与 `removal_rules.removals(gs)`，**不读 `inst.zone`**（脏字段不可信）。
  · 每个函数**自己**判定「本体 + 真实格位 + 未抑制 + 印刷牌文形状」；任一不成立 ⇒ 返回 None／0 且
    **零改动**（不动面板、不写 `gs.log`／`actions.mutations`、不发事件）。
  · 命中：改状态 ＋（需要时）追加 `Mutation` ＋ `gs.log` **恰好一行** `(LOG_KIND, 标签, inst, 详情)`。
  · 「完全修复」＝`inst.damage` 归零 ＋ `Mutation('repair', inst, amount=修复前伤害)` ＋
    既有 `repaired` 事件（`repaired_observers` 的观察者靠它；与 `effect_lang._repair` 同口径）。
  · 随机一律走 `random_ops.effect_rng(actions)`（引擎种子源，可复现）。

## 未核实口径（`ASSUMPTIONS`）

  · `su100` 的「受伤」＝`inst.damage > 0`（与 `effect_lang._qualifier_ok` 的 damaged 同口径）。
  · 「动员」＝卡池属性键 `mobilize`（`keywords.KEYWORD_NAMES['动员']`）；引擎**没有**专门的
    mobilization 字段，「失去动员」的既有标记是词条失去（`removed_keywords` 含 `mobilize`，
    或印刷属性里有 `mobilize` 而当前 `effective_attributes` 里没有）。
  · 「收缴」的既有写点 `event_hooks.on_seize` 用 `'seize'` 门控；本卡卡池属性是 `salvage`
    （`keywords.KEYWORD_NAMES` 把「打捞」映射到 salvage，「收缴」未登记）⇒ 本层门控取
    `seize`／`salvage` 的**并集**（只放宽，不改变既有派发）。
  · 随机对战词条池＝`combat_keywords.KEYWORDS`（官方 7 个 Combat Keywords）；抽到 `heavyArmor`
    时按引擎带数值的最小档 `heavyArmor1` 授予（牌文未写档位，未核实）；抽到已具有的词条记
    `duplicate`、**不重复授予**（与 `choice_family_round2` 的随机词条口径一致）。
  · 「单位不因消灭离开战场」＝该实例真实位置在**手牌／卡组／移除区**（非战场、非弃牌区）；
    「单位」不区分敌我（牌文没写阵营）。
"""
from actions import Event, Mutation
from facts import DECK, DISCARD, FRONTLINE, HAND, ON_BOARD, REMOVED, SUPPORT

import combat_keywords
import random_ops

SHAPE_SU100 = '受伤时具有 +4 攻击力。'
SHAPE_MOBILIZE = '本单位失去动员时，完全修复所有友方单位。'
SHAPE_SAPPORO = '单位不因消灭离开战场时，本单位获得 +1+1 和 1 个随机对战词条。'
SHAPE_WINTER = '本单位收缴单位时，完全修复本单位。'

LOG_KIND = 'damage_state_round3'
MOBILIZE_KEY = 'mobilize'
SEIZE_KEYS = ('seize', 'salvage')          # 既有 on_seize 用 seize；本卡卡池写 salvage
HEAVY_ARMOR_GRANT = 'heavyArmor1'          # 引擎带数值档位的最小档

CARDS = {
    'su100': SHAPE_SU100,
    '43e_rgiment_motoris': SHAPE_MOBILIZE,
    'sapporo_regiment': SHAPE_SAPPORO,
    'winter_regiment': SHAPE_WINTER,
}

ASSUMPTIONS = (
    '真实格位：在场/离场一律扫 player.lane(support/frontline)、player.hand/deck/discard 与 '
    'removal_rules.removals(gs)，**不读 inst.zone**；',
    'su100：受伤＝inst.damage > 0（与 effect_lang._qualifier_ok 的 damaged 同口径），返回 4 或 0，纯函数；',
    '动员：属性键 mobilize；「失去动员」＝当前 effective_attributes 无 mobilize 且（印刷属性有 mobilize '
    '或 removed_keywords 含 mobilize）——引擎无专门 mobilization 字段，这是既有的「词条失去」标记；',
    '收缴：既有写点 event_hooks.on_seize 门控 seize；本卡卡池属性是 salvage（「收缴」未进词条表）⇒ '
    '门控取 seize／salvage 并集（只放宽）；',
    '随机对战词条池＝combat_keywords.KEYWORDS（官方 7 个）；抽到 heavyArmor 按 heavyArmor1 授予（档位未核实）；'
    '已具有的词条记 duplicate、不重复授予；随机源＝random_ops.effect_rng（可复现）；',
    '「不因消灭离开战场」＝真实位置在手牌／卡组／移除区（非战场、非弃牌区）；「单位」不区分敌我；',
    '完全修复＝damage 归零 ＋ Mutation(「repair」, amount=修复前伤害) ＋ 既有 repaired 事件；本层不 play 牌。')


# ── 内部工具 ────────────────────────────────────────────────────────────
def _norm(text):
    """牌文归一化：去掉全部空白（含 \\r\\n）。"""
    return ''.join(str(text or '').split())


def _gs(actions_or_gs):
    return getattr(actions_or_gs, 'gs', actions_or_gs)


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
    except Exception:                                   # noqa: BLE001 —— 移除区不可读按未知
        pass
    return None


def _on_board_real(gs, inst):
    return _real_location(gs, inst) == 'board'


def _is_shape(gs, inst, shape):
    """本体判定：真实在场 + 未抑制 + 印刷牌文（归一化）精确相等。"""
    if not _on_board_real(gs, inst):
        return False
    if getattr(inst, 'inhibited', False):
        return False
    try:
        text = gs.facts.effective_text(inst)
    except Exception:                                   # noqa: BLE001
        return False
    return _norm(text) == _norm(shape)


def _observer(gs, side, inst, shape):
    """本体解析：传入实例优先（须同阵营且形状命中）；否则取该方场上**唯一**的对应卡。"""
    players = getattr(gs, 'players', None) or {}
    if side not in players:
        return None
    if inst is not None and getattr(inst, 'owner', None) == side and _is_shape(gs, inst, shape):
        return inst
    found = [unit for unit in players[side].units_on_board() if _is_shape(gs, unit, shape)]
    if len(found) != 1:                                 # 0 张或同形多张 ⇒ 不猜
        return None
    return found[0]


def _mobilization_lost(gs, inst):
    """「失去动员」：当前无 mobilize，且印刷属性有 mobilize 或 removed_keywords 含 mobilize。"""
    try:
        raw = set((gs.facts.raw_attributes.get(inst.card_id) or []) if hasattr(
            gs.facts, 'raw_attributes') else ())
        current = set(gs.facts.effective_attributes(inst) or ())
    except Exception:                                   # noqa: BLE001
        return False
    if MOBILIZE_KEY in current:
        return False
    removed = set(getattr(inst, 'removed_keywords', ()) or ())
    return MOBILIZE_KEY in raw or MOBILIZE_KEY in removed


def _has_seize(gs, inst):
    """「具有收缴」：引擎 `on_seize` 的 `seize` 与本卡卡池的 `salvage` 取并集。"""
    attrs = set()
    try:
        attrs = set(gs.facts.effective_attributes(inst) or ())
    except Exception:                                   # noqa: BLE001
        pass
    flags = set(getattr(inst, 'granted_keywords', ()) or ())
    return any(key in attrs or key in flags for key in SEIZE_KEYS)


def _combo_keywords(facts, inst):
    """当前对战词条集合（按 `combat_keywords` 的归一化口径：heavyArmorN → heavyArmor）。"""
    found = set()
    for attribute in facts.effective_attributes(inst):
        base = combat_keywords.base_attribute(attribute)
        for prefix in combat_keywords.ATTRIBUTE_PREFIXES:
            if base == prefix or base.startswith(prefix):
                found.add('heavyArmor' if prefix == 'heavyArmor' else prefix)
                break
    return found


def _grant_random_keyword(actions, gs, inst):
    """从官方 7 个对战词条里均匀抽 1 个授予；已具有则不重复授予（记 duplicate）。"""
    rng = random_ops.effect_rng(actions)
    picked = rng.choose(list(combat_keywords.KEYWORDS))
    already = _combo_keywords(gs.facts, inst)
    applied = picked not in already
    if applied:
        granted = getattr(inst, 'granted_keywords', None)
        if granted is None:                             # 兼容构造（防御）
            inst.granted_keywords = set()
            granted = inst.granted_keywords
        granted.add(HEAVY_ARMOR_GRANT if picked == 'heavyArmor' else picked)
    return picked, applied


def _repair_unit(actions, gs, inst):
    """完全修复一个实例：damage 归零 ＋ Mutation ＋ repaired 事件；返回修复前伤害（0＝无需修复）。"""
    before = int(getattr(inst, 'damage', 0) or 0)
    if before <= 0:
        return 0
    inst.damage = 0
    mutations = getattr(actions, 'mutations', None)
    if mutations is not None:
        mutations.append(Mutation('repair', inst, amount=before))
    try:
        actions.drain_events(Event('repaired', side=inst.owner, inst=inst))
    except Exception:                                   # noqa: BLE001 —— 事件派发失败不影响修复本身
        pass
    return before


def _mutate(actions, kind, inst, **detail):
    mutations = getattr(actions, 'mutations', None)
    if mutations is not None:
        mutations.append(Mutation(kind, inst, source=LOG_KIND, **detail))


def _log(gs, tag, inst, detail):
    gs.log.append((LOG_KIND, tag, getattr(inst, 'inst', None), detail))


# ── ① su100：受伤时具有 +4 攻击力（纯函数）──────────────────────────────
def attack_bonus(gs, inst):
    """该实例受伤（`damage > 0`）且是 `su100` 本体时返回 **4**，否则 **0**。**只读**。"""
    if not _is_shape(gs, inst, SHAPE_SU100):
        return 0
    if int(getattr(inst, 'damage', 0) or 0) <= 0:
        return 0
    return 4


# ── ② 43e_rgiment_motoris：失去动员 ⇒ 完全修复所有友方单位 ───────────────
def on_mobilization_lost(actions, side, inst=None):
    """本体**失去动员**后：该方全部在场单位逐个完全修复（含本体）。"""
    gs = _gs(actions)
    unit = _observer(gs, side, inst, SHAPE_MOBILIZE)
    if unit is None:
        return None
    if not _mobilization_lost(gs, unit):
        return None                                     # 动员还在 ⇒ 未命中、零改动
    owner = unit.owner
    healed = []
    for friend in list(gs.players[owner].units_on_board()):
        before = _repair_unit(actions, gs, friend)
        if before:
            healed.append({'inst': friend.inst, 'card': friend.card_id, 'amount': before})
    _log(gs, 'mobilization_lost', unit, {'healed': healed, 'count': len(healed)})
    return {'ok': True, 'source': unit.inst, 'side': owner, 'healed': healed,
            'count': len(healed), 'assumption': ASSUMPTIONS[2]}


# ── ③ sapporo_regiment：单位不因消灭离开战场 ⇒ 本体 +1+1 与 1 个随机对战词条 ──
def on_unit_left_without_destroy(actions, side, left_inst):
    """某单位**非消灭**离场后：`side` 方的本体获得 +1+1 与 1 个随机对战词条。"""
    gs = _gs(actions)
    unit = _observer(gs, side, None, SHAPE_SAPPORO)
    if unit is None:
        return None
    if left_inst is None or getattr(left_inst, 'inst', None) is None:
        return None
    if not gs.facts.is_unit(left_inst.card_id):
        return None                                     # 「单位」才触发
    location = _real_location(gs, left_inst)
    if location in (None, 'board', DISCARD):
        return None                                     # 未知/仍在场/进了弃牌区（＝因消灭）⇒ 未命中
    unit.attack_delta += 1
    unit.defense_delta += 1
    _mutate(actions, 'stat_delta', unit, attack=1, defense=1)
    picked, applied = _grant_random_keyword(actions, gs, unit)
    _log(gs, 'left_without_destroy', unit,
         {'attack': 1, 'defense': 1, 'picked': picked, 'applied': applied,
          'left': left_inst.inst, 'left_card': left_inst.card_id,
          'left_location': location})
    return {'ok': True, 'source': unit.inst, 'attack': 1, 'defense': 1,
            'picked': picked, 'applied': applied, 'duplicate': not applied,
            'left': left_inst.inst, 'left_location': location,
            'assumption': ASSUMPTIONS[4]}


# ── ④ winter_regiment：本单位收缴单位 ⇒ 完全修复本单位 ───────────────────
def on_seize(actions, side, inst=None):
    """本体（具收缴）收缴单位后：把自身伤害归零（完全修复自己）。"""
    gs = _gs(actions)
    unit = _observer(gs, side, inst, SHAPE_WINTER)
    if unit is None:
        return None
    if not _has_seize(gs, unit):
        return None                                     # 已失去收缴 ⇒ 未命中、零改动
    before = _repair_unit(actions, gs, unit)
    _log(gs, 'seize_repair', unit, {'healed': before})
    return {'ok': True, 'source': unit.inst, 'side': unit.owner, 'healed': before,
            'fully_repaired': True, 'assumption': ASSUMPTIONS[5]}


__all__ = ('attack_bonus', 'on_mobilization_lost', 'on_unit_left_without_destroy', 'on_seize',
           'SHAPE_SU100', 'SHAPE_MOBILIZE', 'SHAPE_SAPPORO', 'SHAPE_WINTER',
           'LOG_KIND', 'CARDS', 'ASSUMPTIONS')
