# -*- coding: utf-8 -*-
"""**槽位对齐 / 移除卡组顶空军随机分配伤害 / 开发后条件 AOE / 授予"移至前线"触发**（轮 320）。

· `the_great_expanse`「使友方指挥点槽数与敌方相等。每获得 1 个指挥点槽，使所有友方单位获得一次 +1 攻击力。」
  ⇒ 若友方槽位落后，补齐到敌方数目；**每补 1 个** ⇒ 所有友方单位 **+1 攻**（合计 +补数）。
· `flight_to_oblivion`「移除卡组顶的 1 张空军。造成等同于其攻击力的伤害，随机分配至所有敌方目标。」
  ⇒ 取自己卡组顶第一张空军，移出卡组；其攻击力按 **R54**（单位+总部）随机逐个分配，总部只吃伤害。
· `bomber_mafia`「开发 1 张美国轰炸机。若剩余指挥点数不小于 5，对所有敌方单位造成 2 点伤害。」
  ⇒ 开发 1 张 USA 轰炸机；**开发后**剩余 CP ≥5 ⇒ 全体敌方单位 **2 伤**。
· `bocage_warfare`「使支援阵线 1 个友方单位获得：“移至前线时，获得 +2+2。”」
  ⇒ 给目标写授予片段；该单位**移到前线时** +2+2（一次性）。
· `echelon`「使所有友方单位获得：“其他友方单位被攻击时，本单位获得 +1+1。“」
  ⇒ 给全体友方写授予片段；**其他友方单位被攻击时**，带此片段的单位 +1+1。
"""
import random_ops

EXPANSE_TEXT = '使友方指挥点槽数与敌方相等。每获得 1 个指挥点槽，使所有友方单位获得一次 +1 攻击力。'
OBLIVION_TEXT = '移除卡组顶的 1 张空军。造成等同于其攻击力的伤害，随机分配至所有敌方目标。'
BOMBER_MAFIA_TEXT = '开发 1 张美国轰炸机。若剩余指挥点数不小于 5，对所有敌方单位造成 2 点伤害。'
BOCAGE_TEXT = '使支援阵线 1 个友方单位获得：“移至前线时，获得 +2+2。”'
ECHELON_TEXT = '使所有友方单位获得：“其他友方单位被攻击时，本单位获得 +1+1。“'

BOCAGE_MARK = '移至前线时，获得 +2+2。'
ECHELON_MARK = '其他友方单位被攻击时，本单位获得 +1+1。'

ASSUMPTION = ('"指挥点槽数与敌方相等"只在**友方少于敌方**时补齐；"随机分配"按 R54 目标池（单位+总部），'
              '总部只吃伤害；"卡组顶的 1 张空军"取卡组顺序第一张战斗机/轰炸机。')

AIR_TYPES = ('fighter', 'bomber')


def plan(text):
    body = (text or '').strip()
    kind = {EXPANSE_TEXT: 'expanse', OBLIVION_TEXT: 'oblivion',
            BOMBER_MAFIA_TEXT: 'bomber_mafia', BOCAGE_TEXT: 'bocage',
            ECHELON_TEXT: 'echelon'}.get(body)
    return {'kind': kind} if kind else None


def _grant(inst, mark):
    granted = getattr(inst, 'granted_ability_text', None)
    if granted is None:
        granted = []
        inst.granted_ability_text = granted
    if mark not in granted:
        granted.append(mark)


def run(actions, side, text, target=None, choice=None, card_inst=None):
    spec = plan(text)
    if spec is None:
        return None
    gs = actions.gs
    player = gs.players[side]
    enemy = 'opp' if side == 'self' else 'self'
    kind = spec['kind']
    if kind == 'expanse':
        enemy_slots = gs.players[enemy].slots
        gained = max(0, enemy_slots - player.slots)
        player.slots = max(player.slots, enemy_slots)
        if gained:
            for unit in player.units_on_board():
                if unit is not None:
                    unit.attack_delta += gained
        gs.log.append(('great_expanse', side, gained))
        return {'ok': True, 'gained': gained, 'slots': player.slots, 'assumption': ASSUMPTION}
    if kind == 'oblivion':
        top_air = None
        for card in player.deck:
            if gs.facts.get(card.card_id).get('type') in AIR_TYPES:
                top_air = card
                break
        if top_air is None:
            return {'ok': False, 'reason': '卡组里没有空军'}
        player.deck.remove(top_air)
        from facts import REMOVED
        top_air.move_to(REMOVED)
        damage = int(gs.facts.get(top_air.card_id).get('attack') or 0)
        targets = [u for u in gs.players[enemy].units_on_board() if u is not None]
        from damage import damage_unit, damage_hq
        rng = random_ops.effect_rng(actions)
        dealt = []
        for _ in range(damage):
            pool = [('unit', u) for u in targets if getattr(u, 'zone', None) in ('support', 'frontline')]
            pool.append(('hq', None))
            kind_pick, unit = rng.choose(pool)
            if kind_pick == 'hq':
                damage_hq(actions, enemy, 1, source='flight_to_oblivion')
                dealt.append(('hq', 1))
            else:
                damage_unit(actions, unit, 1, source='flight_to_oblivion')
                dealt.append(('unit', getattr(unit, 'inst', None)))
        gs.log.append(('flight_to_oblivion', side, top_air.card_id, damage, len(dealt)))
        return {'ok': True, 'removed': top_air.card_id, 'damage': damage, 'dealt': dealt,
                'assumption': ASSUMPTION}
    if kind == 'bomber_mafia':
        import develop_capture as _dev
        pool = [cid for cid, row in gs.facts.catalog.cards.items()
                if row.get('faction') == 'USA' and row.get('type') == 'bomber']
        developed = _dev._develop_pool(actions, side, pool, choice, '美国轰炸机')
        if not developed.get('ok'):
            return developed
        out = {'ok': True, 'developed': developed['developed'], 'developed_inst': developed['inst'].inst}
        if player.command_points >= 5:
            from damage import damage_unit
            hit = []
            for unit in list(gs.players[enemy].units_on_board()):
                if unit is None:
                    continue
                damage_unit(actions, unit, 2, source='bomber_mafia')
                hit.append(getattr(unit, 'inst', None))
            out['aoe'] = hit
        out['assumption'] = ASSUMPTION
        return out
    if kind == 'bocage':
        if target is None or getattr(target, 'zone', None) != 'support':
            return {'ok': False, 'reason': '需要指定支援阵线的友方单位'}
        _grant(target, BOCAGE_MARK)
        gs.log.append(('bocage_granted', side, getattr(target, 'inst', None)))
        return {'ok': True, 'granted': BOCAGE_MARK, 'assumption': ASSUMPTION}
    # echelon
    affected = []
    for unit in player.units_on_board():
        if unit is None:
            continue
        _grant(unit, ECHELON_MARK)
        affected.append(getattr(unit, 'inst', None))
    gs.log.append(('echelon_granted', side, affected))
    return {'ok': True, 'granted': affected, 'assumption': ASSUMPTION}


def on_move_frontline(actions, side, inst):
    """`bocage_warfare`：带片段单位移到前线时 +2+2（一次性）。"""
    if inst is None:
        return None
    granted = getattr(inst, 'granted_ability_text', None) or []
    if BOCAGE_MARK not in granted:
        return None
    inst.attack_delta += 2
    inst.defense_delta += 2
    granted.remove(BOCAGE_MARK)
    actions.gs.log.append(('bocage_frontline_buff', getattr(inst, 'inst', None)))
    return {'kind': 'bocage_frontline_buff', 'attack': 2, 'defense': 2}


def on_friendly_attacked(actions, attacked):
    """`echelon`：其他友方单位被攻击时，带片段的单位 +1+1。"""
    if attacked is None:
        return None
    gs = getattr(actions, 'gs', None)
    if gs is None:
        return None
    owner = getattr(attacked, 'owner', None)
    if owner is None:
        return None
    touched = []
    for unit in gs.players[owner].units_on_board():
        if unit is None or getattr(unit, 'inst', None) == getattr(attacked, 'inst', None):
            continue
        granted = getattr(unit, 'granted_ability_text', None) or []
        if ECHELON_MARK not in granted:
            continue
        unit.attack_delta += 1
        unit.defense_delta += 1
        touched.append(getattr(unit, 'inst', None))
    if touched:
        gs.log.append(('echelon_triggered', owner, touched))
    return touched or None
