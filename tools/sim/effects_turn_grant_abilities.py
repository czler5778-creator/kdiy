"""被授予的**回合开始/结束**能力：整句模板（W-02 授予余量第二批，轮 135）。

两张卡的授予内层是回合时序触发（此前 `plan_grant` 如实拒绝、且回合执行器未逐片化）：
  · `frontal_defense`「使 1 个友方单位获得：“友方回合结束时，对所有单位造成 1 点伤害。”」
    → 由 `turn_flow.end` 的 **授予片段** 逐片派发（本轮新增）
  · `stealth_mission`「使 1 个友方单位获得：“友方回合开始时，移除本单位，获得 6 个指挥点并抽 3 张牌。”」
    → 由 `turn_flow.begin` 的授予片段逐片派发（既有）；内层整句由本层模板接管
      （`compile_effect` 单独编译该句只会命中 `grant_cp`，会**静默丢失**"移除本单位／抽 3 张"）

口径（assumption，未核实项不猜）：
  · 「移除本单位」＝离场到 `removed` 区（与既有移除语义同口径），不是消灭、不进弃牌堆；
  · 获得 6 个指挥点＝当前指挥点 +6（不设上限，回合开始补满发生在该能力之前）；
  · 抽 3 张＝既有 `deck.draw`（含疲劳与手牌上限口径）。
"""
import re

from effect_registry import declare_combined, declare_priority, pattern

TEMPLATES = ('turn_start_remove_self_gain_cp_draw',)
declare_priority(TEMPLATES)
declare_combined(TEMPLATES)

# 句首「友方回合开始时，」会被 `mask_trigger_clauses` 掩成等长 〇（**恰好 7 个**）；
# 整句锚定模板必须在掩码形态下也命中，否则 compile_effect 只会命中文档模板 `grant_cp`（半执行）。
TEXT_RE = re.compile(r'^(?:友方回合开始时|〇{7})\s*[，,]\s*移除本单位\s*[，,]\s*'
                     r'获得\s*(?P<cp>\d+)\s*个指挥点并抽\s*(?P<draw>\d+)\s*张牌。?$')

ASSUMPTION = ('"移除本单位"＝离场到 removed 区（非消灭/不进弃牌）；+N 指挥点不设上限；抽牌走既有 deck.draw')


@pattern('turn_start_remove_self_gain_cp_draw')
def _turn_start_remove_self_gain_cp_draw(actions, side, text, card_id):
    match = TEXT_RE.match((text or '').strip())
    if match is None:
        return None
    cp_gain = int(match.group('cp'))
    draw_count = int(match.group('draw'))

    def run(actions_, side_, target=None, **_ignored):
        gs = actions_.gs
        unit = target
        if unit is None:
            return {'ok': False, 'reason': '缺少本单位实例（自指模板必须由执行器传入）'}
        if getattr(unit, 'zone', None) not in ('support', 'frontline'):
            return {'ok': False, 'reason': '本单位不在场上'}
        player = gs.players[side_]
        player.remove_from_board(unit)
        unit.move_to('removed')
        from actions import Mutation
        actions_.mutations.append(Mutation('remove_self', unit, reason='移除本单位'))
        gs.log.append(('turn_start_remove_self', unit.inst, side_))
        player.command_points += cp_gain
        drawn = actions_.deck.draw(side_, draw_count, actions_)
        gs.log.append(('turn_start_gain_cp_draw', unit.inst, cp_gain, draw_count,
                       list(drawn['drawn']), drawn['fatigue_damage']))
        return {'ok': True, 'removed': unit.inst, 'cp_gain': cp_gain,
                'drawn': list(drawn['drawn']), 'fatigue_damage': drawn['fatigue_damage'],
                'assumption': ASSUMPTION}
    return {'name': 'turn_start_remove_self_gain_cp_draw', 'run': run,
            'self_instance': True, 'assumption': ASSUMPTION}
