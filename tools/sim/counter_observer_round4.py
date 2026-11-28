"""**反击/指向观察者 第四批**（共享任务 task-32；独立新层，只被 Lead 按函数名挂钩）。

四张卡的"触发面"都还没接线（Lead 在生产点调用本层），本模块只提供**可挂钩的函数**：
每个函数自判**本体在场**（扫两方阵线的真实格位，**不读 `inst.zone`**——`remove` 之后该字段不变）、
未命中返回 `None` 且**零改动**、命中写**一行** `gs.log`（前缀 `counter_observer4_`，测试用 `layer_logs()` 计数）。
本层不 play 牌、不新建 `CardFacts()`（一律用 `actions.gs.facts`；模板 run 与类型表模块级缓存）。

## 四张卡 ↔ 函数 ↔ 复用的既有实现

| 卡 | 牌文 | 函数 | 复用 |
| -- | ---- | ---- | ---- |
| `type_95_hago` | 双方使用指令时，对其总部造成 1 点伤害。 | `on_order_used` | `effects_templates_batch3` 的 `bilateral_order_hq_damage.run(played_side=…)`（该模板只缺派发点） |
| `type_89_chiro` | 总部获得防御力时，改为受到等量伤害。 | `on_hq_defense_gained` | 同层 `hq_defense_gain_to_self_damage.run(amount=…, gained_side=…)`；**本层补"取消原增益"**（`gain_applied` 口径，见下） |
| `lysander_pl` | 敌方使用明牌时，对其总部造成 1 点伤害。 | `on_enemy_revealed_played` | 「明牌」用 `revealed_state`／`revealed_intel_bridge.was_revealed_when_played`（R42/R44b）＋`damage.damage_hq` |
| `t28` | 钳击：本单位被消灭时，返回所有者卡组顶。 | `on_destroyed` | 同层 `pincer_self_death_to_owner_deck_top.run(source=本体)`；链接口径＝`pincer_rules.partner_of`／`has_pincer` |

**注意（避免双计）**：`effects_templates_batch3` 里这三条模板的 `dispatch_ref` 都写着"缺派发点"；
`effects_revealed_observer_batch.observer_hook` 也已实现同一条 `lysander_pl`。Lead 接线时**只选一条路**：
用本层的函数，就别再让模板/观察者各自再跑一次（本层与它们的差异见各函数 docstring 与 assumption）。

## 口径与 assumption（未核实项写明，不猜）

  · **「双方使用指令时」**：`side` 可传出令方（推荐）也可传观察者方——本层优先用 `order_inst.owner`
    （出令方），否则用 `side`；「其」＝**出令方**（英文 the player giving the order）；对出令方总部
    **1 点**（用模板 `value`）；多个副本是否叠加**未核实**（本层按"每次出令 1 点"实现）。
  · **「改为受到等量伤害」**：`side`＝**获得防御力的那一方**；模板只加伤害、**不取消**增益，本层补
    `gain_applied`：默认 `False`（**调用方在增益写入前调用**，返回 `replaced=True` ⇒ 调用方**跳过**加防）；
    若只能在增益后调用，传 `gain_applied=True`，本层先把这次加防扣回来再走等量伤害。
  · **「明牌」**：`revealed_state.is_revealed`（R42：明牌只对**手牌中**实例成立）为主；出牌后已离开手牌时
    退回**明牌账本**（`gs.revealed_cards`，R44b「带明牌标记的牌被使用即算使用明牌」）。两者都没有 ⇒ 未命中。
  · **「钳击链接在」**：用 `pincer_rules.partner_of` ＋ `has_pincer`，并要求**伙伴仍在场**（真实格位）。
    不要求伙伴未被压制（那是 `pincer_rules.active` 的口径，本牌只写"钳击：…被消灭时"⇒ 只认链接存在）。
  · 伤害一律走 `damage.damage_hq`；返回卡组顶由模板 run 落位（从弃牌堆/手牌移回 `deck[0]`，不洗切）。
  · 本层日志每次命中恰 1 行；被复用的引擎/模板日志照旧（那是既有层，不是本层）。
"""
import re

CARD_HAGO = 'type_95_hago'
CARD_CHIRO = 'type_89_chiro'
CARD_LYSANDER = 'lysander_pl'
CARD_T28 = 't28'
HAGO_ORDER_DAMAGE = 1
LOG_PREFIX = 'counter_observer4_'

ASSUMPTION = (
    '「双方使用指令时」的「其」＝出令方（英文 the player giving the order），每次出令 1 点、副本是否叠加未核实；'
    '「改为受到等量伤害」由本层补取消原增益（gain_applied 口径）；「明牌」用 revealed_state 账本'
    '（出牌后离开手牌时退回 gs.revealed_cards，R44b）；「钳击链接在」＝partner_of＋has_pincer 且伙伴在场；'
    '伤害走 damage.damage_hq；命中恰 1 行本层日志；不构造 CardFacts')

LYSANDER_RE = re.compile(r'^敌方使用明牌时[，,]\s*对其总部造成 *(?P<amount>\d+) *点伤害 *。?$')
_TEMPLATE_RUNS = {}
_TYPE_WORDS = None


# ── 基础设施 ─────────────────────────────────────────────────────────────
def _gs(actions):
    return getattr(actions, 'gs', None) if actions is not None else None


def _other(side):
    return 'opp' if side == 'self' else 'self'


def _in_lane(player, inst):
    """实例是否真的在本方两个阵线的**格位**里（不读 `inst.zone`：`remove` 之后它不变）。"""
    if player is None or inst is None:
        return False
    for zone in ('support', 'frontline'):
        for cell in player.lane(zone):
            if cell is inst:
                return True
    return False


def _observers(gs, card_id, side=None):
    """`side` 给定时只扫该方；否则扫**双方**。只认真实格位。"""
    out = []
    sides = (side,) if side in ('self', 'opp') else ('self', 'opp')
    for key in sides:
        player = getattr(gs, 'players', {}).get(key)
        if player is None:
            continue
        for inst in player.units_on_board(card_id=card_id):
            if _in_lane(player, inst):
                out.append((key, inst))
    return out


def _log(gs, kind, *row):
    gs.log.append((LOG_PREFIX + kind,) + row)
    return row


def _template_run(name, text):
    """既有模板的 `run`（`effect_registry.build`；模块级缓存，不重复编译）。"""
    if name not in _TEMPLATE_RUNS:
        from effect_registry import build
        compiled = build(name, None, None, text, None)
        _TEMPLATE_RUNS[name] = (compiled or {}).get('run')
    return _TEMPLATE_RUNS[name]


def _type_words():
    global _TYPE_WORDS
    if _TYPE_WORDS is None:
        import effect_lang
        _TYPE_WORDS = dict(getattr(effect_lang, 'TYPE_WORDS', {}) or {})
    return _TYPE_WORDS


def _was_revealed(gs, inst):
    """明牌判定：手牌中的明牌（R42）为主；出牌后已离开手牌时退回明牌账本（R44b）。"""
    if inst is None:
        return False
    try:
        import revealed_state
        if revealed_state.is_revealed(gs, inst):
            return True
    except Exception:                                    # noqa: BLE001
        pass
    return getattr(inst, 'inst', None) in (getattr(gs, 'revealed_cards', None) or set())


# ── ① type_95_hago：双方使用指令时，对出令方总部 1 伤 ─────────────────────
def on_order_used(actions, side, order_inst):
    """「双方使用指令时，对其总部造成 1 点伤害。」——`side` 可传出令方或观察者方（见 docstring）。"""
    gs = _gs(actions)
    if gs is None:
        return None
    user = getattr(order_inst, 'owner', None)
    if user not in ('self', 'opp'):
        user = side if side in ('self', 'opp') else None
    if user is None:
        return None
    if order_inst is not None and gs.facts.get(getattr(order_inst, 'card_id', None) or '') \
            .get('type') != 'order':
        return None                                    # 只接**指令**的使用
    observers = _observers(gs, CARD_HAGO)              # 双方都算（牌文写「双方」）
    if not observers:
        return None
    run = _template_run('bilateral_order_hq_damage', '双方使用指令时，对其总部造成 1 点伤害。')
    if run is None:
        return None
    result = run(actions, observers[0][1].owner, played_side=user)
    if not (result or {}).get('ok'):
        return None                                    # 模板拒绝 ⇒ 未命中（零改动）
    _log(gs, 'hago_order_damage', user, getattr(order_inst, 'inst', None),
         [(key, inst.inst) for key, inst in observers], (result or {}).get('dealt'))
    return {'ok': True, 'card_id': CARD_HAGO, 'user': user,
            'order': getattr(order_inst, 'inst', None),
            'observers': [inst.inst for _key, inst in observers],
            'amount': HAGO_ORDER_DAMAGE, 'dealt': (result or {}).get('dealt'),
            'hq_after': gs.players[user].hq, 'assumption': ASSUMPTION}


# ── ② type_89_chiro：总部获得防御力 ⇒ 改为等量伤害 ───────────────────────
def on_hq_defense_gained(actions, side, amount, gain_applied=False):
    """「总部获得防御力时，改为受到等量伤害。」——`side`＝**获得防御力的一方**。

    · 默认 `gain_applied=False`：**调用方在增益写入前调用**，返回 `replaced=True` ⇒ 调用方跳过加防；
    · `gain_applied=True`：本次加防已经写进去了，本层先把 `amount` 扣回来再走等量伤害。
    """
    gs = _gs(actions)
    if gs is None:
        return None
    if side not in ('self', 'opp'):
        return None
    if isinstance(amount, bool) or not isinstance(amount, int) or amount <= 0:
        return None                                    # 数值不明 ⇒ 未命中（零改动）
    observers = _observers(gs, CARD_CHIRO)             # 牌文没有友/敌方限定 ⇒ 双方任一在场即生效
    if not observers:
        return None
    run = _template_run('hq_defense_gain_to_self_damage', '总部获得防御力时，改为受到等量伤害。')
    if run is None:
        return None
    hq_before = gs.players[side].hq
    if gain_applied:
        gs.players[side].hq = hq_before - amount      # 撤销这次加防（"改为"的取消增益部分）
    hq_undone = gs.players[side].hq
    result = run(actions, observers[0][1].owner, amount=amount, gained_side=side)
    if not (result or {}).get('ok'):
        if gain_applied:                               # 模板拒绝 ⇒ 回滚撤销，保证零改动
            gs.players[side].hq = hq_before
        return None
    _log(gs, 'chiro_gain_to_damage', side, amount, hq_before, hq_undone,
         (result or {}).get('dealt'), [(key, inst.inst) for key, inst in observers])
    return {'ok': True, 'card_id': CARD_CHIRO, 'side': side, 'amount': amount,
            'replaced': True, 'gain_cancelled': bool(gain_applied),
            'gained': hq_undone - (hq_before - amount) if gain_applied else amount,
            'dealt': (result or {}).get('dealt'), 'hq_after': gs.players[side].hq,
            'observers': [inst.inst for _key, inst in observers],
            'assumption': ASSUMPTION}


# ── ③ lysander_pl：敌方使用明牌 ⇒ 对其总部 1 伤 ─────────────────────────
def on_enemy_revealed_played(actions, side, played_inst):
    """「敌方使用明牌时，对其总部造成 1 点伤害。」——`side` 可传观察者方或使用方（按实例归属定）。"""
    gs = _gs(actions)
    if gs is None:
        return None
    user = getattr(played_inst, 'owner', None)
    if user not in ('self', 'opp'):
        user = _other(side) if side in ('self', 'opp') else None
    if user is None:
        return None
    observer_side = _other(user)                       # 「敌方」＝相对使用方
    observers = _observers(gs, CARD_LYSANDER, side=observer_side)
    if not observers:
        return None
    if not _was_revealed(gs, played_inst):
        return None                                    # 不是明牌 ⇒ 未命中（零改动）
    from damage import damage_hq
    amount = 1
    match = LYSANDER_RE.match(gs.facts.effective_text(observers[0][1]) or '')
    if match is not None:
        amount = int(match.group('amount'))
    dealt = damage_hq(actions, user, amount, source='明牌观察者')
    _log(gs, 'lysander_revealed_hq', user, getattr(played_inst, 'inst', None),
         getattr(played_inst, 'card_id', None), amount, dealt)
    return {'ok': True, 'card_id': CARD_LYSANDER, 'user': user,
            'played': getattr(played_inst, 'inst', None),
            'played_card': getattr(played_inst, 'card_id', None),
            'observers': [inst.inst for _key, inst in observers],
            'amount': amount, 'dealt': dealt, 'hq_after': gs.players[user].hq,
            'assumption': ASSUMPTION}


# ── ④ t28：钳击链接在时被消灭 ⇒ 返回所有者卡组顶 ─────────────────────────
def on_destroyed(actions, inst):
    """「钳击：本单位被消灭时，返回所有者卡组顶。」——`inst` 是**被消灭的本体**。"""
    gs = _gs(actions)
    if gs is None or inst is None:
        return None
    if getattr(inst, 'card_id', None) != CARD_T28:
        return None                                    # 只接 t28 本体
    owner = getattr(inst, 'owner', None)
    player = getattr(gs, 'players', {}).get(owner)
    if player is None:
        return None
    if _in_lane(player, inst):
        return None                                    # 还在场上 ⇒ 不是"被消灭"（未命中，零改动）
    import pincer_rules
    if not pincer_rules.has_pincer(gs, inst):
        return None
    partner = pincer_rules.partner_of(gs, inst)
    if partner is None or not _in_lane(gs.players.get(getattr(partner, 'owner', None)), partner):
        return None                                    # 钳击链接不在了（伙伴已离场/无链接）⇒ 未命中
    run = _template_run('pincer_self_death_to_owner_deck_top',
                        gs.facts.get(CARD_T28).get('effect') or '钳击：本单位被消灭时，返回所有者卡组顶。')
    if run is None:
        return None
    result = run(actions, owner, source=inst)
    if not (result or {}).get('ok'):
        return None                                    # 模板拒绝 ⇒ 未命中（零改动）
    _log(gs, 't28_deck_top', owner, inst.inst, getattr(partner, 'inst', None),
         (result or {}).get('origin'), (result or {}).get('deck_size'))
    return {'ok': True, 'card_id': CARD_T28, 'owner': owner, 'inst': inst.inst,
            'partner': getattr(partner, 'inst', None),
            'origin': (result or {}).get('origin'),
            'deck_size': (result or {}).get('deck_size'),
            'assumption': ASSUMPTION}


# ── 读数（测试/回执：一次快照，便于断言"未命中零改动"）──────────────────
def snapshot(actions):
    """零改动断言的基线快照（日志／突变／双方 HQ／各阵线格位与实例号／手牌/牌库顺序／压制）。"""
    gs = _gs(actions)
    out = {'log': len(gs.log), 'mutations': len(getattr(actions, 'mutations', []) or []),
           'hq': {}, 'slots': {}, 'lanes': {}, 'hand': {}, 'deck': {}, 'suppressed': {}}
    for key in ('self', 'opp'):
        player = gs.players[key]
        out['hq'][key] = player.hq
        out['slots'][key] = player.slots
        out['lanes'][key] = {zone: [None if cell is None else cell.inst
                                    for cell in player.lane(zone)]
                             for zone in ('support', 'frontline')}
        out['hand'][key] = [card.inst for card in player.hand]
        out['deck'][key] = [card.inst for card in player.deck]
        out['suppressed'][key] = sorted(inst.inst for inst in player.units_on_board()
                                        if getattr(inst, 'suppressed', False))
    out['revealed'] = sorted(getattr(gs, 'revealed_cards', None) or [])
    return out


def layer_logs(gs):
    """本层自己写的日志行（命中恰 1 行/次；引擎/模板的日志不算）。"""
    return [row for row in (getattr(gs, 'log', None) or [])
            if isinstance(row, tuple) and str(row[0]).startswith(LOG_PREFIX)]
