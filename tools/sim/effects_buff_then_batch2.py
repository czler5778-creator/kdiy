"""**「buff 目标/全体 + 另一效果」第二批**（goal 轮 100）。

修复对象（轮 98 探针确认的剩余候选中的两张，均**不需要新机制**）：
  · `respite`「使所有友方单位获得 +1+3。使敌方总部获得 +5 防御力。」
    —— 整卡被 `aoe_buff_friendly` 吃掉 ⇒ **敌方总部防御句丢失**；
  · `uss_the_sullivans`「使 1 个单位和卡组顶的单位获得 +1+1。抽 1 张牌。」
    —— 整卡被 `draw` 吃掉 ⇒ **双目标 buff 丢失**。

两个整句锚定模板（`declare_priority`＋**`declare_combined`** 独家结算），子句按牌文顺序：
  · `aoe_buff_then_enemy_hq_defense`：全体友方 +A+B → 敌方总部 +N 防御力（复用 `hq_defense` 的 run）；
  · `buff_target_and_deck_top_then_draw`：目标 +A+B → 卡组顶单位 +A+B → 抽 N 张。
未核实（写进 assumption）：「使敌方总部获得 +N 防御力」按**牌文持有者视角**给对方总部加防御。
"""
import re

from effect_registry import declare_combined, declare_priority, pattern

import effect_lang

declare_priority(('aoe_buff_then_enemy_hq_defense', 'buff_target_and_deck_top_then_draw'))
declare_combined(('aoe_buff_then_enemy_hq_defense', 'buff_target_and_deck_top_then_draw'))

ASSUMPTION = ('子句按牌文顺序结算；后半句复用既有模板的 run（不重复实现）；'
              '"使敌方总部获得 +N 防御力"按牌文持有者视角给对方总部加')

_AOE_HQ_RE = re.compile(
    r'^使所有友方单位获得 *\+(?P<atk>\d+)\+(?P<def>\d+)\s*。\s*'
    r'使敌方总部获得 *\+(?P<hq>\d+) *防御力\s*。?$')
_BUFF_DECKTOP_DRAW_RE = re.compile(
    r'^使 *1 *个单位和卡组顶的单位获得 *\+(?P<atk>\d+)\+(?P<def>\d+)\s*。\s*'
    r'抽 *(?P<draw>\d+) *张牌\s*。?$')


@pattern('aoe_buff_then_enemy_hq_defense')
def _aoe_buff_then_enemy_hq(actions, side, text, card_id):
    match = _AOE_HQ_RE.match((text or '').strip())
    if match is None:
        return None
    atk, defense, hq = (int(match.group('atk')), int(match.group('def')), int(match.group('hq')))

    def run(actions_, side_, target=None, **_ignored):
        gs = actions_.gs
        touched = []
        for unit in gs.players[side_].units_on_board():
            unit.attack_delta += atk
            unit.defense_delta += defense
            touched.append(unit.inst)
        steps = [{'step': 'aoe_buff', 'attack': atk, 'defense': defense, 'touched': touched}]
        enemy = 'opp' if side_ == 'self' else 'self'
        compiled = effect_lang.compile_effect('使友方总部获得 +%d 防御力。' % hq)
        if compiled is not None:
            steps.append({'step': 'enemy_hq_defense', 'result': compiled['run'](actions_, enemy)})
        return {'ok': True, 'steps': steps, 'assumption': ASSUMPTION}

    return {'name': 'aoe_buff_then_enemy_hq_defense', 'run': run, 'requires_target': False,
            'assumption': ASSUMPTION}


@pattern('buff_target_and_deck_top_then_draw')
def _buff_target_and_deck_top_then_draw(actions, side, text, card_id):
    match = _BUFF_DECKTOP_DRAW_RE.match((text or '').strip())
    if match is None:
        return None
    atk, defense, draw_n = (int(match.group('atk')), int(match.group('def')), int(match.group('draw')))

    def run(actions_, side_, target=None, **_ignored):
        if target is None:
            return {'ok': False, 'reason': '该效果需要指定目标'}
        gs = actions_.gs
        target.attack_delta += atk
        target.defense_delta += defense
        steps = [{'step': 'buff_target', 'target': getattr(target, 'inst', None),
                  'attack': atk, 'defense': defense}]
        player = gs.players[side_]
        if player.deck:
            top = player.deck[0]
            top.attack_delta += atk
            top.defense_delta += defense
            steps.append({'step': 'buff_deck_top', 'target': getattr(top, 'inst', None),
                          'attack': atk, 'defense': defense})
        else:
            steps.append({'step': 'buff_deck_top', 'skipped': 'deck_empty'})
        deck = getattr(actions_, 'deck', None)
        if deck is not None and draw_n:
            steps.append({'step': 'draw', 'result': deck.draw(side_, draw_n, actions_)})
        return {'ok': True, 'steps': steps, 'assumption': ASSUMPTION}

    return {'name': 'buff_target_and_deck_top_then_draw', 'run': run, 'requires_target': True,
            'assumption': ASSUMPTION}
