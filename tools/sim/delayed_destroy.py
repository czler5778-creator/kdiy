"""**延迟消灭**（goal 轮 65）：`mobile_defense`
「将 2 个“T-70”加入支援阵线。**下个友方回合结束时，将其消灭。**」。

为什么单独一层：该从句是**延迟触发**，不能像轮 64 的代价修正那样"当场施加"。本层建立最小可用的
**延迟账本**：登记（`schedule`）→ 在 `TurnFlow.end` 结算（`resolve`）。到期口径＝
**登记回合之后的第一个友方回合结束**（`gs.turn > scheduled_turn` 且 `side == 登记方`）。

未核实（写进 assumption）：若该单位中途离场/被移除，账本项如何处理（本实现：**跳过已不在场的实例**，
不补触发）；同一回合多次登记的先后顺序（本实现：按登记顺序）。
"""
import re

CLAUSE_RE = re.compile(r'^下个友方回合结束时[，,]\s*将其消灭。?$')
# goal 轮 101：新增两种时点（`honor`／`romanian_bridgehead`）
THIS_TURN_END_RE = re.compile(r'^回合结束时[，,]\s*将其消灭。?$')
TWO_TURNS_RE = re.compile(r'^两回合后[，,]\s*将其消灭。?$')

ASSUMPTION = ('到期＝登记回合之后的**第一个友方回合结束**；已不在场的实例**跳过**（不补触发）；'
              '多项按登记顺序结算')


def plan(text):
    """从句形状 → `{'kind': 'destroy_next_friendly_turn_end'}` 或 `None`（在原文里**句尾**搜）。"""
    if not text:
        return None
    for sentence in [s.strip() for s in text.split('。') if s.strip()]:
        if CLAUSE_RE.match(sentence + '。'):
            return {'kind': 'destroy_next_friendly_turn_end'}
        if THIS_TURN_END_RE.match(sentence + '。'):
            return {'kind': 'destroy_this_turn_end'}
        if TWO_TURNS_RE.match(sentence + '。'):
            return {'kind': 'destroy_after_two_turns'}
    return None


# 真实牌文以「下个」开头（「下个友方回合开始时，失去 N 个指挥点。」）
# 真实牌文可能带句首前缀（「部署：」等）且以「下个」起头
CP_LOSS_RE = re.compile(r'^(?:(?:部署|亡计|揭示|钳击)\s*[：:]\s*)?(?:下个)?'
                       r'(?:(?:友方|敌方))?回合开始时[，,]\s*'
                       r'失去 *(?P<amount>\d+) *个指挥点。?$')


def plan_cp_loss(text):
    """「下个友方回合开始时，失去 N 个指挥点。」→ `{'kind','amount'}` 或 `None`（在原文里逐句搜）。"""
    if not text:
        return None
    for sentence in [s.strip() for s in text.split('。') if s.strip()]:
        match = CP_LOSS_RE.match(sentence + '。')
        if match is not None:
            return {'kind': 'lose_cp_next_friendly_turn_start', 'amount': int(match.group('amount'))}
    return None


def schedule_cp_loss(actions, side, amount):
    """登记"下个友方回合开始时失去 N 个指挥点"。"""
    gs = actions.gs
    store = getattr(gs, 'delayed_effects', None)
    if store is None:
        store = []
        gs.delayed_effects = store
    entry = {'kind': 'lose_cp_next_friendly_turn_start', 'side': side, 'amount': int(amount),
             'scheduled_turn': gs.turn, 'instances': [], 'assumption': ASSUMPTION}
    store.append(entry)
    gs.log.append(('delayed_cp_loss_scheduled', side, amount, gs.turn))
    return entry


def schedule_cp_gain(actions, side, amount):
    """登记「下个友方回合开始时获得 N 个指挥点」（`reichsbank`；与 CP 损失同一账本）。"""
    gs = actions.gs
    store = getattr(gs, 'delayed_effects', None)
    if store is None:
        store = []
        gs.delayed_effects = store
    entry = {'kind': 'gain_cp_next_friendly_turn_start', 'side': side, 'amount': int(amount),
             'scheduled_turn': gs.turn, 'instances': [], 'assumption': ASSUMPTION}
    store.append(entry)
    gs.log.append(('delayed_cp_gain_scheduled', side, amount, gs.turn))
    return entry


def resolve_turn_start(actions, side):
    """在 `TurnFlow.begin(side)` 结算"下个友方回合开始时失去 N 个指挥点"；返回回执。"""
    gs = actions.gs
    store = getattr(gs, 'delayed_effects', None)
    if not store:
        return []
    fired, kept = [], []
    for entry in store:
        due = (entry['kind'] in ('lose_cp_next_friendly_turn_start',
                              'gain_cp_next_friendly_turn_start')
               and entry['side'] == side and gs.turn > entry['scheduled_turn'])
        if not due:
            kept.append(entry)
            continue
        player = gs.players[side]
        before = player.command_points
        if entry['kind'] == 'gain_cp_next_friendly_turn_start':
            player.command_points = before + entry['amount']
        else:
            player.command_points = max(0, before - entry['amount'])
        gs.log.append(('delayed_cp_resolved', side, entry['kind'], entry['amount'],
                       before, player.command_points))
        fired.append({'kind': entry['kind'], 'side': side, 'amount': entry['amount'],
                      'before': before, 'after': player.command_points,
                      'scheduled_turn': entry['scheduled_turn'], 'assumption': entry['assumption']})
    gs.delayed_effects = kept
    return fired





DISCARD_RE = re.compile(r'^(?:下个)?(?:(?:友方|敌方))?回合结束时[，,]\s*将其弃掉。?$')


def plan_discard(text):
    """「下个友方回合结束时，将其弃掉。」→ `{'kind': 'discard_next_friendly_turn_end'}` 或 None。

    知识包口径（EN：`Draw a card. Discard it at the end of your next turn.`）⇒ 「其」＝**刚抽到的那张牌**。
    """
    if not text:
        return None
    for sentence in [s.strip() for s in text.split('。') if s.strip()]:
        if DISCARD_RE.match(sentence + '。'):
            return {'kind': 'discard_next_friendly_turn_end'}
    return None


def schedule_discard(actions, side, instances):
    """登记"下个友方回合结束时弃掉刚抽到的那张牌"。"""
    gs = actions.gs
    # goal 轮 101：入账统一存**实例 id**（resolve 用 gs.find(id) 查）；调用方传实例或 id 都接受
    ids = [getattr(i, chr(39)+chr(39)) if False else getattr(i, 'inst', i) for i in (instances or []) if i]
    if not ids:
        gs.log.append(('delayed_discard_no_targets', side, None))
        return None
    store = getattr(gs, 'delayed_effects', None)
    if store is None:
        store = []
        gs.delayed_effects = store
    entry = {'kind': 'discard_next_friendly_turn_end', 'side': side, 'instances': list(ids),
             'scheduled_turn': gs.turn, 'assumption': ASSUMPTION}
    store.append(entry)
    gs.log.append(('delayed_discard_scheduled', side, len(ids), gs.turn))
    return entry


def schedule(actions, side, instances, kind='destroy_next_friendly_turn_end'):
    """把延迟消灭登记到账本；`kind` ∈ 三种时点（见模块 docstring）。"""
    gs = actions.gs
    # goal 轮 101：入账统一存**实例 id**（`resolve` 用 `gs.find(id)` 查）；调用方传实例或 id 都接受
    ids = [getattr(i, 'inst', i) for i in (instances or []) if i]
    if not ids:
        gs.log.append(('delayed_destroy_no_targets', side, None))
        return None
    store = getattr(gs, 'delayed_effects', None)
    if store is None:
        store = []
        gs.delayed_effects = store
    entry = {'kind': kind, 'side': side,
             'scheduled_turn': gs.turn, 'instances': list(ids), 'assumption': ASSUMPTION,
             # goal 轮 101：新时点用"还需经过几个该方回合结束"计数
             'remaining': 2 if kind == 'destroy_after_two_turns' else None}
    store.append(entry)
    gs.log.append(('delayed_destroy_scheduled', side, len(ids), gs.turn))
    return entry


def resolve(actions, ended_side):
    """在 `TurnFlow.end(ended_side)` 结算到期的项；返回回执列表。"""
    gs = actions.gs
    store = getattr(gs, 'delayed_effects', None)
    if not store:
        return []
    from damage import destroy_unit
    fired, kept = [], []
    for entry in store:
        delay_kinds = ('destroy_next_friendly_turn_end', 'discard_next_friendly_turn_end')
        same_side = entry['side'] == ended_side
        due = (entry['kind'] in delay_kinds and same_side
               and gs.turn > entry['scheduled_turn'])
        # goal 轮 101：**本回合结束**（打出当回合的该方回合结束）
        if entry['kind'] == 'destroy_this_turn_end':
            due = same_side and gs.turn == entry['scheduled_turn']
        # goal 轮 101：**两回合后**（还需经过 2 个该方回合结束）
        if entry['kind'] == 'destroy_after_two_turns' and same_side:
            remaining = entry.get('remaining')
            if remaining is None:
                entry['remaining'] = 2
                due = False
            else:
                entry['remaining'] = remaining - 1
                due = entry['remaining'] <= 0
        if not due:
            kept.append(entry)
            continue
        if entry['kind'] == 'discard_next_friendly_turn_end':
            player = gs.players[ended_side]
            discarded = []
            for iid in entry['instances']:
                inst = gs.find(iid)
                if inst is None or inst not in player.hand:
                    continue
                player.hand.remove(inst)
                player.discard.append(inst)
                discarded.append(iid)
            gs.log.append(('delayed_discard_resolved', ended_side, len(discarded),
                           entry['scheduled_turn']))
            fired.append({'kind': entry['kind'], 'side': ended_side, 'discarded': discarded,
                          'scheduled_turn': entry['scheduled_turn'],
                          'assumption': entry['assumption']})
            continue
        destroyed = []
        for iid in entry['instances']:
            inst = gs.find(iid)
            if inst is None or getattr(inst, 'zone', None) not in ('support', 'frontline'):
                continue
            destroy_unit(actions, inst, reason='延迟:下个友方回合结束时消灭')
            destroyed.append(iid)
        gs.log.append(('delayed_destroy_resolved', ended_side, len(destroyed), entry['scheduled_turn']))
        fired.append({'kind': entry['kind'], 'side': ended_side, 'destroyed': destroyed,
                      'scheduled_turn': entry['scheduled_turn'], 'assumption': entry['assumption']})
    gs.delayed_effects = kept
    return fired
