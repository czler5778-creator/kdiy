"""**明牌牌批**（ITEM-0091，goal 轮 163；依据所有者裁定 R42「明牌按状态建模」）。

三张（此前整卡 unmatched；官方 EN 原文入模块，`revealed_state.py` 提供明牌账本）：
  · `act_on_the_intel`「对 1 个敌方目标造成等同于敌方明牌数量的伤害。」（指令·**使用时选靶**，符合 R41）
  · `agency_africa`「随机将 1 张敌方明牌的复制加入手牌。」
  · `orp_orze`「使 1 张敌方明牌获得 +2 花费。」（指令·使用时选靶＝选那张明牌）

两张**不做**（记承接）：
  · `lysander_pl`「敌方使用明牌时，对其总部造成 1 点伤害。」——被动触发观察者，需要"使用明牌"事件派发点；
  · `infiltrate`「每个友方突击队随机对 1 个敌方目标造成等同于敌方明牌数的伤害。」——"突击队"词条闭集无依据。

未核实（写进 ASSUMPTION）：`act_on_the_intel` 的目标可为**单位或总部**（`HQ` 哨兵），伤害按**敌方**（施放者对手）
明牌数计；`orp_orze` 的"+2 花费"写 `cost_delta`（手牌里读取，与既有"手牌费用"修正同通道）。
"""
import re

from effect_registry import declare_priority, pattern

import copy_ops
import random_ops
import revealed_state
import revealed_intel_bridge as bridge

declare_priority(('intel_revealed_damage', 'copy_random_enemy_revealed', 'revealed_cost_delta'))

DAMAGE_RE = re.compile(r'^对 *1 *个敌方目标造成等同于敌方明牌数量的伤害 *。?$')
COPY_RE = re.compile(r'^随机将 *1 *张敌方明牌的复制加入手牌 *。?$')
COST_RE = re.compile(r'^使 *1 *张敌方明牌获得 *\+(?P<delta>\d+) *花费 *。?$')

ASSUMPTION = ('明牌＝手牌中身份已知的牌（revealed_state 账本）；"敌方明牌"按施放者对手的手牌计；'
              '`act_on_the_intel` 目标可为单位或总部（HQ 哨兵）；+花费写 cost_delta')


def _enemy(side):
    return 'opp' if side == 'self' else 'self'


@pattern('intel_revealed_damage')
def _intel_revealed_damage(actions, side, text, card_id):
    if DAMAGE_RE.match((text or '').strip()) is None:
        return None

    def run(actions_, side_, target=None, **_ignored):
        from damage import damage_hq, damage_unit
        gs = actions_.gs
        if target is None:
            return {'ok': False, 'reason': '需要指定 1 个敌方目标（单位或总部）'}
        amount = bridge.count(gs, _enemy(side_))
        if target == 'HQ':
            result = damage_hq(actions_, _enemy(side_), amount, source='明牌')
            kind = 'HQ'
        else:
            owner = getattr(target, 'owner', None)
            if owner != _enemy(side_):
                return {'ok': False, 'reason': '目标必须是敌方单位（或 HQ 哨兵）'}
            result = damage_unit(actions_, target, amount, source='明牌')
            kind = 'unit'
        gs.log.append(('intel_revealed_damage', side_, kind, amount))
        return {'ok': True, 'target_kind': kind, 'amount': amount, 'result': result,
                'assumption': ASSUMPTION}

    return {'name': 'intel_revealed_damage', 'run': run, 'requires_target': True,
            'player_target': True, 'assumption': ASSUMPTION}


@pattern('copy_random_enemy_revealed')
def _copy_random_enemy_revealed(actions, side, text, card_id):
    if COPY_RE.match((text or '').strip()) is None:
        return None

    def run(actions_, side_, target=None, **_ignored):
        gs = actions_.gs
        pool = bridge.revealed_in_hand(gs, _enemy(side_))
        if not pool:
            return {'ok': False, 'reason': '敌方没有明牌（明牌账本为空）'}
        rng = random_ops.effect_rng(actions_)
        picked = rng.choose(pool)
        result = copy_ops.copy_to_hand(gs, picked.card_id, side_,
                                       mutations=getattr(actions_, 'mutations', None))
        gs.log.append(('copy_random_enemy_revealed', side_, picked.card_id))
        return {'ok': True, 'copied': picked.card_id, 'result': result,
                'assumption': ASSUMPTION}

    return {'name': 'copy_random_enemy_revealed', 'run': run, 'requires_target': False,
            'assumption': ASSUMPTION}


@pattern('revealed_cost_delta')
def _revealed_cost_delta(actions, side, text, card_id):
    match = COST_RE.match((text or '').strip())
    if match is None:
        return None
    delta = int(match.group('delta'))

    def run(actions_, side_, target=None, **_ignored):
        gs = actions_.gs
        if target is None or not hasattr(target, 'card_id'):
            return {'ok': False, 'reason': '需要指定 1 张敌方明牌（未给 target）'}
        if getattr(target, 'owner', None) != _enemy(side_):
            return {'ok': False, 'reason': '目标必须是敌方的牌'}
        if target not in bridge.revealed_in_hand(gs, _enemy(side_)):
            return {'ok': False, 'reason': '目标不是明牌（未在明牌账本中）'}
        target.cost_delta += delta
        gs.log.append(('revealed_cost_delta', side_, getattr(target, 'inst', None), delta))
        return {'ok': True, 'target': getattr(target, 'inst', None), 'delta': delta,
                'assumption': ASSUMPTION}

    return {'name': 'revealed_cost_delta', 'delta': delta, 'run': run,
            'requires_target': True, 'player_target': True, 'assumption': ASSUMPTION}
