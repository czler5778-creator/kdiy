"""**半执行审计扩面**（ITEM-0091，goal 轮 152 建立；轮 153 降噪与置信度复核）——候选清单工具。

背景（轮 149 `aerosani`、轮 151 `75mm_field_artillery` 两个已修样本）：
某些卡被"子句型模板"在**整卡编译**时命中，但真正执行它的派发点**没有 target/choice 槽**，
于是运行时零效果、而 receipt 仍记"已接线"——认账偏乐观（半执行 / 假接线）。

本工具产出候选清单（不修卡），判据两条：
  H1 整卡可编译，但**首句单独编译为 None** ⇒ 模板很可能匹配的是后半句/子成分（半执行高发形态）；
  H2 编译结果声明 `requires_target`/`requires_choice`，但牌文的触发面属于**无 target 槽的派发点**
     （攻击时/被攻击时/消灭时/回合结束时/抽牌时/开发时/部署时（无 player_target 声明的旧模板）…）
     ⇒ 需要人工核对"派发点是否真的把目标传进去了"。

## 轮 153 置信度复核（重要，避免误施工）
对 H2 做**运行时抽样验证**（4 张代表卡：`106th_infantry_regiment`／`17th_rifle_regiment`／
`2e_rima`／`204th_guards`）——结果 **4/4 均为假阳性**：
  · 模板的 `requires_target` 声明并不区分"玩家必须选"与"**本单位**/相邻/按位置自动可定"；
  · 有些卡的触发词（如「亡计」）出现在牌文里，但被认领的模板其实属于**另一句**（部署：…自带 target 槽）。
⇒ **结论：H2 只能当"低置信候选池"，不能直接当施工清单**；真实缺陷必须走轮 149/151/152 的方法：
**逐卡读整句 → 整句锚定模板 → 运行时观测正反例**。H1（`h1_first_clause_gap`）优先级更高。

产物：`artifacts/sim/full-pool-20261016/half-execution-candidates.json`
用法：`python -X utf8 tools/analysis/half_execution_audit.py`
"""
import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'tools' / 'sim'))

from facts import CardFacts              # noqa: E402
from effect_lang import compile_effect   # noqa: E402

OUT = ROOT / 'artifacts/sim/full-pool-20261016/half-execution-candidates.json'

QUOTE_PAIRS = {'「': '」', '“': '”', '"': '"', '(': ')', '（': '）'}


def split_clauses(text):
    """按「。」切句（引号/括号内不切）。"""
    parts, current, stack = [], [], []
    for char in text:
        if char in QUOTE_PAIRS:
            stack.append(QUOTE_PAIRS[char])
        elif stack and char == stack[-1]:
            stack.pop()
        if char == '。' and not stack:
            piece = ''.join(current).strip()
            if piece:
                parts.append(piece + '。')
            current = []
            continue
        if char in '\r\n' and not stack:
            piece = ''.join(current).strip()
            if piece:
                parts.append(piece + '。')
            current = []
            continue
        current.append(char)
    tail = ''.join(current).strip()
    if tail:
        parts.append(tail + '。')
    return parts


# 无 target 槽（或历史上无）的派发点线索：按牌文里的触发词判断"谁在派发"
TRIGGER_HINTS = [
    ('被攻击时', 'combat/event_hooks（攻击结算中，无 target 槽）'),
    ('攻击时', 'combat/event_hooks（攻击结算中，无 target 槽）'),
    ('消灭', 'death_rules（亡计/消灭结算，无 target 槽）'),
    ('亡计', 'death_rules（无 target 槽）'),
    ('回合结束时', 'turn_flow（回合结束，无 target 槽）'),
    ('回合开始时', 'turn_flow（无 target 槽）'),
    ('部署或加入', 'deploy_observers（无 target 槽）'),
    ('加入手牌', 'drawn_card_effects（无 target 槽）'),
    ('抽牌', 'draw/event_hooks（无 target 槽）'),
    ('开发', 'develop 链（无 target 槽）'),
    ('揭示', 'reveal 链（无 target 槽）'),
]

# 轮 153 降噪：**自指/群体**模板的 `requires_target` 是"声明与行为不一致"（执行体自己取自身当 target，
# 不需要玩家选靶）——这些不是 H2 风险，登记在承接 ITEM-0091-GROUP-SCOPE-MISCOMPILE 的口径待修项里。
# 判据优先级：编译结果自带的 `self_instance` / `player_target` 标记（自动），外加这份**模板名**兜底名单
# （历史模板没有自指标记，只能按名识别；宁可漏报也不误报）。
SELF_SHAPED_TEMPLATES = frozenset({
    'self_buff', 'self_buff_by_spent_cp', 'self_buff_scaled', 'promote', 'pincer_ability_marker',
    'group_aura_modifier', 'aoe_defense_other_friendly', 'static_stat_aura', 'defense_set',
    'action_cost_delta', 'action_cost_zero_target',
})


def main():
    facts = CardFacts()
    rows = []
    for cid in sorted(facts.catalog.cards):
        card = facts.get(cid)
        text = (card.get('effect') or '').strip()
        if not text:
            continue
        compiled = compile_effect(text, card.get('type'))
        if compiled is None:
            continue
        reasons = []
        # H1：首句单独编译为 None（模板匹配的是后半句/子成分）
        clauses = split_clauses(text)
        if len(clauses) >= 2:
            first = compile_effect(clauses[0], card.get('type'))
            if first is None:
                rest = compile_effect(''.join(clauses[1:]), card.get('type'))
                if rest is not None:
                    reasons.append('H1：首句无模板、后续句子可编译（整卡模板可能吃掉后半句）')
        # H2：声明 target/choice 但派发点无槽（轮 153 降噪：先剔除"自指/群体声明不一致"噪声）
        if compiled.get('requires_target') or compiled.get('requires_choice'):
            slot = None
            for marker, dispatch in TRIGGER_HINTS:
                if marker in text:
                    slot = dispatch
                    break
            if slot:
                noise = []
                if compiled.get('self_instance'):
                    noise.append('self_instance')
                if compiled.get('player_target'):
                    noise.append('player_target')
                name = compiled.get('name') or ''
                if name in SELF_SHAPED_TEMPLATES:
                    noise.append('self-shaped 模板名')
                if noise:
                    reasons.append('H2噪声（已剔除）：%s' % '/'.join(noise))
                else:
                    reasons.append('H2：模板需要 %s，但触发面派发点%s'
                                   % ('target' if compiled.get('requires_target') else 'choice', slot))
        if reasons:
            rows.append({'card_id': cid, 'type': card.get('type'),
                         'template': compiled.get('name'),
                         'requires_target': bool(compiled.get('requires_target')),
                         'requires_choice': bool(compiled.get('requires_choice')),
                         'player_target': bool(compiled.get('player_target')),
                         'self_instance': bool(compiled.get('self_instance')),
                         'reasons': reasons,
                         'zh': text[:110]})
    h1 = [row for row in rows if any(reason.startswith('H1') for reason in row['reasons'])]
    h2 = [row for row in rows
          if any(reason.startswith('H2：') for reason in row['reasons'])]
    h2_noise = [row for row in rows
                if not any(reason.startswith('H2：') for reason in row['reasons'])
                and any(reason.startswith('H2噪声') for reason in row['reasons'])]
    payload = {'total': len(rows), 'h1_first_clause_gap': len(h1),
               'h2_no_target_slot': len(h2), 'h2_noise_filtered': len(h2_noise),
               'h2_confidence': 'low',
               'h2_runtime_sampling': {
                   'sample': ['106th_infantry_regiment', '17th_rifle_regiment',
                              '2e_rima', '204th_guards'],
                   'verified': 4, 'false_positive': 4,
                   'finding': ('H2 假阳性率高：`requires_target` 不区分"玩家必须选"与"本单位/相邻/按位置自动可定"；'
                               '且触发词可能属于另一句。⇒ H2 只作低置信候选池，施工须逐卡运行时观测'
                               '（轮 149/151/152 方法）')},
               'candidates': [row for row in rows
                              if any(reason.startswith(('H1', 'H2：')) for reason in row['reasons'])],
               'noise_examples': h2_noise[:20],
               'basis': ('H1＝整卡可编译但首句单独不可编译且其余句子可编译 ⇒ 模板可能匹配后半句（**高置信**）；'
                         'H2＝模板声明 requires_target/requires_choice 而牌文触发面属于无 target 槽的派发点'
                         '（攻击/被攻击/消灭/回合结束/抽牌/开发/揭示/加入手牌）——**低置信**，抽样 4/4 为假阳性，'
                         '必须逐卡运行时验证后才能施工')}
    OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding='utf-8')
    print('候选总数:', len(rows), '| H1(高置信):', len(h1), '| H2(低置信):', len(h2),
          '| H2噪声已剔:', len(h2_noise))
    print('--- H2（低置信，须逐卡运行时验证）---')
    for row in h2[:20]:
        print('%-24s %-9s %-24s %s' % (row['card_id'], row['type'], row['template'],
                                       row['reasons'][-1][:70]))
    print('--- H1 ---')
    for row in h1[:10]:
        print('%-24s %-9s %-24s %s' % (row['card_id'], row['type'], row['template'],
                                       row['reasons'][0][:70]))
    print('产物:', OUT.name)


if __name__ == '__main__':
    main()
