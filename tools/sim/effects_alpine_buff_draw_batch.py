"""**`eastern_front_bound`**（goal 轮 113）：「使所有友方山地单位获得 +1+1，抽 1 张山地单位。」
（EN「Give your Alpine units +1+1. Draw an Alpine unit from your deck.」）

此前整卡编译为 **None**（两句都不单独匹配整卡）。
本模板**整句锚定**（`declare_combined` 独家结算），两句按牌文顺序：
  ① 对**友方山地单位**永久 +1/+1（词判定复用 `card_word_filters.matches_word`，山地＝`alpine` 属性）；
  ② 从牌库抽 1 张**山地牌**（复用 `draw_filtered_by_word` 的 run）。
未核实（写进 assumption）：牌文写「山地**单位**」，本实现按"山地牌"检索——
卡池里 `alpine` 只出现在单位上，两者等价（若后续出现山地指令需回来收紧）。
"""
import re

from effect_registry import declare_combined, declare_priority, pattern

import card_word_filters
import effect_lang

declare_priority(('alpine_buff_then_draw_alpine',))
declare_combined(('alpine_buff_then_draw_alpine',))

TEXT_RE = re.compile(
    r'^使所有友方(?P<word>[^，。]{1,6})单位获得 *\+(?P<atk>\d+)\+(?P<def>\d+)\s*[，,]\s*'
    r'抽 *(?P<count>\d+) *张(?P<draw_word>[^，。]{1,6})单位\s*。?$')

ASSUMPTION = ('「抽 N 张<词>单位」按 `<词>牌` 检索（卡池里 alpine 只在单位上 ⇒ 等价；'
              '若出现山地指令需收紧）；buff 为**永久**（牌文无"本回合"）')


@pattern('alpine_buff_then_draw_alpine')
def _alpine_buff_then_draw(actions, side, text, card_id):
    match = TEXT_RE.match((text or '').strip())
    if match is None:
        return None
    word = match.group('word').strip()
    atk, defense = int(match.group('atk')), int(match.group('def'))
    count = int(match.group('count'))
    draw_word = match.group('draw_word').strip()

    def run(actions_, side_, target=None, **_ignored):
        gs = actions_.gs
        touched = []
        for unit in gs.players[side_].units_on_board():
            matched = card_word_filters.matches_word(
                gs.facts, unit, word, context={'gs': gs}) is True
            if not matched:
                continue
            unit.attack_delta += atk
            unit.defense_delta += defense
            touched.append(unit.inst)
        steps = [{'step': 'buff_units', 'word': word, 'attack': atk,
                  'defense': defense, 'touched': touched}]
        draw = effect_lang.compile_effect('抽 %d 张%s牌。' % (count, draw_word))
        if draw is not None:
            steps.append({'step': 'draw', 'result': draw['run'](actions_, side_)})
        return {'ok': True, 'steps': steps, 'assumption': ASSUMPTION}

    return {'name': 'alpine_buff_then_draw_alpine', 'run': run,
            'requires_target': False, 'assumption': ASSUMPTION}
