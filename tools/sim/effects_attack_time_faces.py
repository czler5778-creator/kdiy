"""「本单位攻击时，…」三类伤害修正/追加的编译认账（W-05 第三批，轮 126）。

本层只负责**编译认账**（整句锚定、掩码形态兼容、`passive` 标记）；真正的结算在
`combat.Combat.attack` → `attack_time_faces`（唯一消费点）。与 `static_rule_passthrough` 同一分工：
模板把"这条规则已被实现"登记出来，消费者在同一攻击结算路径里按牌文求值。

三张真实卡：`katyusha`／`panther_d`／`3_7_inch_mountain_howitzer`。
"""
import re

from effect_registry import declare_combined, declare_priority, pattern

TEMPLATES = ('attack_extra_damage_roll',
             'attack_damage_also_to_enemy_hq',
             'attack_left_targets_splash')
declare_priority(TEMPLATES)
declare_combined(TEMPLATES)

# 句首「本单位攻击时，」会被 mask_trigger_clauses 掩成 6 个〇——整句模板必须两种形态都认
HEAD = r'^(?:本单位攻击时|〇{2,20})\s*[，,]\s*'

EXTRA_RE = re.compile(HEAD + r'额外造成\s*0-1\s*点伤害。?\s*$')
HQ_RE = re.compile(HEAD + r'造成的伤害也会施加到敌方总部。?\s*$')
LEFT_RE = re.compile(HEAD + r'也对被攻击目标左侧所有敌方目标造成伤害。?\s*$')

ASSUMPTION = ('编译认账，结算点＝combat.attack → attack_time_faces；'
              '0-1 均匀二选一（种子化 RNG）；"造成的伤害"＝对主目标实际伤害；追加在目标伤害后、反击前')


def _run(_actions, _side, target=None, **_ignored):
    return {'ok': True, 'passive': True}


def _builder(name, regex, consumer):
    def builder(actions, side, text, card_id):
        if regex.match((text or '').strip()) is None:
            return None
        return {'name': name, 'run': _run, 'passive': True, 'self_instance': True,
                'consumer': consumer, 'assumption': ASSUMPTION}
    return builder


pattern('attack_extra_damage_roll')(_builder(
    'attack_extra_damage_roll', EXTRA_RE,
    'attack_time_faces.extra_attack_damage（combat.attack 基础攻击力处）'))
pattern('attack_damage_also_to_enemy_hq')(_builder(
    'attack_damage_also_to_enemy_hq', HQ_RE,
    'attack_time_faces.hq_splash（combat.attack 目标伤害结算后）'))
pattern('attack_left_targets_splash')(_builder(
    'attack_left_targets_splash', LEFT_RE,
    'attack_time_faces.left_splash（combat.attack 目标伤害结算后）'))
