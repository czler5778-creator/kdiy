"""**`resistance_council` 三句复合模板**（goal 轮 102）。

官方 EN：「Pin target unit. Deal 1 damage to the enemy HQ. Add a RESISTANCE card to the enemy deck.」
中：「压制 1 个单位。对敌方总部造成 1 点伤害。将 1 张“抵抗”加入敌方卡组。」

修复前：整卡被单句模板 `suppress` 吃掉 ⇒ 后两句（总部伤害／塞牌）静默丢失（轮 98 探针确认）。
本层锚定整句（`declare_combined` 独家结算），三句按牌文顺序、复用既有子句模板的 run：
  ① `suppress`（压制目标）② `damage_hq`（对敌方总部 1 点）③ `named_into_enemy_deck`（塞"抵抗"入敌方卡组）。
"""
import re

from effect_registry import declare_combined, declare_priority, pattern

import effect_lang

declare_priority(('pin_then_hq_damage_then_enemy_deck',))
declare_combined(('pin_then_hq_damage_then_enemy_deck',))

TEXT_RE = re.compile(
    r'^压制 *(?P<pin>\d+) *个单位\s*。\s*'
    r'对敌方总部造成 *(?P<dmg>\d+) *点伤害\s*。\s*'
    r'将 *1 *张“(?P<named>[^”]+)”加入敌方卡组\s*。?$')

ASSUMPTION = ('三句按牌文顺序结算；子句复用既有模板的 run（`suppress`／`damage_hq`／`named_into_enemy_deck`），'
              '不重复实现；「对敌方总部」＝施放方的对手')


@pattern('pin_then_hq_damage_then_enemy_deck')
def _pin_hq_deck(actions, side, text, card_id):
    match = TEXT_RE.match((text or '').strip())
    if match is None:
        return None
    dmg = int(match.group('dmg'))
    named = match.group('named')

    def run(actions_, side_, target=None, **_ignored):
        if target is None:
            return {'ok': False, 'reason': '该效果需要指定目标（压制 1 个单位）'}
        gs = actions_.gs
        enemy = 'opp' if side_ == 'self' else 'self'
        steps = []
        suppress = effect_lang.compile_effect('压制 1 个单位。')
        if suppress is None:
            return {'ok': False, 'reason': '压制模板缺失'}
        steps.append({'step': 'suppress', 'result': suppress['run'](actions_, side_, target=target)})
        hq = effect_lang.compile_effect('对敌方总部造成 %d 点伤害。' % dmg)
        if hq is not None:
            steps.append({'step': 'damage_enemy_hq', 'result': hq['run'](actions_, side_, target=enemy)})
        add = effect_lang.compile_effect('将 1 张“%s”加入敌方卡组。' % named)
        if add is not None:
            # 注意：`named_into_enemy_deck` 的 `side_` 是**施放方**（内部取对手），不是接收方
            steps.append({'step': 'named_into_enemy_deck',
                          'result': add['run'](actions_, side_)})
        return {'ok': True, 'steps': steps, 'assumption': ASSUMPTION}

    return {'name': 'pin_then_hq_damage_then_enemy_deck', 'run': run,
            'requires_target': True, 'assumption': ASSUMPTION}
