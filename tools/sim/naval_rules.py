"""**海军牌判定**（goal 轮 86，按所有者 2026-10-17 口径）。

所有者口径（两条）：
1. **卡名前缀**：牌名前带各国**海军缩写**的即为海军牌——如德国 `KM`、美国 `USS`、英国 `HMS`、
   日本 `IJN`、意大利 `RM`、波兰 `ORP`、澳新 `HMAS`；德国潜艇用 `U-`（如 `U-16`）。
2. **词条授予**：有些牌会让某张牌（通常是**卡组顶**）"**算作是海军**"——
   如 `RM 罗马号`／`betasom`（直到下个友方回合结束）、`lovat_scouts`（常驻）。

实现要点：
  · `is_naval_card(facts, card_id)`：静态判定（名字前缀）；不含"授予"。
  · `grant_deck_top(gs, side, until_turn=None)`：把该方**卡组顶**标成"算作海军"
    （`until_turn=None` ⇒ 常驻；否则到该回合结束失效）。
  · `is_naval_instance(gs, inst)`：**动态总判定**——静态海军／实例被授予／
    位于该方卡组顶且卡组顶被标成海军 ⇒ 真。
  · `expire(gs, side, turn)`：回合结束时清理到期的卡组顶标记（由 `TurnFlow.end` 调用）。
"""
import re

NAVAL_PREFIXES = ('KM', 'USS', 'HMS', 'IJN', 'RM', 'ORP', 'HMAS', 'HMNZS', 'MN')
_PREFIX_RE = re.compile(r'^(?:%s)\b' % '|'.join(NAVAL_PREFIXES))
_UBOAT_RE = re.compile(r'^U\s*-\s*\d')

ASSUMPTION = ('静态海军＝牌名前缀命中国家海军缩写（含德国潜艇 `U-`）；'
              '"算作海军"的授予以**卡组顶**为单位记录，`until_turn` 到期或常驻；'
              '未覆盖：把**手牌/场上**某张牌单独标成海军的写法（当前卡池未见）')


def is_naval_card(facts, card_id):
    """静态判定：该卡本身是否是海军牌（只看牌名前缀）。"""
    name = (facts.get(card_id) or {}).get('name') or ''
    return bool(_PREFIX_RE.match(name) or _UBOAT_RE.match(name))


def naval_prefix(facts, card_id):
    """命中的前缀（诊断用）；不是海军牌则 None。"""
    name = (facts.get(card_id) or {}).get('name') or ''
    match = _PREFIX_RE.match(name)
    if match:
        return match.group(0)
    if _UBOAT_RE.match(name):
        return 'U-'
    return None


def grant_deck_top(gs, side, until_turn=None):
    """把该方**卡组顶**标成"算作海军"；`until_turn=None` 表示常驻。返回登记项。"""
    ledger = getattr(gs, 'naval_deck_top', None)
    if ledger is None:
        ledger = {}
        gs.naval_deck_top = ledger
    ledger[side] = {'until_turn': until_turn}
    gs.log.append(('naval_deck_top_granted', side, until_turn))
    return ledger[side]


# 场上**静态**授予源（单位在即生效、离场即失效）：`lovat_scouts`「友方卡组顶的牌算作是海军。」
STATIC_GRANT_TEXT = '友方卡组顶的牌算作是海军'


def static_grant_sources(gs, side):
    """该方场上持"卡组顶算作海军"的静态源（返回实例 id 列表）。"""
    sources = []
    for unit in gs.players[side].units_on_board():
        if STATIC_GRANT_TEXT in (gs.facts.effective_text(unit) or ''):
            sources.append(getattr(unit, 'inst', None))
    return sources


def deck_top_is_naval(gs, side):
    """该方卡组顶当前是否"算作海军"：**场上静态源** 或 **限时/常驻授予账**。"""
    sources = static_grant_sources(gs, side)
    if sources:
        return True, {'static': sources}
    entry = (getattr(gs, 'naval_deck_top', None) or {}).get(side)
    if entry is None:
        return False, None
    until = entry.get('until_turn')
    if until is None:
        return True, None
    return gs.turn <= until, until


def expire(gs, side):
    """回合结束时清理**到期的**卡组顶标记（常驻的不清）。返回被清除的项。"""
    ledger = getattr(gs, 'naval_deck_top', None)
    if not ledger:
        return []
    entry = ledger.get(side)
    if entry is None:
        return []
    until = entry.get('until_turn')
    if until is not None and gs.turn > until:
        removed = ledger.pop(side, None)
        gs.log.append(('naval_deck_top_expired', side, until))
        return [removed] if removed else []
    return []


def deck_top_has_naval(gs, side):
    """**卡组顶那张牌是否是海军牌**（静态前缀／lovat 型授予／限时授予统一判定）。

    与 `deck_top_is_naval` 的区别：那个只回答"卡组顶是否被标成海军"（授予面），
    本函数回答牌文「若卡组顶是海军牌」的**实际牌面**判定（轮 190 修正：`blockade` 型条件用本函数）。
    """
    deck = getattr(gs.players.get(side), 'deck', None) or []
    if not deck:
        return False, None
    return bool(is_naval_instance(gs, deck[0])), getattr(deck[0], 'card_id', None)


def is_naval_instance(gs, inst):
    """**动态总判定**：静态海军 ∨ 实例被授予 ∨ 位于该方卡组顶且卡组顶算作海军。"""
    if inst is None:
        return False
    facts = gs.facts
    if is_naval_card(facts, getattr(inst, 'card_id', None)):
        return True
    if 'naval' in (getattr(inst, 'granted_keywords', None) or set()):
        return True
    if getattr(inst, 'zone', None) == 'deck':
        player = gs.players.get(getattr(inst, 'owner', None))
        if player is not None and player.deck and player.deck[0] is inst:
            active, _until = deck_top_is_naval(gs, inst.owner)
            return active
    return False
