# -*- coding: utf-8 -*-
"""**动态数值正文**（轮 279）：正文里的「等同于其<属性>」需要一个**事件实例**的数值。

覆盖（部署触发族，真实卡）：
  · `1st_cavalry_troop`「其他友方单位部署时，本单位获得等同于其行动花费的攻击力。」
      → observer.attack_delta += deployed 的行动花费
  · `8e_marocains`「其他友方单位部署时，使友方总部获得等同于其行动花费的防御力。」
      → 观察者方总部防御 += deployed 的行动花费
  · `halifax_b_mk_i`「友方轰炸机部署时，随机对 1 个敌方目标造成等同于其攻击力的伤害。」
      → 随机 1 个敌方目标（单位或总部；R54：抽到总部只伤害）受 deployed 攻击力 的伤害

为什么不能靠 `run_face_body`：它的模板只认**常量**（`+N`／`N 点伤害`），「等同于其行动花费」要读
**被部署实例**的字段；本层在触发派发器里、拿到 `promoted=事件实例` 之后执行。

口径：行动花费＝`deployed.action_cost`（印刷行动费）；攻击力＝**印刷攻击力**（不叠加光环，避免与
auras 循环）；随机目标用 `random_ops` 的种子化 RNG（R52），先列候选再抽。
"""
import re

ASSUMPTION = ('动态数值正文：行动花费取被部署实例的印刷行动费；攻击力取印刷攻击力（不含光环）；'
              '随机目标用种子化 RNG（R52）；「随机对 1 个敌方目标」按 R54 含总部（只伤害不压制）。')

PATTERNS = (
    ('attack_from_deployed_cost', re.compile(
        r'^(?:本单位|本卡)获得等同于其行动花费的攻击力。?$')),
    ('hq_defense_from_deployed_cost', re.compile(
        r'^使友方总部获得等同于其行动花费的防御力。?$')),
    ('random_damage_from_deployed_attack', re.compile(
        r'^随机对 *1 *个敌方目标造成等同于其攻击力的伤害。?$')),
    # 轮 283：`somua_s35`「使其获得 +1+1 和 -1 行动花费」（事件实例）
    ('buff_and_op_cost', re.compile(
        r'^使其获得 *\+(?P<atk>\d+)\+(?P<def>\d+) *和 *(?P<op>-\d+) *行动花费。?$')),
    # 轮 283：`33rd_livorno_regiment`「本单位被攻击时，若攻击力大于 1，获得 -1 攻击力」
    ('attacked_attack_gt', re.compile(
        r'^若攻击力大于 *(?P<gt>\d+)[，,]获得 *(?P<delta>-\d+) *攻击力。?$')),
    # 轮 282：`5th_regiment` 失去槽位的双分支正文（按观察者所在区执行其一）
    ('zone_branch', re.compile(
        r'^若在场上[，,]获得 *\+(?P<atk>\d+)\+(?P<def>\d+)[，,]若在手中[，,]获得 *(?P<cost>-\d+) *花费。?$')),
)

ACTION_COSTS = {'infantry': 1, 'tank': 2, 'artillery': 2, 'fighter': 2, 'bomber': 2}


def plan(body):
    text = (body or '').strip()
    for kind, pattern in PATTERNS:
        if pattern.match(text):
            return kind
    return None


def _action_cost(gs, inst):
    cost = getattr(inst, 'action_cost', None)
    if cost is None:
        card_type = gs.facts.get(inst.card_id).get('type')
        cost = ACTION_COSTS.get(card_type, 1)
    return int(cost or 0)


def _printed_attack(gs, inst):
    return int(gs.facts.get(inst.card_id).get('attack') or 0)


def run(actions, observer, deployed, body=None):
    """按 body 类型执行；返回回执 dict（ok/reason/detail）。"""
    gs = actions.gs
    kind = plan(body)
    if kind is None:
        return {'ok': False, 'reason': '非动态数值正文'}
    if deployed is None:
        return {'ok': False, 'reason': '缺少触发实例（无法取"其"的数值）', 'assumption': ASSUMPTION}
    if kind == 'buff_and_op_cost':
        match = None
        for _k, _p in PATTERNS:
            if _k == 'buff_and_op_cost':
                match = _p.match((body or '').strip())
        if match is None or deployed is None:
            return {'ok': False, 'reason': 'buff_and_op_cost 解析/事件实例缺失'}
        target = deployed
        target.attack_delta = (getattr(target, 'attack_delta', 0) or 0) + int(match.group('atk'))
        target.defense_delta = (getattr(target, 'defense_delta', 0) or 0) + int(match.group('def'))
        target.action_cost_delta = (getattr(target, 'action_cost_delta', 0) or 0) + int(match.group('op'))
        gs.log.append(('buff_and_op_cost', getattr(target, 'inst', None),
                       int(match.group('atk')), int(match.group('def')), int(match.group('op'))))
        return {'ok': True, 'kind': kind, 'atk': int(match.group('atk')),
                'def': int(match.group('def')), 'op_cost': int(match.group('op'))}
    if kind == 'attacked_attack_gt':
        match = None
        for _k, _p in PATTERNS:
            if _k == 'attacked_attack_gt':
                match = _p.match((body or '').strip())
        if match is None or deployed is None:
            return {'ok': False, 'reason': 'attacked_attack_gt 解析/事件实例缺失'}
        attacker_attack = int(gs.facts.get(deployed.card_id).get('attack') or 0)
        if attacker_attack <= int(match.group('gt')):
            return {'ok': True, 'kind': kind, 'applied': False,
                    'reason': '攻击力不大于阈值'}
        delta = int(match.group('delta'))
        observer.attack_delta = (getattr(observer, 'attack_delta', 0) or 0) + delta
        gs.log.append(('attacked_attack_gt', getattr(observer, 'inst', None),
                       attacker_attack, delta))
        return {'ok': True, 'kind': kind, 'applied': True,
                'attacker_attack': attacker_attack, 'delta': delta}
    if kind == 'zone_branch':
        match = None
        for _k, _p in PATTERNS:
            if _k == 'zone_branch':
                match = _p.match((body or '').strip())
        if match is None:
            return {'ok': False, 'reason': 'zone_branch 解析失败'}
        zone = getattr(observer, 'zone', None)
        if zone in ('support', 'frontline'):
            observer.attack_delta = (getattr(observer, 'attack_delta', 0) or 0) + int(match.group('atk'))
            observer.defense_delta = (getattr(observer, 'defense_delta', 0) or 0) + int(match.group('def'))
            gs.log.append(('zone_branch_board', getattr(observer, 'inst', None),
                           int(match.group('atk')), int(match.group('def'))))
            return {'ok': True, 'kind': kind, 'applied': 'board',
                    'atk': int(match.group('atk')), 'def': int(match.group('def'))}
        if zone == 'hand':
            delta = int(match.group('cost'))
            observer.cost_delta = (getattr(observer, 'cost_delta', 0) or 0) + delta
            gs.log.append(('zone_branch_hand', getattr(observer, 'inst', None), delta))
            return {'ok': True, 'kind': kind, 'applied': 'hand', 'cost': delta}
        return {'ok': False, 'reason': '观察者不在场上/手中'}
    if kind == 'attack_from_deployed_cost':
        value = _action_cost(gs, deployed)
        observer.attack_delta = (getattr(observer, 'attack_delta', 0) or 0) + value
        gs.log.append(('dynamic_amount_attack', getattr(observer, 'inst', None), value))
        return {'ok': True, 'kind': kind, 'value': value, 'assumption': ASSUMPTION}
    if kind == 'hq_defense_from_deployed_cost':
        value = _action_cost(gs, deployed)
        side = getattr(observer, 'owner', None)
        gs.players[side].hq += value
        actions.mutations.append(__import__('actions').Mutation(
            'hq_defense', None, side=side, value=value, source='动态数值:行动花费'))
        gs.log.append(('dynamic_amount_hq_defense', side, value))
        return {'ok': True, 'kind': kind, 'value': value, 'assumption': ASSUMPTION}
    # random_damage_from_deployed_attack
    value = _printed_attack(gs, deployed)
    side = getattr(observer, 'owner', None)
    enemy = 'opp' if side == 'self' else 'self'
    candidates = [unit for unit in gs.players[enemy].units_on_board() if unit is not None]
    candidates.append(('hq', enemy))
    import random_ops
    try:
        rng = random_ops.effect_rng(actions)
        target = rng.pick(candidates, 1)[0] if hasattr(rng, 'pick') else candidates[0]
    except Exception:                                      # noqa: BLE001
        target = candidates[0]
    if isinstance(target, tuple) and target[0] == 'hq':
        import damage
        damage.damage_hq(actions, target[1], value, source='动态数值:攻击力')
        hit = {'target': 'hq', 'side': target[1], 'amount': value}
    else:
        import damage
        damage.damage_unit(actions, target, value, source='动态数值:攻击力')
        hit = {'target': getattr(target, 'inst', None), 'amount': value}
    gs.log.append(('dynamic_amount_random_damage', side, value, hit.get('target')))
    return {'ok': True, 'kind': kind, 'value': value, 'hit': hit, 'assumption': ASSUMPTION}
