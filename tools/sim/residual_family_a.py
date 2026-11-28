"""残余触发批次 A（task-33）：5 张卡的**消费端**独立层。

本文件**不是** `effects_` 前缀层 ⇒ 不会被 `effect_registry.discover()` 加载；只**暴露函数**给
生产派发点接线，测试直接调函数。**不改任何既有文件**、不 play 牌。

## 五张卡与必暴露函数（牌文从 `facts.CardFacts().get(cid)['effect']` 读）

| 卡号 | 牌文 | 函数 |
|---|---|---|
| `kawasaki_ki10` | 友方日本单位攻击后，本单位具有 +1 攻击力，直到回合结束。 | `on_friendly_attack(actions, side, attacker)` |
| `il2m_pl` | 友方重甲单位交战并存活后，使其获得 +1+1。 | `on_fight_survived(actions, side, unit)` |
| `infantry_regiment_25` | 对战词条数不小于 2 的友方单位攻击时，使友方总部获得 +2 防御力。 | `on_friendly_attack_hq_defense(actions, side, attacker)` |
| `light_detachment_15` | 攻击力更高的单位部署时，本单位获得 +1 攻击力。 | `on_unit_deployed(actions, side, deployed)` |
| `infantry_regiment_61` | 友方被收缴单位部署时，使其获得 +3+3。 | `on_unit_deployed(actions, side, deployed)` |

`light_detachment_15` 与 `infantry_regiment_61` 共用 `on_unit_deployed(actions, side, deployed)`
一个入口，内部按**在场观察者**分别结算（可同时命中，各自一行日志）。

## 纪律（前几批的教训）

  1. **observer 自判本体/在场**：真实格位（扫 `player.lane(support/frontline)`，**不读 `inst.zone`**）
     ＋ 印刷牌文形状 ＋ 未抑制；`side` 必须存在。不满足 ⇒ `None`，**零改动**、不写 log。
  2. 命中才动状态 ＋ 写**一行** `gs.log`（`(LOG_KIND, 标签, inst, 详情)`）。
  3. 临时加成走既有口径：`attack_delta += N` ＋ `temporary_buffs.append((gs.turn, N, 0))`
     （到期由 `Instance.expire_temporary_buffs` 回收，本层不另写到期逻辑）。
  4. 永久加成：面板增量 ＋ `Mutation('stat_delta', ...)`（与既有写点一致）。
  5. 总部防御力**复用既有 `hq_defense` 模板**（`effect_lang.compile_effect('使友方总部获得 +2 防御力。')`），
     因此「双方总部无法获得防御力」这类静态拦截自动生效；被拦截 ⇒ `None` 且零改动（不自己写 hq）。
  6. **性能**：**不**构造 `CardFacts()`；形状用 `gs.facts` 惰性缓存（`_SHAPE_CACHE`），
     纯查询前先做 `card_id` 便宜门控。

## 未核实口径（`ASSUMPTIONS`）

  · `kawasaki_ki10` 的「友方日本单位」＝`facts.get(card_id)['faction'] == 'Japan'` 且是单位；
    攻击者**是否仍在场不做要求**（攻击事件已发生；它可能在反击中死亡）——只校验阵营/单位身份。
  · `il2m_pl` 的「重甲」＝既有 `combat.heavy_armor` 同口径（`effective_attributes` 里
    `heavyArmor*`／`heavy_armor*` 前缀）；「交战并存活」＝该单位**真实格位仍在战场**（由调用方在
    交战结算后调用）；每次调用＝该单位一次交战事件（不加去重，集成侧每事件调一次）。
  · `infantry_regiment_25` 的「对战词条数」＝既有 `combat_keywords.count(facts, inst)`（官方 7 个）；
    总部 +2 复用 `hq_defense` 模板口径。
  · `light_detachment_15` 的「攻击力更高」＝双方 `current_stats(gs.facts, gs)['attack']` **当前值**
    比较（部署者在部署后求值）；「单位」不区分敌我（牌文没写阵营）。
  · `infantry_regiment_61` 的「被收缴」＝`gs.seized_copies`（`event_hooks.on_seize` 写入的复制实例号）；
    「友方」＝部署者与观察者同阵营。
"""
from actions import Mutation
from facts import DECK, DISCARD, FRONTLINE, HAND, ON_BOARD, REMOVED, SUPPORT

CARD_KI10 = 'kawasaki_ki10'
CARD_IL2M = 'il2m_pl'
CARD_25TH = 'infantry_regiment_25'
CARD_LIGHT15 = 'light_detachment_15'
CARD_61ST = 'infantry_regiment_61'

CARD_IDS = frozenset((CARD_KI10, CARD_IL2M, CARD_25TH, CARD_LIGHT15, CARD_61ST))

LOG_KIND = 'residual_family_a'

JAPAN_FACTION = 'Japan'
KI10_ATTACK_BONUS = 1
IL2M_ATTACK_BONUS = 1
IL2M_DEFENSE_BONUS = 1
HQ_DEFENSE_BONUS = 2
LIGHT15_ATTACK_BONUS = 1
SEIZED_ATTACK_BONUS = 3
SEIZED_DEFENSE_BONUS = 3
HQ_DEFENSE_TEXT = '使友方总部获得 +%d 防御力。' % HQ_DEFENSE_BONUS
HEAVY_ARMOR_PREFIXES = ('heavyArmor', 'heavy_armor')

ASSUMPTIONS = (
    'kawasaki_ki10 的「友方日本单位」＝facts.faction == Japan 且是单位；攻击者是否仍在场不做要求'
    '（攻击事件已发生，可能在反击中死亡）；临时加成走 temporary_buffs 可累积；',
    'il2m_pl 的「重甲」＝既有 combat.heavy_armor 同口径（effective_attributes 的 heavyArmor*/heavy_armor*）；'
    '「交战并存活」＝真实格位仍在战场（调用方在交战结算后调用）；每次调用＝该单位一次交战事件，不去重；',
    'infantry_regiment_25 的「对战词条数」＝combat_keywords.count（官方 7 个）；总部 +2 复用 hq_defense 模板'
    '（被「无法获得防御力」静态拦截时 ⇒ None 且零改动）；',
    'light_detachment_15 的「攻击力更高」＝双方 current_stats 的当前攻击力比较；「单位」不区分敌我；',
    'infantry_regiment_61 的「被收缴」＝gs.seized_copies（event_hooks.on_seize 写入的复制实例号）；'
    '「友方」＝部署者与观察者同阵营；',
    'observer 一律按真实格位判定（不读 inst.zone）；不构造 CardFacts()（形状用 gs.facts 惰性缓存）。')

_SHAPE_CACHE = {}
_HQ_PLAN = None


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


def _observers(gs, side, card_id):
    """该方场上**全部**本体（按实例号排序；多份各触发一次）。"""
    players = getattr(gs, 'players', None) or {}
    if side not in players:
        return []
    found = [unit for unit in players[side].units_on_board() if _is_shape(gs, unit, card_id)]
    return sorted(found, key=lambda item: item.inst)


def _log(gs, tag, inst, detail):
    gs.log.append((LOG_KIND, tag, getattr(inst, 'inst', None), detail))


def _mutate(actions, inst, attack=0, defense=0):
    mutations = getattr(actions, 'mutations', None)
    if mutations is not None:
        mutations.append(Mutation('stat_delta', inst, attack=attack, defense=defense,
                                  source=LOG_KIND))


def _temp_attack(inst, turn, attack):
    """既有临时加成口径：写面板 ＋ `temporary_buffs`（到期由 expire_temporary_buffs 回收）。"""
    inst.attack_delta += attack
    inst.temporary_buffs.append((turn, attack, 0))


def _current_attack(gs, inst):
    try:
        return int(inst.current_stats(gs.facts, gs).get('attack') or 0)
    except Exception:                                   # noqa: BLE001
        return 0


def _has_heavy_armor(gs, inst):
    """「重甲」：既有 `combat.heavy_armor` 同口径（属性键前缀）。"""
    try:
        attrs = gs.facts.effective_attributes(inst) or ()
    except Exception:                                   # noqa: BLE001
        return False
    return any(isinstance(attr, str) and attr.startswith(HEAVY_ARMOR_PREFIXES) for attr in attrs)


def _is_japanese_unit(gs, inst):
    card_id = getattr(inst, 'card_id', None)
    if not card_id:
        return False
    try:
        if not gs.facts.is_unit(card_id):
            return False
        row = gs.facts.get(card_id) or {}
    except Exception:                                   # noqa: BLE001
        return False
    return row.get('faction') == JAPAN_FACTION


def _is_seized(gs, inst):
    """「被收缴」：`event_hooks.on_seize` 写下的复制实例号清单。"""
    seized = getattr(gs, 'seized_copies', None) or ()
    return getattr(inst, 'inst', None) in set(seized)


def _hq_defense_plan():
    """既有 `hq_defense` 模板（只编译一次；不构造 CardFacts()）。"""
    global _HQ_PLAN
    if _HQ_PLAN is None:
        import effect_lang
        _HQ_PLAN = effect_lang.compile_effect(HQ_DEFENSE_TEXT)
    return _HQ_PLAN


# ── ① kawasaki_ki10：友方日本单位攻击后，本体 +1 攻直到回合结束（可累积）──
def on_friendly_attack(actions, side, attacker):
    """`side` 方有本体且 `attacker` 是**友方日本单位** ⇒ 每张本体 +1 攻击力（临时）。"""
    gs = _gs(actions)
    if gs is None or side not in (getattr(gs, 'players', None) or {}):
        return None
    watched = _observers(gs, side, CARD_KI10)
    if not watched:
        return None
    if attacker is None or getattr(attacker, 'inst', None) is None:
        return None
    if getattr(attacker, 'owner', None) != side:
        return None
    if not _is_japanese_unit(gs, attacker):
        return None                                     # 不是「友方日本单位」 ⇒ 未命中
    buffed = []
    for watcher in watched:
        _temp_attack(watcher, gs.turn, KI10_ATTACK_BONUS)
        buffed.append({'inst': watcher.inst, 'attack': KI10_ATTACK_BONUS,
                       'attack_delta': watcher.attack_delta})
    _log(gs, 'friendly_attack', watched[0],
         {'side': side, 'attacker': attacker.inst, 'attacker_card': attacker.card_id,
          'buffed': [row['inst'] for row in buffed], 'attack': KI10_ATTACK_BONUS})
    return {'ok': True, 'side': side, 'attacker': attacker.inst, 'temporary': True,
            'attack': KI10_ATTACK_BONUS, 'buffed': buffed,
            'observers': [item.inst for item in watched], 'assumption': ASSUMPTIONS[0]}


# ── ② il2m_pl：友方重甲单位交战并存活 ⇒ 该单位 +1+1 ─────────────────────
def on_fight_survived(actions, side, unit):
    """`side` 方有本体且 `unit` 是**友方重甲且仍存活** ⇒ 该单位 +1+1（永久）。"""
    gs = _gs(actions)
    if gs is None or side not in (getattr(gs, 'players', None) or {}):
        return None
    watched = _observers(gs, side, CARD_IL2M)
    if not watched:
        return None
    if unit is None or getattr(unit, 'inst', None) is None:
        return None
    if getattr(unit, 'owner', None) != side:
        return None                                     # 必须友方
    if _real_location(gs, unit) != 'board':
        return None                                     # 没存活 ⇒ 未命中
    if not _has_heavy_armor(gs, unit):
        return None                                     # 非重甲 ⇒ 未命中
    unit.attack_delta += IL2M_ATTACK_BONUS
    unit.defense_delta += IL2M_DEFENSE_BONUS
    _mutate(actions, unit, attack=IL2M_ATTACK_BONUS, defense=IL2M_DEFENSE_BONUS)
    _log(gs, 'fight_survived', watched[0],
         {'side': side, 'unit': unit.inst, 'card': unit.card_id,
          'attack': IL2M_ATTACK_BONUS, 'defense': IL2M_DEFENSE_BONUS,
          'observers': [item.inst for item in watched]})
    return {'ok': True, 'side': side, 'unit': unit.inst, 'attack': IL2M_ATTACK_BONUS,
            'defense': IL2M_DEFENSE_BONUS,
            'observers': [item.inst for item in watched], 'assumption': ASSUMPTIONS[1]}


# ── ③ infantry_regiment_25：词条数≥2 的友方单位攻击 ⇒ 友方总部 +2 防 ─────
def on_friendly_attack_hq_defense(actions, side, attacker):
    """`side` 方有本体且 `attacker` 是**对战词条数≥2 的友方单位** ⇒ 该方总部 +2 防御力。"""
    gs = _gs(actions)
    if gs is None or side not in (getattr(gs, 'players', None) or {}):
        return None
    watched = _observers(gs, side, CARD_25TH)
    if not watched:
        return None
    if attacker is None or getattr(attacker, 'inst', None) is None:
        return None
    if getattr(attacker, 'owner', None) != side:
        return None
    import combat_keywords
    try:
        keyword_count = combat_keywords.count(gs.facts, attacker)
    except Exception:                                   # noqa: BLE001
        return None
    if keyword_count < 2:
        return None                                     # 词条数不足 ⇒ 未命中
    plan = _hq_defense_plan()
    if plan is None or not plan.get('run'):
        return None
    player = gs.players[side]
    hq_before = player.hq
    outcome = plan['run'](actions, side)
    if not outcome.get('ok'):
        return None                                     # 被静态拦截 ⇒ 零改动（hq_defense 自己记日志）
    _log(gs, 'friendly_attack_hq_defense', watched[0],
         {'side': side, 'attacker': attacker.inst, 'keyword_count': keyword_count,
          'hq_before': hq_before, 'hq_after': player.hq,
          'observers': [item.inst for item in watched]})
    return {'ok': True, 'side': side, 'attacker': attacker.inst,
            'keyword_count': keyword_count, 'hq_before': hq_before, 'hq_after': player.hq,
            'hq_defense': HQ_DEFENSE_BONUS,
            'observers': [item.inst for item in watched], 'assumption': ASSUMPTIONS[2]}


# ── ④⑤ 部署观察者（两个入口合一）─────────────────────────────────────
def on_unit_deployed(actions, side, deployed):
    """部署事件：`light_detachment_15`（攻击力更高的单位部署 ⇒ 本体 +1 攻）与
    `infantry_regiment_61`（友方被收缴单位部署 ⇒ 该单位 +3+3）分别结算。"""
    gs = _gs(actions)
    if gs is None or side not in (getattr(gs, 'players', None) or {}):
        return None
    if deployed is None or getattr(deployed, 'inst', None) is None:
        return None
    if not getattr(gs.facts, 'is_unit', lambda _cid: False)(deployed.card_id):
        return None                                     # 部署的必然是单位（防御性）
    applied = []
    # ④ light_detachment_15：攻击力更高的单位部署（敌我不限）⇒ 本体 +1 攻
    for watcher in _observers(gs, side, CARD_LIGHT15):
        if _current_attack(gs, deployed) <= _current_attack(gs, watcher):
            continue
        watcher.attack_delta += LIGHT15_ATTACK_BONUS
        _mutate(actions, watcher, attack=LIGHT15_ATTACK_BONUS)
        _log(gs, 'deployed_higher_attack', watcher,
             {'side': side, 'deployed': deployed.inst, 'card': deployed.card_id,
              'deployed_attack': _current_attack(gs, deployed),
              'watcher_attack': _current_attack(gs, watcher) - LIGHT15_ATTACK_BONUS,
              'attack': LIGHT15_ATTACK_BONUS})
        applied.append({'observer': CARD_LIGHT15, 'watcher': watcher.inst,
                        'attack': LIGHT15_ATTACK_BONUS})
    # ⑤ infantry_regiment_61：友方被收缴单位部署 ⇒ 使其 +3+3
    if getattr(deployed, 'owner', None) == side and _is_seized(gs, deployed):
        for watcher in _observers(gs, side, CARD_61ST):
            deployed.attack_delta += SEIZED_ATTACK_BONUS
            deployed.defense_delta += SEIZED_DEFENSE_BONUS
            _mutate(actions, deployed, attack=SEIZED_ATTACK_BONUS,
                    defense=SEIZED_DEFENSE_BONUS)
            _log(gs, 'deployed_seized', watcher,
                 {'side': side, 'deployed': deployed.inst, 'card': deployed.card_id,
                  'attack': SEIZED_ATTACK_BONUS, 'defense': SEIZED_DEFENSE_BONUS})
            applied.append({'observer': CARD_61ST, 'watcher': watcher.inst,
                            'target': deployed.inst,
                            'attack': SEIZED_ATTACK_BONUS,
                            'defense': SEIZED_DEFENSE_BONUS})
    if not applied:
        return None
    return {'ok': True, 'side': side, 'deployed': deployed.inst, 'applied': applied,
            'assumption': ASSUMPTIONS[3] + ASSUMPTIONS[4]}


__all__ = ('on_friendly_attack', 'on_fight_survived', 'on_friendly_attack_hq_defense',
           'on_unit_deployed', 'CARD_IDS', 'LOG_KIND', 'ASSUMPTIONS')
