"""费用／部署光环 第二批（`cost_aura_round3`）：4 张卡的**独立 provider 层**。

写域：本文件 ＋ `test_sim_cost_aura_round3.py`。**不改**任何既有文件
（`auras.py`／`actions.py`／`facts.py`／`combat.py`／`movement.py`／既有测试／pin 一律不动）。

## 四张卡与「先搜仓库」得到的既有口径

| 卡 | 牌文（`facts.CardFacts().get(cid)['effect']`） | 本层函数 |
|---|---|---|
| `committed_crew` | 直到回合结束，所有喷火花费为 0，使其部署时获得 +3+3。 | `run_committed_crew`（登记当回合标记）／`cost_override`（喷火 ⇒ 0）／`on_spitfire_deployed`（+3+3） |
| `raf_ground_crew` | 友方喷火具有 -2 花费，其部署时获得 +1+1。 | `cost_delta`（友方喷火 -2，观察者在场）／`on_spitfire_deployed`（+1+1） |
| `outmaneuver` | 使 1 个日本单位的行动花费为 0，直到回合结束。若是烟幕单位，使其获得 +2+2。 | `run_outmaneuver` |
| `l4_grasshopper` | 友方谢尔曼具有 -1 花费和闪击。 | `cost_delta`（友方谢尔曼 -1）／`grants_blitz` |

**「喷火」＝卡名含「喷火」且 `type == 'fighter'`**：池内 6 张（`spitfire_mk_ia`／`spitfire_mk_ii`／
`spitfire_mk_iia`／`spitfire_mk_v`／`spitfire_mk_v_pl`／`usaaf_spitfire_ix`，后者名字是「USAAF 喷火 IX」
⇒ 必须是**中缀**匹配）。注意池内另有 `flammpanzer`「**喷火坦克**」（Germany tank，喷火器坦克）——
既有 `head_plans_combat.NAME_FAMILIES` 只按"卡名含喷火"匹配（注释里列的正是 6 张战斗机，但未加兵种
限定，会把喷火坦克也算进来）；本层按**卡池真实口径**加 `fighter` 限定，测试逐 id 钉住 6 张、并断言
`flammpanzer` 不命中。
**「谢尔曼」＝卡名含「谢尔曼」**：池内 2 张（`m4_sherman`／`m4_sherman_pl`），无歧义（沿用
`copy_family_round2` 的"卡名含族名"口径）。

**复用的既有写点／读点（不自创第二套状态）**

· 「行动花费为 0，直到回合结束」——**复刻 `actions.py` 里 `outmaneuver` 的既有窄规则**
  （`actions.py` 第 1370-1388 行，template `outmaneuver_cost_and_smoke_bonus`）：把
  `target.action_cost_delta` 补到使 `operation_cost + delta == 0`，并把该笔临时修正记进
  `gs.temporary_action_costs[side]`（回合结束由 `turn_flow.end` 统一回滚）。
  **该卡已接线，本层是独立 provider ⇒ 接线二选一，避免双重结算。**
· 「烟幕」＝`facts.effective_attributes(inst)` 含 `smokescreen`（该读点已自动剔除
  `lost_smokescreen`／`inhibited`）⇒ 不另写状态位。
· 观察者「在场」＝扫 `player.lane(zone)`（`ON_BOARD` 两条阵线）的**真实格位**，并校验
  `observer.owner == side` ＋ `facts.effective_text(observer)` 与牌文**逐字相等**（被抑制 ⇒ 空串 ⇒ 无光环；
  牌文若被改，本层不静默继承）。
· `committed_crew` 的当回合标记 `gs.committed_crew_turns = {side: gs.turn}`：仓库里没有"某个类别
  当回合花费为 0"的既有存储（`action_cost_auras.action_cost_zero` 是按**实例**、`effects_hand_passive
  .zero_cost_active` 是**看牌文条件**），故新增一个**按回合号自键**的最小标记，回合结束自然失效，
  不需要回合开始清理。

## 纯函数纪律与性能

· 纯函数部分（`cost_override`／`cost_delta`／`grants_blitz`／族判定）**每帧求值、无副作用**：
  不写盘面、不写 `gs.log`、不缓存结果；未命中返回 `0`／`None`／`False`。
· 「命中写一行 `gs.log`」只落在**效果入口**（`run_committed_crew`／`on_spitfire_deployed`／
  `run_outmaneuver`）——每个成功调用恰好追加一行。
· **性能**：热路径只做 `gs.facts.get(card_id)` 的 O(1) 名称/兵种查询与 O(棋盘) 的观察者扫描，
  **绝不构造 `CardFacts()`**（构造会打开官方卡资料库；本轮刚修过 155s→14s 的同类回归）。
  模块级 `cached_facts()` 单例只服务 `describe()`／`family_card_ids()` 这类自检路径，并做二次缓存。

## assumption（未核实；接线前请读）

1. `committed_crew`「所有喷火」按**施放方**（`side`）作用域登记：`cost_override` 只在
   `inst.owner == 施放方` 且标记仍是本回合时生效；对手的喷火不受影响（牌文无阵营词，是否应为双方未核实）。
2. `on_spitfire_deployed` 是**两张卡共用的部署钩子**：同一次部署可同时吃到 `committed_crew` 的 +3+3
   与在場 `raf_ground_crew` 的 +1+1（共 +4+4，每张 observer 各 +1+1）；只对 `inst.owner == side`
   的喷火生效。
3. 同类光环按观察者张数**相加**（`raf_ground_crew` ×N ⇒ -2N／+N+N；`l4_grasshopper` ×N ⇒ -N），
   与 `auras._sum` 的既有习惯一致。
4. `cost_override` 返回**绝对覆盖值**（0），优先于 `cost_delta` 的增减：消费点应写成
   「override is not None ? override : max(0, base + delta)」。
5. `run_outmaneuver` 沿用既有窄规则的目标口径：**友方在场日本单位**且官方 `operation_cost` 是整数
   （牌文只写「1 个日本单位」没写「友方」；既有实现按友方，若所有者裁定为任意日本单位，需同时改
   两处）。
6. `run_committed_crew`／`run_outmaneuver` 是**效果入口**（调用点＝打出该指令的窄规则），它们不
   接收卡实例、因而**不做牌文自检**；标记名/函数名与卡号绑定由调用点保证。
7. 纯函数对"未命中"一律静默（返回 0/None/False），不写日志——避免每帧读取刷爆 `gs.log`。
"""
from facts import ON_BOARD

# ── 卡号与牌文（逐字相等才认；牌文改了本层不再静默继承）─────────────────
COMMITTED_CREW = 'committed_crew'
RAF_GROUND_CREW = 'raf_ground_crew'
OUTMANEUVER = 'outmaneuver'
L4_GRASSHOPPER = 'l4_grasshopper'

CARD_IDS = (COMMITTED_CREW, RAF_GROUND_CREW, OUTMANEUVER, L4_GRASSHOPPER)
CARD_TEXTS = {
    COMMITTED_CREW: '直到回合结束，所有喷火花费为 0，使其部署时获得 +3+3。',
    RAF_GROUND_CREW: '友方喷火具有 -2 花费，其部署时获得 +1+1。',
    OUTMANEUVER: '使 1 个日本单位的行动花费为 0，直到回合结束。若是烟幕单位，使其获得 +2+2。',
    L4_GRASSHOPPER: '友方谢尔曼具有 -1 花费和闪击。',
}

# ── 卡名族与数值（牌面写死的量）──────────────────────────────────────────
SPITFIRE_WORD = '喷火'
SPITFIRE_TYPE = 'fighter'          # 排除「喷火坦克」(flammpanzer，tank)
SHERMAN_WORD = '谢尔曼'
JAPAN_FACTION = 'Japan'
SMOKESCREEN = 'smokescreen'

RAF_DEPLOY_COST = -2               # 「友方喷火具有 -2 花费」
COMMITTED_CREW_DEPLOY_BONUS = 3    # 「其部署时获得 +3+3」
RAF_DEPLOY_BONUS = 1               # 「其部署时获得 +1+1」
OUTMANEUVER_SMOKE_BONUS = 2        # 「若是烟幕单位，使其获得 +2+2」
GRASSHOPPER_DEPLOY_COST = -1       # 「友方谢尔曼具有 -1 花费」

# 当回合标记（按回合号自键：`{side: turn}`；回合结束自然失效）
COMMITTED_CREW_MARKER = 'committed_crew_turns'

ASSUMPTION = (
    '「喷火」＝卡名含「喷火」且 type==fighter（池内 6 张；排除 flammpanzer「喷火坦克」）；'
    '「谢尔曼」＝卡名含「谢尔曼」（池内 M4 谢尔曼 2 张）；'
    'committed_crew 的「所有喷火」按施放方 side 作用域（turn-keyed 标记，对手不受影响，未核实是否应双方）；'
    'outmaneuver 复刻既有窄规则（actions.py 1370-1388）：友方在场日本单位、临时 action_cost_delta＋'
    'temporary_action_costs、烟幕读 effective_attributes；'
    'on_spitfire_deployed 为两卡共用部署钩子：+3+3 与 +1+1 可叠加（observer 各 +1+1）；'
    '同类光环按 observer 张数相加；cost_override 是绝对覆盖(0)且优先于 cost_delta；'
    '纯函数不写日志，命中日志只落在 run_*/on_* 效果入口')

NOT_IMPLEMENTED = (
    'on_spitfire_deployed 的消费点：需 Lead 在部署路径调用（共享文件）',
    'cost_override／cost_delta 的消费点：Actions.deploy_cost／Instance.current_cost(gs=…)（共享文件）',
    'grants_blitz 的消费点：movement.has_blitz／词条合成处（共享文件）',
    'outmaneuver 已有窄规则（actions.py 的 outmaneuver_cost_and_smoke_bonus）⇒ 接线二选一，'
    '避免双重结算',
)


# ── 模块级缓存（**绝不在热路径构造 CardFacts**）──────────────────────────
_FACTS_CACHE = None
_FAMILY_CACHE = {}


def cached_facts():
    """模块级 `CardFacts` 单例（只服务 describe()／family_card_ids() 等自检路径）。

    热路径（cost_override／cost_delta／grants_blitz／on_*／run_*）只读 `gs.facts`，
    **不**调用本函数——构造 `CardFacts()` 会打开官方卡资料库，是性能回归的高发点。
    """
    global _FACTS_CACHE
    if _FACTS_CACHE is None:
        from facts import CardFacts
        _FACTS_CACHE = CardFacts()
    return _FACTS_CACHE


# ── 只读小工具（无副作用、失败安全）────────────────────────────────────
def _other(side):
    return 'opp' if side == 'self' else 'self'


def _side_of(inst):
    side = getattr(inst, 'owner', None)
    return side if side in ('self', 'opp') else None


def _card_id_of(inst):
    value = getattr(inst, 'card_id', None)
    return value if isinstance(value, str) else None


def _facts_of(gs):
    return getattr(gs, 'facts', None)


def _row(facts, card_id):
    if facts is None or not isinstance(card_id, str):
        return None
    try:
        return facts.get(card_id)
    except Exception:                                       # noqa: BLE001  卡池没有这张卡
        return None


def _text_of(gs, inst):
    """该实例当前**有效**牌文（被抑制 ⇒ 空串；与 `auras._source_text` 同一读法）。"""
    facts = _facts_of(gs)
    reader = getattr(facts, 'effective_text', None)
    try:
        if reader is not None:
            return (reader(inst) or '').strip()
        row = _row(facts, _card_id_of(inst)) or {}
        return (row.get('effect') or '').strip()
    except Exception:                                       # noqa: BLE001  读取失败＝无光环
        return ''


def _on_board(gs, inst):
    """实例是否在**真实格位**上（只读 `player.lane`，不读 `inst.zone`）。"""
    if gs is None or inst is None:
        return False
    side = _side_of(inst)
    player = (getattr(gs, 'players', None) or {}).get(side)
    if player is None:
        return False
    for zone in ON_BOARD:
        try:
            for cell in player.lane(zone):
                if cell is inst:
                    return True
        except (ValueError, AttributeError, TypeError):
            continue
    return False


def _observers(gs, side, card_id):
    """某方**真实格位**上、牌文逐字等于该卡牌的观察者实例列表（排除被抑制者）。"""
    if gs is None or side is None:
        return []
    player = (getattr(gs, 'players', None) or {}).get(side)
    if player is None:
        return []
    expected = CARD_TEXTS.get(card_id)
    if not expected:
        return []
    out = []
    for zone in ON_BOARD:
        try:
            lane = player.lane(zone)
        except (ValueError, AttributeError, TypeError):
            continue
        for observed in lane:
            if observed is None:
                continue
            if getattr(observed, 'owner', None) != side:
                continue
            if _card_id_of(observed) != card_id:
                continue
            if _text_of(gs, observed) != expected:
                continue
            out.append(observed)
    return out


# ── 卡名族判定（唯一口径；不缓存结果，O(1) 查询）───────────────────────
def is_spitfire(facts, card_id):
    """「喷火」＝卡名含「喷火」**且** `type == 'fighter'`（排除 `flammpanzer`「喷火坦克」）。"""
    row = _row(facts, card_id)
    if row is None:
        return False
    return SPITFIRE_WORD in (row.get('name') or '') and row.get('type') == SPITFIRE_TYPE


def is_sherman(facts, card_id):
    """「谢尔曼」＝卡名含「谢尔曼」（池内 `m4_sherman`／`m4_sherman_pl`）。"""
    row = _row(facts, card_id)
    if row is None:
        return False
    return SHERMAN_WORD in (row.get('name') or '')


def _is_spitfire_inst(gs, inst):
    return is_spitfire(_facts_of(gs), _card_id_of(inst))


def _is_sherman_inst(gs, inst):
    return is_sherman(_facts_of(gs), _card_id_of(inst))


def family_card_ids(family, facts=None):
    """某卡名族的全部卡号（自检/回执用；结果按族名缓存，卡池静态）。

    `facts` 为 None 时用模块级缓存单例（**不在热路径**）。
    """
    key = (family or '').strip()
    if facts is None and key in _FAMILY_CACHE:
        return _FAMILY_CACHE[key]
    pool = facts if facts is not None else cached_facts()
    if key == SPITFIRE_WORD:
        found = frozenset(cid for cid in pool.catalog.cards if is_spitfire(pool, cid))
    elif key == SHERMAN_WORD:
        found = frozenset(cid for cid in pool.catalog.cards if is_sherman(pool, cid))
    else:
        found = frozenset()
    if facts is None:
        _FAMILY_CACHE[key] = found
    return found


# ── 当回合标记 ─────────────────────────────────────────────────────
def _marker_store(gs):
    store = getattr(gs, COMMITTED_CREW_MARKER, None)
    return store if isinstance(store, dict) else None


def committed_crew_active(gs, side):
    """`run_committed_crew` 登记的本回合标记是否对 `side` 生效（纯读取）。"""
    store = _marker_store(gs)
    if not store or side not in ('self', 'opp'):
        return False
    turn = getattr(gs, 'turn', None)
    return turn is not None and store.get(side) == turn


# ── ① committed_crew：登记当回合标记（效果入口）────────────────────────
def run_committed_crew(actions, side):
    """「直到回合结束，所有喷火花费为 0，使其部署时获得 +3+3。」——登记当回合标记。

    返回读数 dict；`actions`/`gs`/`side` 无效返回 None（未命中有零改动）。
    **命中写一行 `gs.log`。**
    """
    gs = getattr(actions, 'gs', None)
    if gs is None or side not in ('self', 'opp'):
        return None
    store = getattr(gs, COMMITTED_CREW_MARKER, None)
    if not isinstance(store, dict):
        store = {}
        setattr(gs, COMMITTED_CREW_MARKER, store)
    store[side] = gs.turn
    affected = [inst.inst for inst in (gs.players.get(side).hand if gs.players.get(side) else [])
                if _is_spitfire_inst(gs, inst)]
    gs.log.append(('committed_crew', side, gs.turn, sorted(affected)))
    return {'ok': True, 'side': side, 'expires_turn': gs.turn,
            'spitfire_in_hand': sorted(affected), 'assumption': ASSUMPTION}


def cost_override(gs, inst):
    """「所有喷火花费为 0（直到回合结束）」——喷火且标记生效 ⇒ 返回 **0**；未命中 ⇒ `None`。

    返回值是**绝对覆盖值**：消费点应写成 `override if override is not None else 正常费用`；
    `None` 表示本层不覆盖（与 `cost_delta` 的增减相加不同）。
    """
    if gs is None or inst is None:
        return None
    owner = _side_of(inst)
    if owner is None or not _is_spitfire_inst(gs, inst):
        return None
    if not committed_crew_active(gs, owner):
        return None
    return 0


# ── ② raf_ground_crew ＋ ④ l4_grasshopper：部署费修正（纯函数）──────────
def cost_delta(gs, inst):
    """部署费修正合计（每帧求值、无副作用）：

    · `raf_ground_crew`「友方喷火具有 -2 花费」→ 友方喷火 -2 × 在场观察者数；
    · `l4_grasshopper`「友方谢尔曼具有 -1 花费」→ 友方谢尔曼 -1 × 在场观察者数；
    未命中任何一条 ⇒ 0。（同张卡不可能既是喷火又是谢尔曼，故两条不会同时命中。）
    """
    if gs is None or inst is None:
        return 0
    owner = _side_of(inst)
    if owner is None:
        return 0
    total = 0
    if _is_spitfire_inst(gs, inst):
        total += RAF_DEPLOY_COST * len(_observers(gs, owner, RAF_GROUND_CREW))
    if _is_sherman_inst(gs, inst):
        total += GRASSHOPPER_DEPLOY_COST * len(_observers(gs, owner, L4_GRASSHOPPER))
    return total


def grants_blitz(gs, inst):
    """「友方谢尔曼具有…闪击」——谢尔曼且 `l4_grasshopper` 在本方真实格位 ⇒ True。"""
    if gs is None or inst is None:
        return False
    owner = _side_of(inst)
    if owner is None or not _is_sherman_inst(gs, inst):
        return False
    return bool(_observers(gs, owner, L4_GRASSHOPPER))


# ── ①＋② 共用部署钩子：喷火部署时的 +3+3 / +1+1（效果入口）──────────────
def on_spitfire_deployed(actions, side, inst):
    """喷火**部署时**的加成（`committed_crew` +3+3 ＆ `raf_ground_crew` +1+1，可叠加）。

    只在 `inst` 是喷火且 `inst.owner == side` 时生效；两项都不成立 ⇒ None（零改动）。
    **命中写一行 `gs.log`。**
    """
    gs = getattr(actions, 'gs', None)
    if gs is None or inst is None or side not in ('self', 'opp'):
        return None
    if _side_of(inst) != side or not _is_spitfire_inst(gs, inst):
        return None
    attack = defense = 0
    sources = []
    if committed_crew_active(gs, side):
        attack += COMMITTED_CREW_DEPLOY_BONUS
        defense += COMMITTED_CREW_DEPLOY_BONUS
        sources.append(COMMITTED_CREW)
    ground_crew = len(_observers(gs, side, RAF_GROUND_CREW))
    if ground_crew:
        attack += RAF_DEPLOY_BONUS * ground_crew
        defense += RAF_DEPLOY_BONUS * ground_crew
        sources.append(RAF_GROUND_CREW)
    if not sources:
        return None
    inst.attack_delta += attack
    inst.defense_delta += defense
    gs.log.append(('spitfire_deployed_bonus', side, inst.inst, attack, defense, tuple(sources)))
    return {'ok': True, 'target': inst.inst, 'attack': attack, 'defense': defense,
            'sources': tuple(sources), 'assumption': ASSUMPTION}


# ── ③ outmaneuver：日本单位行动费置 0（＋烟幕 +2+2）（效果入口）────────
def run_outmaneuver(actions, side, target):
    """「使 1 个日本单位的行动花费为 0，直到回合结束。若是烟幕单位，使其获得 +2+2。」

    **复刻既有窄规则**（`actions.py` 第 1370-1388 行）：目标须是**友方在场日本单位**且官方
    `operation_cost` 为整数；把 `action_cost_delta` 补到 0 并记入 `gs.temporary_action_costs[side]`
    （回合结束统一回滚）；烟幕读 `facts.effective_attributes`（已剔除 lost_smokescreen/inhibited）⇒ +2+2。
    未命中（不是友方在场日本单位 / 无行动费记录 / 目标为空）⇒ None，零改动。
    **命中写一行 `gs.log`。**
    """
    gs = getattr(actions, 'gs', None)
    if gs is None or side not in ('self', 'opp') or target is None:
        return None
    if _side_of(target) != side or not _on_board(gs, target):
        return None
    facts = _facts_of(gs)
    row = _row(facts, _card_id_of(target)) or {}
    if row.get('faction') != JAPAN_FACTION:
        return None
    base_cost = row.get('operation_cost')
    if type(base_cost) is not int:
        return None
    temporary_delta = -max(0, base_cost + int(getattr(target, 'action_cost_delta', 0) or 0))
    target.action_cost_delta = (getattr(target, 'action_cost_delta', 0) or 0) + temporary_delta
    book = getattr(gs, 'temporary_action_costs', None)
    if isinstance(book, dict):
        book.setdefault(side, []).append((target.inst, temporary_delta))
    smoke = SMOKESCREEN in (facts.effective_attributes(target) or set())
    if smoke:
        target.attack_delta += OUTMANEUVER_SMOKE_BONUS
        target.defense_delta += OUTMANEUVER_SMOKE_BONUS
    gs.log.append(('outmaneuver_cost_zero', side, target.inst, temporary_delta, smoke))
    return {'ok': True, 'target': target.inst, 'temporary_action_cost': 0,
            'action_cost_delta': target.action_cost_delta,
            'action_cost_after': max(0, base_cost + target.action_cost_delta),
            'smokescreen_bonus': smoke,
            'attack': OUTMANEUVER_SMOKE_BONUS if smoke else 0,
            'defense': OUTMANEUVER_SMOKE_BONUS if smoke else 0,
            'assumption': ASSUMPTION}


def describe():
    """给回执/审阅用的只读描述（含牌文、数值、族名单、assumption 与未完成消费点）。"""
    facts = cached_facts()
    return {
        'module': 'cost_aura_round3',
        'cards': {
            COMMITTED_CREW: {'text': CARD_TEXTS[COMMITTED_CREW],
                             'functions': ['run_committed_crew', 'cost_override',
                                           'on_spitfire_deployed'],
                             'marker': COMMITTED_CREW_MARKER, 'bonus': COMMITTED_CREW_DEPLOY_BONUS},
            RAF_GROUND_CREW: {'text': CARD_TEXTS[RAF_GROUND_CREW],
                              'functions': ['cost_delta', 'on_spitfire_deployed'],
                              'deploy_cost': RAF_DEPLOY_COST, 'bonus': RAF_DEPLOY_BONUS},
            OUTMANEUVER: {'text': CARD_TEXTS[OUTMANEUVER], 'functions': ['run_outmaneuver'],
                          'smoke_bonus': OUTMANEUVER_SMOKE_BONUS,
                          'existing_rule': "actions.py:1370-1388（outmaneuver_cost_and_smoke_bonus）"},
            L4_GRASSHOPPER: {'text': CARD_TEXTS[L4_GRASSHOPPER],
                             'functions': ['cost_delta', 'grants_blitz'],
                             'deploy_cost': GRASSHOPPER_DEPLOY_COST, 'keyword': 'blitz'},
        },
        'families': {
            SPITFIRE_WORD: sorted(family_card_ids(SPITFIRE_WORD, facts)),
            SHERMAN_WORD: sorted(family_card_ids(SHERMAN_WORD, facts)),
        },
        'assumption': ASSUMPTION,
        'not_implemented': list(NOT_IMPLEMENTED),
        'purity': '纯函数无副作用/每帧求值/未命中返回 0|None|False；命中日志只在 run_*/on_*；'
                  '热路径不构造 CardFacts（模块级 cached_facts() 仅自检用）',
    }


_FACTS = None


def plan_kind(text):
    """轮 327（Lead 集成）：`committed_crew` 走本层；`outmaneuver` 由既有窄规则接管，不登记。"""
    body = (text or '').strip()
    if not body:
        return None
    global _FACTS
    if _FACTS is None:
        from facts import CardFacts
        _FACTS = CardFacts()
    if body == (_FACTS.get('committed_crew')['effect'] or '').strip():
        return 'committed_crew'
    return None
