"""区变更层：把「移至前线」编成可执行的区变更（ITEM-0091，2026-10-16；tier A 第二切片）。

**选片依据（客户端证据）**：REAA ITEM-0012 知识包 `knowledge/per-card-interfaces.jsonl` 里，
「移至前线」簇的卡都调用 `DoesSideControlTheFrontline`／`GetLocationCardBySide`（阵线判定与取卡），
`item0012-gap-symbol-index.json` 给出逐卡 `call_sites`（function/kind/pos）。我方 435 缺口里
`DoesSideControlTheFrontline` 涉及 15 张卡——本层先接其中形状最清楚的 3 张：

  · `18_infantry_regiment`「部署：移至前线。」（步兵，自指）
  · `5e_chasseurs`「部署：指向 1 个单位，使其移至前线。」（步兵，玩家自选目标）
  · `chasing_shadows`「指向 1 个单位，使其移至前线。」（指令，玩家自选目标）

此前这三张是**有意拒绝**：`effects_targeting.py` 的层说明与 `choice_program.py` 都把
「移至前线」列为「现无对应效果原语（movement 只处理行动合法性）」。本层补的就是这个原语——
**复用 `movement.Movement`**（占位、独占、阵线满员、反制触发链全部走同一处判定），不另写第二份规则。

**未核实（写进返回值 assumption）**：效果强制的移动按 `as_action=False` 执行，即**不消耗被移动
单位的行动、也不标记它已行动**（牌文没说，官方条文未覆盖）。前线独占与满员仍按 `can_move_to` 判定，
不成立时**整条拒绝、零状态改动**（fail-closed）。

**整句锚定**：只认上面两种形状；群体（所有／随机）、带触发从句、带显式阵营词的写法一律拒绝。
"""
import re

from effect_registry import declare_priority, pattern
from facts import FRONTLINE

declare_priority(('move_self_to_frontline', 'move_target_to_frontline'))

SELF_RE = re.compile(r'^(?:部署：)?移至前线。?$')
TARGET_RE = re.compile(
    r'^(?:部署：)?(?:指向\s*(?P<count>\d+)\s*个单位，使其移至前线'
    r'|使其移至前线)。?$')

ASSUMPTION = ('效果强制的移动不消耗被移动单位的行动、也不标记已行动（牌文未说明，未核实）；'
              '前线独占／满员沿用 movement.can_move_to 的同一判定')


def _push_to_frontline(actions_, inst):
    """把 `inst` 推到它自己一方的前线；返回可读结果（不成立时零改动）。"""
    from movement import Movement
    if inst is None:
        return {'ok': False, 'reason': '需要确定被移动的单位'}
    result = Movement(actions_).move(inst.owner, inst, FRONTLINE, index=None, as_action=False)
    return {'ok': bool(result.get('ok')), 'unit': inst.inst, 'owner': inst.owner,
            'zone_after': inst.zone, 'move_result': result,
            'reason': None if result.get('ok') else result.get('reason'),
            'assumption': ASSUMPTION}


@pattern('retreat_self')
def _retreat_self(actions, side, text, card_id):
    """「本单位撤退。」（自指，例如 `pzl_p_7` 的观察者本体从句）。

    撤退去向沿用 `Actions.retreat`（既有唯一实现：官方去向 + `leave_board` 事件 + 不可撤退判据）。
    """
    import re as _re
    if _re.fullmatch(r'(?:部署：)?(?:本单位|本卡)撤退。?', (text or '').strip()) is None:
        return None

    def run(actions_, side_, target=None):
        inst = target
        if inst is None:
            return {'ok': False, 'reason': '该效果需要本单位实例'}
        result = actions_.retreat(getattr(inst, 'owner', side_), inst)
        return result

    return {'name': 'retreat_self', 'run': run, 'requires_target': False,
            'self_instance': True,
            'assumption': '撤退＝返回手牌（沿用 Actions.retreat 的既有去向）'}


@pattern('move_self_to_frontline')
def _move_self_to_frontline(actions, side, text, card_id):
    """「（部署：）移至前线。」——作用于**被部署／被打出的本单位**（由执行器传 target）。"""
    if SELF_RE.match((text or '').strip()) is None:
        return None

    def run(actions_, side_, target=None, **_ignored):
        inst = target
        if inst is None:
            return {'ok': False, 'reason': '该效果作用于本单位，但调用方没有传实例',
                    'assumption': ASSUMPTION}
        return _push_to_frontline(actions_, inst)

    return {'name': 'move_self_to_frontline', 'run': run, 'requires_target': False,
            'self_instance': True, 'assumption': ASSUMPTION}


@pattern('move_target_to_frontline')
def _move_target_to_frontline(actions, side, text, card_id):
    """「（部署：）指向 1 个单位，使其移至前线。」——目标由玩家指定。"""
    match = TARGET_RE.match((text or '').strip())
    if match is None or int(match.group('count') or 1) != 1:
        return None

    def run(actions_, side_, target=None, **_ignored):
        if target is None:
            return {'ok': False, 'reason': '该效果需要指定目标（玩家自选）',
                    'assumption': ASSUMPTION}
        return _push_to_frontline(actions_, target)

    return {'name': 'move_target_to_frontline', 'run': run, 'requires_target': True,
            'player_target': True, 'limit': 1, 'assumption': ASSUMPTION}
