"""**实例代价修正**（goal 轮 64，`imperial_weapon_no_2`）。

形状：主句创建了一批实例（`named_to_deck_top` 的 `placed`、`add_named_to_hand` 的 `added`…），
紧随的从句写「使其花费和行动花费为 0」／「使其花费为 0」——该从句单独编译成 `set_cost_zero`
（**要求指定目标**），无法独立执行，但它指的就是**主句刚创建的那批实例**。

本层把修正施加到那批实例上（`cost_delta` ＝ `-卡池花费`；若牌文写了「行动花费」再置
`action_cost_delta` ＝ `-卡池行动花费`），并把逐实例回执写进 `result['instance_cost_zero']`。

**只接受这一种形状**（整句锚定）；主句没暴露实例清单时**如实不施加**并记日志（不猜目标）。
"""
import re

# 该从句通常出现在**第二句**（「将 4 张…置于卡组顶。使其花费和行动花费为 0。」）⇒
# 在原文里搜**句尾**形状，并要求它前面有句号（即自成一句），避免命中其它位置的片段。
INSTANCE_ZERO_RE = re.compile(r'(?:。|^)\s*使其花费(?:和行动花费)?为\s*0。?\s*$')

ASSUMPTION = ('"其"＝**主句刚创建的那批实例**（`placed`／`added` 清单）；行动花费只在牌文写了'
              '"和行动花费"时才置 0（读卡池 `operation_cost`，缺记录则如实拒绝）')


def instance_ids(result):
    """从主句结果里取"刚创建的实例"清单（各模板的键名不同，集中在这里）。"""
    if not isinstance(result, dict):
        return []
    for key in ('placed', 'added', 'made', 'created'):
        value = result.get(key)
        if isinstance(value, list) and value:
            return list(value)
    return []


def plan(text):
    """返回 `{'also_action': bool, 'assumption': str}` 或 `None`。"""
    match = INSTANCE_ZERO_RE.search((text or '').strip())   # 从句在**第二句** ⇒ 用 search
    if match is None:
        return None
    return {'also_action': '和行动花费' in text, 'assumption': ASSUMPTION}


def apply_to_instances(actions, text, result):
    """把"使其花费(和行动花费)为 0"施加到主句创建的实例上；返回回执列表（不改则空）。"""
    plan_ = plan(text)
    if plan_ is None:
        return []
    ids = instance_ids(result)
    if not ids:
        actions.gs.log.append(('instance_cost_zero_no_targets', None, text[:28]))
        return []
    facts = actions.gs.facts
    entries = []
    for iid in ids:
        inst = actions.gs.find(iid)          # 真实 API：`GameState.find(inst_id)`
        if inst is None:
            entries.append({'inst': iid, 'ok': False, 'reason': '实例不可解析'})
            continue
        base = facts.get(inst.card_id)['cost'] or 0
        inst.cost_delta = -base
        row = {'inst': iid, 'card_id': inst.card_id, 'cost_before': base, 'ok': True}
        if plan_['also_action']:
            op = facts.get(inst.card_id).get('operation_cost')
            if type(op) is not int:
                row.update({'ok': False, 'reason': '该卡没有官方行动费记录（不猜）'})
            else:
                inst.action_cost_delta = -op
                row['action_cost_before'] = op
        entries.append(row)
    actions.gs.log.append(('instance_cost_zero', None, len(ids), plan_['also_action']))
    return entries
