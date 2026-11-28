# -*- coding: utf-8 -*-
"""R57 复制族**第二批**独立层（task-13）：4 张卡的解析与执行。

本层不改任何共享文件：只提供 `plan(text)` / `run(...)`（以及 38th 的 `copy_on_slot_loss`），
由 Lead 在 `order_target_dispatch`（或等价派发处）按 kind 接入。牌文**一律从卡池读**，
代码里只留正则/常量，不手抄牌面。

## 覆盖的 4 张卡（kind → 语义）

  1. `38th_independent`（Japan infantry）「无法攻击或移动。若友方本单位复制数不小于 4，抑制本单位。
     友方失去 1 个指挥点槽时，复制本单位。」
     · `run`      ＝静态判定面：**复制数 ≥ 阈值(4) ⇒ 抑制本单位**（`Instance.inhibit()`，既有写点）；
       不满足则零改动、`inhibited=False`。阈值从牌文正则取（不写死 4）。
     · `copy_on_slot_loss(actions, side)` ＝触发面：该方**失去 1 个指挥点槽时**，把场上每个
       `38th_independent` 复制 1 份入手牌（落点未写明 ⇒ 手牌，写进 assumption），随后复检
       复制数 ≥ 阈值 ⇒ 抑制。触发时机本身由 Lead 的槽位观察者调用（本层不伪造事件）。
     · 「无法攻击或移动」：引擎**没有**该禁制的消费者（`movement.can_act`／`combat` 都不读该标志），
       本层**不写假标志**，只把该句记进 `restrictions` 与 assumption（欠账上报）。
  2. `colossus`（Britain order）「随机将敌方卡组中的 3 张指令的复制洗入友方卡组。使其获得：“抽 1 张牌。”」
     · 随机＝引擎种子化 RNG（`random_ops.effect_rng`，所有者裁定 R2，同种子可复现）；
     · 复制＝**凭空造**（`gs.new_instance` → `player.deck`），算**卡组外**（R57）；
     · 洗入＝`player.deck = deck.rng.shuffle(player.deck)`（与 `shuffle_named_into_deck` 同口径）；
     · 「使其获得：“抽 1 张牌。”」＝给每个复制体写 `granted_ability_text`（既有字段/既有授予通道）；
       该句的**消费点**（抽到/打出时触发）在共享层，本层不接（assumption 写明）；
     · 数量/兵种/授予原文全部由牌文正则取。
  3. `hell_on_wheels`（USA order）「复制 1 个友方坦克，使其获得 -2 行动花费。若是谢尔曼，使其攻击力翻倍。」
     · 复制落点：**牌面未写落点** ⇒ 按 R57 的"落点必须写明"缺口，本层**假设入手牌**（写进 assumption）；
     · 复制体复用 `copy_ops.copy_to_hand`（唯一写点），随后在**复制体**上写
       `action_cost_delta -= N`（行动花费，既有字段/既有读点 `Actions.act`）；
     · 「若是谢尔曼」：牌名含牌文里的族名（默认「谢尔曼」，牌文正则取）⇒ 攻击力翻倍：
       用 `Instance.set_attack_delta(+印刷攻击力)`（既有写点，`current_stats` 直接读）；
     · 手牌满 ⇒ `copy_to_hand` 报 shortfall，本层**整条拒绝、零改动**（不半结）。
  4. `second_front`（Germany order）「移除 1 个德国陆军。下个敌方回合结束时，将其返回并复制。」
     · **复用既有 `second_front.SecondFront`**（所有者 2026-10-06 口径：返回 1＋复制 1＝1→2、
       效果进场不触发部署；延迟结算在 `turns.TurnEngine`）——本层只做目标预检＋适配返回形状；
     · 牌文没写敌我 ⇒ 按**目标的持有方**结算（`resolve(target.owner, target)`）：移除→返回→复制
       全部归其所有者（受"移除/返回"最直白的读法；assumption 写明）。
     · 回合引擎优先复用调用方已有的（`actions.turns`／`actions.flow.turns`），否则落在
       `gs._copy_family_round2_turns`（可用本层 `turn_engine(gs)` 取回并推进）。

## 接口契约（Lead 集成时按此调用）

  · `plan(text) -> dict|None`：**精确匹配 strip 后的四张牌文**（文本从 CardFacts 读，不手抄）；
    返回 `{'kind', ...解析出的参数}`。
  · `run(actions, side, text, target=None, choice=None, card_inst=None) -> dict`：
    必含 `'ok'`；拒绝给 `'reason'`；成功在 `gs.log` 记一行 `('copy_family_round2', kind, ...)`。
  · `copy_on_slot_loss(actions, side) -> dict`（38th 专用，见上）。
  · `turn_engine(gs)`：取回本层使用的回合引擎（`second_front` 延迟结算用）。
"""
import re

import copy_ops

KINDS = ('38th_independent', 'colossus', 'hell_on_wheels', 'second_front')

ASSUMPTION = (
    'R57 口径：复制＝凭空造（gs.new_instance），算**卡组外**；落点按牌面写明，未写明者取保守假设并在此登记。'
    '本层不改共享文件、不伪造触发：38th 的槽位触发由 Lead 的观察者调 copy_on_slot_loss；'
    'colossus 授予的「抽 1 张牌」只写 granted_ability_text，消费点在共享层；'
    'hell_on_wheels 牌面未写落点 ⇒ 假设入手牌；second_front 复用既有 SecondFront（1→2、效果进场不算部署）。')

_QUOTED_RE = re.compile(r'[：:]\s*[“"]([^”"]+)[”"]')
_COPY_THRESHOLD_RE = re.compile(r'复制数不小于\s*(\d+)')
_SHERMAN_RE = re.compile(r'若是(?P<word>[^，。]{1,8})[，,]\s*使其攻击力翻倍')
_OP_COST_RE = re.compile(r'获得\s*(?P<delta>-\d+)\s*行动花费')
_ORDER_COUNT_RE = re.compile(r'随机将敌方卡组中的\s*(?P<count>\d+)\s*张(?P<type>指令|单位)的复制洗入友方卡组')
_FACTION_RE = re.compile(r'移除\s*1\s*个(?P<faction>[\u4e00-\u9fa5]{2,4})陆军')
_TEXT_CACHE = {}


def _card_text(card_id):
    """牌文（从卡池读；缓存）。判不出返回空串。"""
    if card_id not in _TEXT_CACHE:
        from facts import CardFacts
        try:
            _TEXT_CACHE[card_id] = (CardFacts().get(card_id)['effect'] or '').strip()
        except Exception:                                    # noqa: BLE001
            _TEXT_CACHE[card_id] = ''
    return _TEXT_CACHE[card_id]


def plan(text):
    """精确匹配四张牌文（strip 后逐字比较）→ spec；否则 None。"""
    body = (text or '').strip()
    if not body:
        return None
    if body == _card_text('38th_independent'):
        match = _COPY_THRESHOLD_RE.search(body)
        return {'kind': '38th_independent',
                'copy_threshold': int(match.group(1)) if match else 4,
                'restrictions': ['无法攻击或移动'],
                'restriction_note': '「无法攻击或移动」在引擎里没有消费者（movement/combat 均不读），'
                                    '本层不写假标志'}
    if body == _card_text('colossus'):
        match = _ORDER_COUNT_RE.search(body)
        quoted = _QUOTED_RE.search(body)
        return {'kind': 'colossus',
                'count': int(match.group('count')) if match else 3,
                'type_word': match.group('type') if match else '指令',
                'card_type': 'order' if (match is None or match.group('type') == '指令') else 'unit',
                'grant_text': quoted.group(1).strip() if quoted else None}
    if body == _card_text('hell_on_wheels'):
        match = _SHERMAN_RE.search(body)
        cost = _OP_COST_RE.search(body)
        return {'kind': 'hell_on_wheels',
                'family_word': match.group('word').strip() if match else '谢尔曼',
                'op_cost': int(cost.group('delta')) if cost else -2,
                'target_type': 'tank', 'side_relative': '友方'}
    if body == _card_text('second_front'):
        match = _FACTION_RE.search(body)
        from effect_lang import FACTION_WORDS
        word = match.group('faction') if match else '德国'
        return {'kind': 'second_front', 'faction_word': word,
                'faction': FACTION_WORDS.get(word)}
    return None


# ── 公用小件 ────────────────────────────────────────────────────────────
def _log(gs, *row):
    gs.log.append(row)


def _other(side):
    return 'opp' if side == 'self' else 'self'


def _on_board(gs, inst):
    if inst is None:
        return False
    owner = getattr(inst, 'owner', None)
    zone = getattr(inst, 'zone', None)
    if owner in (None, '') or zone not in ('support', 'frontline'):
        return False
    player = gs.players.get(owner)
    return player is not None and inst in player.lane(zone)


def _matches_card(gs, inst, card_id):
    return getattr(inst, 'card_id', None) == card_id


def _units_with_card(gs, side, card_id):
    player = gs.players.get(side)
    if player is None:
        return []
    return [unit for unit in player.units_on_board() if _matches_card(gs, unit, card_id)]


def copy_count(gs, side, card_id, exclude_inst=None):
    """该方**同名实例**数（复制数代理口径）。

    引擎没有"复制"账本（R57：复制＝凭空造实例），因此以"该方持有的同 `card_id` 实例数
    （手牌＋场上＋卡组＋弃牌，排除 source 自身）"作为「友方本单位复制数」的**代理**。
    """
    player = gs.players[side]
    pools = (list(player.hand), list(player.deck), list(player.discard),
             list(player.units_on_board()))
    seen = set()
    total = 0
    for pool in pools:
        for inst in pool:
            if inst is None or id(inst) in seen:
                continue
            seen.add(id(inst))
            if getattr(inst, 'inst', None) == getattr(exclude_inst, 'inst', None):
                continue
            if _matches_card(gs, inst, card_id):
                total += 1
    return total


def _inhibit(actions, inst):
    """抑制＝`Instance.inhibit()`（既有写点：重置指定三属性、移除现有能力）。"""
    gs = actions.gs
    inst.inhibit()
    try:
        from actions import Mutation
        actions.mutations.append(Mutation('inhibit', inst, source='38th_independent'))
    except Exception:                                        # noqa: BLE001
        pass
    gs.log.append(('copy_family_round2_inhibit', inst.inst))


# ── ① 38th_independent ─────────────────────────────────────────────────
def _38th_instance(actions, side, target=None, card_inst=None):
    """定位 38th_independent 的**场上实例**（card_inst/target 优先，否则该方场上找）。"""
    gs = actions.gs
    for candidate in (card_inst, target):
        if candidate is not None and _matches_card(gs, candidate, '38th_independent') \
                and _on_board(gs, candidate):
            return candidate
    units = _units_with_card(gs, side, '38th_independent')
    return units[0] if units else None


def _run_38th(actions, side, spec, target=None, card_inst=None):
    gs = actions.gs
    inst = _38th_instance(actions, side, target, card_inst)
    if inst is None:
        return {'ok': False, 'reason': '该方场上没有 38th_independent（静态判定无主体）',
                'assumption': ASSUMPTION}
    threshold = spec.get('copy_threshold', 4)
    count = copy_count(gs, inst.owner, inst.card_id, exclude_inst=inst)
    inhibited = False
    if count >= threshold:
        _inhibit(actions, inst)
        inhibited = True
    else:
        _log(gs, 'copy_family_round2_check', side, inst.inst, count, threshold, inhibited)
    return {'ok': True, 'source': inst.inst, 'copy_count': count, 'threshold': threshold,
            'inhibited': inhibited, 'inhibited_now': inhibited,
            'restrictions': list(spec.get('restrictions') or ()),
            'restriction_note': spec.get('restriction_note'), 'assumption': ASSUMPTION}


def copy_on_slot_loss(actions, side):
    """38th 触发面：该方**失去 1 个指挥点槽**时调用。

    对场上每个 `38th_independent`：复制 1 份入手牌（落点未写明 ⇒ 手牌，假设），
    随后复检「复制数 ≥ 阈值 ⇒ 抑制本单位」。无来源 ⇒ 拒绝且零改动。
    """
    gs = getattr(actions, 'gs', None)
    if gs is None or side not in getattr(gs, 'players', {}):
        return {'ok': False, 'reason': '缺少对局上下文或未知阵营', 'assumption': ASSUMPTION}
    units = _units_with_card(gs, side, '38th_independent')
    if not units:
        return {'ok': False, 'reason': '该方场上没有 38th_independent（触发源不在场）',
                'copied': [], 'assumption': ASSUMPTION}
    spec = plan(_card_text('38th_independent')) or {'copy_threshold': 4}
    threshold = spec.get('copy_threshold', 4)
    copied, shortfall, inhibited = [], 0, []
    for unit in units:
        result = copy_ops.copy_to_hand(gs, unit.card_id, side,
                                       mutations=getattr(actions, 'mutations', None),
                                       reason='38th_independent_slot_loss')
        copied.extend(result.get('made') or [])
        shortfall += int(result.get('shortfall') or 0)
        count = copy_count(gs, side, unit.card_id, exclude_inst=unit)
        if count >= threshold:
            _inhibit(actions, unit)
            inhibited.append(unit.inst)
    _log(gs, 'copy_family_round2_slot_loss', side, [u.inst for u in units],
         copied, shortfall, inhibited)
    return {'ok': True, 'copied': copied, 'shortfall': shortfall,
            'copy_count': copy_count(gs, side, units[0].card_id, exclude_inst=units[0]),
            'threshold': threshold, 'inhibited': inhibited, 'assumption': ASSUMPTION}


# ── ② colossus ──────────────────────────────────────────────────────────
def _run_colossus(actions, side, spec):
    gs = actions.gs
    enemy = _other(side)
    wanted = spec.get('card_type', 'order')
    pool = [inst for inst in gs.players[enemy].deck
            if gs.facts.get(inst.card_id).get('type') == wanted]
    if not pool:
        return {'ok': False, 'reason': '敌方卡组里没有%s' % spec.get('type_word', '指令'),
                'assumption': ASSUMPTION}
    from random_ops import effect_rng
    rng = effect_rng(actions)
    count = min(int(spec.get('count') or 3), len(pool))
    picked = rng.pick(pool, count)
    player = gs.players[side]
    copies = []
    for source in picked:
        copy = gs.new_instance(source.card_id, side, 'deck')
        grant = spec.get('grant_text')
        if grant:
            copy.granted_ability_text.append(grant)
        player.deck.append(copy)
        copies.append(copy)
    shuffled = False
    deck = getattr(actions, 'deck', None)
    if deck is not None and getattr(deck, 'gs', None) is gs:
        player.deck = deck.rng.shuffle(player.deck)
        shuffled = True
    _log(gs, 'copy_family_round2_colossus', side,
         [c.card_id for c in copies], [c.inst for c in copies], shuffled)
    return {'ok': True, 'picked': [s.card_id for s in picked],
            'picked_insts': [getattr(s, 'inst', None) for s in picked],
            'copies': [c.inst for c in copies], 'count': len(copies),
            'shortfall': int(spec.get('count') or 3) - len(copies),
            'grant_text': spec.get('grant_text'), 'shuffled': shuffled,
            'deck_size': len(player.deck), 'assumption': ASSUMPTION}


# ── ③ hell_on_wheels ────────────────────────────────────────────────────
def _is_family(gs, inst, word):
    name = gs.facts.get(inst.card_id).get('name') or ''
    return bool(word) and (word in name)


def _run_hell_on_wheels(actions, side, spec, target=None):
    gs = actions.gs
    if target is None:
        return {'ok': False, 'reason': '需要指定 1 个友方坦克', 'assumption': ASSUMPTION}
    if getattr(target, 'owner', None) != side:
        return {'ok': False, 'reason': '目标不是友方单位（牌文写「友方坦克」）',
                'assumption': ASSUMPTION}
    if gs.facts.get(target.card_id).get('type') != spec.get('target_type', 'tank'):
        return {'ok': False, 'reason': '目标不是坦克（type=%r）'
                % gs.facts.get(target.card_id).get('type'), 'assumption': ASSUMPTION}
    if not _on_board(gs, target):
        return {'ok': False, 'reason': '目标不在场上', 'assumption': ASSUMPTION}
    swapped = copy_ops.copy_to_hand(gs, target.card_id, side,
                                    mutations=getattr(actions, 'mutations', None),
                                    reason='hell_on_wheels')
    if not swapped.get('made'):
        return {'ok': False, 'reason': '复制落点（假设＝手牌）已满：%s'
                % swapped.get('reason'), 'assumption': ASSUMPTION}
    copy = gs.find(swapped['instance'])
    if copy is None:
        return {'ok': False, 'reason': '复制体无法在状态里定位（不猜）',
                'assumption': ASSUMPTION}
    op_cost = int(spec.get('op_cost') or -2)
    copy.action_cost_delta += op_cost
    doubled = False
    attack_delta = 0
    if _is_family(gs, target, spec.get('family_word')):
        printed = gs.facts.get(target.card_id).get('attack')
        if type(printed) is int and printed > 0:
            copy.set_attack_delta(copy.attack_delta + printed)
            attack_delta = printed
            doubled = True
    _log(gs, 'copy_family_round2_hell_on_wheels', side, target.inst, copy.inst,
         op_cost, doubled)
    stats = copy.current_stats(gs.facts)
    return {'ok': True, 'source': target.inst, 'copy': copy.inst, 'card_id': copy.card_id,
            'hand_size': len(gs.players[side].hand),
            'action_cost_delta': op_cost, 'doubled': doubled, 'attack_delta': attack_delta,
            'copy_stats': {'attack': stats['attack'], 'defense': stats['defense']}
            if isinstance(stats, dict) else stats,
            'landing': 'hand（牌面未写落点，按 R57 缺口假设入手牌）',
            'assumption': ASSUMPTION}


# ── ④ second_front ─────────────────────────────────────────────────────
def turn_engine(gs):
    """取回本层使用的 `TurnEngine`（second_front 的延迟结算；可 advance 触发）。"""
    import turns as turns_mod
    engine = getattr(gs, '_copy_family_round2_turns', None)
    if engine is None:
        engine = turns_mod.TurnEngine(gs)
        gs._copy_family_round2_turns = engine
    return engine


def _engine_for(actions):
    gs = actions.gs
    flow = getattr(actions, 'flow', None)
    turns = getattr(flow, 'turns', None) if flow is not None else None
    if turns is None:
        turns = getattr(actions, 'turns', None)
    if turns is None:
        turns = getattr(gs, '_copy_family_round2_turns', None)
    if turns is None:
        turns = turn_engine(gs)
    return turns


def _run_second_front(actions, side, spec, target=None):
    gs = actions.gs
    if target is None:
        return {'ok': False, 'reason': '需要指定 1 个德国陆军', 'assumption': ASSUMPTION}
    card = gs.facts.get(target.card_id)
    if card.get('type') not in ('infantry', 'tank', 'artillery'):
        return {'ok': False, 'reason': '目标不是陆军（type=%r）' % card.get('type'),
                'assumption': ASSUMPTION}
    faction = spec.get('faction')
    if faction and card.get('faction') != faction:
        return {'ok': False, 'reason': '目标不是%s单位（牌文「移除 1 个%s陆军」）'
                % (spec.get('faction_word'), spec.get('faction_word')),
                'assumption': ASSUMPTION}
    if not _on_board(gs, target):
        return {'ok': False, 'reason': '目标不在场上', 'assumption': ASSUMPTION}
    from second_front import SecondFront
    front = SecondFront(actions, _engine_for(actions))
    try:
        result = front.resolve(target.owner, target)       # 牌文未写敌我 ⇒ 按目标所有者结算
    except Exception as exc:                                # noqa: BLE001
        return {'ok': False, 'reason': '%s: %s' % (type(exc).__name__, exc),
                'assumption': ASSUMPTION}
    out = dict(result, ok=bool(result.get('ok')), kind='second_front',
               target_owner=target.owner, assumption=ASSUMPTION)
    _log(gs, 'copy_family_round2_second_front', side, result.get('removed'),
         result.get('card_id'), result.get('fire_turn'))
    return out


# ── 入口 ────────────────────────────────────────────────────────────────
def run(actions, side, text, target=None, choice=None, card_inst=None):
    """按牌文分派执行；必含 `ok`（拒绝给 reason）。未识别的牌文返回 None。"""
    spec = plan(text)
    if spec is None:
        return None
    gs = getattr(actions, 'gs', None)
    if gs is None:
        return {'ok': False, 'reason': '缺少对局上下文', 'assumption': ASSUMPTION}
    kind = spec['kind']
    if kind == '38th_independent':
        return _run_38th(actions, side, spec, target=target, card_inst=card_inst)
    if kind == 'colossus':
        return _run_colossus(actions, side, spec)
    if kind == 'hell_on_wheels':
        return _run_hell_on_wheels(actions, side, spec, target=target)
    if kind == 'second_front':
        return _run_second_front(actions, side, spec, target=target)
    return None
