"""「压制/抑制」**被动**形状的消费端（ITEM-0091，goal 第 13 批）。

实测三张牌文都是**没有触发时机的常驻被动**（卡面只写"压制/抑制 被本单位伤害/攻击的单位"）：

  · `matilda_mk_ii`「压制受到本单位伤害的单位。」
  · `85mm_d44_field_gun`「压制被本单位伤害的单位和其相邻单位。」
  · `h39_swg`「抑制被本单位攻击的单位。」

⇒ 语义＝**本单位造成对战伤害/发起攻击时**，对被伤害/被攻击的那个单位施加压制或抑制。
消费点（唯二，都在既有写点里，不另开一条结算路径）：

  · 伤害：`damage.damage_unit(..., source_inst=…)` 记账后调 `on_damage(actions, source_inst, victim)`；
  · 攻击：`combat._record_attacked(attacker, defender)` 记账后调 `on_attack(actions, attacker, defender)`。

编译侧（`effects_suppress_shapes`）只登记**空体标记**（`state_changed=False`＋`dispatch_ref`），
模板名进 `passives.PASSIVE_TEMPLATES`，由本模块在被伤害/被攻击时消费。

边界（未核实）：相邻＝同一战线内实例下标 ±1；单位离场后不再作用（与"有效在场来源"同口径）。
"""
from __future__ import annotations

import re

from facts import FRONTLINE, SUPPORT
from pincer_rules import pincer_body

DAMAGED_PASSIVE_RE = re.compile(r'^(?P<kind>压制|抑制)(?:受到?|被)本单位伤害的单位'
                                r'(?P<adjacent>和其相邻单位)?。?$')
ATTACKED_PASSIVE_RE = re.compile(r'^(?P<kind>压制|抑制)被本单位攻击的单位。?$')

# goal 第 29 批：「消灭受到本单位对战伤害的单位。」（与压制/抑制同一消费点）
# goal 轮 46：允许「敌方/友方」与筛选词（`m10_wolverine`「消灭受到本单位伤害的**敌方坦克**。」
# ——牌文里没有「单位」后缀，因此筛选用 `[^。]{0,10}` 收尾并交给消费点判定）
DESTROY_DAMAGED_RE = re.compile(
    r'^消灭(?:受到?|被)本单位(?:对战)?伤害的'
    r'(?:(?P<side>敌方|友方))?(?P<filter>[^。]{0,10}?)(?:单位)?。?$')

ASSUMPTION = '被动在被伤害/被攻击时消费；相邻＝同一战线内实例下标 ±1；单位离场后不再作用'


def _neighbors(gs, inst):
    player = gs.players[inst.owner]
    lane = player.lane(inst.zone)
    if inst not in lane:
        return []
    index = lane.index(inst)
    out = []
    for offset in (-1, 1):
        position = index + offset
        if 0 <= position < len(lane):
            out.append(lane[position])
    return out


def _apply(actions, inst, kind):
    if inst.zone not in (SUPPORT, FRONTLINE):
        return None
    if kind == '压制':
        inst.pin(actions.gs)
        return {'ok': True, 'kind': kind, 'target': inst.inst, 'suppressed': True}
    from effect_lang import _apply_inhibit
    return dict(_apply_inhibit(actions, inst), kind=kind, target=inst.inst)


def _source_text(actions, inst):
    """本单位用于被动匹配的牌文；**钳击包装**按内层展开（未生效则返回空＝不消费）。

    goal 第 29 批：`2nd_para_c`「钳击：消灭受到本单位对战伤害的单位。」编译成
    `pincer_ability_marker`（内层 `destroy_damaged_by_self`）。消费侧若只看整段牌文，
    永远匹配不到被动词形；因此这里把包装展开，并**要求配对生效**（钳击语义）。
    """
    if getattr(inst, 'inhibited', False):
        return ''
    # goal 第 34 批：**grant-aware** ⇒ 被授予的被动（「消灭受到本单位伤害的单位。」）可被消费
    facts = actions.gs.facts
    reader = getattr(facts, 'grant_aware_text', None) or getattr(facts, 'effective_text', None)
    text = reader(inst) or ''
    body = pincer_body(text)
    if body is None:
        return text
    import pincer_rules
    if not pincer_rules.active(actions.gs, inst):
        return ''
    return body if body.endswith('。') else body + '。'


def _destroy_filter_ok(actions, source_inst, victim, match):
    """被动消灭形状的**副作用筛选**（`敌方/友方` ＋ 筛选词）。

    筛选词优先走 `card_word_filters.matches_word`（属性/裁定依据），否则按兵种词
    （`effect_lang.TYPE_WORDS`）；两者都判不出 ⇒ **不命中**（如实不杀，不猜）。
    """
    side_word = (match.groupdict().get('side') or '').strip()
    if side_word:
        want = 'self' if side_word == '友方' else ('opp' if source_inst.owner == 'self' else 'self')
        if getattr(victim, 'owner', None) != want:
            return False
    filt = (match.groupdict().get('filter') or '').strip()
    if not filt:
        return True
    import card_word_filters
    verdict = card_word_filters.matches_word(actions.gs.facts, victim, filt)
    if verdict is not None:
        return verdict is True
    from effect_lang import TYPE_WORDS
    if filt in TYPE_WORDS and TYPE_WORDS[filt]:
        return actions.gs.facts.get(victim.card_id)['type'] in TYPE_WORDS[filt]
    return False


def on_damage(actions, source_inst, victim):
    """本单位（`source_inst`）对 `victim` 造成伤害后：按被动形状压制之（可含相邻）。"""
    if source_inst is None or victim is None:
        return []
    text = _source_text(actions, source_inst).strip()
    # 轮 189：授予式被动（`long_range_desert_group`）与印刷牌文会拼成一段（印刷在前），
    # 整段 match 会失配 ⇒ 再**逐条**尝试被授予的原文。
    candidates = [text] + [(part or '').strip()
                           for part in (getattr(source_inst, 'granted_ability_text', None) or [])]
    for candidate in candidates:
        if candidate and (DESTROY_DAMAGED_RE.match(candidate)
                          or DAMAGED_PASSIVE_RE.match(candidate)
                          or ATTACKED_PASSIVE_RE.match(candidate)):
            text = candidate
            break
    # goal 第 29 批：「消灭受到本单位对战伤害的单位。」——同一消费点，效果换成消灭
    destroy_match = DESTROY_DAMAGED_RE.match(text)
    if destroy_match is not None:
        if victim.zone not in (SUPPORT, FRONTLINE):
            return []
        if not _destroy_filter_ok(actions, source_inst, victim, destroy_match):
            return []
        from damage import destroy_unit
        result = destroy_unit(actions, victim, reason='被动:消灭受到本单位伤害的单位')
        return [{'kind': '消灭', 'target': victim.inst, 'result': result}]
    match = DAMAGED_PASSIVE_RE.match(text)
    if match is None:
        return []
    kind, adjacent = match.group('kind'), bool(match.group('adjacent'))
    targets = [victim]
    if adjacent:
        targets.extend(_neighbors(actions.gs, victim))
    seen = set()
    hits = []
    for target in targets:
        if target.inst in seen or target.zone not in (SUPPORT, FRONTLINE):
            continue
        seen.add(target.inst)
        result = _apply(actions, target, kind)
        if result:
            hits.append(result)
    if hits:
        actions.gs.log.append(('suppress_passive_on_damage', source_inst.inst,
                               sorted(seen), kind, adjacent))
    return hits


def on_attack(actions, attacker, defender):
    """本单位（`attacker`）攻击 `defender` 后：按被动形状抑制之。"""
    if attacker is None or defender is None:
        return []
    text = _source_text(actions, attacker).strip()
    match = ATTACKED_PASSIVE_RE.match(text)
    if match is None:
        return []
    kind = match.group('kind')
    result = _apply(actions, defender, kind)
    if result:
        actions.gs.log.append(('suppress_passive_on_attack', attacker.inst,
                               defender.inst, kind))
        return [result]
    return []
