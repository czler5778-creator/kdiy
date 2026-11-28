# -*- coding: utf-8 -*-
"""**抉择／随机词条族（第二批）**（共享任务 task-19；轮 275）。

三张卡各一个入口，Lead 按名挂钩：

  | 卡号 | 牌文 | 入口 |
  | ---- | ---- | ---- |
  | `forged_in_fire` | 使 1 个单位获得 1 个随机对战词条。然后若其对战词条数不小于 2，抽 1 张牌。 | `run_forged(actions, side, target, choice=None, order_inst=None)` |
  | `compromise` | 抉择：抽 1 张牌，使总部获得 +3 防御力 或 双方进行两次。 | `run_compromise(actions, side, choice, order_inst=None)` |
  | `form_battle_line` | 抉择：将 3 个“轻步兵”加入支援阵线，使其获得闪击 或 +1+1。 | `run_form_battle_line(actions, side, choice, order_inst=None)` |

## 纪律（前几批的教训）

  1. **每个入口自己判定本体/在场**：`side` 必须存在；`order_inst` 若传入则必须是**该卡本体**且拥有者＝`side`
     （不传则不校验——因为钩子可能只拿到 `side`）；`target` 必须**此刻真在场上**（真实格位，不只信
     `inst.zone`）且是单位。不满足 ⇒ `{'ok': False, 'reason': ...}` 且**零改动**。
  2. **命中才动状态**：成功才写状态，并在 `gs.log` 写**一行** `('choice_family_round2', …)`。
  3. **非法 choice**（`None`／非 0/1）⇒ `{'ok': False, 'reason': 'invalid_choice'}`，零改动、不写 log。
  4. 引擎没有的机制**不猜**：`compromise` 的 choice=1（「双方进行两次」＝额外行动次数）在引擎里没有
     消费点，返回 `{'ok': False, 'skipped': 'not_modeled', 'reason': …}`，零改动。
  5. **随机走引擎 RNG**：`random_ops.effect_rng(actions).choose(...)`（可复现，种子来自 `Deck.rng`）；
     词条池取既有 `combat_keywords.KEYWORDS`（官方 7 个 Combat Keywords，**不硬编码**，
     计数用 `combat_keywords.count`）。
  6. 不 play 牌、不碰共享文件。

## assumption（未核实，写清楚）

  · 「随机对战词条」＝`combat_keywords.KEYWORDS` 的 7 类，**均匀独立**抽取；抽到已具有的词条记为
    `duplicate`（不重复授予、不改变状态）；「对战词条数」用 `combat_keywords.count`（heavyArmor1/2/3 各算 1）；
  · `forged_in_fire` 的目标可以是**任意一方**的场上单位（牌文只写「1 个单位」），不区分敌我；
    抽牌记给**施放方**（`side`）；
  · `compromise` 的「总部获得 +3 防御力」复用既有 `hq_defense` 模板口径（含「双方总部无法获得防御力」
    的静态拦截；被拦时如实回执 `blocked_by`，抽牌部分仍然结算）；
  · 「双方进行两次」＝额外行动次数机制，引擎**无消费点** ⇒ `not_modeled`（不猜具体语义）；
  · `form_battle_line`：「轻步兵」按**卡名**从卡池查（`facts.catalog` 里 name=='轻步兵' ⇒ `light_infantry`），
    不硬编码卡号；3 个都加入**支援阵线**（支援容量 4），**空格不足 3 个就整卡拒绝**（部分加入不做）；
    「使其获得闪击／+1+1」的对象是**新加入的 3 个单位**。
"""
import random_ops

import combat_keywords
import effect_lang as _effect_lang
from facts import FRONTLINE, ON_BOARD, SUPPORT

CARD_FORGED = 'forged_in_fire'
CARD_COMPROMISE = 'compromise'
CARD_FORM = 'form_battle_line'
LIGHT_INFANTRY_NAME = '轻步兵'
FORM_SQUAD_SIZE = 3
LOG_KIND = 'choice_family_round2'

ASSUMPTION = ('随机词条池＝既有 combat_keywords.KEYWORDS（官方 7 个），均匀独立抽取、重复记 duplicate、'
              '计数用 combat_keywords.count；forged 的目标不区分敌我但抽牌给施放方；compromise 的 +3 防御力'
              '复用既有 hq_defense 口径（含静态拦截），「双方进行两次」引擎无消费点 ⇒ not_modeled；'
              'form_battle_line 的「轻步兵」按卡名查（light_infantry）、3 个整体加入支援阵线、'
              '空格不足 3 个整卡拒绝、闪击/+1+1 给新加入的 3 个单位；order_inst 可选（传入则校验本体）')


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


def _order_guard(gs, side, order_inst, expected_card):
    """可选的本体校验：传了 `order_inst` 就必须是这张卡、且属于 `side`。返回错误回执或 None。"""
    if order_inst is None:
        return None
    if getattr(order_inst, 'card_id', None) != expected_card:
        return _fail('wrong_card', expected=expected_card,
                     actual=getattr(order_inst, 'card_id', None))
    if getattr(order_inst, 'owner', None) != side:
        return _fail('wrong_owner', expected=side,
                     actual=getattr(order_inst, 'owner', None))
    return None


def _base_players(gs, side):
    if gs is None:
        return _fail('no_state')
    if side not in gs.players:
        return _fail('invalid_side', side=side)
    return None


def _draw(actions, side, count=1):
    """抽牌：优先走 `Deck.draw`（含疲劳/溢出回执），没有 deck 就按手牌/牌库手动搬。"""
    gs = actions.gs
    deck = getattr(actions, 'deck', None)
    if deck is not None and hasattr(deck, 'draw'):
        result = deck.draw(side, count, actions=actions)
        return result.get('drawn') or []
    player = gs.players[side]
    drawn = []
    for _ in range(count):
        if not player.deck:
            break
        card = player.deck.pop(0)
        card.zone = 'hand'
        player.hand.append(card)
        drawn.append(getattr(card, 'inst', None))
    return drawn


def light_infantry_card_id(facts):
    """「轻步兵」卡号：按**卡名**从卡池查（不硬编码卡号）。"""
    for card_id, raw in facts.catalog.cards.items():
        if (raw.get('name') or '') == LIGHT_INFANTRY_NAME:
            return card_id
    return None


def _free_slots(player, zone):
    return sum(1 for cell in player.lane(zone) if cell is None)


def _combo_attributes(facts, inst):
    """实例当前的对战词条集合（按 `combat_keywords` 的归一化口径）。"""
    found = set()
    for attribute in facts.effective_attributes(inst):
        base = combat_keywords.base_attribute(attribute)
        for prefix in combat_keywords.ATTRIBUTE_PREFIXES:
            if base == prefix or base.startswith(prefix):
                found.add('heavyArmor' if prefix == 'heavyArmor' else prefix)
                break
    return found


# ── 1. forged_in_fire ───────────────────────────────────────────────────
def run_forged(actions, side, target, choice=None, order_inst=None):
    """`forged_in_fire`：给 1 个单位 1 个随机对战词条；若其词条数 ≥2 再抽 1 张牌。"""
    gs = _gs(actions)
    failure = _base_players(gs, side)
    if failure is not None:
        return failure
    failure = _order_guard(gs, side, order_inst, CARD_FORGED)
    if failure is not None:
        return failure
    if target is None:
        return _fail('missing_target')
    if not on_board(gs, target):
        return _fail('target_not_on_board')
    if not gs.facts.is_unit(target.card_id):
        return _fail('target_not_unit', card_id=target.card_id)
    rng = random_ops.effect_rng(actions)
    pool = list(combat_keywords.KEYWORDS)          # 既有官方 7 个对战词条，不硬编码
    picked = rng.choose(pool)
    before = _combo_attributes(gs.facts, target)
    applied = picked not in before
    if applied:
        target.granted_keywords.add(picked)
    keyword_count = combat_keywords.count(gs.facts, target)
    drawn = []
    if keyword_count >= 2:
        drawn = _draw(actions, side, 1)
    _log(gs, CARD_FORGED, 'forged', target=target.inst, picked=picked, applied=applied,
         keyword_count=keyword_count, drawn=len(drawn), side=side)
    return {'ok': True, 'card_id': CARD_FORGED, 'side': side, 'target': target.inst,
            'picked': picked, 'applied': applied, 'duplicate': not applied,
            'keyword_count': keyword_count, 'drawn': drawn,
            'drew': len(drawn), 'assumption': ASSUMPTION}


# ── 2. compromise ───────────────────────────────────────────────────────
def run_compromise(actions, side, choice, order_inst=None):
    """`compromise`：choice=0 抽 1 + 总部 +3 防御力；choice=1「双方进行两次」＝引擎未实现。"""
    gs = _gs(actions)
    failure = _base_players(gs, side)
    if failure is not None:
        return failure
    failure = _order_guard(gs, side, order_inst, CARD_COMPROMISE)
    if failure is not None:
        return failure
    if choice not in (0, 1):
        return _fail('invalid_choice', choice=choice)
    if choice == 1:
        return {'ok': False, 'skipped': 'not_modeled',
                'reason': '「双方进行两次」需要"额外行动次数"机制，引擎没有消费点（不猜语义）',
                'card_id': CARD_COMPROMISE, 'side': side, 'choice': 1,
                'assumption': ASSUMPTION}
    player = gs.players[side]
    drawn = _draw(actions, side, 1)
    compiled = _effect_lang.compile_effect('使总部获得 +3 防御力。')
    if compiled is None or not compiled.get('run'):
        hq_result = {'uncompiled': True}
    else:
        hq_result = compiled['run'](actions, side)
    hq_ok = bool(hq_result.get('ok', True))
    _log(gs, CARD_COMPROMISE, 'compromise', choice=0, drawn=len(drawn),
         hq=player.hq, hq_ok=hq_ok, side=side)
    return {'ok': True, 'card_id': CARD_COMPROMISE, 'side': side, 'choice': 0,
            'drawn': drawn, 'drew': len(drawn), 'hq': player.hq,
            'hq_defense': hq_result, 'hq_ok': hq_ok, 'assumption': ASSUMPTION}


# ── 3. form_battle_line ─────────────────────────────────────────────────
def run_form_battle_line(actions, side, choice, order_inst=None):
    """`form_battle_line`：3 个「轻步兵」加入支援阵线；choice=0 给闪击，choice=1 给 +1+1。"""
    gs = _gs(actions)
    failure = _base_players(gs, side)
    if failure is not None:
        return failure
    failure = _order_guard(gs, side, order_inst, CARD_FORM)
    if failure is not None:
        return failure
    if choice not in (0, 1):
        return _fail('invalid_choice', choice=choice)
    card_id = light_infantry_card_id(gs.facts)
    if card_id is None:
        return _fail('missing_card', name=LIGHT_INFANTRY_NAME)
    player = gs.players[side]
    free = _free_slots(player, SUPPORT)
    if free < FORM_SQUAD_SIZE:
        return _fail('support_lane_full', free=free, needed=FORM_SQUAD_SIZE)
    added = []
    for _ in range(FORM_SQUAD_SIZE):
        inst = gs.new_instance(card_id, side, SUPPORT)
        index = player.place(inst, SUPPORT)
        if index is None:
            return _fail('place_failed', added=[row['inst'] for row in added])
        if choice == 0:
            inst.granted_keywords.add('blitz')
        else:
            inst.attack_delta += 1
            inst.defense_delta += 1
        added.append({'inst': inst.inst, 'index': index, 'card_id': card_id})
    _log(gs, CARD_FORM, 'form_battle_line', choice=choice, added=len(added),
         card=card_id, side=side)
    return {'ok': True, 'card_id': CARD_FORM, 'side': side, 'choice': choice,
            'card': card_id, 'added': added, 'count': len(added),
            'keywords': ['blitz'] if choice == 0 else [],
            'attack_delta': 0 if choice == 0 else 1,
            'defense_delta': 0 if choice == 0 else 1, 'assumption': ASSUMPTION}


_PLAN_FACTS = None


def plan_kind(text):
    """轮 325（Lead 集成）：按精确牌文分派 `forged` / `form_battle_line`。

    `compromise` 暂不登记（其「双方进行两次」分支尚未建模，不能算整体接线）。
    """
    body = (text or '').strip()
    if not body:
        return None
    from facts import CardFacts
    global _PLAN_FACTS
    if _PLAN_FACTS is None:
        _PLAN_FACTS = CardFacts()
    facts = _PLAN_FACTS
    for card_id, kind in (('forged_in_fire', 'forged'),
                          ('form_battle_line', 'form_battle_line')):
        if body == (facts.get(card_id)['effect'] or '').strip():
            return kind
    return None
