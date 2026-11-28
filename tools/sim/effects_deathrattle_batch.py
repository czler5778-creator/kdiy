# -*- coding: utf-8 -*-
"""W-01：18 张「亡计/死亡触发」卡的**逐卡亡计计划**（轮 350）。

背景：`death_clause` 的通用白名单只认可证明自洽的句式；这 18 张因"条件/延迟从句、
外部先行词（其/目标）、模板语义被改写"被如实拒绝。本层为它们写**精确计划**：
  · `plan(card_id, text)` 返回 ([step], None) 或 None（未处理 → 交回既有层）；
  · step 的 run 签名与 `death_rules` 一致：run(actions, side, dead_instance)；
  · 被动/观察者型（114th、ita、matsumoto）返回**标记步骤**（无自亡计可执行内容），
    其真实触发由 `on_deathrattle_triggered()` 在死亡派发点调用（见 `death_rules` 补丁）；
  · 递归继承（kokuras_sword）按 R60：可无限继承，但每事件 200 次上限（只防死循环）。

owner 裁定与口径：R60（递归/继承＋200 次护栏）、R54（随机目标=单位+总部、总部只伤害不压制）、
R61（多段从左到右）、R66（动员）。其余按牌文原文（CARD_TEXT）。
"""
import re

from damage import damage_hq, damage_unit
import random_ops

ASSUMPTION = ('按牌文原文逐张实现；随机用可复现 RNG；"所有目标"按 R54 视为单位＋双方总部；'
              '递归继承按 R60（每事件 200 次护栏，只防死循环）。')

KOKURAS_TEXT = '若是敌方回合，随机将 1 个日本陆军加入支援阵线，使其获得此效果。'
BATTLE_KEYWORDS = ('blitz', 'guard', 'ambush', 'shock', 'fury', 'smokescreen')


def _gs(actions):
    return actions.gs


def _log(actions, template, *row):
    actions.gs.log.append(('deathrattle_batch', template) + tuple(row))


def _alive_units(gs, side):
    return list(gs.players[side].units_on_board())


def _rand(actions):
    return random_ops.effect_rng(actions)


def _pick_friendly(gs, side, exclude=None):
    pool = [u for u in _alive_units(gs, side) if u is not exclude]
    return pool


def _card_by_name(gs, name):
    for cid in gs.facts.catalog.cards:
        if (gs.facts.get(cid).get('name') or '') == name:
            return cid
    return None


# ── 逐卡 run ────────────────────────────────────────────────────────────
def _r_144(actions, side, dead):
    gs = _gs(actions)
    player = gs.players[side]
    lost = (getattr(gs, 'slots_lost', None) or {}).get(side)
    if lost is None:
        lost = getattr(player, 'slots_lost', 0) or 0
    enemy = 'opp' if side == 'self' else 'self'
    if lost <= 0:
        return {'ok': True, 'skipped': 'no_lost_slots'}
    damage_hq(actions, enemy, int(lost), source='亡计:第144团')
    return {'ok': True, 'damage': int(lost)}


def _r_152mm(actions, side, dead):
    gs = _gs(actions)
    touched = []
    for owner in ('self', 'opp'):
        for unit in list(_alive_units(gs, owner)):
            damage_unit(actions, unit, 1, source='亡计:152mm')
            touched.append(getattr(unit, 'inst', None))
    for owner in ('self', 'opp'):
        damage_hq(actions, owner, 1, source='亡计:152mm')
    return {'ok': True, 'units': touched, 'hqs': 2}


def _r_164(actions, side, dead):
    gs = _gs(actions)
    pool = _pick_friendly(gs, side)
    if not pool:
        return {'ok': True, 'skipped': 'no_friendly_unit'}
    unit = _rand(actions).choose(pool)
    unit.attack_delta += 1
    unit.defense_delta += 1
    return {'ok': True, 'buff': getattr(unit, 'inst', None)}


def _r_179(actions, side, dead):
    if dead is None:
        return {'ok': False, 'reason': '没有死亡实例可复制'}
    gs = _gs(actions)
    player = gs.players[side]
    copy = gs.new_instance(dead.card_id, side, 'support')
    placed = player.place(copy, 'support')
    if placed is None:
        return {'ok': False, 'reason': '支援阵线已满'}
    import promotion
    promoted = promotion.Promotion(gs).promote(copy)
    return {'ok': True, 'copy': copy.inst, 'promote': promoted}


def _r_289(actions, side, dead):
    gs = _gs(actions)
    player = gs.players[side]
    before = {c.inst for c in player.hand}
    drawn = actions.deck.draw(side, 1, actions)
    fresh = [c for c in player.hand if c.inst not in before]
    if not fresh:
        return {'ok': True, 'skipped': 'no_draw'}
    inst = fresh[0]
    cost = (gs.facts.get(inst.card_id).get('cost') or 0)
    cost += getattr(inst, 'cost_delta', 0)
    cost = max(0, int(cost))
    player.hq += cost
    return {'ok': True, 'drawn': inst.card_id, 'hq_defense': cost, 'hq': player.hq}


def _r_55(actions, side, dead):
    gs = _gs(actions)
    ledger = getattr(gs, 'pending_turn_cp', None)
    if ledger is None:
        ledger = []
        gs.pending_turn_cp = ledger
    ledger.append({'side': side, 'amount': 3, 'turn': gs.turn})
    return {'ok': True, 'scheduled': 3}


def _r_5sasebo(actions, side, dead):
    gs = _gs(actions)
    player = gs.players[side]
    player.deck = actions.deck.rng.shuffle(list(player.deck))
    drawn = actions.deck.draw(side, 1, actions)
    return {'ok': True, 'shuffled': True, 'drawn': drawn.get('drawn') or []}


def _r_akita(actions, side, dead):
    gs = _gs(actions)
    enemy = 'opp' if side == 'self' else 'self'
    pool = [(u, 'unit') for u in _alive_units(gs, enemy)] + [('HQ', 'hq')]
    choice, kind = _rand(actions).choose(pool)
    if kind == 'hq':
        damage_hq(actions, enemy, 2, source='亡计:秋田联队')
        return {'ok': True, 'hq': 2}
    damage_unit(actions, choice, 2, source='亡计:秋田联队')
    return {'ok': True, 'unit': getattr(choice, 'inst', None)}


def _r_is2(actions, side, dead):
    gs = _gs(actions)
    player = gs.players[side]
    token = _card_by_name(gs, '步兵第 42 团')
    if token is None:
        return {'ok': False, 'reason': '找不到“步兵第 42 团”'}
    made = []
    for keyword in ('guard', 'shock'):
        if None not in player.lane('support'):
            break
        inst = gs.new_instance(token, side, 'support')
        if player.place(inst, 'support') is None:
            break
        inst.granted_keywords.add(keyword)
        made.append({'inst': inst.inst, 'keyword': keyword})
    return {'ok': True, 'added': made}


def _r_kokuras(actions, side, dead):
    gs = _gs(actions)
    if getattr(gs, 'active', None) == side:
        return {'ok': True, 'skipped': 'not_enemy_turn'}
    depth = getattr(gs, 'death_recursion_depth', 0) + 1
    if depth > 200:                                   # R60 工程护栏
        gs.log.append(('death_recursion_capped', side, depth))
        return {'ok': False, 'reason': '递归超过 200 次（R60 护栏）'}
    gs.death_recursion_depth = depth
    try:
        pool = sorted(cid for cid in gs.facts.catalog.cards
                      if gs.facts.get(cid).get('faction') == 'Japan'
                      and gs.facts.get(cid).get('type') in ('infantry', 'tank', 'artillery'))
        if not pool:
            return {'ok': False, 'reason': '没有日本陆军'}
        picked = _rand(actions).choose(pool)
        player = gs.players[side]
        if None not in player.lane('support'):
            return {'ok': False, 'reason': '支援阵线已满'}
        inst = gs.new_instance(picked, side, 'support')
        player.place(inst, 'support')
        import effects_death_grant_compile as _edg
        _edg._grant_deathrattle(gs, inst, KOKURAS_TEXT)
        return {'ok': True, 'added': picked, 'inst': inst.inst, 'depth': depth}
    finally:
        gs.death_recursion_depth = depth - 1


def _r_p38h(actions, side, dead):
    gs = _gs(actions)
    player = gs.players[side]
    top = next((c for c in player.deck
                if gs.facts.get(c.card_id).get('type') in ('infantry', 'tank', 'artillery',
                                                           'fighter', 'bomber')), None)
    if top is None:
        return {'ok': True, 'skipped': 'no_unit_in_deck'}
    top.attack_delta += 3
    top.granted_keywords.add('blitz')
    return {'ok': True, 'unit': top.inst, 'card_id': top.card_id}


def _r_t3476d(actions, side, dead):
    import effects_death_grant_compile as _edg
    gs = _gs(actions)
    taken = _edg._draw_specific(actions, side,
                                lambda inst: 'T-34' in (_edg._card_name(gs, inst.card_id)))
    if taken is None:
        return {'ok': True, 'skipped': 'no_t34_in_deck'}
    if not taken.get('ok'):
        return taken
    taken['inst'].cost_delta -= 2
    return {'ok': True, 'drawn': taken['inst'].card_id,
            'inst': taken['inst'].inst, 'cost_delta': taken['inst'].cost_delta}


def _r_professionals(actions, side, dead):
    gs = _gs(actions)
    player = gs.players[side]
    touched = []
    for inst in player.deck:
        if gs.facts.get(inst.card_id).get('type') not in ('infantry', 'tank', 'artillery',
                                                          'fighter', 'bomber'):
            continue
        inst.attack_delta += 2
        inst.defense_delta += 3
        keyword = _rand(actions).choose(list(BATTLE_KEYWORDS))
        inst.granted_keywords.add(keyword)
        touched.append({'inst': inst.inst, 'keyword': keyword})
    return {'ok': True, 'touched': touched}


def _r_tsuruga(actions, side, dead):
    gs = _gs(actions)
    if dead is None:
        return {'ok': False, 'reason': '没有死亡实例'}
    attack = dead.current_stats(gs.facts, gs)['attack']
    enemy = 'opp' if side == 'self' else 'self'
    damage_hq(actions, enemy, int(attack), source='亡计:敦贺联队')
    return {'ok': True, 'damage': int(attack)}


def _r_marker(actions, side, dead):
    return {'ok': True, 'note': '被动/观察者型：由 on_deathrattle_triggered 接线'}


PLANS = {
    '144th_infantry_regiment': ('death_hq_damage_lost_slots', _r_144),
    '152mm_howitzer_gun': ('death_damage_all_targets', _r_152mm),
    '164th_infantry_regiment': ('death_random_friendly_buff', _r_164),
    '179th_tomahawks': ('death_copy_self_support_promote', _r_179),
    '289th_gatchina': ('death_draw_then_hq_cost_defense', _r_289),
    '55th_rifles': ('death_schedule_cp_next_turn', _r_55),
    '5th_sasebo_snlf': ('death_shuffle_draw_one', _r_5sasebo),
    'akita_regiment': ('death_random_enemy_damage_two', _r_akita),
    'is_ii_1944_early': ('death_add_two_tokens_keywords', _r_is2),
    'kokuras_sword': ('death_kokuras_inherit', _r_kokuras),
    'p38h_lightning': ('death_deck_top_buff_blitz', _r_p38h),
    't3476d': ('death_draw_t34_discount', _r_t3476d),
    'the_professionals': ('death_deck_units_buff_keyword', _r_professionals),
    'tsuruga_regiment': ('death_hq_damage_own_attack', _r_tsuruga),
}


def plan(card_id, text):
    """(steps, refusal) 或 None（未处理，交回既有层）。"""
    entry = PLANS.get(card_id)
    if entry is None:
        return None
    name, run = entry
    self_instance = card_id in ('179th_tomahawks', 'tsuruga_regiment', 'the_professionals')
    step = {'fragment': (text or '').strip(), 'template': name, 'run': run}
    if self_instance:
        step['self_instance'] = True
    return [step], None


# ── 观察者/倍率钩子（由 death_rules 在死亡派发点调用）──────────────────
CLASSIFICATION = {
    '114th_infantry_regiment': '静态规则已接线',      # 亡计倍率（death_multiplier_sources 已接）
    'ita_regiment': '触发派发已接线',                  # 亡计观察者（+1+1）
    'matsumoto_regiment': '触发派发已接线',            # 亡计观察者（敌方总部 1 伤）
    'fortunes_of_war': '打出即结算',                   # 指令本体在 effects_batch_187
    '5th_sasebo_snlf': '触发派发已接线',               # 海军观察者＋亡计（洗切抽），非整卡亡计
}


def classification(card_id):
    return CLASSIFICATION.get(card_id)


def on_deathrattle_triggered(actions, side, dead=None):
    """任何一方亡计实际触发后：ita_regiment 获得 +1+1；matsumoto_regiment 对敌方总部 1 伤。"""
    gs = _gs(actions)
    out = []
    for owner in ('self', 'opp'):
        for unit in _alive_units(gs, owner):
            text = (gs.facts.effective_text(unit) or '')
            if unit.card_id == 'ita_regiment':
                unit.attack_delta += 1
                unit.defense_delta += 1
                out.append({'card': 'ita_regiment', 'inst': unit.inst})
            elif unit.card_id == 'matsumoto_regiment':
                enemy = 'opp' if owner == 'self' else 'self'
                damage_hq(actions, enemy, 1, source='亡计观察者:松本联队')
                out.append({'card': 'matsumoto_regiment', 'inst': unit.inst})
    if out:
        gs.log.append(('deathrattle_observers', out))
    return out


def apply_scheduled_turn_cp(actions, side):
    """把「下个友方回合开始时获得 N 个指挥点」在该方回合开始兑现。"""
    gs = _gs(actions)
    ledger = getattr(gs, 'pending_turn_cp', None) or []
    granted = 0
    keep = []
    for row in ledger:
        if row.get('side') == side and row.get('turn', 0) < gs.turn:
            granted += int(row.get('amount') or 0)
        else:
            keep.append(row)
    if granted:
        gs.players[side].command_points += granted
        gs.log.append(('scheduled_turn_cp', side, granted))
    gs.pending_turn_cp = keep
    return granted
