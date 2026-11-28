"""**轮 176 批：4 张自包含指令卡**（ITEM-0091；机制族＝"单卡结算，复用既有原语"）。

本轮目标（提速后首批，4 张）：
  · `dilemma`「将 1 个单位的攻击力和行动花费交换。」——指令·使用时选靶（R41 合法）；
    交换"当前攻击力（面板值＋修正）"与"行动花费（`action_cost`）"，双方都写回**修正量**，保证可逆/可核。
  · `depths_of_winter`「移除所有单位。将等量"轻步兵"加入同一阵线。」——
    逐阵线统计被移除单位数，再在**原阵线**补等量 `light_infantry`（前线/支援各自补）。
  · `airdrop`「使前线 1 个敌方单位撤退。然后若前线没有单位，将 2 个"第 2 伞兵旅"加入前线。」——
    指令·使用时选靶（敌方前线单位）；撤退后若前线无任何单位 ⇒ 在**友方**前线加入 2 个 `2nd_parachute`。
  · `counterattack`「使所有友方老兵单位获得 +2+2。使每个友方单位随机与 1 个敌方单位战斗。」——
    先群体 +2+2（"老兵"依据＝`card_word_filters`），再逐友方单位随机与敌方单位战斗（复用 `effects_fight_batch.fight`）。
"""
import re

from effect_registry import declare_combined, declare_priority, pattern
from facts import FRONTLINE, SUPPORT

import card_word_filters
import random_ops

declare_combined(('swap_attack_and_action_cost', 'destroy_all_then_add_same_lane'))
declare_priority(('swap_attack_and_action_cost', 'destroy_all_then_add_same_lane',
                  'retreat_enemy_frontline_then_add_named', 'veteran_buff_then_random_fights'))

DILEMMA_RE = re.compile(r'^将 *1 *个单位的攻击力和行动花费交换 *。?$')
WINTER_RE = re.compile(r'^移除所有单位 *。\s*将等量“[^”]+”加入同一阵线 *。?$')
AIRDROP_RE = re.compile(
    r'^使前线 *1 *个敌方单位撤退 *。\s*然后若前线没有单位 *[，,]\s*将 *(?P<count>\d+) *个“[^”]+”加入前线 *。?$')
COUNTER_RE = re.compile(
    r'^使所有友方老兵单位获得 *\+(?P<atk>\d+)\+(?P<def>\d+) *。\s*使每个友方单位随机与 *1 *个敌方单位战斗 *。?$')

ASSUMPTION = ('行动花费＝印刷 operation_cost＋实例 action_cost_delta（不含棋盘光环，未核实加成是否参与交换）；'
              '"老兵"依据＝`card_word_filters`（VeteranOf 家族）；"战斗"复用 `effects_fight_batch.fight`；'
              '随机目标用引擎 RNG（同种子可复现）')


def _enemy(side):
    return 'opp' if side == 'self' else 'self'


def _add_to_lane(actions, side, lane, card_id, count):
    gs = actions.gs
    player = gs.players[side]
    placed = []
    for _ in range(count):
        if player.free_slots(lane) <= 0:
            break
        inst = gs.new_instance(card_id, side, lane)
        if player.place(inst, lane) is None:
            break
        inst.deployed_turn = gs.turn
        placed.append(inst.inst)
        gs.log.append(('add_to_lane', side, card_id, lane, inst.inst))
    return placed


@pattern('swap_attack_and_action_cost')
def _swap_attack_and_action_cost(actions, side, text, card_id):
    if DILEMMA_RE.match((text or '').strip()) is None:
        return None

    def run(actions_, side_, target=None, **_ignored):
        gs = actions_.gs
        if target is None or not hasattr(target, 'card_id'):
            return {'ok': False, 'reason': '需要指定 1 个单位（未给 target）'}
        printed = gs.facts.get(target.card_id)
        attack = int(target.current_stats(gs.facts, gs)['attack'])
        # 行动花费＝印刷 `operation_cost` ＋ 实例修正（**不含棋盘光环**，见 ASSUMPTION）
        action_cost = int(printed.get('operation_cost') or 0) + int(target.action_cost_delta)
        # 互换＝把"当前值"互相搬过去：按**差值**调整实例修正量（这样连换两次会回到原值，可逆）
        target.attack_delta += action_cost - attack
        target.action_cost_delta += attack - action_cost
        gs.log.append(('swap_attack_and_action_cost', side_, target.inst, attack, action_cost))
        return {'ok': True, 'target': target.inst, 'attack': attack, 'action_cost': action_cost,
                'assumption': ASSUMPTION}

    return {'name': 'swap_attack_and_action_cost', 'run': run, 'requires_target': True,
            'player_target': True, 'assumption': ASSUMPTION}


@pattern('destroy_all_then_add_same_lane')
def _destroy_all_then_add_same_lane(actions, side, text, card_id):
    match = WINTER_RE.match((text or '').strip())
    if match is None:
        return None

    def run(actions_, side_, target=None, **_ignored):
        from damage import destroy_unit
        gs = actions_.gs
        counts = {FRONTLINE: 0, SUPPORT: 0}
        victims = []
        for player_side in ('self', 'opp'):
            player = gs.players[player_side]
            for lane in (FRONTLINE, SUPPORT):
                for inst in list(player.lane(lane)):
                    if inst is None:
                        continue
                    counts[lane] += 1
                    victims.append(inst.inst)
                    destroy_unit(actions_, inst, reason='depths_of_winter')
        placed = {}
        for lane in (FRONTLINE, SUPPORT):
            if counts[lane]:
                placed[lane] = _add_to_lane(actions_, side_, lane, 'light_infantry', counts[lane])
        return {'ok': True, 'removed': victims, 'counts': counts, 'placed': placed,
                'assumption': ASSUMPTION}

    return {'name': 'destroy_all_then_add_same_lane', 'run': run, 'requires_target': False,
            'assumption': ASSUMPTION}


@pattern('retreat_enemy_frontline_then_add_named')
def _retreat_enemy_frontline_then_add_named(actions, side, text, card_id):
    match = AIRDROP_RE.match((text or '').strip())
    if match is None:
        return None
    count = int(match.group('count'))

    def run(actions_, side_, target=None, **_ignored):
        gs = actions_.gs
        enemy = _enemy(side_)
        if target is None or not hasattr(target, 'card_id'):
            return {'ok': False, 'reason': '需要指定 1 个敌方前线单位（未给 target）'}
        if getattr(target, 'owner', None) != enemy or getattr(target, 'zone', None) != FRONTLINE:
            return {'ok': False, 'reason': '目标必须是敌方**前线**单位'}
        result = actions_.retreat(enemy, target)
        if not result.get('ok'):
            return {'ok': False, 'reason': '撤退失败：%s' % result.get('reason')}
        frontline_empty = all(inst is None for inst in gs.players[enemy].frontline)
        placed = []
        if frontline_empty:
            placed = _add_to_lane(actions_, side_, FRONTLINE, '2nd_parachute', count)
        return {'ok': True, 'retreated': target.inst, 'frontline_empty': frontline_empty,
                'placed': placed, 'assumption': ASSUMPTION}

    return {'name': 'retreat_enemy_frontline_then_add_named', 'count': count, 'run': run,
            'requires_target': True, 'player_target': True, 'assumption': ASSUMPTION}


@pattern('veteran_buff_then_random_fights')
def _veteran_buff_then_random_fights(actions, side, text, card_id):
    match = COUNTER_RE.match((text or '').strip())
    if match is None:
        return None
    attack, defense = int(match.group('atk')), int(match.group('def'))

    def run(actions_, side_, target=None, **_ignored):
        from effects_fight_batch import fight
        gs = actions_.gs
        veterans = [inst for inst in gs.players[side_].units_on_board()
                    if card_word_filters.matches_word(gs.facts, inst, '老兵') is True]
        for inst in veterans:
            inst.attack_delta += attack
            inst.defense_delta += defense
        enemy_units = [inst for inst in gs.players[_enemy(side_)].units_on_board()]
        rng = random_ops.effect_rng(actions_)
        fights = []
        for inst in gs.players[side_].units_on_board():
            if not enemy_units:
                break
            opponent = rng.choose(enemy_units)
            result = fight(actions_, inst, opponent)
            fights.append({'attacker': inst.inst, 'defender': opponent.inst,
                           'result': result.get('ok')})
        return {'ok': True, 'buffed': [inst.inst for inst in veterans], 'fights': fights,
                'assumption': ASSUMPTION}

    return {'name': 'veteran_buff_then_random_fights', 'attack': attack, 'defense': defense,
            'run': run, 'requires_target': False, 'assumption': ASSUMPTION}
