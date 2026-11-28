r"""**轮 177 批：5 张简单指令/静态卡**（ITEM-0091；机制族＝既有原语组合，零新底座）。

  · `supply_drop`「使 1 个坦克或步兵获得 +4 防御力和守护，失去烟幕。」——指令·选靶（R41）；
    目标限兵种坦克/步兵；写 `defense_delta +4`、授予 `guard`、置 `lost_smokescreen=True`。
  · `scorched_earth`「使所有单位的行动花费为 4。」——双方场上所有单位：把 `action_cost_delta`
    **设为**（4 − 印刷 operation_cost），并登记临时账（`直到`未写 ⇒ 常驻到本局，见 ASSUMPTION）。
  · `patriotic_firestorm`「本回合，友方支援阵线所有单位具有 +2 攻击力。」——临时账（`temporary_buffs`，
    与 `temporary_buff` 同口径，回合结束回收），只作用于**支援阵线**友方单位。
  · `irregular_recruits`「随机将总计 2 张"轻步兵"和/或"爆破"加入手中。」——引擎 RNG 从
    `['light_infantry','blast']` 各取若干（总数 2、可重复），逐张 `copy_ops.copy_to_hand` 入手（手牌上限判定同源）。
  · `colonial_dreams`「手牌中单位数最多的玩家抽 2 张牌。」——比较双方**手牌中单位牌数**；
    唯一多者抽 2 张；**平局零动作**（未核实平局口径，写 ASSUMPTION）。
"""
import re

from effect_registry import declare_combined, declare_priority, pattern
from facts import SUPPORT

import copy_ops
import random_ops
import temporary_keywords  # noqa: F401  （同族口径：临时账的统一说明）

declare_combined(('supply_drop_guard_tank_infantry', 'scorched_earth_action_cost_four',
                  'temp_support_attack', 'random_two_named_tokens', 'chinese_draw_by_unit_count'))
declare_priority(('supply_drop_guard_tank_infantry', 'scorched_earth_action_cost_four',
                  'temp_support_attack', 'random_two_named_tokens', 'chinese_draw_by_unit_count'))

SUPPLY_RE = re.compile(r'^使 *1 *个坦克或步兵获得 *\+4 *防御力和守护 *[，,]\s*失去烟幕 *。?$')
SCORCH_RE = re.compile(r'^使所有单位的行动花费为 *4 *。?$')
PATRIOTIC_RE = re.compile(r'^本回合 *[，,]\s*友方支援阵线所有单位具有 *\+2 *攻击力 *。?$')
IRREGULAR_RE = re.compile(r'^随机将总计 *2 *张“[^”]+”和/或“[^”]+”加入手中 *。?$')
DREAMS_RE = re.compile(r'^手牌中单位数最多的玩家抽 *2 *张牌 *。?$')

ASSUMPTION = ('枪：`scorched_earth` 未写期限 ⇒ 视为常驻到本局；`colonial_dreams` 平局零动作（未核实）；'
              '`irregular_recruits` 的"和/或"按每张独立随机（同种子可复现）')


@pattern('supply_drop_guard_tank_infantry')
def _supply_drop(actions, side, text, card_id):
    if SUPPLY_RE.match((text or '').strip()) is None:
        return None

    def run(actions_, side_, target=None, **_ignored):
        gs = actions_.gs
        if target is None or not hasattr(target, 'card_id'):
            return {'ok': False, 'reason': '需要指定 1 个坦克或步兵（未给 target）'}
        if getattr(target, 'owner', None) != side_:
            return {'ok': False, 'reason': '目标必须是友方单位'}
        if gs.facts.get(target.card_id).get('type') not in ('tank', 'infantry'):
            return {'ok': False, 'reason': '目标必须是坦克或步兵'}
        target.defense_delta += 4
        granted = getattr(target, 'granted_keywords', None)
        if granted is None:
            granted = set()
            target.granted_keywords = granted
        granted.add('guard')
        target.lost_smokescreen = True
        gs.log.append(('supply_drop', side_, target.inst))
        return {'ok': True, 'target': target.inst, 'defense': 4, 'keyword': 'guard',
                'assumption': ASSUMPTION}

    return {'name': 'supply_drop_guard_tank_infantry', 'run': run,
            'requires_target': True, 'player_target': True, 'assumption': ASSUMPTION}


@pattern('scorched_earth_action_cost_four')
def _scorched_earth(actions, side, text, card_id):
    if SCORCH_RE.match((text or '').strip()) is None:
        return None

    def run(actions_, side_, target=None, **_ignored):
        gs = actions_.gs
        changed = []
        for player_side in ('self', 'opp'):
            for inst in gs.players[player_side].units_on_board():
                printed = int(gs.facts.get(inst.card_id).get('operation_cost') or 0)
                inst.action_cost_delta = 4 - printed
                changed.append(inst.inst)
        gs.log.append(('scorched_earth', side_, len(changed)))
        return {'ok': True, 'changed': changed, 'assumption': ASSUMPTION}

    return {'name': 'scorched_earth_action_cost_four', 'run': run,
            'requires_target': False, 'assumption': ASSUMPTION}


@pattern('temp_support_attack')
def _patriotic_firestorm(actions, side, text, card_id):
    if PATRIOTIC_RE.match((text or '').strip()) is None:
        return None

    def run(actions_, side_, target=None, **_ignored):
        gs = actions_.gs
        touched = []
        for inst in gs.players[side_].lane(SUPPORT):
            if inst is None:
                continue
            inst.temporary_buffs.append((gs.turn, 2, 0))
            inst.attack_delta += 2
            touched.append(inst.inst)
        gs.log.append(('patriotic_firestorm', side_, touched))
        return {'ok': True, 'touched': touched, 'attack': 2, 'assumption': ASSUMPTION}

    return {'name': 'temp_support_attack', 'run': run, 'requires_target': False,
            'assumption': ASSUMPTION}


@pattern('random_two_named_tokens')
def _irregular_recruits(actions, side, text, card_id):
    if IRREGULAR_RE.match((text or '').strip()) is None:
        return None

    def run(actions_, side_, target=None, **_ignored):
        gs = actions_.gs
        rng = random_ops.effect_rng(actions_)
        pool = ['light_infantry', 'blast']
        made = []
        for _ in range(2):
            choice = rng.choose(pool)
            result = copy_ops.copy_to_hand(gs, choice, side_,
                                           mutations=getattr(actions_, 'mutations', None))
            made.append({'card_id': choice, 'result': result})
        return {'ok': True, 'made': made, 'assumption': ASSUMPTION}

    return {'name': 'random_two_named_tokens', 'run': run, 'requires_target': False,
            'assumption': ASSUMPTION}


@pattern('chinese_draw_by_unit_count')
def _colonial_dreams(actions, side, text, card_id):
    if DREAMS_RE.match((text or '').strip()) is None:
        return None

    def run(actions_, side_, target=None, **_ignored):
        from deck import Deck
        gs = actions_.gs
        counts = {}
        for player_side in ('self', 'opp'):
            counts[player_side] = sum(1 for c in gs.players[player_side].hand
                                      if gs.facts.get(c.card_id).get('type') in
                                      ('infantry', 'tank', 'fighter', 'bomber', 'artillery', 'destroyer'))
        if counts['self'] == counts['opp']:
            return {'ok': True, 'draw': None, 'counts': counts,
                    'reason': '双方手牌单位数相同 ⇒ 平局零动作（未核实口径）',
                    'assumption': ASSUMPTION}
        winner = 'self' if counts['self'] > counts['opp'] else 'opp'
        deck = getattr(actions_, 'deck', None) or Deck(gs)
        result = deck.draw(winner, 2, actions=actions_)
        actions_.drain_events()
        return {'ok': True, 'draw': result, 'winner': winner, 'counts': counts,
                'assumption': ASSUMPTION}

    return {'name': 'chinese_draw_by_unit_count', 'run': run, 'requires_target': False,
            'assumption': ASSUMPTION}
