"""「开发／限定抽取」族第三批：**随机复制手牌单位**、**按总花费子集和生成**、**撤退＋按总攻击力生成（整句组合）**。

为什么单独成层：batch1（筛选词池开发／精英随机加入／分别加入／多限定抽取）与 batch2
（限定目标移动／具名填入阵线／激活手牌反制）之后，本族仍未命中的卡里，能**端到端**跑通、
且筛选词全部落在卡池字段（`type`／`faction`／`cost`／`attack`）上的只剩三张。本层逐一接线，
并且刻意与同日已落地的兄弟层不重叠（`effects_random_filter_batch` 明确拒绝过
`mass_deployment`／`seaborne_invasion`，理由＝"没有子集和选取原语"——本层把该原语实现出来；
`effects_copy_batch`／`effects_copy_transform_batch2`／`effects_decktop_scope_batch` 以
"复制没写落点"拒绝过 `uncle_sam`——客户端图证据写明了落点是手牌，见下）：

  1. `duplicate_random_hand_unit`「随机复制手牌中的 N 张<筛选>。」
     · `uncle_sam`「随机复制手牌中的 1 张单位。」
       （英文 "Duplicate a random unit in your hand."；客户端 op
       `GetAllCards`＋`GetRandomCard`＋**`SpawnCardInHandBySide`**＋`IsLocatedInHand`＋`IsUnit`
       ⇒ 落点＝**手牌**、复制＝**新建实例**（不是把原实例搬走），"没写落点"这一拒绝理由被图证据推翻）
  2. `random_add_units_by_total_cost`「随机将总花费等同于指挥点槽数的 N 个<筛选>加入支援阵线。」
     · `mass_deployment`「随机将总花费等同于指挥点槽数的 3 个美国单位加入支援阵线。」
       （英文 "Add 3 US units to your support line with total cost equal to your kredit slots."；
       客户端 op `GetRandomCard`＋`getAndDecryptKredit`）——**子集和**（sum(cost) == 槽数）
  3. `retreat_frontline_then_add_units_by_total_attack`
     「使前线所有敌方单位撤退，随机将 N 个攻击力之和为 M 的<筛选>加入前线。」（**整句**，`declare_combined`）
     · `seaborne_invasion`「使前线所有敌方单位撤退，随机将 2 个攻击力之和为 6 的美国步兵加入前线。」
       （英文 "All enemy units in the frontline retreat. Add two US infantry units there with total attack of 6."；
       客户端 op `GetCardsInFrontlineBySide`＋`MakeCardRetreat`＋`getPossibleCardsFromStaticCards`＋
       `getTwoCardsFromPossibleCards`＋`findPairOfUnits`＋`getAndDecryptAttack`＋`SpawnCardOnBattlefield`）

## 判定与边界（宁可拒绝也不近似）

  · 筛选词只认**卡池字段**：`faction`／`type`（复用 `effect_lang._parse_unit_filter` 同一份口径，
    「单位」＝五类单位卡）＋定量 `花费不大于 N 的`／`花费为 N 的`；`海军`（R22 卡名前缀）／
    `特种`（R26 id 名单）／`流亡`／`研发`／`主国`／`构筑之外的`／`明牌`／`相近`／`山地`
    （除 `attributes` 外无字段判据）**一律拒绝**，不自造判定器；引号具名与否定式（非／除了）拒绝；
  · 子句头＝行首（可选 `指令：` 等效果前缀）＋可选**触发从句**前缀（「…时／后，」或掩码形态「〇…，」）；
    **条件**从句前缀（`若／如果／否则／改为`）拒绝——`actions.play_order` 与 `turn_flow` 都带
    `_UNMODELED_COND_RE` 守卫，接了也打不出去；
  · 命中片段之后到文本末尾只允许句号／分号／空白（`_TAIL`）：单句模板不得吃下半句；
    多子句的 `seaborne_invasion` 用**整句锚定**并 `declare_combined` 声明"整句已被解释"
    （其余子句命中会被编译层丢弃，见 `effect_registry.declare_combined`）；
  · **整句预检、拒绝零改动**：候选不足／支援阵线放不下／前线不可占／说不清的筛选词 ⇒ `ok=False`
    且**一个状态字节都不改**（`play_order` 对 `ok=False` 不扣费也不弃牌）；
  · 随机一律 `random_ops.effect_rng(actions)`（所有者裁定 R2；与 `effects_random_filter_batch` 同口径），
    不使用 `random` 模块、不读调用方注入的 rng 字段。

## 未核实口径（写进 `assumption`）

  · 池＝卡池中 **collectible** 的卡（与 `effects_generate`／batch1 同口径），不是卡组；
  · 子集和选取的**分布**未核实：本层先随机选"花费／攻击力组合"，再在组内随机取卡，
    不是对所有合法卡组做均匀抽样；同一 `card_id` 在一次结算里**不重复**（"N 个"读作 N 张不同的卡）；
  · `mass_deployment`／`seaborne_invasion` 的落位按**新建实例**且置 `deployed_turn`（召唤失调口径
    同 `take_deck_top_to_support`／`spawn_ops.spawn_unit`；`effects_generate.random_add_to_support`
    不置该字段，两种口径差异未核实）；
  · `uncle_sam` 的复制＝**新建实例**（无实例级修正继承），手牌上限 9 放不下时整条拒绝、零改动
    （结算中的这张指令本身会离手，预检时按 `resolving` 扣掉它）；
  · `seaborne_invasion` 的第一句按"**所有**前线敌方单位都必须能撤退"整句预检：只要有一个带
    `alpine`（山地）或「无法撤退」，整条拒绝、零改动（撤一半再放就是不完整结算）；撤退去向由
    `actions.retreat` 的官方口径决定（前线 → 支援阵线，满员则回手牌）。
"""
import itertools
import re

from effect_lang import _parse_unit_filter
from effect_registry import declare_combined, declare_priority, pattern
from facts import FRONTLINE, HAND, HAND_LIMIT, SUPPORT
import random_ops

declare_priority(('duplicate_random_hand_unit', 'random_add_units_by_total_cost',
                  'retreat_frontline_then_add_units_by_total_attack'))
declare_combined(('retreat_frontline_then_add_units_by_total_attack',))

UNIT_TYPES = ('infantry', 'tank', 'artillery', 'fighter', 'bomber')
_QUOTE_RE = re.compile(r'[“”"‘’]')
_NEGATIONS = ('非', '除了', '除', '不')
_HEAD = r'^(?:指令：|部署：|战吼：|亡计：)*(?P<lead>(?:[^，。]{1,24}?[时后][，,]\s*|〇+[，,]\s*)?)'
_TAIL = r'(?:[。；\s])*$'

RNG_ASSUMPTION = ('随机源＝random_ops.effect_rng(actions)（引擎种子源，所有者裁定 R2「同种子可复现」）；'
                  '不使用 random 模块、不读调用方注入的 rng 字段')
POOL_ASSUMPTION = ('池＝卡池中满足筛选词且 collectible 的卡（与 effects_generate／effects_develop_draw_batch '
                   '同口径，非卡组）；是否应含 collectible=false 的衍生形态未核实')
DUP_ASSUMPTION = ('复制＝按同一 card_id **新建实例**入其所有者手牌（客户端 op SpawnCardInHandBySide），'
                  '不继承原实例的实例级修正；手牌上限 9 放不下时整条拒绝零改动'
                  '（预检按 resolving 扣掉正在结算的这张指令）')
COST_ASSUMPTION = ('「总花费等同于指挥点槽数」＝sum(卡池印刷花费) == 该方 slots；'
                   '「N 个」读作 N 张**不同**的卡；选取分布未核实（先随机选花费组合、再组内随机取卡，'
                   '不是对全部合法卡组均匀抽样）；落位新建实例并置 deployed_turn（召唤失调）')
ATTACK_ASSUMPTION = ('「攻击力之和为 M」＝sum(卡池印刷攻击力) == M；「N 个」读作 N 张不同的卡；'
                     '分布口径同 COST_ASSUMPTION；第一句按"所有前线敌方单位都能撤退"整句预检，'
                     '否则整条拒绝零改动；撤退去向由 actions.retreat 官方口径决定')


def _strip_cost(text):
    match = re.match(r'花费不大于 *(\d+) *的', text)
    if match:
        return text[match.end():], int(match.group(1)), None
    match = re.match(r'花费为 *(\d+) *的', text)
    if match:
        return text[match.end():], None, int(match.group(1))
    return text, None, None


def _parse_pool_filter(raw):
    """`[花费不大于 N 的]<国家>?<兵种|单位>` → spec；判不出返回 None（整条不编译）。"""
    text = (raw or '').strip()
    if not text or _QUOTE_RE.search(text) or text.startswith(_NEGATIONS):
        return None
    text, cost_le, cost_eq = _strip_cost(text)
    if text.endswith('卡牌') and len(text) > 2:
        text = text[:-2]
    elif text.endswith('牌') and len(text) > 1:
        text = text[:-1]
    is_unit = text.endswith('单位')
    if is_unit:
        text = text[:-2]
    parsed = _parse_unit_filter(text) if text else {'types': None, 'faction': None, 'factions': None}
    if parsed is None or parsed.get('navy') or parsed.get('exile') or parsed.get('special'):
        return None
    factions = tuple(parsed.get('factions') or ())
    if not factions and parsed.get('faction'):
        factions = (parsed['faction'],)
    types = parsed.get('types')
    if is_unit and not types:
        types = UNIT_TYPES
    if not (types or factions):
        return None
    return {'types': types, 'factions': factions, 'cost_le': cost_le, 'cost_eq': cost_eq}


def _card_ok(facts, card_id, spec):
    """逐张判据（手牌实例用；与 `_pool` 同一口径，但不要求 collectible）。"""
    card = facts.get(card_id)
    if not card:
        return False
    if spec['factions'] and card['faction'] not in spec['factions']:
        return False
    if spec['types'] and card['type'] not in spec['types']:
        return False
    cost = card['cost']
    if spec['cost_le'] is not None and not (type(cost) is int and cost <= spec['cost_le']):
        return False
    if spec['cost_eq'] is not None and cost != spec['cost_eq']:
        return False
    return True


def _pool(facts, spec):
    """卡池候选（只取 collectible，卡号字典序保证未注入 rng 时也可复现）。"""
    out = []
    for card_id, row in facts.catalog.cards.items():
        if not row.get('collectible'):
            continue
        if _card_ok(facts, card_id, spec):
            out.append(card_id)
    return sorted(out)


def _rng(actions_):
    return random_ops.effect_rng(actions_)


def _spec_note(spec):
    return {'types': list(spec['types']) if spec['types'] else None,
            'factions': list(spec['factions']), 'cost_le': spec['cost_le'],
            'cost_eq': spec['cost_eq']}


def _values_of(facts, spec, field):
    """卡池里按 `field`（'cost'／'attack'）分组：{值: [card_id…]}（只保留非负整数）。"""
    groups = {}
    for card_id in _pool(facts, spec):
        value = facts.get(card_id).get(field)
        if type(value) is not int or value < 0:
            continue
        groups.setdefault(value, []).append(card_id)
    return groups


def _feasible_patterns(groups, count, total):
    """可行的 `count` 元取值组合（非降序），且每档有足够的**不同卡号**可选。"""
    values = sorted(groups)
    out = []
    for pattern in itertools.combinations_with_replacement(values, count):
        if sum(pattern) != total:
            continue
        ok = True
        for value in set(pattern):
            if len(groups[value]) < pattern.count(value):
                ok = False
                break
        if ok:
            out.append(pattern)
    return out


def _pick_cards(rng, groups, pattern):
    """按组合各档随机取**不同**卡号，再打乱顺序（落位顺序未核实 ⇒ 随机）。"""
    buckets = {value: list(ids) for value, ids in groups.items()}
    picked = []
    for value in pattern:
        card_id = rng.choose(buckets[value])
        buckets[value].remove(card_id)
        picked.append(card_id)
    return rng.shuffle(picked)


def _has_context(actions_):
    return actions_ is not None and getattr(actions_, 'gs', None) is not None


def _no_context(reason):
    return {'ok': False, 'reason': reason, 'assumption': POOL_ASSUMPTION}


# ── 模板 1：随机复制手牌中的 N 张<筛选> ─────────────────────────────────────
_DUP_RE = re.compile(_HEAD + r'随机复制手牌中的 *(?P<count>\d+) *张 *(?P<filter>[^，。；]{1,12}?)'
                     + _TAIL)


@pattern('duplicate_random_hand_unit')
def _duplicate_random_hand_unit(actions, side, text, card_id):
    """「随机复制手牌中的 N 张<筛选>。」→ 随机取 N 张不同的手牌，各复制一份（新建实例）入手。"""
    match = _DUP_RE.match((text or '').strip())
    if match is None:
        return None
    count = int(match.group('count'))
    if count < 1:
        return None
    spec = _parse_pool_filter(match.group('filter'))
    if spec is None:
        return None
    raw = match.group('filter').strip()

    def run(actions_, side_, target=None, **kwargs):
        if not _has_context(actions_):
            return _no_context('缺少对局上下文，无法复制手牌')
        gs = actions_.gs
        player = gs.players[side_]
        resolving = kwargs.get('resolving')
        candidates = sorted([inst for inst in player.hand
                             if inst is not resolving and _card_ok(gs.facts, inst.card_id, spec)],
                            key=lambda inst: inst.inst)
        base = {'filter': raw, 'spec': _spec_note(spec), 'count': count,
                'candidates': [inst.inst for inst in candidates],
                'assumption': POOL_ASSUMPTION + '；' + RNG_ASSUMPTION + '；' + DUP_ASSUMPTION}
        if len(candidates) < count:
            return dict(base, ok=False, duplicated=[],
                        reason='手牌里没有满足「%s」的 %d 张不同的单位（实际 %d 张）'
                               % (raw, count, len(candidates)))
        held = len(player.hand) - (1 if resolving in player.hand else 0)
        if held + count > HAND_LIMIT.value:
            return dict(base, ok=False, duplicated=[], reason='手牌已满',
                        detail='余 %d 位，需要 %d 张' % (HAND_LIMIT.value - held, count))
        picked = _rng(actions_).pick(candidates, count)
        made = []
        for source in picked:
            copy = gs.new_instance(source.card_id, side_, HAND)
            player.hand.append(copy)
            from actions import Mutation
            actions_.mutations.append(Mutation('duplicate_random_hand_unit', copy, by=side_,
                                               zone=HAND, source=source.inst))
            gs.log.append(('duplicate_random_hand_unit', side_, source.inst, copy.inst,
                           source.card_id))
            made.append({'source': source.inst, 'copy': copy.inst, 'card_id': source.card_id})
        return dict(base, ok=True, duplicated=made, hand_size=len(player.hand))

    return {'name': 'duplicate_random_hand_unit', 'count': count, 'filter': raw,
            'spec': _spec_note(spec), 'run': run, 'requires_target': False,
            'assumption': POOL_ASSUMPTION + '；' + RNG_ASSUMPTION + '；' + DUP_ASSUMPTION}


# ── 模板 2：随机将总花费等同于指挥点槽数的 N 个<筛选>加入支援阵线 ──────────
_TOTAL_COST_RE = re.compile(_HEAD + r'随机将总花费等同于指挥点槽数的 *(?P<count>\d+) *个 *'
                            r'(?P<filter>[^，。；]{1,12}?)加入支援阵线' + _TAIL)


@pattern('random_add_units_by_total_cost')
def _random_add_units_by_total_cost(actions, side, text, card_id):
    """「随机将总花费等同于指挥点槽数的 N 个<筛选>加入支援阵线。」→ 子集和（sum(cost)==slots）。"""
    match = _TOTAL_COST_RE.match((text or '').strip())
    if match is None:
        return None
    count = int(match.group('count'))
    if count < 2 or count > 3:          # 组合枚举上限（本卡 N=3）；更大的 N 未给出依据 ⇒ 拒绝
        return None
    spec = _parse_pool_filter(match.group('filter'))
    if spec is None:
        return None
    raw = match.group('filter').strip()

    def run(actions_, side_, target=None, **_ignored):
        if not _has_context(actions_):
            return _no_context('缺少对局上下文，无法生成单位')
        gs = actions_.gs
        player = gs.players[side_]
        slots = int(getattr(player, 'slots', 0) or 0)
        groups = _values_of(gs.facts, spec, 'cost')
        patterns = _feasible_patterns(groups, count, slots)
        base = {'filter': raw, 'spec': _spec_note(spec), 'count': count, 'slots': slots,
                'pool_size': sum(len(ids) for ids in groups.values()),
                'patterns': len(patterns),
                'assumption': POOL_ASSUMPTION + '；' + RNG_ASSUMPTION + '；' + COST_ASSUMPTION}
        if not patterns:
            return dict(base, ok=False, placed=[],
                        reason='卡池里没有总花费等于 %d 的 %d 张「%s」（零改动）'
                               % (slots, count, raw))
        if player.free_slots(SUPPORT) < count:
            return dict(base, ok=False, placed=[], reason='支援阵线放不下 %d 个单位（零改动）' % count)
        rng = _rng(actions_)
        picked = _pick_cards(rng, groups, rng.choose(patterns))
        placed = []
        for card in picked:
            inst = gs.new_instance(card, side_, SUPPORT)
            slot = player.place(inst, SUPPORT)
            if slot is None:                                  # 预检后空位消失
                return dict(base, ok=False, placed=placed, reason='支援阵线在置入时已满')
            inst.deployed_turn = gs.turn                       # 召唤失调（同 take_deck_top_to_support）
            from actions import Mutation
            actions_.mutations.append(Mutation('random_add_units_by_total_cost', inst, by=side_,
                                               zone=SUPPORT, slot=slot))
            gs.log.append(('random_add_units_by_total_cost', side_, inst.inst, card, slot))
            placed.append({'card_id': card, 'cost': gs.facts.get(card)['cost'], 'inst': inst.inst,
                           'slot': slot})
        return dict(base, ok=True, placed=placed, total_cost=sum(row['cost'] for row in placed))

    return {'name': 'random_add_units_by_total_cost', 'count': count, 'filter': raw,
            'spec': _spec_note(spec), 'run': run, 'requires_target': False,
            'assumption': POOL_ASSUMPTION + '；' + RNG_ASSUMPTION + '；' + COST_ASSUMPTION}


# ── 模板 3：使前线所有敌方单位撤退，随机将 N 个攻击力之和为 M 的<筛选>加入前线 ──
_RETREAT_ADD_RE = re.compile(
    _HEAD + r'使前线所有敌方单位撤退 *[，,] *随机将 *(?P<count>\d+) *个攻击力之和为 *(?P<total>\d+) *的 *'
    r'(?P<filter>[^，。；]{1,12}?)加入前线' + _TAIL)


def _other(side):
    return 'opp' if side == 'self' else 'self'


def _retreatable(gs, inst):
    """该单位能否撤退（与 `actions.retreat` 的前置检查同口径）。"""
    if 'alpine' in gs.facts.effective_attributes(inst):
        return False
    import effects_restriction_conjunction as restrictions
    from actions import CANNOT_RETREAT
    return not restrictions.has_restriction(gs, inst, CANNOT_RETREAT)


@pattern('retreat_frontline_then_add_units_by_total_attack')
def _retreat_frontline_then_add(actions, side, text, card_id):
    """整句：「使前线所有敌方单位撤退，随机将 N 个攻击力之和为 M 的<筛选>加入前线。」"""
    match = _RETREAT_ADD_RE.match((text or '').strip())
    if match is None:
        return None
    count = int(match.group('count'))
    total = int(match.group('total'))
    if count < 2 or count > 3:
        return None
    spec = _parse_pool_filter(match.group('filter'))
    if spec is None:
        return None
    raw = match.group('filter').strip()

    def run(actions_, side_, target=None, **_ignored):
        if not _has_context(actions_):
            return _no_context('缺少对局上下文，无法结算')
        gs = actions_.gs
        player = gs.players[side_]
        opponent = _other(side_)
        groups = _values_of(gs.facts, spec, 'attack')
        patterns = _feasible_patterns(groups, count, total)
        enemies = [inst for inst in gs.players[opponent].frontline if inst is not None]
        base = {'filter': raw, 'spec': _spec_note(spec), 'count': count, 'total_attack': total,
                'pool_size': sum(len(ids) for ids in groups.values()), 'patterns': len(patterns),
                'frontline_enemies': [inst.inst for inst in enemies],
                'assumption': POOL_ASSUMPTION + '；' + RNG_ASSUMPTION + '；' + ATTACK_ASSUMPTION}
        if not patterns:
            return dict(base, ok=False, placed=[], retreated=[],
                        reason='卡池里没有攻击力之和为 %d 的 %d 张「%s」（零改动）' % (total, count, raw))
        blocked = [inst.inst for inst in enemies if not _retreatable(gs, inst)]
        if blocked:
            return dict(base, ok=False, placed=[], retreated=[], blocked=blocked,
                        reason='前线有无法撤退的敌方单位（山地／无法撤退）⇒ 整条拒绝零改动')
        if player.free_slots(FRONTLINE) < count:
            return dict(base, ok=False, placed=[], retreated=[],
                        reason='前线放不下 %d 个单位（零改动）' % count)
        free_index = next((index for index, cell in enumerate(player.frontline) if cell is None),
                          None)
        if free_index is None:
            return dict(base, ok=False, placed=[], retreated=[], reason='我方前线已满（零改动）')
        rng = _rng(actions_)
        picked = _pick_cards(rng, groups, rng.choose(patterns))
        retreated = []
        for inst in enemies:
            result = actions_.retreat(opponent, inst)
            retreated.append({'inst': inst.inst, 'card_id': inst.card_id,
                              'ok': bool(result.get('ok')), 'destination': result.get('destination')})
        claim_ok, why = gs.claim_frontline(side_, free_index)
        if not claim_ok:
            return dict(base, ok=True, placed=[], retreated=retreated, total_attack=0,
                        reason='前线上仍有敌方单位，无法加入（撤退后的占线判定）：%s' % why)
        placed = []
        for card in picked:
            inst = gs.new_instance(card, side_, FRONTLINE)
            slot = player.place(inst, FRONTLINE)
            if slot is None:
                return dict(base, ok=False, placed=placed, retreated=retreated,
                            reason='前线在置入时已满')
            inst.deployed_turn = gs.turn
            from actions import Mutation
            actions_.mutations.append(Mutation('retreat_frontline_then_add_units_by_total_attack',
                                               inst, by=side_, zone=FRONTLINE, slot=slot))
            gs.log.append(('retreat_frontline_then_add', side_, inst.inst, card, slot))
            placed.append({'card_id': card, 'attack': gs.facts.get(card)['attack'],
                           'inst': inst.inst, 'slot': slot})
        return dict(base, ok=True, placed=placed, retreated=retreated,
                    total_attack=sum(row['attack'] for row in placed))

    return {'name': 'retreat_frontline_then_add_units_by_total_attack', 'count': count,
            'total_attack': total, 'filter': raw, 'spec': _spec_note(spec), 'run': run,
            'requires_target': False,
            'assumption': POOL_ASSUMPTION + '；' + RNG_ASSUMPTION + '；' + ATTACK_ASSUMPTION}
