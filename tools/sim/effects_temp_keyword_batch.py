"""**临时词条批**（ITEM-0091，goal 轮 170；W-08；依据 R42「奋战＝fury」）。

`burst_of_fire`「使 1 个友方战斗机具有 +1 攻击力和奋战，直到回合结束。」
——旧模板 `temporary_buff` 只做 +1 攻击力、**「奋战」被静默丢弃（半执行）**。
本层整句锚定模板 `temporary_buff_and_keyword`：
  · 目标必须是**战斗机**（牌文点名，`requires_target`，指令使用时选靶 ⇒ R41 合法）；
  · 写既有 `temporary_buffs`（(回合, +攻击, 防御) 同口径）；
  · 「奋战」按 R42 映射为 `fury`，经新层 `temporary_keywords.grant` 记账（**直到回合结束**到期，
    到期点复用 `Instance.expire_temporary_buffs`，不新增 turn_flow 调用点）。
"""
import re

from effect_registry import declare_combined, declare_priority, pattern

import keywords as keyword_tools
import temporary_keywords

declare_combined(('temporary_buff_and_keyword',))
declare_priority(('temporary_buff_and_keyword',))

TEXT_RE = re.compile(
    r'^使 *1 *个友方战斗机具有 *(?P<attack>[+-]\d+) *攻击力和(?P<word>奋战) *，*直到回合结束 *。?$')

ASSUMPTION = ('「奋战」＝fury（R42）；"直到回合结束"用 temporary_keywords（与 temporary_buffs 同一到期点）；'
              '目标必须是战斗机（指令使用时选靶，R41）')


@pattern('temporary_buff_and_keyword')
def _temporary_buff_and_keyword(actions, side, text, card_id):
    match = TEXT_RE.match((text or '').strip())
    if match is None:
        return None
    attack = int(match.group('attack'))
    word = match.group('word')
    keyword = keyword_tools.attribute_for_word(word)
    if keyword is None:
        return None

    def run(actions_, side_, target=None, **_ignored):
        gs = actions_.gs
        if target is None or not hasattr(target, 'card_id'):
            return {'ok': False, 'reason': '需要指定 1 个友方战斗机（未给 target）'}
        if getattr(target, 'owner', None) != side_:
            return {'ok': False, 'reason': '目标必须是友方单位'}
        if gs.facts.get(target.card_id).get('type') != 'fighter':
            return {'ok': False, 'reason': '目标必须是战斗机'}
        target.temporary_buffs.append((gs.turn, attack, 0))
        target.attack_delta += attack
        temporary_keywords.grant(gs, target, keyword)
        gs.log.append(('temporary_buff_and_keyword', side_, getattr(target, 'inst', None),
                       attack, keyword))
        return {'ok': True, 'target': getattr(target, 'inst', None), 'attack': attack,
                'keyword': keyword, 'assumption': ASSUMPTION}

    return {'name': 'temporary_buff_and_keyword', 'attack': attack, 'keyword': keyword,
            'run': run, 'requires_target': True, 'player_target': True,
            'assumption': ASSUMPTION}
