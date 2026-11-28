# -*- coding: utf-8 -*-
"""**持续加费 / 敌方单位自伤 / 卡组词条授予**（轮 317）。

· `grim_day`「直到下个友方回合开始，敌方指向或攻击友方单位时，+2 花费。」
  ⇒ 该方单位被**敌方**指向/攻击时额外 **+2 花费**；下个该方回合开始到期。
  消费点复用既有 `targeting_surcharge.surcharge_for`（攻击与指令指向同一处）。
· `supply_shortage`「使所有敌方单位获得：“本单位所有者回合开始时，对本单位造成 1 点伤害。”」
  ⇒ 给敌方每个在场单位写授予标记；**其所有者回合开始时**各受 **1 点伤害**。
· `way_of_subjects`「使卡组中的所有日本牌获得协力，且：“使用时，使友方总部获得 +1 防御力。”」
  ⇒ 卡组里的日本牌获得 `bond` 属性与"使用时"授予片段；打出/部署后 **友方总部 +1 防御力**。
"""
GRIM_DAY_TEXT = '直到下个友方回合开始，敌方指向或攻击友方单位时，+2 花费。'
SUPPLY_SHORTAGE_TEXT = '使所有敌方单位获得：“本单位所有者回合开始时，对本单位造成 1 点伤害。”'
WAY_OF_SUBJECTS_TEXT = '使卡组中的所有日本牌获得协力，且：“使用时，使友方总部获得 +1 防御力。”'

SUPPLY_MARK = '本单位所有者回合开始时，对本单位造成 1 点伤害。'
WAY_USE_MARK = '使用时，使友方总部获得 +1 防御力。'

ASSUMPTION = ('"指向或攻击"按既有 `targeting_surcharge` 两个消费点（攻击 / 指令指向）；'
              '"日本牌"按 `faction == Japan`；"协力"按卡池属性键 `bond`（效果语义未建模，只登记属性）；'
              '"使用时"在打出/部署成功后执行一次。')


def plan(text):
    body = (text or '').strip()
    kind = {GRIM_DAY_TEXT: 'grim_day', SUPPLY_SHORTAGE_TEXT: 'supply',
            WAY_OF_SUBJECTS_TEXT: 'way'}.get(body)
    return {'kind': kind} if kind else None


def run(actions, side, text, target=None, choice=None, card_inst=None):
    spec = plan(text)
    if spec is None:
        return None
    gs = actions.gs
    kind = spec['kind']
    if kind == 'grim_day':
        gs.grim_day = {'side': side, 'turn': gs.turn}
        gs.log.append(('grim_day_set', side, gs.turn))
        return {'ok': True, 'surcharge': 2, 'assumption': ASSUMPTION}
    if kind == 'supply':
        enemy = 'opp' if side == 'self' else 'self'
        marked = []
        for unit in gs.players[enemy].units_on_board():
            if unit is None:
                continue
            granted = getattr(unit, 'granted_ability_text', None)
            if granted is None:
                granted = []
                unit.granted_ability_text = granted
            granted.append(SUPPLY_MARK)
            marked.append(getattr(unit, 'inst', None))
        gs.log.append(('supply_shortage_marked', side, marked))
        return {'ok': True, 'marked': marked, 'assumption': ASSUMPTION}
    # way_of_subjects
    player = gs.players[side]
    affected = []
    for card in player.deck:
        if gs.facts.get(card.card_id).get('faction') != 'Japan':
            continue
        keywords = getattr(card, 'granted_keywords', None)
        if keywords is None:
            keywords = set()
            card.granted_keywords = keywords
        keywords.add('bond')
        granted = getattr(card, 'granted_ability_text', None)
        if granted is None:
            granted = []
            card.granted_ability_text = granted
        if WAY_USE_MARK not in granted:
            granted.append(WAY_USE_MARK)
        affected.append(getattr(card, 'inst', None))
    gs.log.append(('way_of_subjects_granted', side, len(affected)))
    return {'ok': True, 'granted': affected, 'assumption': ASSUMPTION}


def surcharge_extra(gs, target):
    """`grim_day`：该方单位被敌方指向/攻击时 +2。"""
    rule = getattr(gs, 'grim_day', None)
    if not rule:
        return 0
    owner = getattr(target, 'owner', None)
    if owner != rule['side']:
        return 0
    return 2


def on_turn_begin(actions, side):
    """`supply_shortage`：该方回合开始时，带标记的单位各受 1 点伤害。"""
    gs = actions.gs
    from damage import damage_unit
    damaged = []
    for unit in list(gs.players[side].units_on_board()):
        if unit is None:
            continue
        granted = getattr(unit, 'granted_ability_text', None) or []
        if SUPPLY_MARK not in granted:
            continue
        damage_unit(actions, unit, 1, source='supply_shortage')
        damaged.append(getattr(unit, 'inst', None))
    if damaged:
        gs.log.append(('supply_shortage_damage', side, damaged))
    return damaged or None


def expire_on_turn_begin(gs, side):
    rule = getattr(gs, 'grim_day', None)
    if rule and rule.get('side') == side and rule.get('turn') != gs.turn:
        gs.grim_day = None
        gs.log.append(('grim_day_expired', side, gs.turn))
        return {'grim_day': 'expired'}
    return None


def on_card_used(actions, side, inst):
    """`way_of_subjects` 的「使用时，使友方总部获得 +1 防御力。」"""
    if inst is None:
        return None
    granted = getattr(inst, 'granted_ability_text', None) or []
    if WAY_USE_MARK not in granted:
        return None
    gs = actions.gs
    gs.players[side].hq += 1
    granted.remove(WAY_USE_MARK)
    gs.log.append(('way_of_subjects_hq_defense', side, getattr(inst, 'inst', None)))
    return {'kind': 'way_of_subjects_hq_defense', 'hq_defense': 1}
