r"""**杀伤触发 + 临时词条**（ITEM-0091，goal 轮 171；W-08 收尾）。

`hudson_mk_iii`「本单位消灭 1 个单位后，具有奋战，直到回合结束。」
——阻塞件已在轮 170 全部解除：①「奋战→fury」译名（R42）②临时词条到期账本（`temporary_keywords`）；
派发点＝`event_hooks.on_unit_killed`（`combat.attack` 确认目标离场后调用，`_compiled` 编译整卡正文）。

本模板（整句锚定，**同时接受掩码形**——`effect_lang._matches` 会把触发从句掩成「〇〇〇」再跑一遍）：
  `^(?:本单位(?:攻击并)?消灭 *\d* *个?(?:敌方)?单位(?:时|后)?|〇+)\s*[，,]\s*具有(?P<word>奋战) *，*直到回合结束 *。?$`
执行：把施放者自身（`target`＝attacker，`requires_victim=False` 时由 `on_unit_killed` 传入）的
「奋战」按 R42 映射为 `fury`，经 `temporary_keywords.grant` 记账（回合结束到期）。
"""
import re

from effect_registry import declare_combined, declare_priority, pattern

import keywords as keyword_tools
import temporary_keywords

declare_combined(('kill_then_temporary_keyword',))
declare_priority(('kill_then_temporary_keyword',))

TEXT_RE = re.compile(
    r'^(?:本单位(?:攻击并)?消灭 *\d* *个?(?:敌方)?单位(?:时|后)?|〇+)\s*[，,]\s*'
    r'具有(?P<word>奋战) *，*直到回合结束 *。?$')

ASSUMPTION = ('杀伤触发＝"目标被本次攻击消灭并离场"（沿用 event_hooks 既有边界：效果型消灭无消灭者归属）；'
              '「奋战」＝fury（R42）；「直到回合结束」用 temporary_keywords（与 temporary_buffs 同一到期点）')


@pattern('kill_then_temporary_keyword')
def _kill_then_temporary_keyword(actions, side, text, card_id):
    match = TEXT_RE.match((text or '').strip())
    if match is None:
        return None
    keyword = keyword_tools.attribute_for_word(match.group('word'))
    if keyword is None:
        return None

    def run(actions_, side_, target=None, **_ignored):
        gs = actions_.gs
        inst = target if target is not None and hasattr(target, 'card_id') else None
        if inst is None:
            return {'ok': False, 'reason': '杀伤触发需要施放者自身实例（未传入）'}
        temporary_keywords.grant(gs, inst, keyword)
        gs.log.append(('kill_temp_keyword', side_, getattr(inst, 'inst', None), keyword))
        return {'ok': True, 'source': getattr(inst, 'inst', None), 'keyword': keyword,
                'assumption': ASSUMPTION}

    return {'name': 'kill_then_temporary_keyword', 'keyword': keyword, 'run': run,
            'requires_target': False, 'self_instance': True, 'assumption': ASSUMPTION}
