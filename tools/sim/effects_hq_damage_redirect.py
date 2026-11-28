"""「友方总部受到伤害时，改为由本单位承受」的编译认账（W-05 第五批，轮 128）。

本层只登记"该规则已实现"（整句锚定、掩码形态兼容、`passive` 标记）；结算点在
`damage.damage_hq` → `hq_damage_redirect.transfer_to_unit`（唯一消费点）。
真实卡：`royal_ulster_rifles`。
"""
import re

from effect_registry import declare_combined, declare_priority, pattern

TEMPLATES = ('hq_damage_redirect_to_self',)
declare_priority(TEMPLATES)
declare_combined(TEMPLATES)

# 「友方总部受到伤害时，」会被 mask_trigger_clauses 掩成等长 〇（**恰好 9 个**：友1方2总3部4受5到6伤7害8时9）。
# 不能用 〇{2,20} 的宽形态：会把 `gladiator_escort`「“斯特林 Mk I S3”受到伤害时，改为由本单位承受。」
# 的掩码形态（更长 〇 串）也抢过来（轮 128 实测被 mask 不变式守卫抓到）。
RE = re.compile(r'^(?:友方总部受到伤害时|〇{9})\s*[，,]\s*改为由本单位承受。?\s*$')

ASSUMPTION = ('编译认账，结算点＝damage.damage_hq → hq_damage_redirect.transfer_to_unit；'
              '全额转移、优先于总部受伤反制、被抑制不转移（细节见 hq_damage_redirect.ASSUMPTION）')


def _run(_actions, _side, target=None, **_ignored):
    return {'ok': True, 'passive': True}


@pattern('hq_damage_redirect_to_self')
def _hq_damage_redirect_to_self(actions, side, text, card_id):
    if RE.match((text or '').strip()) is None:
        return None
    return {'name': 'hq_damage_redirect_to_self', 'run': _run, 'passive': True,
            'self_instance': True, 'consumer': 'hq_damage_redirect.transfer_to_unit'
            '（damage.damage_hq 入口）', 'assumption': ASSUMPTION}
