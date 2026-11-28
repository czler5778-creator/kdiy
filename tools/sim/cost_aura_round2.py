"""费用／面板光环（第二轮）：三条**纯函数 provider**，供消费端按帧读取。

写域：本文件 ＋ `test_sim_cost_aura_round2.py`。**不改**任何既有文件
（`auras.py`／`actions.py`／`facts.py`／`combat.py`／`event_hooks.py`／既有测试／pin 一律不动）。

## 三张卡与「先搜仓库」得到的既有口径（不自创第二套状态）

| 卡 | 牌文（`facts.CardFacts().get(cid)['effect']`） | 本层函数 | 唯一口径来源 |
|---|---|---|---|
| `3rd_canadian_division` | 友方被收缴单位具有 -2 花费。 | `deploy_cost_delta`／`cost_delta` | 「被收缴」的既有标记＝`gs.seized_copies`（**实例 id 列表**），唯一写点＝`event_hooks.on_seize`（R44：1/1 复制加入收缴方手牌、至多花费 3）。「花费」＝**部署费**（与「行动花费」是两个字段） |
| `214th_amur` | 使所有友方 T-34 具有 +1 重甲和 -1 行动花费。 | `action_cost_delta`／`armor_bonus`／`cost_delta` | 「T-34」＝`card_id` 前缀 `t34`（池内 7 张：`t34_1942`／`t34_1942_b`／`t3476d`／`t3485`／`t3485_1944`／`t3485_1945`／`t34_76_pl`，卡名均以「T-34」开头）；「重甲」＝`facts.effective_attributes` 的 `heavyArmorN`，读取点 `combat.Combat.heavy_armor`（**取最大、封顶 `HEAVY_ARMOR_CAP`＝3**）；「行动花费」＝`operation_cost` 字段 |
| `black_watch` | 敌方指令具有 +2 花费。 | `enemy_order_surcharge` | 「指令」＝`facts.is_order`（`type == 'order'`）；加费 provider 的形状参照 `targeting_surcharge`（纯函数，消费点由 Lead 接线） |

## 纪律（任务要求）

· **纯函数**：不写 `gs`／不写实例／不写 `gs.log`／不加 mutation；每次调用都从**当前盘面**重算
  （"每帧求值"），无缓存、无记忆。
· 观察者**自行判定**：扫 `gs.players[side].lane(zone)` 的**真实格位**（只读 `ON_BOARD` 两条阵线，
  **不**读 `inst.zone`），并要求 `observer.owner == side`（临时控制来的敌方单位不算"本方"）＋
  `facts.effective_text(observer)` 与该卡牌文**逐字相等**（被抑制＝空串 ⇒ 光环失效；牌文若被改，
  本层**不静默继承**，直接返回 0）。
· 未命中一律返回 `0`；`gs`／`inst` 为 `None`、缺 `owner`/`card_id`、字段类型异常 ⇒ 0，**不抛异常**。

## assumption（未核实；接线前请读）

1. 「被收缴」用 R44 的 `gs.seized_copies`（收缴时**新建的复制实例 id**）识别：复制进手牌后实例
   始终保留自己的 `.inst`，因此上手／上场后仍可识别。官方是否还有"战场上被收缴"的其它状态位未核实。
2. 多条同类光环按既有的**相加**口径（与 `auras._sum` 同习惯）：2 张 observer ⇒ -4／-2／+4；
   但重甲按 `combat.Combat.heavy_armor` 的**取最大值**语义**不叠加** ⇒ `armor_bonus` 恒为 +1。
3. `armor_bonus` 返回**该光环授予的重甲档位（+1）**，不是"与原生重甲的加法增量"：合并请用既有
   `min(HEAVY_ARMOR_CAP, max(现有, 1))` 语义（原生已是 `heavyArmor1` 的 T-34 仍为 1，实测见
   `test_sim_value_channels`）。
4. **`214th_amur` 在既有实现里已生效**：`effects_group_modifier_batch` 的光环 spec
   （`keywords:['heavyArmor1']`／`op_cost:-1`／`name_prefix:'T-34'`）经 `auras` 通道进入
   `Combat.keywords`／`auras.op_cost_delta`。本层是**独立 provider**（任务契约）：**接线时二选一**
   （本层 或 既有 spec），否则同一个 +1／-1 会被算两遍。`armor_bonus` 因"取最大"是幂等的；
   `action_cost_delta` **不是**（相加），务必只接一条。
5. **`black_watch` 的消费点尚不存在**：需要在 `actions.Actions.play_order` 的 `cost` 计算处，按
   **打出方**读取 `enemy_order_surcharge(gs, 该指令实例)` 并相加（共享文件，Lead 改）。
6. `3rd_canadian_division` 的消费点同理：读取方通常是**手牌里的实例**（部署费只在手牌读取），
   需要在 `Actions.deploy_cost`／`Instance.current_cost(gs=…)` 一类费用读取处相加（共享文件，Lead 改）；
   本函数不按区过滤（区过滤由消费方负责，与 `auras.cost_delta` 同口径）。
7. 同名卡多张时按张数叠加（见 assumption 2）；"同名唯一"之类限制牌文没写。
"""
from facts import ON_BOARD

# ── 卡号与牌文（牌文逐字相等才认；改了牌文 ⇒ 本层不再静默继承）──────────
CANADIAN = '3rd_canadian_division'
AMUR = '214th_amur'
BLACK_WATCH = 'black_watch'

CANADIAN_TEXT = '友方被收缴单位具有 -2 花费。'
AMUR_TEXT = '使所有友方 T-34 具有 +1 重甲和 -1 行动花费。'
BLACK_WATCH_TEXT = '敌方指令具有 +2 花费。'

CARD_IDS = (CANADIAN, AMUR, BLACK_WATCH)
CARD_TEXTS = {CANADIAN: CANADIAN_TEXT, AMUR: AMUR_TEXT, BLACK_WATCH: BLACK_WATCH_TEXT}

# ── 数值（牌面写死的量，不来自任何可变状态）─────────────────────────────
CANADIAN_DEPLOY_COST = -2          # 「具有 -2 花费」＝部署费
AMUR_ACTION_COST = -1              # 「具有 -1 行动花费」＝行动费
AMUR_ARMOR = 1                     # 「+1 重甲」＝heavyArmor1 档位（取最大值语义）
BLACK_WATCH_ORDER_SURCHARGE = 2    # 「敌方指令具有 +2 花费」
T34_PREFIX = 't34'                 # 「友方 T-34」＝card_id 前缀（任务指定口径）
DEPLOY_FIELD = 'cost'
ACTION_FIELD = 'operation_cost'

ASSUMPTION = ('「被收缴」＝gs.seized_copies（event_hooks.on_seize 写入的复制实例 id，R44）；'
              '「花费」＝部署费、「行动花费」＝行动费（两个字段，不可混算）；'
              '「T-34」＝card_id 前缀 t34；重甲按既有「取最大值、封顶 3」语义**不叠加**；'
              '同类光环按张数相加；214th_amur 既有 spec 已生效 ⇒ 接线二选一，避免重复计算；'
              'black_watch 与 3rd_canadian_division 的**消费点**需 Lead 在共享文件接线')

NOT_IMPLEMENTED = (
    'black_watch 的消费点（Actions.play_order 的 cost 计算）——共享文件，本层只提供纯函数',
    '3rd_canadian_division 的消费点（Actions.deploy_cost／current_cost 读取处）——共享文件',
    '214th_amur 与既有 effects_group_modifier_batch spec 的合并/二选一——Lead 决策',
)


# ── 只读小工具（全部无副作用、失败安全）────────────────────────────────
def _other(side):
    return 'opp' if side == 'self' else 'self'


def _side_of(inst):
    side = getattr(inst, 'owner', None)
    return side if side in ('self', 'opp') else None


def _card_id_of(inst):
    value = getattr(inst, 'card_id', None)
    return value if isinstance(value, str) else None


def _text_of(gs, inst):
    """该实例当前**有效**牌文（被抑制 ⇒ 空串；与 `auras._source_text` 同一读法）。"""
    facts = getattr(gs, 'facts', None)
    reader = getattr(facts, 'effective_text', None)
    try:
        if reader is not None:
            return (reader(inst) or '').strip()
        row = facts.get(_card_id_of(inst)) or {}
        return (row.get('effect') or '').strip()
    except Exception:                                       # noqa: BLE001  读取失败＝无光环
        return ''


def _observers(gs, side, card_id, expected_text):
    """某方**真实格位**上、牌文逐字等于 `expected_text` 的观察者实例列表。

    只读 `player.lane(zone)`（`ON_BOARD` 两条阵线）——**不读 `inst.zone`**；
    `observed.owner == side` 用于排除"临时控制来的敌方单位"；`effective_text` 为空
    （被抑制）时自然不算。
    """
    if gs is None or side is None:
        return []
    player = (getattr(gs, 'players', None) or {}).get(side)
    if player is None:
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
            if _text_of(gs, observed) != expected_text:
                continue
            out.append(observed)
    return out


def _is_t34(card_id):
    return isinstance(card_id, str) and card_id.lower().startswith(T34_PREFIX)


def _is_seized(gs, inst):
    """R44 的「被收缴」标记：实例 id 在 `gs.seized_copies` 里。"""
    seized = getattr(gs, 'seized_copies', None)
    if not seized:
        return False
    inst_id = getattr(inst, 'inst', None)
    if inst_id is None:
        return False
    try:
        return inst_id in seized
    except TypeError:                                       # 非可迭代的异常替身
        return False


# ── 1) 3rd_canadian_division：友方被收缴单位具有 -2 花费（部署费）────────
def deploy_cost_delta(gs, inst):
    """「友方被收缴单位具有 -2 花费。」——作用于 `inst` 的**部署费**修正（每帧求值）。"""
    if gs is None or inst is None:
        return 0
    owner = _side_of(inst)
    if owner is None:
        return 0
    observers = _observers(gs, owner, CANADIAN, CANADIAN_TEXT)
    if not observers:
        return 0
    if not _is_seized(gs, inst):
        return 0
    return CANADIAN_DEPLOY_COST * len(observers)


# ── 2) 214th_amur：友方 T-34 具有 -1 行动花费 ／ +1 重甲 ────────────────
def action_cost_delta(gs, inst):
    """「使所有友方 T-34 具有 +1 重甲和 -1 行动花费。」的**行动费**部分（每帧求值）。"""
    if gs is None or inst is None:
        return 0
    owner = _side_of(inst)
    if owner is None:
        return 0
    if not _is_t34(_card_id_of(inst)):
        return 0
    observers = _observers(gs, owner, AMUR, AMUR_TEXT)
    if not observers:
        return 0
    return AMUR_ACTION_COST * len(observers)


def armor_bonus(gs, inst):
    """「使所有友方 T-34 具有 +1 重甲」——返回该光环授予的重甲**档位**（未命中 0）。

    **不是**加法增量：既有读取点 `combat.Combat.heavy_armor` 按 `heavyArmorN` **取最大值**
    （封顶 `HEAVY_ARMOR_CAP`＝3），所以原生已是 `heavyArmor1` 的 T-34 合并不变；
    多条同源也只返回 +1（不叠加，见模块 assumption 2/3）。
    """
    if gs is None or inst is None:
        return 0
    owner = _side_of(inst)
    if owner is None:
        return 0
    if not _is_t34(_card_id_of(inst)):
        return 0
    if not _observers(gs, owner, AMUR, AMUR_TEXT):
        return 0
    return AMUR_ARMOR


# ── 3) black_watch：敌方指令具有 +2 花费（指令费用）────────────────────
def enemy_order_surcharge(gs, inst):
    """「敌方指令具有 +2 花费。」——`inst` 是**对手的指令**时返回 +2（每帧求值）。

    「指令」按 `facts.is_order`（`type == 'order'`）；加费按张数相加。
    """
    if gs is None or inst is None:
        return 0
    owner = _side_of(inst)
    if owner is None:
        return 0
    facts = getattr(gs, 'facts', None)
    card_id = _card_id_of(inst)
    try:
        if facts is None or card_id is None or not facts.is_order(card_id):
            return 0
    except Exception:                                       # noqa: BLE001  判不出来＝未命中
        return 0
    observers = _observers(gs, _other(owner), BLACK_WATCH, BLACK_WATCH_TEXT)
    if not observers:
        return 0
    return BLACK_WATCH_ORDER_SURCHARGE * len(observers)


# ── 聚合入口（任务点名的名字：两张卡的减费都归 `cost_delta`）───────────
def cost_delta(gs, inst):
    """本层两条**费用**光环的合计修正（部署费 ＋ 行动费）。

    任务把 `3rd_canadian_division`（-2 部署费）与 `214th_amur`（-1 行动花费）都映射到这个
    名字上，故这里返回二者之和；**两个数值属于不同费用字段**，需要按字段取用时请直接调
    `deploy_cost_delta`／`action_cost_delta`（本函数只是聚合，不改变任何口径）。
    未命中任何一条 ⇒ 0。
    """
    return deploy_cost_delta(gs, inst) + action_cost_delta(gs, inst)


def describe():
    """给回执/审阅用的只读描述（含牌文、数值、assumption 与未完成消费点）。"""
    return {
        'module': 'cost_aura_round2',
        'cards': {
            CANADIAN: {'text': CANADIAN_TEXT, 'functions': ['deploy_cost_delta', 'cost_delta'],
                       'field': DEPLOY_FIELD, 'delta': CANADIAN_DEPLOY_COST,
                       'marker': 'gs.seized_copies（event_hooks.on_seize／R44）'},
            AMUR: {'text': AMUR_TEXT,
                   'functions': ['action_cost_delta', 'armor_bonus', 'cost_delta'],
                   'field': ACTION_FIELD, 'delta': AMUR_ACTION_COST,
                   'armor': AMUR_ARMOR, 'filter': 'card_id 前缀 %s' % T34_PREFIX,
                   'armor_read': 'combat.Combat.heavy_armor（取最大、封顶 3）'},
            BLACK_WATCH: {'text': BLACK_WATCH_TEXT, 'functions': ['enemy_order_surcharge'],
                          'value': BLACK_WATCH_ORDER_SURCHARGE,
                          'filter': "facts.is_order（type == 'order'）"},
        },
        'assumption': ASSUMPTION,
        'not_implemented': list(NOT_IMPLEMENTED),
        'purity': '无副作用、每帧求值、未命中返回 0；不写盘面、不写 log、不加 mutation',
    }
