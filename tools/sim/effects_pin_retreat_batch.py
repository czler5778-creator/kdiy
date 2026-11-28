"""**`creeping_barrage`：「压制 1 个单位。压制移除时，使其撤退。」**（goal 轮 97）

官方 EN：「Pin target unit. When the Pin is removed, Retreat it.」

此前：整卡被单句模板 `retreat_target` 吃掉 ⇒ **压制句被丢**（轮 95/96 两次实测确认），
且"压制移除时才撤退"的**时序**也没建模（旧模板会立刻撤退，语义相反）。

本层：
  · `plan(text)` 识别该整句形状；
  · `@pattern('pin_then_retreat_on_unpin')` 锚定整卡（`declare_combined`：命中时丢弃其它子句命中）——
    立即**压制**目标并把"待撤退"登记到 `gs.retreat_when_unpinned`；
  · `on_unpinned(actions, inst)` 挂在**解除压制**的路径（`effects_conditional_combined._unpin` 已改为调用本层）：
    若该单位在待办账本里 ⇒ **撤退**（`movement.retreat`）并出账。

未核实（写进 assumption）：若单位在压制期间被消灭/离场，待办项按"随实例消失"处理（不另行清理）。
"""
import re

from effect_registry import declare_combined, declare_priority, pattern

declare_priority(('pin_then_retreat_on_unpin',))
declare_combined(('pin_then_retreat_on_unpin',))

# 注意：编译前触发从句会被 `mask_trigger_clauses` 掩成「〇〇〇〇〇」⇒ 两种形态都要认
TEXT_RE = re.compile(
    r'^压制 *(?P<n>\d+) *个单位\s*。\s*(?:压制移除时|〇+)\s*[，,]\s*使其撤退\s*。?$')

ASSUMPTION = ('「压制移除时，使其撤退」＝在**解除压制**的那一刻才撤退（不是打出时立即撤退）；'
              '待办账本 `gs.retreat_when_unpinned` 以实例 id 为键')

LEDGER = 'retreat_when_unpinned'


def plan(text):
    match = TEXT_RE.match((text or '').strip())
    if match is None:
        return None
    return {'count': int(match.group('n')), 'text': (text or '').strip()}


def _ledger(gs):
    ledger = getattr(gs, LEDGER, None)
    if ledger is None:
        ledger = set()
        setattr(gs, LEDGER, ledger)
    return ledger


@pattern('pin_then_retreat_on_unpin')
def _pin_then_retreat(actions, side, text, card_id):
    plan_ = plan(text)
    if plan_ is None:
        return None

    def run(actions_, side_, target=None, **_ignored):
        if target is None:
            return {'ok': False, 'reason': '该效果需要指定目标'}
        gs = actions_.gs
        if hasattr(target, 'pin'):
            target.pin(gs)
        else:
            target.suppressed = True
        _ledger(gs).add(getattr(target, 'inst', None))
        gs.log.append(('pin_then_retreat_registered', getattr(target, 'inst', None)))
        return {'ok': True, 'temp': 'pinned', 'target': getattr(target, 'inst', None),
                'retreat_on_unpin': True, 'assumption': ASSUMPTION}

    return {'name': 'pin_then_retreat_on_unpin', 'run': run, 'requires_target': True,
            'assumption': ASSUMPTION}


def on_unpinned(actions, inst):
    """解除压制时调用：若在待办账本里 ⇒ 撤退。返回回执（不在账本则空 dict）。"""
    gs = actions.gs
    ledger = getattr(gs, LEDGER, None)
    if not ledger or getattr(inst, 'inst', None) not in ledger:
        return {}
    ledger.discard(getattr(inst, 'inst', None))
    result = {'retreat_on_unpin': True, 'target': getattr(inst, 'inst', None)}
    try:
        result['retreat'] = actions.retreat(getattr(inst, 'owner', None), inst)
    except Exception as exc:                              # noqa: BLE001
        result['retreat'] = {'ok': False, 'reason': '%s: %s' % (type(exc).__name__, exc)}
    gs.log.append(('retreat_on_unpin', getattr(inst, 'inst', None)))
    return result
