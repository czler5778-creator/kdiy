"""「<scope><filter>具有 ±N 行动花费」光环的**消费端**（ITEM-0091，2026-10-16；goal 第 10 批）。

实测 4 张（全量分析缺口）：

  · `269th_rifles_vet`「友方坦克具有 -1 行动花费。」（常驻，己方光环）
  · `greif`「其他友方坦克具有 -1 行动花费。」（常驻，「其他」＝排除光环自身）
  · `37_mm_antiaircraft_gun`「所有敌方空军具有 +2 行动花费。」（常驻，作用于对手）
  · `a20_havoc`「部署：使友方轰炸机具有 -2 行动花费，直到回合结束。」（**临时**，当回合）

消费点＝`actions.Actions.act()` 的行动费计算（那里已读实例级 `action_cost_delta`，本模块只补**棋盘光环**一项，
不另写第二份行动费口径；下限 0 仍在 `act` 里）。临时光环按**回合号自键**（`expires_turn == gs.turn`），
不需要"回合开始清零"。

边界（未核实）：光环只按**兵种**匹配（`effect_lang.TYPE_WORDS`），不做阵营/能力词筛选；「其他友方」只排除光环自身。
"""
from __future__ import annotations

import re

from effect_lang import TYPE_WORDS

# **锚定整句**：常驻光环必须是"整句只有这一条修正"（`友方坦克具有 -1 行动花费。`）；
# 带「使」前缀或「直到回合结束」的临时写法由 `TEMP_AURA_RE` 单独承担——两者不能混。
AURA_RE = re.compile(r'^(?P<scope>所有敌方|敌方|其他友方|友方)(?P<filter>[^，。]{0,10}?)'
                     r'具有 *(?P<delta>[-+]\d+) *行动花费。?$')
TEMP_AURA_RE = re.compile(r'^(?:部署：|亡计：|指令：)?使(?P<scope>友方|敌方|其他友方)'
                          r'(?P<filter>[^，。]{0,10}?)具有 *(?P<delta>[-+]\d+) *行动花费，直到回合结束。?$')

ASSUMPTION = '光环按兵种匹配（不做阵营/能力词筛选）；「其他友方」只排除光环自身'


def _other(side):
    return 'opp' if side == 'self' else 'self'


def filter_supported(word):
    """筛选词必须是**已登记兵种**（`effect_lang.TYPE_WORDS`），否则不接（拒绝优先）。"""
    return word in TYPE_WORDS


def _type_ok(facts, card_id, word):
    """兵种词 → 是否命中该卡（词表走 `effect_lang.TYPE_WORDS`，不另写一份）。"""
    types = TYPE_WORDS.get(word)
    if not types:
        return word in ('单位', '')
    return facts.get(card_id).get('type') in types


def collect(gs):
    """棋盘上的常驻光环：[(owner_side, scope, filter, delta, source_inst)]。"""
    out = []
    for side in ('self', 'opp'):
        for inst in gs.players[side].units_on_board():
            text = gs.facts.effective_text(inst) or ''
            match = AURA_RE.match(text.strip())
            if match and filter_supported(match.group('filter').strip()):
                out.append((side, match.group('scope'), match.group('filter').strip(),
                            int(match.group('delta')), inst.inst))
    for row in getattr(gs, 'temporary_action_cost_auras', None) or []:
        if row.get('expires_turn') == gs.turn:
            out.append((row['owner'], row['scope'], row['filter'], row['delta'], row.get('source')))
    return out


def mark_action_cost_zero(gs, inst, expires_turn=None):
    """「本回合（其）行动花费为 0」的写入点（goal 第 11 批）。

    按实例登记，`expires_turn` 默认＝当回合（回合号自键，不需要回合开始清零）。
    """
    store = getattr(gs, 'action_cost_zero', None)
    if store is None:
        store = {}
        gs.action_cost_zero = store
    store[inst.inst] = gs.turn if expires_turn is None else expires_turn
    gs.log.append(('action_cost_zero', inst.owner, inst.inst, store[inst.inst]))
    return store[inst.inst]


def is_action_cost_zero(gs, inst):
    """该实例的行动花费是否被置 0（且仍在有效回合内）。"""
    store = getattr(gs, 'action_cost_zero', None) or {}
    expires = store.get(inst.inst)
    return expires is not None and expires >= gs.turn


def delta_for(gs, inst):
    """作用于 `inst` 的行动费修正合计（常驻光环 ＋ 当回合临时光环）。"""
    total = 0
    sources = []
    for owner, scope, word, delta, source in collect(gs):
        acting_side = inst.owner
        if scope in ('友方', '其他友方'):
            if owner != acting_side:
                continue
            if scope == '其他友方' and source == inst.inst:
                continue
        elif scope in ('敌方', '所有敌方'):
            if owner == acting_side:
                continue
        if not _type_ok(gs.facts, inst.card_id, word):
            continue
        total += delta
        sources.append({'source': source, 'scope': scope, 'filter': word, 'delta': delta})
    return total, sources
