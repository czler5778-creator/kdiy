"""**`retribution_i` 复合模板**（goal 轮 94）：四个子句按顺序结算。

牌文：「造成 3 点伤害。抽 3 张牌。额外获得 3 个指挥点槽。使所有友方单位获得 +3+3。」
官方 EN：「Deal 3 damage. Draw 3 cards. Gain 3 extra kredit slots. Your units get +3+3.」

此前整卡编译为 **None**（`damage_any_unit` 只认「对 1 个单位/对其造成 N 点伤害」这类显式宾语位，
裸「造成 3 点伤害。」不被吃 ⇒ 整卡无模板）。

本模板**锚定整句形状**（同 `the_tide_turns` 惯例），逐句用既有原语结算：
  ① `damage_unit(目标, 3)`（**目标由使用者指定**，与模拟器「伤害效果需指定目标」的既有口径一致）；
  ② 抽 3 张（走 `Deck.draw` 的疲劳/上限处理）；
  ③ 额外获得 3 个指挥点槽；
  ④ 所有友方单位 +3/+3（面板修正）。
未核实（写进 assumption）：**裸「造成 3 点伤害」的目标语义**——按模拟器既有约定"由使用者指定"处理。
"""
import re

from effect_registry import declare_combined, declare_priority, pattern

import effect_lang

declare_priority(('retribution_compound',))
# 整句锚定：本模板命中时丢弃其它子句命中（否则 `aoe_buff_friendly` 等会抢整句）
declare_combined(('retribution_compound',))

TEXT_RE = re.compile(
    r'^造成 *(?P<dmg>\d+) *点伤害\s*。\s*抽 *(?P<draw>\d+) *张牌\s*。\s*'
    r'额外获得 *(?P<slots>\d+) *个指挥点槽\s*。\s*使所有友方单位获得 *\+(?P<atk>\d+)\+(?P<def>\d+)\s*。?$')

ASSUMPTION = ('裸「造成 N 点伤害」的目标语义未在牌文中说明 ⇒ 按模拟器既有约定**由使用者指定目标**；'
              '四个子句按牌文顺序结算')


@pattern('retribution_compound')
def _retribution(actions, side, text, card_id):
    match = TEXT_RE.match((text or '').strip())
    if match is None:
        return None
    dmg = int(match.group('dmg'))
    draw_n = int(match.group('draw'))
    slots = int(match.group('slots'))
    atk = int(match.group('atk'))
    defense = int(match.group('def'))

    def run(actions_, side_, target=None, **_ignored):
        gs = actions_.gs
        steps = []
        if target is None:
            return {'ok': False, 'reason': '该效果需要指定目标（造成 %d 点伤害）' % dmg,
                    'assumption': ASSUMPTION}
        from damage import damage_unit
        dealt = damage_unit(actions_, target, dmg, source='retribution')
        steps.append({'step': 'damage', 'target': getattr(target, 'inst', None), 'dealt': dealt})
        deck = getattr(actions_, 'deck', None)
        drawn = {}
        if deck is not None and draw_n:
            drawn = deck.draw(side_, draw_n, actions_)
            steps.append({'step': 'draw', 'drawn': drawn.get('drawn'),
                          'fatigue_damage': drawn.get('fatigue_damage')})
        if slots:
            gs.players[side_].slots += slots
            steps.append({'step': 'slots', 'slots': gs.players[side_].slots})
        touched = []
        for unit in gs.players[side_].units_on_board():
            unit.attack_delta += atk
            unit.defense_delta += defense
            touched.append(unit.inst)
        steps.append({'step': 'buff', 'attack': atk, 'defense': defense, 'touched': touched})
        return {'ok': True, 'steps': steps, 'assumption': ASSUMPTION}

    return {'name': 'retribution_compound', 'run': run, 'requires_target': True,
            'assumption': ASSUMPTION}
