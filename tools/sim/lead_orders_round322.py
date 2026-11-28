# -*- coding: utf-8 -*-
"""**Lead 本轮的订单批次**（轮 322）：筛选随机入手 / 条件抽牌 / 移前线+首张指令授予伏击。

· `allied_research_effort`「抉择：随机将 1 张花费不小于 7 的美国或英国指令 或 单位加入手牌。」
  `choice=0` ⇒ 从"美国或英国、花费≥7 的**指令**"随机 1 张入手；`choice=1` ⇒ 从同类**单位**随机 1 张入手。
· `expansion`「若前线有友方日本单位，抽 2 张牌。」⇒ 条件成立时抽 2（否则零改动）。
· `escaut_plan`「指向 1 个单位，使其移至前线。若是本回合使用的第一张指令，使其获得伏击。」
  ⇒ 目标移到前线（前线满则拒绝）；若这是**本回合第一张指令**，目标获得 **伏击（ambush）**。
· `exposed` 的"若友方美国单位 ⇒ -1 花费"属**费用光环**（`auras`，Lead 共享文件），本层只做后半句
  「对 1 个没有对战词条的单位造成 5 点伤害。」；费用部分在 `auras.cost_delta` 里补（同轮）。
"""
import random_ops

ALLIED_TEXT = '抉择：随机将 1 张花费不小于 7 的美国或英国指令 或 单位加入手牌。'
EXPANSION_TEXT = '若前线有友方日本单位，抽 2 张牌。'
ESCAUT_TEXT = '指向 1 个单位，使其移至前线。若是本回合使用的第一张指令，使其获得伏击。'
EXPOSED_TEXT = '若有友方美国单位，具有 -1 花费。对 1 个没有对战词条的单位造成 5 点伤害。'

ASSUMPTION = ('`allied_research_effort` 的两支按"指令 / 单位"解读（choice 0/1），随机 1 张；'
              '`escaut_plan` 的"移至前线"对**任意单位**生效（牌文未限定敌我），前线满则拒绝；'
              '"第一张指令"按 `gs.order_played_triggers`/本回合指令计数判定；`exposed` 的费用部分在 auras 侧。')

FACTIONS = ('USA', 'Britain')
MIN_COST = 7


def plan(text):
    body = (text or '').strip()
    kind = {ALLIED_TEXT: 'allied', EXPANSION_TEXT: 'expansion',
            ESCAUT_TEXT: 'escaut', EXPOSED_TEXT: 'exposed'}.get(body)
    return {'kind': kind} if kind else None


def _first_order_this_turn(gs, side):
    try:
        import turn_order_counters as _toc
        return _toc.order_count(gs, side) <= 1
    except Exception:                                    # noqa: BLE001
        return False


def run(actions, side, text, target=None, choice=None, card_inst=None):
    spec = plan(text)
    if spec is None:
        return None
    gs = actions.gs
    player = gs.players[side]
    kind = spec['kind']
    if kind == 'allied':
        want_type = 'order' if (choice is None or int(choice) == 0) else 'unit'
        pool = [cid for cid, row in gs.facts.catalog.cards.items()
                if row.get('faction') in FACTIONS
                and int(row.get('cost') or 0) >= MIN_COST
                and (row.get('type') == 'order' if want_type == 'order'
                     else row.get('type') in ('infantry', 'tank', 'artillery', 'fighter', 'bomber'))]
        if not pool:
            return {'ok': False, 'reason': '卡池里没有满足条件的牌'}
        from facts import HAND_LIMIT
        if len(player.hand) >= int(HAND_LIMIT.value):
            return {'ok': False, 'reason': '手牌已满'}
        rng = random_ops.effect_rng(actions)
        picked = rng.choose(pool)
        inst = gs.new_instance(picked, side, 'hand')
        player.hand.append(inst)
        gs.log.append(('allied_research_effort', side, picked, want_type))
        return {'ok': True, 'picked': picked, 'branch': want_type,
                'inst': getattr(inst, 'inst', None), 'assumption': ASSUMPTION}
    if kind == 'expansion':
        has = any(u is not None and getattr(u, 'zone', None) == 'frontline'
                  and gs.facts.get(u.card_id).get('faction') == 'Japan'
                  for u in player.units_on_board())
        if not has:
            return {'ok': False, 'reason': '前线没有友方日本单位'}
        drawn = actions.deck.draw(side, 2, actions, normal_turn_draw=False)
        gs.log.append(('expansion_draw', side, 2))
        return {'ok': True, 'drawn': drawn, 'assumption': ASSUMPTION}
    if kind == 'escaut':
        if target is None or getattr(target, 'zone', None) not in ('support', 'frontline'):
            return {'ok': False, 'reason': '需要指定场上单位'}
        if getattr(target, 'zone', None) == 'frontline':
            return {'ok': False, 'reason': '目标已在前线'}
        owner = target.owner
        owner_player = gs.players[owner]
        if owner_player.free_slots('frontline') <= 0:
            return {'ok': False, 'reason': '前线已满'}
        owner_player.remove_from_board(target)
        owner_player.place(target, 'frontline')
        granted_ambush = False
        if _first_order_this_turn(gs, side):
            keywords = getattr(target, 'granted_keywords', None)
            if keywords is None:
                keywords = set()
                target.granted_keywords = keywords
            keywords.add('ambush')
            granted_ambush = True
        gs.log.append(('escaut_plan', side, getattr(target, 'inst', None), granted_ambush))
        return {'ok': True, 'moved_to': 'frontline', 'ambush': granted_ambush,
                'assumption': ASSUMPTION}
    # exposed 的后半句
    if target is None or getattr(target, 'zone', None) not in ('support', 'frontline'):
        return {'ok': False, 'reason': '需要指定场上单位'}
    # "没有对战词条"＝不含关键词表里的词条（卡池属性里还混有 VeteranOf 等非对战词条）
    try:
        import keywords as _kw
        keyword_values = set(_kw.KEYWORD_NAMES.values())
    except Exception:                                    # noqa: BLE001
        keyword_values = set()
    if keyword_values & set(gs.facts.effective_attributes(target) or []):
        return {'ok': False, 'reason': '目标具有对战词条'}
    from damage import damage_unit
    damage_unit(actions, target, 5, source='exposed')
    gs.log.append(('exposed_damage', side, getattr(target, 'inst', None), 5))
    return {'ok': True, 'damage': 5, 'assumption': ASSUMPTION}


def exposed_cost(gs, inst):
    """`exposed`：该方场上有美国单位时，本牌费用 -1。"""
    owner = getattr(inst, 'owner', None)
    if owner is None:
        return 0
    if (gs.facts.effective_text(inst) or '').strip() != EXPOSED_TEXT:
        return 0
    for unit in gs.players[owner].units_on_board():
        if unit is not None and gs.facts.get(unit.card_id).get('faction') == 'USA':
            return -1
    return 0
