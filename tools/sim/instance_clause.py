"""**实例从句通道**（goal 轮 72）：主句创建/抽取的实例，被紧随的从句进一步加工。

两个形状（均由知识包英文原文判定指代）：
  · `hand_cost_delta`——`ijn_akagi`「**使其本回合具有 -2 花费。**」（EN: "They cost 2 less to play this turn."）
    目标＝**刚抽到的牌**（`result['drawn']`）；`cost_delta -= N` 并记入 `gs.temporary_costs`，**回合末归还**。
  · `scaled_random_damage`——`audacity`「**其随机对 1 个敌方单位造成等同于其攻击力的伤害。**」
    （EN: "Deal damage to a random enemy unit equal to its attack."）
    源实例＝**主句刚加入的单位**（`placed`／`added` 清单）；伤害量＝该实例**当前攻击力**；目标＝**随机敌方单位**。

未核实（写进 assumption）：随机选择与其它随机效果同源（`random_ops.effect_rng`）；
`hand_cost_delta` 只减部署费（牌文写"花费"，未写"行动花费"）。
"""
import re

HAND_COST_RE = re.compile(r'(?:。|^)\s*使其本回合具有 *(?P<amount>-?\d+) *花费。?\s*$')
SCALED_RANDOM_RE = re.compile(r'(?:。|^)\s*其随机对 *1 *个敌方单位造成等同于其攻击力的伤害。?\s*$')

ASSUMPTION = ('「其」由知识包英文原文判定：`ijn_akagi` ⇒ 刚抽的牌（本回合 -N 部署费、回合末归还）；'
              '`audacity` ⇒ 主句刚加入的单位（伤害＝其当前攻击力，目标为随机敌方单位）')


def plan(text):
    """从句形状 → `{'kind': ...}`；不在原文里则 None。"""
    if not text:
        return None
    match = HAND_COST_RE.search(text.strip())
    if match is not None:
        return {'kind': 'hand_cost_delta', 'amount': abs(int(match.group('amount')))}
    if SCALED_RANDOM_RE.search(text.strip()) is not None:
        return {'kind': 'scaled_random_damage'}
    return None


def apply(actions, side, text, result):
    """把从句施加到主句创建/抽取的实例上；返回回执（不改则空）。"""
    plan_ = plan(text)
    if plan_ is None or not isinstance(result, dict):
        return {}
    gs = actions.gs

    if plan_['kind'] == 'hand_cost_delta':
        ids = list(result.get('drawn') or [])
        if not ids:
            gs.log.append(('instance_clause_no_targets', 'hand_cost_delta', None))
            return {}
        ledger = getattr(gs, 'temporary_costs', None)
        if ledger is None:
            ledger = {'self': [], 'opp': []}
            gs.temporary_costs = ledger
        entries = []
        for iid in ids:
            inst = gs.find(iid)
            if inst is None:
                entries.append({'inst': iid, 'ok': False, 'reason': '实例不可解析'})
                continue
            inst.cost_delta -= plan_['amount']
            ledger[side].append((iid, -plan_['amount']))
            entries.append({'inst': iid, 'card_id': inst.card_id, 'ok': True,
                            'cost_delta': inst.cost_delta,
                            'current_cost': inst.current_cost(gs.facts, gs=gs)})
        gs.log.append(('instance_clause_applied', 'hand_cost_delta', side, len(entries)))
        return {'kind': 'hand_cost_delta', 'amount': plan_['amount'], 'entries': entries,
                'temporary': True, 'assumption': ASSUMPTION}

    if plan_['kind'] == 'scaled_random_damage':
        ids = []
        for key in ('placed', 'added', 'made', 'created'):
            value = result.get(key)
            if isinstance(value, list) and value:
                ids = list(value)
                break
        if not ids:
            gs.log.append(('instance_clause_no_targets', 'scaled_random_damage', None))
            return {}
        source = gs.find(ids[0])
        if source is None:
            gs.log.append(('instance_clause_no_targets', 'scaled_random_damage', ids[0]))
            return {}
        stats = source.current_stats(gs.facts, gs=gs)
        attack = stats['attack'] if isinstance(stats, dict) else stats[0]
        enemy_side = 'opp' if side == 'self' else 'self'
        enemies = list(gs.players[enemy_side].units_on_board())
        if not enemies:
            gs.log.append(('instance_clause_no_enemy', 'scaled_random_damage', None))
            return {'kind': 'scaled_random_damage', 'ok': False, 'reason': '敌方场上没有单位',
                    'amount': attack, 'assumption': ASSUMPTION}
        import random_ops
        target = random_ops.effect_rng(actions).choose(enemies)
        from damage import damage_unit
        damage_unit(actions, target, attack)
        gs.log.append(('instance_clause_applied', 'scaled_random_damage', side, target.inst, attack))
        return {'kind': 'scaled_random_damage', 'ok': True, 'source': source.inst,
                'amount': attack, 'target': target.inst, 'damage': target.damage,
                'assumption': ASSUMPTION}
    return {}
