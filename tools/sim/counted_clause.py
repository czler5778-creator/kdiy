"""**计数从句通道**（goal 轮 73）：主句结算出的**数量**决定紧随从句的次数/强度。

两个形状：
  · `per_destroyed`——`maus`「部署：消灭所有花费不大于 3 的单位。**每有 1 个，对 1 个敌方目标造成 2 点伤害。**」
    计数＝主句实际消灭数（`result['count']`／`hits`）；对**敌方单位**逐个造成 2 点伤害。
  · `per_even_cost_removed`——`jet_prototype`「部署：移除卡组顶 6 张牌。**每有 1 张偶数花费的牌，获得 -1 行动花费。**」
    计数＝被移除牌里**卡池花费为偶数**的张数；把 `-N` 施加到**被部署的本单位**（`action_cost_delta`）。

未核实（写进 assumption）：`maus` 的官方规则里"对 1 个敌方目标"由**玩家选择**目标；
本模拟在调用方未提供选择时**随机**取敌方单位（与 `pressurized_cabin` 的既有口径一致），
并把 `assumption` 写进回执；敌方无单位时如实回报。
"""
import re

PER_DESTROYED_RE = re.compile(r'每有 *1 *个[，,]\s*(?P<body>.+?)')
EVEN_RE = re.compile(r'每有 *1 *张偶数花费的牌[，,]\s*(?P<body>.+?)')

ASSUMPTION = ('计数来自主句**实际结算**的数量；`maus` 的目标选择在未提供选择时**随机**取敌方单位'
              '（官方为玩家选择，已记承接）；敌方无单位时如实回报，不静默')


def plan(text):
    """从句形状 → `{'kind': ...}`；不在原文里则 None。"""
    if not text:
        return None
    for sentence in [s.strip() for s in text.split('。') if s.strip()]:
        if '每有 1 张偶数花费的牌' in sentence:
            return {'kind': 'per_even_cost_removed', 'sentence': sentence + '。',
                    'body': (EVEN_RE.search(sentence).group('body') if EVEN_RE.search(sentence) else '')}
        if '每有 1 个' in sentence:
            match = PER_DESTROYED_RE.search(sentence)
            return {'kind': 'per_destroyed', 'sentence': sentence + '。',
                    'body': (match.group('body') if match else '')}
    return None


def apply(actions, side, text, result, source_inst=None):
    """按主句计数施加从句；返回回执（不适用则空 dict）。"""
    plan_ = plan(text)
    if plan_ is None or not isinstance(result, dict) or not result.get('ok'):
        return {}
    gs = actions.gs

    if plan_['kind'] == 'per_even_cost_removed':
        removed = [i for i in (result.get('removed') or []) if i]
        count = 0
        detail = []
        for iid in removed:
            inst = gs.find(iid)
            if inst is None:
                continue
            cost = gs.facts.get(inst.card_id).get('cost') or 0
            if cost % 2 == 0:
                count += 1
                detail.append({'inst': iid, 'cost': cost})
        target = source_inst
        if target is None or count == 0:
            gs.log.append(('counted_clause_applied', 'per_even_cost_removed', count))
            return {'kind': 'per_even_cost_removed', 'count': count,
                    'applied': bool(target) and count > 0, 'detail': detail,
                    'assumption': ASSUMPTION}
        target.action_cost_delta -= count
        gs.log.append(('counted_clause_applied', 'per_even_cost_removed', count, target.inst))
        return {'kind': 'per_even_cost_removed', 'count': count, 'applied': True,
                'target': target.inst, 'action_cost_delta': target.action_cost_delta,
                'detail': detail, 'assumption': ASSUMPTION}

    if plan_['kind'] == 'per_destroyed':
        count = result.get('count')
        if not isinstance(count, int):
            hits = result.get('hits')
            count = len(hits) if isinstance(hits, list) else 0
        enemy_side = 'opp' if side == 'self' else 'self'
        enemies = [u for u in gs.players[enemy_side].units_on_board()]
        if count <= 0:
            gs.log.append(('counted_clause_applied', 'per_destroyed', 0))
            return {'kind': 'per_destroyed', 'count': 0, 'applied': False, 'assumption': ASSUMPTION}
        if not enemies:
            gs.log.append(('counted_clause_no_enemy', 'per_destroyed', count))
            return {'kind': 'per_destroyed', 'count': count, 'applied': False,
                    'reason': '敌方场上没有单位（如实回报）', 'assumption': ASSUMPTION}
        import random_ops
        from damage import damage_unit
        rng = random_ops.effect_rng(actions)
        hits = []
        for _ in range(count):
            pool = [u for u in gs.players[enemy_side].units_on_board()]
            if not pool:
                break
            victim = rng.choose(pool)
            damage_unit(actions, victim, 2)
            hits.append({'inst': victim.inst, 'damage': victim.damage})
        gs.log.append(('counted_clause_applied', 'per_destroyed', count, len(hits)))
        return {'kind': 'per_destroyed', 'count': count, 'applied': True, 'hits': hits,
                'body': plan_['body'], 'assumption': ASSUMPTION}
    return {}
