"""**行动权限**（常驻规格）：压制门例外与"同一回合移动并攻击"（goal 检验轮）。

规格化（spec-only）：模板只产出 `{'allow_suppressed': True}` 或 `{'move_and_attack': True, ...筛选}`，
由唯一消费者 `action_permissions` 在 `movement.can_act` 里查询——**不改实例状态**、不写第二份筛选口径
（筛选复用 `auras._matches`：`self_only`／`attribute`／`word`／types／factions）。

实测 3 张：`14_panzergrenadier_vet`「友方被压制的单位可以行动。」／`59_panzergrenadier`
「本单位能在同一回合移动并攻击。」／`obice_da_7513`「所有友方山地单位能在同一回合中移动并攻击。」
"""
import re

from effect_registry import declare_priority, pattern

TEMPLATES = ('allow_suppressed_friendly_to_act', 'allow_move_and_attack_same_turn')
declare_priority(TEMPLATES)

SUPPRESSED_RE = re.compile(r'^友方被压制的单位可以行动。?$')
MOVE_ATTACK_SELF_RE = re.compile(r'^本单位能在同一回合移动并攻击。?$')
MOVE_ATTACK_GROUP_RE = re.compile(
    r'^(?:所有|使所有)?友方(?P<filter>[^，。]{1,12}?)单位能在同一回合(?:中)?移动并攻击。?$')

ASSUMPTION = ('权限按**常驻规格**读取：来源在场即生效；「本单位」＝`self_only`；'
              '「友方<筛选>单位」的筛选复用 `auras._matches`（属性/词/兵种/阵营/卡名前缀）')


def _spec(name, extra, text):
    return {'name': name, 'run': lambda *a, **k: {'ok': True, 'spec_only': True, 'state_changed': False},
            'requires_target': False, 'state_changed': False, 'aura': dict(extra),
            'assumption': ASSUMPTION, 'raw': text}


@pattern('allow_suppressed_friendly_to_act')
def _allow_suppressed(actions, side, text, card_id):
    if SUPPRESSED_RE.match((text or '').strip()) is None:
        return None
    return _spec('allow_suppressed_friendly_to_act', {'allow_suppressed': True}, text)


@pattern('allow_move_and_attack_same_turn')
def _allow_move_attack(actions, side, text, card_id):
    stripped = (text or '').strip()
    if MOVE_ATTACK_SELF_RE.match(stripped):
        return _spec('allow_move_and_attack_same_turn', {'move_and_attack': True, 'self_only': True},
                     text)
    match = MOVE_ATTACK_GROUP_RE.match(stripped)
    if match is None:
        return None
    import keywords
    filt = match.group('filter').strip()
    spec = {'move_and_attack': True}
    attribute = keywords.attribute_for_word(filt)
    if attribute is not None:
        spec['attribute'] = attribute
    else:
        import card_word_filters
        if card_word_filters.word_basis(filt) is not None:
            spec['word'] = filt
        else:
            return None                     # 筛选词无依据 ⇒ 拒绝（不猜）
    return _spec('allow_move_and_attack_same_turn', spec, text)


REFUSED = (
    ('for_the_emperor', '临时到期（"直到回合结束"）——权限通道目前只做常驻'),
)
