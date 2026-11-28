"""**指令路径的溢出伤害**（W-03 余量第一批，轮 132）。

三张真实卡（此前 `damage_any_unit` 单句模板吃掉整句 ⇒ **溢出子句静默丢失**，其中 2 张还被计数成"已接线"）：
  · `battery`「对 1 个单位造成 4 点伤害，溢出伤害转移到敌方总部。」
  · `arming_the_resistance`「对 1 个单位造成 5 点伤害。将等同于溢出伤害的“抵抗”加入敌方卡组。」
  · `firebomb`「对 1 个单位造成 5 点伤害，若剩余指挥点数不小于 2，随机将溢出的伤害分配至所有敌方目标。」

统一口径（assumption，写进返回值）：
  · **溢出伤害**＝本次伤害实际值 − 目标**伤害前剩余防御力**（`current_stats.defense − damage`，最低 0）；
    实际值取 `damage_unit` 的返回（被免疫/减伤时小于请求值 ⇒ 溢出按实际值重算）；
  · "敌方总部/敌方目标"＝**施放方的对手**；
  · 溢出为 0 时后置子句不执行、零状态改动（如实返回 `overflow=0`）；
  · `firebomb` 的"剩余指挥点数"＝执行期当前指挥点（扣费后，见 `play_order` 结算顺序），不足 2 时只打基础伤害
    （牌文写着"若剩余指挥点数不小于 2"⇒ 不足则不随机分配，如实返回 `condition=False`）。
"""
import re

from effect_registry import declare_combined, declare_priority, pattern

import effect_lang

TEMPLATES = ('order_damage_overflow_hq', 'order_damage_overflow_resistance',
             'order_damage_overflow_random')
declare_priority(TEMPLATES)
declare_combined(TEMPLATES)

HQ_RE = re.compile(r'^对 *1 *个单位造成 *(?P<dmg>\d+) *点伤害\s*[，,]\s*溢出伤害转移到敌方总部。?$')
RESISTANCE_RE = re.compile(r'^对 *1 *个单位造成 *(?P<dmg>\d+) *点伤害\s*。\s*'
                           r'将等同于溢出伤害的“(?P<named>[^”]+)”加入敌方卡组。?$')
RANDOM_RE = re.compile(r'^对 *1 *个单位造成 *(?P<dmg>\d+) *点伤害\s*[，,]\s*'
                       r'若剩余指挥点数不小于 *(?P<cp>\d+) *[，,]\s*'
                       r'随机将溢出的伤害分配至所有敌方目标。?$')

ASSUMPTION = ('溢出＝实际伤害 − 目标伤害前剩余防御力（最低 0，按 damage_unit 实际值重算）；'
              '"敌方总部/敌方目标"＝施放方的对手；溢出 0 时后置子句不执行；'
              'firebomb 的"剩余指挥点数"＝当前指挥点 − 本指令应付费用（扣费发生在 run 之后，'
              '应付费用由 play_order 写入 playing_order_cost）')


def _remaining_defense(target, gs):
    stats = target.current_stats(gs.facts, gs)
    return max(0, int(stats['defense']) - int(getattr(target, 'damage', 0) or 0))


def _apply_overflow_damage(actions, target, requested, source):
    """打基础伤害并返回 (实际伤害, 溢出)。"""
    from damage import damage_unit
    gs = actions.gs
    defense_before = _remaining_defense(target, gs)
    actual = damage_unit(actions, target, requested, source=source)
    overflow = max(0, int(actual) - defense_before)
    return int(actual), overflow, defense_before


def _opponent(side):
    return 'opp' if side == 'self' else 'self'


@pattern('order_damage_overflow_hq')
def _order_damage_overflow_hq(actions, side, text, card_id):
    match = HQ_RE.match((text or '').strip())
    if match is None:
        return None
    requested = int(match.group('dmg'))

    def run(actions_, side_, target=None, **_ignored):
        if target is None or getattr(target, 'zone', None) not in ('support', 'frontline'):
            return {'ok': False, 'reason': '溢出伤害指令需要战场上的目标单位'}
        actual, overflow, defense_before = _apply_overflow_damage(
            actions_, target, requested, source='指令溢出')
        out = {'ok': True, 'damage': requested, 'damage_dealt': actual,
               'defense_before': defense_before, 'overflow': overflow,
               'assumption': ASSUMPTION}
        if overflow:
            from damage import damage_hq
            out['hq_damage'] = damage_hq(actions_, _opponent(side_), overflow,
                                         source='指令溢出')
            actions_.gs.log.append(('order_overflow_hq', side_, overflow, out['hq_damage']))
        return out
    return {'name': 'order_damage_overflow_hq', 'run': run, 'requires_target': True,
            'assumption': ASSUMPTION}


@pattern('order_damage_overflow_resistance')
def _order_damage_overflow_resistance(actions, side, text, card_id):
    match = RESISTANCE_RE.match((text or '').strip())
    if match is None:
        return None
    requested = int(match.group('dmg'))
    named = match.group('named')

    def run(actions_, side_, target=None, **_ignored):
        if target is None or getattr(target, 'zone', None) not in ('support', 'frontline'):
            return {'ok': False, 'reason': '溢出伤害指令需要战场上的目标单位'}
        actual, overflow, defense_before = _apply_overflow_damage(
            actions_, target, requested, source='指令溢出')
        out = {'ok': True, 'damage': requested, 'damage_dealt': actual,
               'defense_before': defense_before, 'overflow': overflow,
               'named': named, 'added': 0, 'assumption': ASSUMPTION}
        if overflow:
            clause = effect_lang.compile_effect('将 %d 张“%s”加入敌方卡组。' % (overflow, named))
            if clause is None:
                return {'ok': False, 'reason': '抵抗塞牌子句未能编译', 'overflow': overflow}
            added = clause['run'](actions_, side_)
            out['added'] = added
            actions_.gs.log.append(('order_overflow_resistance', side_, overflow, named))
        return out
    return {'name': 'order_damage_overflow_resistance', 'run': run, 'requires_target': True,
            'assumption': ASSUMPTION}


@pattern('order_damage_overflow_random')
def _order_damage_overflow_random(actions, side, text, card_id):
    match = RANDOM_RE.match((text or '').strip())
    if match is None:
        return None
    requested = int(match.group('dmg'))
    cp_floor = int(match.group('cp'))

    def run(actions_, side_, target=None, **_ignored):
        if target is None or getattr(target, 'zone', None) not in ('support', 'frontline'):
            return {'ok': False, 'reason': '溢出伤害指令需要战场上的目标单位'}
        actual, overflow, defense_before = _apply_overflow_damage(
            actions_, target, requested, source='指令溢出')
        gs = actions_.gs
        # 扣费在模板 run **之后**（`play_order` 先结算再扣费）⇒「剩余指挥点数」＝当前指挥点 − 本指令应付费用
        # （应付费用由 `play_order` 在 run 前写入 `playing_order_cost`，含花费修正/加费/首张翻倍等既有口径）。
        cost = int(getattr(actions_, 'playing_order_cost', 0) or 0)
        remaining_cp = int(getattr(gs.players[side_], 'command_points', 0) or 0) - cost
        out = {'ok': True, 'damage': requested, 'damage_dealt': actual,
               'defense_before': defense_before, 'overflow': overflow,
               'remaining_cp': remaining_cp, 'cp_floor': cp_floor,
               'condition': remaining_cp >= cp_floor, 'assumption': ASSUMPTION}
        if overflow and out['condition']:
            import random_ops
            out['random_distribution'] = random_ops.split_damage_random(
                actions_, side_, overflow, source='指令溢出')
            gs.log.append(('order_overflow_random', side_, overflow, remaining_cp))
        return out
    return {'name': 'order_damage_overflow_random', 'run': run, 'requires_target': True,
            'assumption': ASSUMPTION}
