# -*- coding: utf-8 -*-
"""**编译模板批次 4：亡计／授予族**（共享任务 task-42；轮 284）。

为**编译尺**补 10 张卡的模板（`@pattern` 由 `effect_registry.discover()` 自动注册）。
本层只负责"牌文 → 可执行计划"的**认领**与一个合理的 `run`；生产点（部署/亡计/被弃/被指向）
由 Lead 接，本层**不 play 牌**。

## 模板与匹配口径

| 模板名 | 卡 | 匹配（窄） |
| ------ | -- | ---------- |
| `death_grant_royal_marine` | `40_royal_marine` | 整卡逐字（含字面 `\\r\\n`） |
| `death_grant_t3476d` | `t3476d` | 整句逐字 |
| `death_grant_kokuras_sword` | `kokuras_sword` | 整句逐字 |
| `death_grant_jungle_warfare` | `jungle_warfare` | **剥离授予引文后**的残留句（`strip_granted_abilities` 的产物） |
| `death_grant_persian_corridor` | `persian_corridor` | 同上（残留＝「…获得：」） |
| `death_grant_victory_garden` | `victory_garden` | 同上 |
| `death_grant_way_of_subjects` | `way_of_subjects` | 同上（残留含「获得协力，且：」） |
| `death_grant_second_front` | `second_front` | 「移除 1 个德国陆军。…将其返回并复制。」（中间触发从句用 `.*` 容忍掩码 〇） |
| `death_grant_g4m1_betty` | `g4m1_betty` | 「…，改为加入支援阵线。部署：随机弃 1 张牌。」（前导时-clause 用 `[^。]*` 容忍） |
| `death_grant_75th_rifle_regiment` | `75th_rifle_regiment` | 「…，将 1 个复制加入友方总部相邻处。」（同上） |

`_matches` 会**分别**用原文与 `mask_trigger_clauses` 后的掩码文调模板，所以每条的 `re.search` 都只锚
**掩不掉的效果体**（触发/条件从句位置用 `.*`／`[^。]*` 吸收掩码 〇）。

## run 的口径

  · 一律 `run(actions_, side_, target=None, **_ignored)` → `{'ok': True/False, …}`；缺条件/缺目标 ⇒ `ok False`；
  · 可复用既有原语：`effect_lang._bounce`（返回卡组顶）、`damage.destroy_unit`、`gs.granted_deathrattles`
    （**既有**被授予亡计的存储与执行口——`death_rules.resolve_death` 会 pop 执行）、`player.free_slots/place`；
  · 未建模的复杂语义（"获得此效果"的继承、亡计翻倍/触发所有友方亡计）**如实写进回执**
    （`not_modeled` 字段），不假装已实现；
  · 性能：run 里用 `actions.gs.facts`，**不构造 `CardFacts()`**。

## assumption（未核实）

  · 四条授予模板匹配的是 `strip_granted_abilities` 之后的**残留句**（原文的引号能力已被既有授予通道
    剥走并在别处挂载）；因此本层 run 额外把"引号内能力"写进 `gs.granted_deathrattles`，供
    `death_rules.resolve_death` 执行——两条通道**不要同时启用**（否则同一条亡计会执行两次）；
  · `kokuras_sword`「使其获得此效果」＝亡计继承，本层**只加单位、不复制亡计**（如实标 `not_modeled`）；
  · `way_of_subjects`「使用时，使友方总部获得 +1 防御力」的"使用时"被动没有既定消费点 ⇒ 记在
    `granted_passives` 并标 `not_modeled`；
  · `second_front` 的"下个敌方回合结束时返回并复制"只登记在 `gs` 账本（Lead 需在回合结束读取）；
  · `g4m1_betty` 的「被弃掉时，改为加入支援阵线」按"目标（被弃实例）放入支援阵线"实现；
    「部署：随机弃 1 张牌」在 run 里作为第二部分顺手做（手牌空则跳过）。
"""
import re

import damage
import effect_lang as _effect_lang
from effect_registry import pattern
from facts import FRONTLINE, HAND, HAND_LIMIT, SUPPORT

LOG_KIND = 'death_grant_compile'
LEDGER_KEY = 'death_grant_compile_ledger'
HAND_LIMIT_VALUE = int(HAND_LIMIT.value)
UNIT_TYPES = ('infantry', 'tank', 'artillery', 'fighter', 'bomber')
JAPAN = 'Japan'
USA = 'USA'

ASSUMPTION = ('本层只做"牌文→计划"认领；生产点由 Lead 接。四条授予模板匹配的是 strip_granted_abilities 之后的'
              '残留句（引号能力已被既有授予通道剥走），本层 run 会把引文写进 gs.granted_deathrattles 供 '
              'death_rules.resolve_death 执行——两条通道不要同时启用；kokuras_sword 的"获得此效果"、'
              'way_of_subjects 的"使用时"被动、second_front 的延迟返回、jungle_warfare 的"触发其亡计"均如实标 '
              'not_modeled；run 里不构造 CardFacts；不 play 牌')


# ── 小工具 ──────────────────────────────────────────────────────────────
def _gs(actions):
    return getattr(actions, 'gs', None)


def _fail(reason, **extra):
    payload = {'ok': False, 'reason': reason}
    payload.update(extra)
    return payload


def _log(gs, template, *row):
    if gs is None:
        return
    gs.log.append(tuple([LOG_KIND, template] + list(row)))


def _on_board(gs, inst):
    if inst is None or gs is None:
        return False
    owner = getattr(inst, 'owner', None)
    zone = getattr(inst, 'zone', None)
    if owner is None or zone not in (SUPPORT, FRONTLINE):
        return False
    player = gs.players.get(owner)
    if player is None:
        return False
    return inst in player.lane(zone)


def _granted_deathrattles(gs):
    store = getattr(gs, 'granted_deathrattles', None)
    if store is None:
        store = {}
        gs.granted_deathrattles = store
    return store


def _grant_deathrattle(gs, inst, inner):
    """把「亡计：<inner>」挂到实例上（既有存储：`gs.granted_deathrattles[inst_id]`）。"""
    store = _granted_deathrattles(gs)
    store.setdefault(getattr(inst, 'inst', None), []).append(
        {'inner': inner, 'source': LOG_KIND, 'text': '亡计：%s' % inner})
    return inner


def _card_name(gs, card_id):
    try:
        return gs.facts.get(card_id).get('name') or ''
    except Exception:                                        # noqa: BLE001
        return ''


def _unit_type(gs, card_id):
    try:
        return gs.facts.get(card_id).get('type')
    except Exception:                                        # noqa: BLE001
        return None


def _faction(gs, card_id):
    try:
        return gs.facts.get(card_id).get('faction')
    except Exception:                                        # noqa: BLE001
        return None


def _draw_specific(actions, side, predicate):
    """从卡组按顺序取第一张满足 predicate 的牌进手牌（手牌满 ⇒ 拒绝）。口径同 `draw_unit`。"""
    gs = actions.gs
    player = gs.players[side]
    if len(player.hand) >= HAND_LIMIT_VALUE:
        return _fail('hand_full')
    for inst in list(player.deck):
        if not predicate(inst):
            continue
        player.deck.remove(inst)
        player.hand.append(inst)
        inst.move_to(HAND)
        return {'ok': True, 'inst': inst, 'card_id': inst.card_id}
    return None


def _add_unit_to(actions, side, card_id, zone=SUPPORT):
    gs = actions.gs
    player = gs.players[side]
    if player.free_slots(zone) <= 0:
        return _fail('lane_full', zone=zone, card_id=card_id)
    inst = gs.new_instance(card_id, side, zone)
    slot = player.place(inst, zone)
    if slot is None:
        return _fail('place_failed', zone=zone)
    inst.deployed_turn = getattr(gs, 'turn', 0)
    return {'ok': True, 'inst': inst, 'slot': slot, 'zone': zone}


# ── 1. 40_royal_marine ──────────────────────────────────────────────────
ROYAL_MARINE_RE = re.compile(
    r'^部署：与 1 个敌方单位战斗。.*亡计：若本单位不是海军，返回卡组顶并算作是海军。?$', re.S)


@pattern('death_grant_royal_marine')
def _royal_marine(actions, side, text, card_id):
    if ROYAL_MARINE_RE.search((text or '').strip()) is None:
        return None

    def run(actions_, side_, target=None, **_ignored):
        gs = actions_.gs
        if target is None:
            return _fail('missing_target')
        if getattr(target, 'card_id', None) != '40_royal_marine':
            return _fail('wrong_card', actual=getattr(target, 'card_id', None))
        import naval_rules
        if naval_rules.is_naval_card(gs.facts, target.card_id):
            return {'ok': True, 'skipped': 'already_naval'}
        player = gs.players[getattr(target, 'owner', side_)]
        if _on_board(gs, target):
            bounce = _effect_lang._bounce(actions_, target, 'deck')
            if not bounce.get('ok'):
                return _fail('bounce_failed', detail=bounce.get('reason'))
        else:
            if target in player.discard:
                player.discard.remove(target)
            player.deck.insert(0, target)
            target.move_to('deck')
        target.granted_keywords.add('naval')
        _log(gs, 'death_grant_royal_marine', side_, getattr(target, 'inst', None))
        return {'ok': True, 'returned_to': 'deck_top', 'naval': True,
                'inst': getattr(target, 'inst', None)}

    return {'name': 'death_grant_royal_marine', 'run': run, 'requires_target': True,
            'assumption': ASSUMPTION}


# ── 2. t3476d ───────────────────────────────────────────────────────────
T3476D_RE = re.compile(r'^亡计：抽 1 张 T-34，使其获得 -2 花费。?$')


@pattern('death_grant_t3476d')
def _t3476d(actions, side, text, card_id):
    if T3476D_RE.search((text or '').strip()) is None:
        return None

    def run(actions_, side_, target=None, **_ignored):
        gs = actions_.gs
        taken = _draw_specific(actions_, side_,
                               lambda inst: 'T-34' in _card_name(gs, inst.card_id))
        if taken is None:
            return _fail('no_t34_in_deck')
        if not taken.get('ok'):
            return taken
        taken['inst'].cost_delta -= 2
        _log(gs, 'death_grant_t3476d', side_, taken['inst'].inst,
             taken['inst'].card_id, taken['inst'].cost_delta)
        return {'ok': True, 'drawn': taken['inst'].card_id,
                'inst': taken['inst'].inst, 'cost_delta': taken['inst'].cost_delta}

    return {'name': 'death_grant_t3476d', 'run': run, 'assumption': ASSUMPTION}


# ── 3. kokuras_sword ────────────────────────────────────────────────────
KOKURAS_RE = re.compile(r'^亡计：若是敌方回合，随机将 1 个日本陆军加入支援阵线，使其获得此效果。?$')


@pattern('death_grant_kokuras_sword')
def _kokuras_sword(actions, side, text, card_id):
    if KOKURAS_RE.search((text or '').strip()) is None:
        return None

    def run(actions_, side_, target=None, **_ignored):
        gs = actions_.gs
        if getattr(gs, 'active', None) == side_:
            return {'ok': True, 'skipped': 'not_enemy_turn'}
        pool = sorted(card_id for card_id in gs.facts.catalog.cards
                      if _faction(gs, card_id) == JAPAN
                      and _unit_type(gs, card_id) in ('infantry', 'artillery', 'tank'))
        if not pool:
            return _fail('no_japanese_ground_pool')
        import random_ops
        picked = random_ops.effect_rng(actions_).choose(pool)
        placed = _add_unit_to(actions_, side_, picked, SUPPORT)
        if not placed.get('ok'):
            return placed
        _log(gs, 'death_grant_kokuras_sword', side_, placed['inst'].inst, picked)
        return {'ok': True, 'added': picked, 'inst': placed['inst'].inst,
                'not_modeled': ['获得此效果（亡计继承）']}

    return {'name': 'death_grant_kokuras_sword', 'run': run, 'assumption': ASSUMPTION}


# ── 4~7. 四条「授予」：匹配 strip_granted_abilities 之后的残留句 ──────────
JUNGLE_RE = re.compile(r'^使 1 个单位获得：触发其亡计。?$')
JUNGLE_ABILITY = '亡计：随机对 1 个敌方目标造成 2 点伤害。'


@pattern('death_grant_jungle_warfare')
def _jungle_warfare(actions, side, text, card_id):
    if JUNGLE_RE.search((text or '').strip()) is None:
        return None

    def run(actions_, side_, target=None, **_ignored):
        gs = actions_.gs
        if target is None:
            return _fail('missing_target')
        if not _on_board(gs, target):
            return _fail('target_not_on_board')
        inner = JUNGLE_ABILITY[len('亡计：'):]
        granted = _grant_deathrattle(gs, target, inner)
        _log(gs, 'death_grant_jungle_warfare', side_, getattr(target, 'inst', None), granted)
        return {'ok': True, 'inst': getattr(target, 'inst', None), 'granted': granted,
                'not_modeled': ['触发其亡计（立即触发需 Lead 派发）']}

    return {'name': 'death_grant_jungle_warfare', 'run': run, 'requires_target': True,
            'assumption': ASSUMPTION}


PERSIAN_RE = re.compile(r'^使 1 个友方英国或美国单位获得：$')
PERSIAN_ABILITY = '亡计：触发所有友方苏联单位的亡计。'


@pattern('death_grant_persian_corridor')
def _persian_corridor(actions, side, text, card_id):
    if PERSIAN_RE.search((text or '').strip()) is None:
        return None

    def run(actions_, side_, target=None, **_ignored):
        gs = actions_.gs
        if target is None:
            return _fail('missing_target')
        if getattr(target, 'owner', None) != side_ or not _on_board(gs, target):
            return _fail('target_not_friendly_on_board')
        granted = _grant_deathrattle(gs, target, PERSIAN_ABILITY[len('亡计：'):])
        _log(gs, 'death_grant_persian_corridor', side_, getattr(target, 'inst', None), granted)
        return {'ok': True, 'inst': getattr(target, 'inst', None), 'granted': granted,
                'not_modeled': ['触发所有友方苏联单位的亡计']}

    return {'name': 'death_grant_persian_corridor', 'run': run, 'requires_target': True,
            'assumption': ASSUMPTION}


VICTORY_RE = re.compile(r'^使卡组中的所有美国单位获得：$')
VICTORY_ABILITY = '亡计：使卡组顶的单位获得 +1+1。'


@pattern('death_grant_victory_garden')
def _victory_garden(actions, side, text, card_id):
    if VICTORY_RE.search((text or '').strip()) is None:
        return None

    def run(actions_, side_, target=None, **_ignored):
        gs = actions_.gs
        player = gs.players[side_]
        inner = VICTORY_ABILITY[len('亡计：'):]
        touched = []
        for inst in player.deck:
            if _faction(gs, inst.card_id) != USA:
                continue
            if _unit_type(gs, inst.card_id) not in UNIT_TYPES:
                continue
            _grant_deathrattle(gs, inst, inner)
            touched.append(getattr(inst, 'inst', None))
        _log(gs, 'death_grant_victory_garden', side_, len(touched))
        return {'ok': True, 'count': len(touched), 'granted': inner,
                'units': touched,
                'not_modeled': [] if touched else ['卡组里没有美国单位']}

    return {'name': 'death_grant_victory_garden', 'run': run, 'assumption': ASSUMPTION}


WAY_RE = re.compile(r'^使卡组中的所有日本牌获得协力，且：$')
WAY_PASSIVE = '使用时，使友方总部获得 +1 防御力。'


@pattern('death_grant_way_of_subjects')
def _way_of_subjects(actions, side, text, card_id):
    if WAY_RE.search((text or '').strip()) is None:
        return None

    def run(actions_, side_, target=None, **_ignored):
        gs = actions_.gs
        player = gs.players[side_]
        touched = []
        for inst in player.deck:
            if _faction(gs, inst.card_id) != JAPAN:
                continue
            keywords = getattr(inst, 'granted_keywords', None)
            if keywords is None:
                keywords = set()
                inst.granted_keywords = keywords
            keywords.add('bond')
            passives = getattr(inst, 'granted_passives', None)
            if passives is None:
                passives = []
                inst.granted_passives = passives
            passives.append(WAY_PASSIVE)
            touched.append(getattr(inst, 'inst', None))
        _log(gs, 'death_grant_way_of_subjects', side_, len(touched))
        return {'ok': True, 'count': len(touched), 'units': touched,
                'bond': True, 'passive': WAY_PASSIVE,
                'not_modeled': ['「使用时」被动的消费点']}

    return {'name': 'death_grant_way_of_subjects', 'run': run, 'assumption': ASSUMPTION}


# ── 8. second_front ─────────────────────────────────────────────────────
SECOND_FRONT_RE = re.compile(r'^移除 1 个德国陆军。.*将其返回并复制。?$', re.S)


@pattern('death_grant_second_front')
def _second_front(actions, side, text, card_id):
    if SECOND_FRONT_RE.search((text or '').strip()) is None:
        return None

    def run(actions_, side_, target=None, **_ignored):
        gs = actions_.gs
        if target is None:
            return _fail('missing_target')
        if not _on_board(gs, target):
            return _fail('target_not_on_board')
        if _faction(gs, target.card_id) != 'Germany':
            return _fail('target_not_german', card_id=target.card_id)
        card_before = target.card_id
        damage.destroy_unit(actions_, target, reason='second_front')
        ledger = getattr(gs, LEDGER_KEY, None)
        if ledger is None:
            ledger = []
            gs.__setattr__(LEDGER_KEY, ledger)
        ledger.append({'card_id': card_before, 'side': side_, 'turn': getattr(gs, 'turn', 0)})
        _log(gs, 'death_grant_second_front', side_, card_before, getattr(gs, 'turn', 0))
        return {'ok': True, 'removed': card_before, 'scheduled': 'next_enemy_turn_end',
                'not_modeled': ['下个敌方回合结束时返回并复制（已登记，需 Lead 读取账本）']}

    return {'name': 'death_grant_second_front', 'run': run, 'requires_target': True,
            'assumption': ASSUMPTION}


# ── 9. g4m1_betty ───────────────────────────────────────────────────────
BETTY_RE = re.compile(r'^[^。]*，改为加入支援阵线。部署：随机弃 1 张牌。?$', re.S)


@pattern('death_grant_g4m1_betty')
def _g4m1_betty(actions, side, text, card_id):
    if BETTY_RE.search((text or '').strip()) is None:
        return None

    def run(actions_, side_, target=None, **_ignored):
        gs = actions_.gs
        placed = None
        if target is not None:
            player = gs.players[getattr(target, 'owner', side_)]
            if player.free_slots(SUPPORT) <= 0:
                return _fail('support_full')
            if getattr(target, 'zone', None) in (SUPPORT, FRONTLINE):
                bounce = _effect_lang._bounce(actions_, target, 'hand')
                if not bounce.get('ok'):
                    return _fail('bounce_failed', detail=bounce.get('reason'))
                player = gs.players[getattr(target, 'owner', side_)]
                if target in player.hand:
                    player.hand.remove(target)
            slot = player.place(target, SUPPORT)
            if slot is None:
                return _fail('place_failed')
            target.move_to(SUPPORT)
            target.deployed_turn = getattr(gs, 'turn', 0)
            placed = {'inst': getattr(target, 'inst', None), 'slot': slot}
        discarded = None
        player = gs.players[side_]
        if player.hand:
            import random_ops
            victim = random_ops.effect_rng(actions_).choose(list(player.hand))
            player.hand.remove(victim)
            victim.move_to('discard')
            player.discard.append(victim)
            discarded = getattr(victim, 'inst', None)
        _log(gs, 'death_grant_g4m1_betty', side_, placed, discarded)
        return {'ok': True, 'placed': placed, 'discarded': discarded,
                'not_modeled': [] if target is not None else ['没有目标实例可加入支援阵线']}

    return {'name': 'death_grant_g4m1_betty', 'run': run, 'assumption': ASSUMPTION}


# ── 10. 75th_rifle_regiment ─────────────────────────────────────────────
RIFLE75_RE = re.compile(r'^[^。]*，将 1 个复制加入友方总部相邻处。?$', re.S)


@pattern('death_grant_75th_rifle_regiment')
def _rifle75(actions, side, text, card_id):
    if RIFLE75_RE.search((text or '').strip()) is None:
        return None

    def run(actions_, side_, target=None, **_ignored):
        gs = actions_.gs
        source = target if getattr(target, 'card_id', None) == '75th_rifle_regiment' else None
        player = gs.players[side_]
        if player.free_slots(SUPPORT) <= 0:
            return _fail('support_full')
        copy_card = getattr(source, 'card_id', None) or '75th_rifle_regiment'
        slot = player.place(gs.new_instance(copy_card, side_, SUPPORT), SUPPORT)
        if slot is None:
            return _fail('place_failed')
        created = player.support[slot]
        created.deployed_turn = getattr(gs, 'turn', 0)
        _log(gs, 'death_grant_75th_rifle_regiment', side_, created.inst, slot)
        return {'ok': True, 'copy': copy_card, 'inst': created.inst, 'slot': slot}

    return {'name': 'death_grant_75th_rifle_regiment', 'run': run, 'assumption': ASSUMPTION}
