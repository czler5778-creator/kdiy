"""「压制/抑制」的直接形状（ITEM-0091，goal 第 13 批）。

实测四张（全量分析缺口，之前都因为"压制谁"说不清而落在形状表外）：

  · `bl_4_5_medium_gun`「部署：压制 1 个敌方单位。」——目标由使用者指定（与 `suppress_target` 同语义，
    但那是「将其压制」的**代词宾语**写法，本层补**直接宾语 + 数量/筛选**写法）。
  · `matilda_mk_ii`「压制受到本单位伤害的单位。」——对象＝**本单位本回合伤害过的单位**（账本
    `gs.damaged_by_turn`，goal 第 13 批新增；与 `kills_by_turn` 同纪律：不知道来源就不记）。
  · `85mm_d44_field_gun`「压制被本单位伤害的单位和其相邻单位。」——同上，再带上这些单位的**相邻单位**。
  · `h39_swg`「抑制被本单位攻击的单位。」——对象＝**本单位本回合攻击过的单位**（账本 `gs.attacked_by_turn`）。

边界（未核实，写进 assumption）：账本按**回合**归集（"本回合"未写在牌面，但"攻击/伤害过"在无回合限定下
取当前回合是最保守读法）；相邻＝同一战线内实例下标 ±1。
"""
import re

from effect_registry import declare_priority, pattern
from facts import FRONTLINE, SUPPORT

declare_priority(('suppress_filtered', 'suppress_damaged_by_self', 'inhibit_attacked_by_self'))

FILTERED_RE = re.compile(r'^(?:部署：|亡计：|指令：)?(?P<kind>压制|抑制) *1 *个'
                         r'(?P<filter>[^，。]{0,10}?)单位。?$')
DAMAGED_RE = re.compile(r'^(?P<kind>压制|抑制)(?:受到?|被)本单位伤害的单位(?P<adjacent>和其相邻单位)?。?$')
ATTACKED_RE = re.compile(r'^(?P<kind>抑制)被本单位攻击的单位。?$')

DISPATCH_REF = 'rules:suppress_passives.on_damage / on_attack（消费点＝伤害/攻击写点）'

ASSUMPTION = ('账本按当前回合归集（牌面未写回合限定，取最保守读法）；相邻＝同一战线内实例下标 ±1；'
              '目标绑定到施放者自身实例（`self_instance`）')


def _apply(actions, side, inst, kind):
    if kind == '压制':
        inst.pin(actions.gs)
        return {'ok': True, 'kind': kind, 'target': inst.inst, 'suppressed': True}
    from effect_lang import _apply_inhibit
    return dict(_apply_inhibit(actions, inst), kind=kind, target=inst.inst)


def _neighbors(gs, inst):
    player = gs.players[inst.owner]
    lane = player.lane(inst.zone)
    if inst not in lane:
        return []
    index = lane.index(inst)
    out = []
    for offset in (-1, 1):
        position = index + offset
        if 0 <= position < len(lane):
            out.append(lane[position])
    return out


@pattern('suppress_filtered')
def _suppress_filtered(actions, side, text, card_id):
    match = FILTERED_RE.match((text or '').strip())
    if match is None:
        return None
    kind = match.group('kind')
    raw = match.group('filter').strip()
    # 只认「敌方/友方」这一种筛选（与 `suppress_target` 同口径）；其余交回其它模板
    wanted = 'opp' if raw.startswith('敌方') else ('self' if raw.startswith('友方') else None)
    if wanted is None or raw not in ('敌方', '友方'):
        return None

    def run(actions_, side_, target=None, **_ignored):
        if target is None:
            return {'ok': False, 'reason': '该效果需要指定目标'}
        if target.owner != (wanted if wanted != 'self' else side_):
            return {'ok': False, 'reason': '目标阵营不符', 'wanted': raw}
        if target.zone not in (SUPPORT, FRONTLINE):
            return {'ok': False, 'reason': '目标不在场上'}
        return dict(_apply(actions_, side_, target, kind), side_filter=raw,
                    assumption=ASSUMPTION)

    return {'name': 'suppress_filtered', 'kind': kind, 'side_filter': raw,
            'run': run, 'requires_target': True, 'assumption': ASSUMPTION}


@pattern('suppress_damaged_by_self')
def _suppress_damaged_by_self(actions, side, text, card_id):
    """「压制（被|受到）本单位伤害的单位[和其相邻单位]」——**常驻被动**，只登记标记。

    真正的结算在 `suppress_passives.on_damage`，由 `damage.damage_unit(..., source_inst=…)`
    在记账后调用（消费点唯一）。本模板 `state_changed=False`。
    """
    match = DAMAGED_RE.match((text or '').strip())
    if match is None:
        return None
    kind, adjacent = match.group('kind'), bool(match.group('adjacent'))

    def run(actions_, side_, text=None, **_ignored):
        return {'ok': True, 'kind': kind, 'adjacent': adjacent,
                'dispatch_ref': DISPATCH_REF, 'state_changed': False,
                'note': '被动在被伤害时消费；本模板只作编译标记'}

    return {'name': 'suppress_damaged_by_self', 'kind': kind, 'adjacent': adjacent,
            'run': run, 'requires_target': False, 'assumption': ASSUMPTION}


@pattern('inhibit_attacked_by_self')
def _inhibit_attacked_by_self(actions, side, text, card_id):
    """「抑制被本单位攻击的单位」——**常驻被动**，只登记标记。

    真正的结算在 `suppress_passives.on_attack`，由 `combat._record_attacked` 调用。
    """
    match = ATTACKED_RE.match((text or '').strip())
    if match is None:
        return None
    kind = match.group('kind')

    def run(actions_, side_, text=None, **_ignored):
        return {'ok': True, 'kind': kind, 'dispatch_ref': DISPATCH_REF,
                'state_changed': False, 'note': '被动在被攻击时消费；本模板只作编译标记'}

    return {'name': 'inhibit_attacked_by_self', 'kind': kind, 'run': run,
            'requires_target': False, 'assumption': ASSUMPTION}


# goal 轮 46：与消费侧（`suppress_passives`）**同形**放宽——允许「敌方/友方」与筛选词，
# 覆盖 `m10_wolverine`「消灭受到本单位伤害的敌方坦克。」（牌文无「单位」后缀）。
DESTROY_DAMAGED_RE = re.compile(
    r'^消灭(?:受到?|被)本单位(?:对战)?伤害的'
    r'(?:(?P<side>敌方|友方))?(?P<filter>[^。]{0,10}?)(?:单位)?。?$')


@pattern('destroy_damaged_by_self')
def _destroy_damaged_by_self(actions, side, text, card_id):
    """「消灭受到本单位对战伤害的单位。」——对**本单位造成过对战伤害**的单位施加消灭。

    与「压制受到本单位伤害的单位。」同一消费点（`suppress_passives.on_damage`），
    只是效果换成消灭（`damage.destroy_unit`）。`2nd_para_c` 的牌文带「钳击：」前缀，
    由 `pincer_ability_marker` 包装转发（消费侧按 `inner` 判定并要求钳击生效）。
    """
    if DESTROY_DAMAGED_RE.match((text or '').strip()) is None:
        return None

    def run(actions_, side_, target=None, **_ignored):
        return {'ok': True, 'state_changed': False,
                'dispatch_ref': 'rules:suppress_passives.on_damage（消灭分支）',
                'note': '消灭在被伤害时消费；本模板只作编译标记'}

    return {'name': 'destroy_damaged_by_self', 'run': run, 'requires_target': False,
            'passive': 'destroy_damaged_by_self', 'state_changed': False,
            'assumption': '主动消费点＝damage.damage_unit(source_inst=…)→suppress_passives.on_damage；'
                          '钳击门控由 pincer_rules.active 判定'}
