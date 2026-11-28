# -*- coding: utf-8 -*-
"""**抉择族第二批**（共享任务 task-25；轮 278）。

五张卡各一个入口，Lead 按名挂钩：

  | 卡号 | 牌文 | 入口 |
  | ---- | ---- | ---- |
  | `planned_attack` | 抉择：造成 2 点伤害并将 1 张“计划”加入手中 或 抽 1 张牌并将 1 张“爆破”加入手中。 | `run_planned_attack(actions, side, choice, target=None)` |
  | `rationing` | 抉择：使所有友方手牌失去协力 或 使友方总部获得 +4 防御力。 | `run_rationing(actions, side, choice)` |
  | `red_dawn` | 抉择：对 1 个单位和友方总部造成 3 点伤害 或 将 1 张“来自人民”加入手牌。 | `run_red_dawn(actions, side, choice, target=None)` |
  | `refit` | 抉择：抽 1 张喷火 或 使 1 个喷火获得闪击。 | `run_refit(actions, side, choice, target=None)` |
  | `naval_battle` | 抉择：消灭所有奇数花费 或 所有偶数花费的单位。 | `run_naval_battle(actions, side, choice)` |

## 既有口径复用（不改它们）

  · 「加入手牌」＝`develop_capture._develop_pool` 同口径：`facts.HAND_LIMIT` 上限检查 → `gs.new_instance(card_id,
    side, 'hand')` → `hand.append`；**手牌满则拒绝且零改动**（在动手前预检）；
  · 卡号按**卡名**从卡池查（`计划`→`plan`、`爆破`→`blast`、`来自人民`→`from_the_people`），模块级缓存；
  · 「喷火」＝`cost_aura_round3.is_spitfire(facts, card_id)`（卡名含「喷火」**且** `type=='fighter'`，
    自动排除「喷火坦克」`flammpanzer`），不另写词表；
  · 伤害：单位 `damage.damage_unit(actions, inst, amount, source=…)`／总部 `damage.damage_hq(actions, side,
    amount, source=…)`；消灭：`damage.destroy_unit(actions, inst, reason=…)`；
  · 「协力」＝`keywords.KEYWORD_NAMES['协力']` ⇒ `bond`；"失去协力"＝写 `removed_keywords`（与
    `reveal_covert.reveal` 移出 `covert` 同一机制，`effective_attributes` 会扣掉）。
  · `choice_family_round2` 的纪律同法：命中才动状态 + 写一行 `('choice_family_round3', …)`；
    非法 choice／缺条件 ⇒ `{'ok': False, 'reason': …}` 且**零改动**、不写 log。

## 性能纪律

本层**代码里绝不构造 `CardFacts()`**（测试用 ast 断言钉住）；卡名→卡号、印刷花费、是否喷火一律走模块级缓存
（`_CARD_ID_CACHE`／`_COST_CACHE`／`_SPITFIRE_CACHE`），避免热路径反复打开官方卡资料库。

## assumption（未核实）

  · `planned_attack` choice=0 的「造成 2 点伤害」目标可为**任意一方**的场上单位，也接受总部（传 `'self'`/`'opp'`
    或 `True`＝敌方总部）；`target=None` ⇒ 拒绝（不猜目标）；choice=1 的抽牌走 `actions.deck.draw`；
  · `rationing` choice=0 只动**手牌**（不动场上单位、不动卡组）；没有任何手牌带协力 ⇒ `affected=[]`、零改动、不写 log；
    choice=1 总部 +4 防御力复用既有 `hq_defense` 模板口径（含「双方总部无法获得防御力」静态拦截）；
  · `red_dawn` choice=0 是"对目标单位 **和** 友方总部各 3 点"（自伤是代价，友方总部真扣）；
    choice=1 加入「来自人民」；
  · `refit` choice=0 按卡组顺序取**第一张喷火**（找不到 ⇒ 拒绝，不抽顶牌兜底）；choice=1 目标缺省＝本方场上
    第一个喷火（按 `inst` 排序），非喷火目标 ⇒ 拒绝；
  · `naval_battle` 按**印刷 cost**（`facts.get(card_id)['cost']`）奇偶、**双方场上单位都算**；没有符合条件的单位
    ⇒ 拒绝且零改动；消灭走 `damage.destroy_unit`（死亡链由既有层处理）。
"""
import damage
import effect_lang as _effect_lang
import keywords
from cost_aura_round3 import is_spitfire
from facts import HAND, HAND_LIMIT, ON_BOARD, SUPPORT

CARDS = {
    'planned_attack': 'planned_attack',
    'rationing': 'rationing',
    'red_dawn': 'red_dawn',
    'refit': 'refit',
    'naval_battle': 'naval_battle',
}
CARD_PLANNED = CARDS['planned_attack']
CARD_RATIONING = CARDS['rationing']
CARD_RED_DAWN = CARDS['red_dawn']
CARD_REFIT = CARDS['refit']
CARD_NAVAL = CARDS['naval_battle']

NAME_PLAN = '计划'
NAME_BLAST = '爆破'
NAME_FROM_THE_PEOPLE = '来自人民'

LOG_KIND = 'choice_family_round3'
BOND = keywords.KEYWORD_NAMES['协力']            # 'bond'
BLITZ = keywords.KEYWORD_NAMES['闪击']            # 'blitz'
PLANNED_DAMAGE = 2
RED_DAWN_DAMAGE = 3
RATIONING_HQ_DEFENSE = 4
HAND_LIMIT_VALUE = int(HAND_LIMIT.value)

_CARD_ID_CACHE = {}        # name -> card_id | None
_COST_CACHE = {}           # card_id -> int | None
_SPITFIRE_CACHE = {}       # card_id -> bool

ASSUMPTION = ('「加入手牌」按 develop_capture 口径（HAND_LIMIT 预检、手牌满则整卡拒绝零改动）；卡名→卡号按卡池唯一名查并缓存；'
              '「喷火」＝cost_aura_round3.is_spitfire（fighter 且卡名含喷火，排除喷火坦克）；planned_attack choice=0 的 2 点'
              '伤害可打任意一方单位或总部（target=None 拒绝）、choice=1 走 Deck.draw；rationing choice=0 只动手牌、无协力则'
              '零改动不写 log、choice=1 复用 hq_defense（含静态拦截）；red_dawn choice=0＝目标单位＋友方总部各 3 点（自伤是'
              '代价）；refit choice=0 按卡组顺序取第一张喷火（无则拒绝）、choice=1 缺省取本方第一个喷火；naval_battle 按印刷'
              ' cost 奇偶、双方场上都算、无符合单位则拒绝；拒绝路径零改动且不写 log；不 play 牌；代码里零 CardFacts()')


# ── 小工具 ──────────────────────────────────────────────────────────────
def _gs(actions):
    return getattr(actions, 'gs', None)


def _fail(reason, **extra):
    payload = {'ok': False, 'reason': reason}
    payload.update(extra)
    return payload


def _log(gs, card_id, event, **detail):
    if gs is None:
        return
    parts = [card_id, event]
    for key in sorted(detail):
        parts.append('%s=%s' % (key, detail[key]))
    gs.log.append(tuple([LOG_KIND] + parts))


def on_board(gs, inst):
    """该实例**此刻真在场上**（不只信 `inst.zone`；`Player.remove_from_board` 只清格位）。"""
    if inst is None or gs is None:
        return False
    owner = getattr(inst, 'owner', None)
    zone = getattr(inst, 'zone', None)
    if owner is None or zone not in ON_BOARD:
        return False
    player = gs.players.get(owner)
    if player is None:
        return False
    return inst in player.lane(zone)


def card_id_by_name(facts, name):
    """按**卡名**取卡池唯一卡号（模块级缓存；不构造 `CardFacts`；判不出返回 None，不猜）。"""
    if name in _CARD_ID_CACHE:
        return _CARD_ID_CACHE[name]
    found = None
    for card_id, raw in facts.catalog.cards.items():
        if (raw.get('name') or '') == name:
            found = card_id
            break
    _CARD_ID_CACHE[name] = found
    return found


def printed_cost(facts, card_id):
    """印刷花费（模块级缓存；`cost` 不是整数 ⇒ None）。"""
    if card_id in _COST_CACHE:
        return _COST_CACHE[card_id]
    try:
        cost = facts.get(card_id).get('cost')
    except Exception:                                        # noqa: BLE001
        cost = None
    value = cost if type(cost) is int else None
    _COST_CACHE[card_id] = value
    return value


def is_spitfire_card(facts, card_id):
    """「喷火」判定（复用 `cost_aura_round3.is_spitfire`，带模块级缓存）。"""
    if card_id in _SPITFIRE_CACHE:
        return _SPITFIRE_CACHE[card_id]
    value = bool(is_spitfire(facts, card_id))
    _SPITFIRE_CACHE[card_id] = value
    return value


def _hand_room(gs, side):
    return len(gs.players[side].hand) < HAND_LIMIT_VALUE


def _add_to_hand(gs, side, card_id):
    """「加入手牌」（develop_capture 口径）：返回实例；调用方负责预检手牌空间。"""
    inst = gs.new_instance(card_id, side, HAND)
    gs.players[side].hand.append(inst)
    return inst


def _draw(actions, side, count=1):
    gs = actions.gs
    deck = getattr(actions, 'deck', None)
    if deck is not None and hasattr(deck, 'draw'):
        return deck.draw(side, count, actions=actions)
    player = gs.players[side]
    drawn = []
    for _ in range(count):
        if not player.deck:
            break
        card = player.deck.pop(0)
        card.zone = HAND
        player.hand.append(card)
        drawn.append(getattr(card, 'inst', None))
    return {'side': side, 'drawn': drawn}


def _take_from_deck(actions, side, predicate):
    """按卡组顺序取第一张满足 `predicate(inst)` 的牌进手牌；找不到 ⇒ None（不抽顶牌兜底）。"""
    gs = actions.gs
    player = gs.players[side]
    for inst in list(player.deck):
        if not predicate(inst):
            continue
        player.deck.remove(inst)
        if len(player.hand) >= HAND_LIMIT_VALUE:
            player.discard.append(inst)
            inst.move_to('discard')
            return {'ok': True, 'drawn': [], 'card_id': inst.card_id,
                    'inst': getattr(inst, 'inst', None), 'to': 'discard',
                    'skipped': 'hand_full'}
        player.hand.append(inst)
        inst.move_to(HAND)
        return {'ok': True, 'drawn': [getattr(inst, 'inst', None)],
                'card_id': inst.card_id, 'inst': getattr(inst, 'inst', None),
                'to': 'hand'}
    return None


def _units_on_board(gs):
    out = []
    for side in ('self', 'opp'):
        player = gs.players.get(side)
        if player is None:
            continue
        for unit in player.units_on_board():
            if unit is not None:
                out.append((side, unit))
    return out


def _unit_target(actions, side, target, reason_prefix='target'):
    """校验"目标单位"：必须真在场上。返回 `(inst, None)` 或 `(None, 错误回执)`。"""
    gs = actions.gs
    if target is None:
        return None, _fail('%s_missing' % reason_prefix)
    if not hasattr(target, 'card_id'):
        return None, _fail('%s_not_unit_or_hq' % reason_prefix,
                           actual=type(target).__name__)
    if not on_board(gs, target):
        return None, _fail('%s_not_on_board' % reason_prefix)
    return target, None


def _hq_side(actions, side, target):
    """把 target 解析成"总部归谁"：`True`＝敌方总部、`'self'`/`'opp'`＝对应方；否则 None。"""
    if target is True:
        return 'opp' if side == 'self' else 'self'
    if isinstance(target, str) and target in ('self', 'opp'):
        return target
    return None


# ── 1. planned_attack ───────────────────────────────────────────────────
def run_planned_attack(actions, side, choice, target=None):
    """`planned_attack`：choice=0 造成 2 伤并加入「计划」；choice=1 抽 1 张并加入「爆破」。"""
    gs = _gs(actions)
    if gs is None or side not in gs.players:
        return _fail('invalid_side_or_state')
    if choice not in (0, 1):
        return _fail('invalid_choice', choice=choice)
    if not _hand_room(gs, side):
        return _fail('hand_full', hand=len(gs.players[side].hand))
    if choice == 0:
        if target is None:
            return _fail('target_missing')
        hq_side = _hq_side(actions, side, target)
        if hq_side is not None:
            dealt = damage.damage_hq(actions, hq_side, PLANNED_DAMAGE,
                                     source=CARD_PLANNED)
            kind = 'hq'
        else:
            unit, failure = _unit_target(actions, side, target)
            if failure is not None:
                return failure
            dealt = damage.damage_unit(actions, unit, PLANNED_DAMAGE,
                                       source=CARD_PLANNED)
            kind = 'unit'
        card_id = card_id_by_name(gs.facts, NAME_PLAN)
        if card_id is None:
            return _fail('missing_card', name=NAME_PLAN)
        added = _add_to_hand(gs, side, card_id)
        _log(gs, CARD_PLANNED, 'planned_attack', side=side, choice=0, damage=dealt,
             target_kind=kind, added=card_id, inst=added.inst)
        return {'ok': True, 'card_id': CARD_PLANNED, 'side': side, 'choice': 0,
                'damage': dealt, 'target_kind': kind, 'added': card_id,
                'inst': getattr(added, 'inst', None), 'hand': len(gs.players[side].hand),
                'assumption': ASSUMPTION}
    drawn = _draw(actions, side, 1)
    card_id = card_id_by_name(gs.facts, NAME_BLAST)
    if card_id is None:
        return _fail('missing_card', name=NAME_BLAST)
    added = _add_to_hand(gs, side, card_id)
    _log(gs, CARD_PLANNED, 'planned_attack', side=side, choice=1,
         drawn=len(drawn.get('drawn') or []), added=card_id, inst=added.inst)
    return {'ok': True, 'card_id': CARD_PLANNED, 'side': side, 'choice': 1,
            'drawn': drawn.get('drawn') or [], 'drew': len(drawn.get('drawn') or []),
            'added': card_id, 'inst': getattr(added, 'inst', None),
            'hand': len(gs.players[side].hand), 'assumption': ASSUMPTION}


# ── 2. rationing ────────────────────────────────────────────────────────
def run_rationing(actions, side, choice):
    """`rationing`：choice=0 所有友方手牌失去协力；choice=1 友方总部 +4 防御力。"""
    gs = _gs(actions)
    if gs is None or side not in gs.players:
        return _fail('invalid_side_or_state')
    if choice not in (0, 1):
        return _fail('invalid_choice', choice=choice)
    player = gs.players[side]
    if choice == 0:
        affected = []
        for inst in player.hand:
            if BOND not in gs.facts.effective_attributes(inst):
                continue
            removed = getattr(inst, 'removed_keywords', None)
            if removed is None:
                removed = set()
                inst.removed_keywords = removed
            removed.add(BOND)
            affected.append({'inst': getattr(inst, 'inst', None),
                             'card_id': inst.card_id})
        if not affected:
            return {'ok': True, 'card_id': CARD_RATIONING, 'side': side, 'choice': 0,
                    'affected': [], 'skipped': 'no_bond_in_hand',
                    'assumption': ASSUMPTION}
        _log(gs, CARD_RATIONING, 'rationing', side=side, choice=0,
             affected=[row['inst'] for row in affected])
        return {'ok': True, 'card_id': CARD_RATIONING, 'side': side, 'choice': 0,
                'affected': affected, 'count': len(affected),
                'assumption': ASSUMPTION}
    hq_before = player.hq
    compiled = _effect_lang.compile_effect('使友方总部获得 +4 防御力。')
    if compiled is None or not compiled.get('run'):
        return _fail('uncompiled_hq_reference', clause='使友方总部获得 +4 防御力。')
    hq_result = compiled['run'](actions, side)
    _log(gs, CARD_RATIONING, 'rationing', side=side, choice=1,
         hq=player.hq, hq_ok=bool(hq_result.get('ok', True)))
    return {'ok': True, 'card_id': CARD_RATIONING, 'side': side, 'choice': 1,
            'hq': player.hq, 'hq_delta': player.hq - hq_before,
            'hq_result': hq_result, 'assumption': ASSUMPTION}


# ── 3. red_dawn ─────────────────────────────────────────────────────────
def run_red_dawn(actions, side, choice, target=None):
    """`red_dawn`：choice=0 对 1 个单位与友方总部各 3 伤；choice=1 加入「来自人民」。"""
    gs = _gs(actions)
    if gs is None or side not in gs.players:
        return _fail('invalid_side_or_state')
    if choice not in (0, 1):
        return _fail('invalid_choice', choice=choice)
    if choice == 0:
        unit, failure = _unit_target(actions, side, target)
        if failure is not None:
            return failure
        hq_side = side                          # 牌文：**友方**总部也受 3 点（自伤是代价）
        player = gs.players[side]
        hq_before = player.hq
        unit_damage = damage.damage_unit(actions, unit, RED_DAWN_DAMAGE,
                                         source=CARD_RED_DAWN)
        hq_damage = damage.damage_hq(actions, hq_side, RED_DAWN_DAMAGE,
                                     source=CARD_RED_DAWN)
        _log(gs, CARD_RED_DAWN, 'red_dawn', side=side, choice=0, unit=unit.inst,
             unit_damage=unit_damage, hq_damage=hq_damage, hq=player.hq)
        return {'ok': True, 'card_id': CARD_RED_DAWN, 'side': side, 'choice': 0,
                'unit': unit.inst, 'unit_damage': unit_damage,
                'hq_damage': hq_damage, 'hq_before': hq_before, 'hq': player.hq,
                'assumption': ASSUMPTION}
    if not _hand_room(gs, side):
        return _fail('hand_full', hand=len(gs.players[side].hand))
    card_id = card_id_by_name(gs.facts, NAME_FROM_THE_PEOPLE)
    if card_id is None:
        return _fail('missing_card', name=NAME_FROM_THE_PEOPLE)
    added = _add_to_hand(gs, side, card_id)
    _log(gs, CARD_RED_DAWN, 'red_dawn', side=side, choice=1, added=card_id,
         inst=added.inst)
    return {'ok': True, 'card_id': CARD_RED_DAWN, 'side': side, 'choice': 1,
            'added': card_id, 'inst': getattr(added, 'inst', None),
            'hand': len(gs.players[side].hand), 'assumption': ASSUMPTION}


# ── 4. refit ────────────────────────────────────────────────────────────
def run_refit(actions, side, choice, target=None):
    """`refit`：choice=0 抽 1 张喷火；choice=1 使 1 个喷火获得闪击。"""
    gs = _gs(actions)
    if gs is None or side not in gs.players:
        return _fail('invalid_side_or_state')
    if choice not in (0, 1):
        return _fail('invalid_choice', choice=choice)
    if choice == 0:
        taken = _take_from_deck(
            actions, side,
            lambda inst: is_spitfire_card(gs.facts, inst.card_id))
        if taken is None:
            return _fail('no_spitfire_in_deck')
        _log(gs, CARD_REFIT, 'refit', side=side, choice=0, drawn_card=taken['card_id'],
             inst=taken['inst'], to=taken['to'])
        return {'ok': True, 'card_id': CARD_REFIT, 'side': side, 'choice': 0,
                'drawn': taken['drawn'], 'card': taken['card_id'], 'to': taken['to'],
                'skipped': taken.get('skipped'), 'assumption': ASSUMPTION}
    if target is None:
        candidates = sorted((unit for _owner, unit in _units_on_board(gs)
                             if unit.owner == side
                             and getattr(unit, 'zone', None) in ON_BOARD
                             and is_spitfire_card(gs.facts, unit.card_id)),
                            key=lambda item: item.inst)
        if not candidates:
            return _fail('no_spitfire_on_board')
        target = candidates[0]
    else:
        if getattr(target, 'owner', None) != side:
            return _fail('target_not_friendly', owner=getattr(target, 'owner', None))
        if not on_board(gs, target):
            return _fail('target_not_on_board')
        if not is_spitfire_card(gs.facts, target.card_id):
            return _fail('target_not_spitfire', card_id=getattr(target, 'card_id', None))
    target.granted_keywords.add(BLITZ)
    _log(gs, CARD_REFIT, 'refit', side=side, choice=1, unit=target.inst,
         keyword=BLITZ)
    return {'ok': True, 'card_id': CARD_REFIT, 'side': side, 'choice': 1,
            'unit': target.inst, 'keyword': BLITZ, 'assumption': ASSUMPTION}


# ── 5. naval_battle ─────────────────────────────────────────────────────
def run_naval_battle(actions, side, choice):
    """`naval_battle`：choice=0 消灭所有**奇数**花费单位；choice=1 消灭所有**偶数**花费单位（双方场上）。"""
    gs = _gs(actions)
    if gs is None or side not in gs.players:
        return _fail('invalid_side_or_state')
    if choice not in (0, 1):
        return _fail('invalid_choice', choice=choice)
    want_odd = choice == 0
    victims = []
    for owner, unit in _units_on_board(gs):
        cost = printed_cost(gs.facts, unit.card_id)
        if cost is None:
            continue
        if (cost % 2 == 1) == want_odd:
            victims.append((owner, unit))
    if not victims:
        return _fail('no_matching_units', parity='odd' if want_odd else 'even')
    destroyed = []
    for owner, unit in victims:
        inst_id = getattr(unit, 'inst', None)
        card_id = getattr(unit, 'card_id', None)
        damage.destroy_unit(actions, unit, reason=CARD_NAVAL)
        destroyed.append({'owner': owner, 'inst': inst_id, 'card_id': card_id})
    _log(gs, CARD_NAVAL, 'naval_battle', side=side, choice=choice,
         parity='odd' if want_odd else 'even', destroyed=[row['inst'] for row in destroyed])
    return {'ok': True, 'card_id': CARD_NAVAL, 'side': side, 'choice': choice,
            'parity': 'odd' if want_odd else 'even', 'destroyed': destroyed,
            'count': len(destroyed), 'assumption': ASSUMPTION}
