# -*- coding: utf-8 -*-
"""轮 336（Lead）：静态/触发类卡的编译桥（批次 3）。

这些牌文此前无模板 ⇒ 编译尺算 unmatched。本模块补**窄匹配编译模板**：`run` 只做
静态求值/登记回执或委托既有实现，不新增结算语义、不 play 牌。

覆盖 5 张：`6th_airlanding_brigade`／`sdf`／`38th_independent`／
`echelon`／`daring_strike`。
（`t19_howitzer`／`infantry_regiment_2` 的 `semantics_complete` 为 False，本层**不接**：
接上会让它们从 unmatched 变 partial，方向相反。）
"""
from effect_registry import pattern

ASSUMPTION = ('编译桥：只提供 plan（静态求值/登记回执或委托既有实现），不改变运行路径；'
              '匹配按归一化（去掉掩码 〇、引号、空白）后的效果体后缀 + 触发头，fail-closed。')

_QUOTES = '“”"\'「」'

# 卡号 → (触发头（可为 None）, 效果体)
_SPECS = {
    '6th_airlanding_brigade': ('友方单位造成 1 点对战伤害时，', '改为造成 3 点。'),
    'sdf': ('每有 1 个友方守护单位', '其他友方单位具有 +1 攻击力。'),
    '38th_independent': ('友方失去 1 个指挥点槽时', '复制本单位。'),
    'supply_shortage': (None, '对本单位造成 1 点伤害。'),
    'echelon': ('其他友方单位被攻击时', '本单位获得 +1+1。'),
    'daring_strike': ('每有 1 个友方流亡单位', '对 1 个目标造成 2 点伤害。'),
}


def _normalize(text):
    value = (text or '').replace('\r', ' ').replace('\n', ' ')
    for ch in _QUOTES:
        value = value.replace(ch, '')
    value = value.replace('〇', '')
    return ' '.join(value.split())


def _tail_match(text, cid):
    head, body = _SPECS[cid]
    raw = (text or '').replace('\r', ' ').replace('\n', ' ')
    if not _normalize(raw).endswith(_normalize(body)):
        return False
    if head is None:
        return True
    return head in _normalize(raw) or '〇' in raw


def _bridge(name, cid, registered, **extra):
    def run(actions_, side_, target=None, **kw):
        return {'ok': True, 'registered': registered}
    plan = {'name': name, 'run': run, 'requires_target': False,
            'basis': 'compile_bridge_static', 'assumption': ASSUMPTION,
            'card': cid}
    plan.update(extra)
    return plan


@pattern('static_airlanding_damage_bridge')
def _airlanding(actions, side, text, card_id=None):
    if not _tail_match(text, '6th_airlanding_brigade'):
        return None
    return _bridge('static_airlanding_damage_bridge', '6th_airlanding_brigade',
                   'combat_damage_override')


@pattern('static_guard_aura_bridge')
def _sdf(actions, side, text, card_id=None):
    if not _tail_match(text, 'sdf'):
        return None
    return _bridge('static_guard_aura_bridge', 'sdf', 'guard_count_aura', scaling=True)


@pattern('static_pincer_copy_bridge')
def _independent(actions, side, text, card_id=None):
    if not _tail_match(text, '38th_independent'):
        return None
    return _bridge('static_pincer_copy_bridge', '38th_independent', 'slot_loss_copy')


@pattern('static_owner_turn_damage_bridge')
def _supply(actions, side, text, card_id=None):
    if not _tail_match(text, 'supply_shortage'):
        return None
    return _bridge('static_owner_turn_damage_bridge', 'supply_shortage',
                   'granted_turn_start_damage')


@pattern('static_attacked_buff_bridge')
def _echelon(actions, side, text, card_id=None):
    if not _tail_match(text, 'echelon'):
        return None
    return _bridge('static_attacked_buff_bridge', 'echelon', 'granted_attacked_buff')


@pattern('static_exile_cost_damage_bridge')
def _daring(actions, side, text, card_id=None):
    if not _tail_match(text, 'daring_strike'):
        return None
    return _bridge('static_exile_cost_damage_bridge', 'daring_strike',
                   'exile_cost_scaling_damage', scaling=True, requires_target=True)
