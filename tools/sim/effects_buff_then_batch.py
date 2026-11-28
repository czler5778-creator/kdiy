"""**「先 buff 目标，再做另一件事」复合模板家族**（goal 轮 99）。

修复对象（轮 98 探针确认的 9 张候选里的一组）：整卡被**后半句**模板吃掉 ⇒ **前半句 buff 静默丢失**：
  · `aunt_frieda`「使 1 个友方步兵获得 +1+1。将 1 张“坦克机动”加入手中。」（整卡被 `add_named_to_hand` 吃掉）
  · `tank_maneuver`「使 1 个友方坦克获得 +2+1。将 1 张“空中支援”加入手中。」（同上）
  · `retribution_k`「使 1 个单位获得 +1+1。使其行动花费为 0 。」（整卡被 `set_cost_zero` 吃掉）

本层三个**整句锚定**模板（都 `declare_combined`：命中即丢弃其它子句命中）：
  · `buff_then_add_named`——buff 目标（面板修正）＋「将 1 张“X”加入手中」（复用 `add_named_to_hand` 的 run）；
  · `buff_then_cost_zero`——buff 目标＋「使其行动花费为 0」（复用 `set_cost_zero` 的 run）。
未核实（写进 assumption）：buff 的"获得 +A+B"按**本就由玩家指定的那个目标**结算（与 `self_buff` 同口径）。
"""
import re

from effect_registry import declare_combined, declare_priority, pattern

import effect_lang

declare_priority(('buff_then_add_named', 'buff_then_cost_zero'))
declare_combined(('buff_then_add_named', 'buff_then_cost_zero'))

ASSUMPTION = ('buff 由玩家指定的目标承受（与 `self_buff` 同口径）；后半句复用既有模板的 run，不重复实现')

_ADD_NAMED_RE = re.compile(
    r'^使 *1 *个(?P<scope>友方步兵|友方坦克|友方单位|单位)获得 *\+(?P<atk>\d+)\+(?P<def>\d+)\s*。\s*'
    r'将 *1 *张“(?P<named>[^”]+)”加入手中\s*。?$')
_COST_ZERO_RE = re.compile(
    r'^使 *1 *个单位获得 *\+(?P<atk>\d+)\+(?P<def>\d+)\s*。\s*使其行动花费为 *0\s*。?$')


def _buff(target, atk, defense):
    target.attack_delta += atk
    target.defense_delta += defense
    return {'target': getattr(target, 'inst', None), 'attack': atk, 'defense': defense}


@pattern('buff_then_add_named')
def _buff_then_add_named(actions, side, text, card_id):
    match = _ADD_NAMED_RE.match((text or '').strip())
    if match is None:
        return None
    atk, defense = int(match.group('atk')), int(match.group('def'))
    named = match.group('named')

    def run(actions_, side_, target=None, **_ignored):
        if target is None:
            return {'ok': False, 'reason': '该效果需要指定目标'}
        steps = [{'step': 'buff', **_buff(target, atk, defense)}]
        compiled = effect_lang.compile_effect('将 1 张“%s”加入手中。' % named)
        if compiled is None:
            return {'ok': False, 'reason': '"%s"没有加入手牌的模板' % named, 'steps': steps}
        steps.append({'step': 'add_named', 'result': compiled['run'](actions_, side_)})
        return {'ok': True, 'steps': steps, 'assumption': ASSUMPTION}

    return {'name': 'buff_then_add_named', 'run': run, 'requires_target': True,
            'assumption': ASSUMPTION}


@pattern('buff_then_cost_zero')
def _buff_then_cost_zero(actions, side, text, card_id):
    match = _COST_ZERO_RE.match((text or '').strip())
    if match is None:
        return None
    atk, defense = int(match.group('atk')), int(match.group('def'))

    def run(actions_, side_, target=None, **_ignored):
        if target is None:
            return {'ok': False, 'reason': '该效果需要指定目标'}
        steps = [{'step': 'buff', **_buff(target, atk, defense)}]
        compiled = effect_lang.compile_effect('使其行动花费为 0 。')
        if compiled is None:
            return {'ok': False, 'reason': '置 0 模板缺失', 'steps': steps}
        steps.append({'step': 'cost_zero', 'result': compiled['run'](actions_, side_, target=target)})
        return {'ok': True, 'steps': steps, 'assumption': ASSUMPTION}

    return {'name': 'buff_then_cost_zero', 'run': run, 'requires_target': True,
            'assumption': ASSUMPTION}
