"""部署触发的两个**派发侧修正**：翻倍与抑制（ITEM-0091，2026-10-16；goal 第 2 批）。

两张真实牌（全量分析 `derivable-now`）的语义**不在效果体里，而在派发侧**：

  · `b26_marauder`「友方非指向部署触发两次。」
  · `petlyakov_pe2ft`「双方部署无法触发。」

本模块是这两句的**唯一判定处**（文本判定，与 `death_rules.MULTIPLIER_TEXT` 同一口径——这类牌文
的实现点在派发层，不在 `effect_lang` 模板里）：

  · `doubling_sources(gs, side)`：该方**在场**单位里写着「友方非指向部署触发两次」的来源实例；
  · `suppression_source(gs)`：**任一方在场**写着「双方部署无法触发」的来源实例（双方都抑制）；
  · `is_non_targeted(compiled)`：「非指向」判据＝编译出的计划**不要求目标**（`requires_target`／
    `player_target` 都为空）。`requires_source`（「本单位」自指）不算指向。

**边界（未核实，写进调用方记录）**：
  · 翻倍只作用于**被部署单位自己的「部署：」效果体**；其他部署观察者（如「友方部署单位时，本单位撤退」）
    是否同样翻倍，牌文未说明 ⇒ 不动它们。
  · 抑制按事件层屏蔽 `deploy` 类规则的**全部**触发（双方），与牌文「无法触发」一致；是否有例外类型未核实。
"""
from __future__ import annotations

SUPPRESS_TEXT = '双方部署无法触发'
DOUBLE_TEXT = '友方非指向部署触发两次'

BOUNDARY = ('翻倍只作用于被部署单位自身的「部署：」效果体；其他部署观察者是否翻倍未核实；'
            '抑制按事件层屏蔽全部 deploy 类规则（双方），例外类型未核实')


def _effective_text(gs, inst):
    return gs.facts.effective_text(inst) or ''


def doubling_sources(gs, side):
    """该方在场单位里写着「友方非指向部署触发两次」的来源实例 id 列表（顺序＝场上次序）。"""
    found = []
    for inst in gs.players[side].units_on_board():
        if DOUBLE_TEXT in _effective_text(gs, inst):
            found.append(inst.inst)
    return found


def suppression_source(gs):
    """任一方在场写着「双方部署无法触发」的来源实例 id（无则 None）。"""
    for side in ('self', 'opp'):
        for inst in gs.players[side].units_on_board():
            if SUPPRESS_TEXT in _effective_text(gs, inst):
                return inst.inst
    return None


def is_non_targeted(compiled):
    """「非指向」＝计划不要求目标（`requires_target`／`player_target` 均为假）。"""
    if not compiled:
        return False
    return not (compiled.get('requires_target') or compiled.get('player_target'))
