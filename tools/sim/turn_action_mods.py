# -*- coding: utf-8 -*-
"""**回合型行动/伤害修正与计数增益**（轮 316）。

· `snowstorm`「使所有单位的行动花费为 4，直到下个友方回合开始。」
  ⇒ 记录"行动花费覆盖为 4"（该方回合内 + 敌方回合内生效），**下个该方回合开始**到期；`Actions._act` 消费。
· `overrun`「本回合，陆军攻击时，造成等同于其防御力的伤害。」
  ⇒ 记录"陆军攻击伤害＝自身防御力"（本回合该方），`combat` 单位分支消费。
· `claim_objective`「本回合，单位行动每花费过 1 个指挥点，使所有友方单位获得一次 +1 攻击力。」
  ⇒ 记录本回合效果；每次该方行动扣费 N 点后，**所有友方单位 +N 攻击**（每 1 点一次）。
· `spirit_of_rome`「友方总部防御力每大于敌方总部 1 点，使 1 个友方步兵获得一次 +1+1。」
  ⇒ 计数＝(我方总部 − 敌方总部)，对同一目标按计数重复 +1+1。
"""
SNOWSTORM_TEXT = '使所有单位的行动花费为 4，直到下个友方回合开始。'
OVERRUN_TEXT = '本回合，陆军攻击时，造成等同于其防御力的伤害。'
CLAIM_OBJECTIVE_TEXT = '本回合，单位行动每花费过 1 个指挥点，使所有友方单位获得一次 +1 攻击力。'
SPIRIT_OF_ROME_TEXT = '友方总部防御力每大于敌方总部 1 点，使 1 个友方步兵获得一次 +1+1。'

ASSUMPTION = ('"直到下个友方回合开始"＝施放方下一个回合开始时到期；"行动花费为 4"是**覆盖值**（含修正后仍为 4）；'
              '"陆军"＝步兵/坦克/炮兵；"每花费过 1 个指挥点"按实际扣费累计。')


def plan(text):
    body = (text or '').strip().split('\r')[0].strip()
    kind = {SNOWSTORM_TEXT: 'snowstorm', OVERRUN_TEXT: 'overrun',
            CLAIM_OBJECTIVE_TEXT: 'claim', SPIRIT_OF_ROME_TEXT: 'spirit'}.get(body)
    return {'kind': kind} if kind else None


def run(actions, side, text, target=None, choice=None, card_inst=None):
    spec = plan(text)
    if spec is None:
        return None
    gs = actions.gs
    kind = spec['kind']
    if kind == 'snowstorm':
        gs.op_cost_override = {'value': 4, 'side': side, 'turn': gs.turn}
        gs.log.append(('op_cost_override_set', side, 4))
        return {'ok': True, 'value': 4, 'assumption': ASSUMPTION}
    if kind == 'overrun':
        gs.overrun_rule = {'side': side, 'turn': gs.turn}
        gs.log.append(('overrun_set', side))
        return {'ok': True, 'assumption': ASSUMPTION}
    if kind == 'claim':
        gs.claim_objective = {'side': side, 'turn': gs.turn, 'spent': 0, 'granted': 0}
        gs.log.append(('claim_objective_set', side))
        return {'ok': True, 'assumption': ASSUMPTION}
    # spirit_of_rome
    if target is None or getattr(target, 'zone', None) not in ('support', 'frontline'):
        return {'ok': False, 'reason': '需要指定友方步兵'}
    enemy = 'opp' if side == 'self' else 'self'
    count = max(0, gs.players[side].hq - gs.players[enemy].hq)
    for _ in range(count):
        target.attack_delta += 1
        target.defense_delta += 1
    gs.log.append(('spirit_of_rome', side, getattr(target, 'inst', None), count))
    return {'ok': True, 'count': count, 'assumption': ASSUMPTION}


def op_cost_override(gs, inst):
    """`snowstorm`：行动花费覆盖 4（该方回合 / 敌方回合内都生效，直到该方下个回合开始）。"""
    rule = getattr(gs, 'op_cost_override', None)
    if not rule:
        return None
    if inst is None or getattr(inst, 'owner', None) != rule['side']:
        return None
    return rule['value']


def overrun_damage(gs, attacker, side, base_damage):
    """`overrun`：本回合陆军攻击时，伤害＝自身防御力。"""
    rule = getattr(gs, 'overrun_rule', None)
    if not rule or rule['side'] != side:
        return base_damage
    if attacker is None:
        return base_damage
    if gs.facts.get(attacker.card_id).get('type') not in ('infantry', 'tank', 'artillery'):
        return base_damage
    return attacker.current_stats(gs.facts, gs)['defense']


def note_action_cost(actions, side, cost):
    """`claim_objective`：该方本回合每花费 1 个指挥点 ⇒ 所有友方单位 +1 攻击。"""
    gs = getattr(actions, 'gs', None)
    rule = getattr(gs, 'claim_objective', None) if gs is not None else None
    if not rule or rule.get('side') != side or rule.get('turn') != gs.turn:
        return None
    if not cost:
        return None
    for unit in gs.players[side].units_on_board():
        if unit is None:
            continue
        unit.attack_delta += int(cost)
    rule['spent'] = rule.get('spent', 0) + int(cost)
    rule['granted'] = rule.get('granted', 0) + int(cost)
    gs.log.append(('claim_objective_buff', side, int(cost)))
    return {'granted_attack': int(cost)}


def expire_on_turn_begin(gs, side):
    """施放方下个回合开始时到期。"""
    out = {}
    rule = getattr(gs, 'op_cost_override', None)
    if rule and rule.get('side') == side and rule.get('turn') != gs.turn:
        gs.op_cost_override = None
        out['op_cost_override'] = 'expired'
    rule = getattr(gs, 'claim_objective', None)
    if rule and rule.get('side') == side and rule.get('turn') != gs.turn:
        gs.claim_objective = None
        out['claim_objective'] = 'expired'
    if out:
        gs.log.append(('turn_mods_expired', side, sorted(out)))
    return out or None
