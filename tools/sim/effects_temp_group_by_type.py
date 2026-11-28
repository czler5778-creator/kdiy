"""goal 第 35 批：**按兵种过滤的临时群体攻击修正**（`heatwave`）。

牌文：「使所有陆军具有 +2 攻击力，空军具有 +3 攻击力，直到回合结束。」
  · 「所有陆军／空军」**不写阵营** ⇒ 双方同兵种单位都算（与族批 `temp_all_attack_then_suppress_unattacked`
    对「使所有单位」的裁定同口径，R3）；
  · 临时性复用**既有账本** `inst.temporary_buffs`（`(turn, attack, defense)`）＋ `Instance.expire_temporary_buffs`
    回收（与 `group_temporary_attack`／`temporary_buff` 同一机制，不另立一套）；
  · **整句锚定**（两个兵种短语都写进正则）⇒ 不半编译。

本轮**如实拒绝**（见 `REFUSED`）：`for_the_emperor`（还含「-1 行动花费」——临时**行动花费**没有账本，
`expire_temporary_buffs` 只回攻防）、`out_of_the_sun`（含「若本回合使用过晴天牌」条件）、
`snowstorm`（「行动花费**为 4**」是绝对设值＋到期点是"下个友方回合开始"）。
"""
import re

from effect_registry import declare_priority, pattern
from facts import FRONTLINE, SUPPORT

declare_priority(('group_temporary_attack_by_type',))

TYPE_WORDS = {'陆军': ('infantry', 'tank', 'artillery'), '空军': ('fighter', 'bomber'),
              '坦克': ('tank',), '步兵': ('infantry',), '炮兵': ('artillery',),
              '战斗机': ('fighter',), '轰炸机': ('bomber',)}

ASSUMPTION = ('「所有<兵种>」不写阵营 ⇒ **双方**同兵种单位都算（R3，与族批对「使所有单位」的裁定同口径）；'
              '临时修正在**回合结束时**（既有 `expire_temporary_buffs` 的回合口径）回收')

GROUP_BY_TYPE_RE = re.compile(
    r'^(?:本回合，)?使所有(?P<first>' + '|'.join(TYPE_WORDS) + r')具有 *(?P<first_value>[+-]\d+) *攻击力'
    r'(?:[，,](?P<second>' + '|'.join(TYPE_WORDS) + r')具有 *(?P<second_value>[+-]\d+) *攻击力)?'
    r'[，,]?直到回合结束。?$')


@pattern('group_temporary_attack_by_type')
def _group_temporary_attack_by_type(actions, side, text, card_id):
    match = GROUP_BY_TYPE_RE.match((text or '').strip())
    if match is None:
        return None
    groups = [(TYPE_WORDS[match.group('first')], int(match.group('first_value')))]
    if match.group('second'):
        groups.append((TYPE_WORDS[match.group('second')], int(match.group('second_value'))))

    def run(actions_, side_, target=None, **_ignored):
        gs = actions_.gs
        touched = []
        for types, value in groups:
            for owner in ('self', 'opp'):
                for inst in list(gs.players[owner].units_on_board()):
                    if inst.zone not in (SUPPORT, FRONTLINE):
                        continue
                    if gs.facts.get(inst.card_id).get('type') not in types:
                        continue
                    inst.attack_delta += value
                    inst.temporary_buffs.append((gs.turn, value, 0))
                    touched.append(inst.inst)
        gs.log.append(('group_temporary_attack_by_type', side_,
                       [(list(types), value) for types, value in groups], sorted(touched)))
        return {'ok': True, 'groups': [(list(types), value) for types, value in groups],
                'touched': sorted(touched), 'assumption': ASSUMPTION}

    return {'name': 'group_temporary_attack_by_type', 'run': run, 'requires_target': False,
            'assumption': ASSUMPTION}


# 轮 335：三张原拒绝的卡已由 effects_turn_modifier_compile 补上编译模板
# （只做编译登记，不在此层结算），因此本层的拒绝清单清空。
REFUSED = ()
