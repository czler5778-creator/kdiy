# -*- coding: utf-8 -*-
"""**按计数重复 / 双支抉择**（轮 308）：`case_blue` 与 `shock_tactics`。

· `case_blue`「每有 1 个攻击力不小于 4 的友方单位，对 1 个敌方目标造成 4 点伤害。」
  计数＝我方场上攻击力 ≥4 的单位数；对同一目标**按计数重复**造成 4 点（目标离场即停）。
· `shock_tactics`「使 1 个陆军获得闪击 或 冲击。若有攻击力不小于 4 的友方单位，两项都触发。」
  `choice=0` ⇒ 闪击；`choice=1` ⇒ 冲击；若存在攻击力 ≥4 的友方单位 ⇒ **两项都授予**。
"""
import effect_lang

CASE_BLUE_TEXT = '每有 1 个攻击力不小于 4 的友方单位，对 1 个敌方目标造成 4 点伤害。'
SHOCK_TACTICS_TEXT = '使 1 个陆军获得闪击 或 冲击。若有攻击力不小于 4 的友方单位，两项都触发。'

CARRIER_COVER_TEXT = '使所有友方战斗机获得 +1+1 或 移至前线。'

ASSUMPTION = ('R61 逐段：计数在前、效果按计数重复；目标离场即停（不换目标，牌文写"1 个敌方目标"）。'
              '"若有攻击力不小于 4 的友方单位，两项都触发"按回合时点求值。')


def _friendly_units(gs, side):
    return [u for u in gs.players[side].units_on_board() if u is not None]


def plan(text):
    body = (text or '').strip()
    # 抉择卡的牌文带「抉择：」前缀；本层按去掉前缀的正文比较。
    body = body.split('：', 1)[1].strip() if body.startswith('抉择：') else body
    if body == CASE_BLUE_TEXT:
        return {'kind': 'counted_damage'}
    if body == SHOCK_TACTICS_TEXT:
        return {'kind': 'shock_tactics'}
    if body == CARRIER_COVER_TEXT:
        return {'kind': 'carrier_cover'}
    return None


def _count_strong(gs, side):
    return len([u for u in gs.players[side].units_on_board()
                if u is not None and u.current_stats(gs.facts, gs)['attack'] >= 4])


def _has_strong(gs, side):
    return _count_strong(gs, side) > 0


def run(actions, side, text, target=None, choice=None):
    spec = plan(text)
    if spec is None:
        return None
    gs = actions.gs
    if spec['kind'] == 'counted_damage':
        if target is None:
            return {'ok': False, 'reason': '需要指定目标'}
        from damage import damage_unit
        count = _count_strong(gs, side)
        if count <= 0:
            return {'ok': True, 'count': 0, 'dealt': [], 'assumption': ASSUMPTION}
        dealt = []
        for _ in range(count):
            if getattr(target, 'zone', None) not in ('support', 'frontline'):
                break
            damage_unit(actions, target, 4, source='case_blue', source_inst=None)
            dealt.append(4)
        gs.log.append(('case_blue_counted', side, count, len(dealt)))
        return {'ok': True, 'count': count, 'dealt': dealt, 'assumption': ASSUMPTION}
    if spec['kind'] == 'carrier_cover':
        fighters = [u for u in _friendly_units(gs, side)
                    if gs.facts.get(u.card_id).get('type') in ('fighter', 'bomber')]
        if choice is None or int(choice) == 0:
            touched = []
            for unit in fighters:
                unit.attack_delta += 1
                unit.defense_delta += 1
                touched.append(getattr(unit, 'inst', None))
            gs.log.append(('carrier_cover_buff', side, touched))
            return {'ok': True, 'branch': 'buff', 'touched': touched,
                    'assumption': ASSUMPTION}
        moved, blocked = [], []
        player = gs.players[side]
        for unit in fighters:
            if getattr(unit, 'zone', None) == 'frontline':
                continue
            if player.free_slots('frontline') <= 0:
                blocked.append(getattr(unit, 'inst', None))
                continue
            player.remove_from_board(unit)
            player.place(unit, 'frontline')
            moved.append(getattr(unit, 'inst', None))
        gs.log.append(('carrier_cover_move', side, moved, blocked))
        return {'ok': True, 'branch': 'move', 'moved': moved, 'blocked': blocked,
                'assumption': ASSUMPTION}
    # shock_tactics
    if target is None:
        return {'ok': False, 'reason': '需要指定目标（陆军）'}
    chosen = [] if choice is None else [int(choice)]
    grants = []
    if 0 in chosen or not chosen:
        grants.append(('blitz', '闪击'))
    if 1 in chosen:
        grants.append(('shock', '冲击'))
    forced = _has_strong(gs, side)
    if forced:
        grants = [('blitz', '闪击'), ('shock', '冲击')]
    granted = []
    for keyword, word in grants:
        try:
            template = effect_lang._grant_keyword(actions, side, '使其获得%s' % word, None)
            if template:
                result = template['run'](actions, side, target)
                granted.append({'keyword': keyword, 'result': result})
                continue
        except Exception:                                # noqa: BLE001
            pass
        target.granted_keywords.add(keyword)
        granted.append({'keyword': keyword, 'manual': True})
    gs.log.append(('shock_tactics', side, [g['keyword'] for g in granted], forced))
    return {'ok': True, 'granted': granted, 'forced': forced, 'assumption': ASSUMPTION}
