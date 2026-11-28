"""逐卡规则层的**唯一派生源**：哪些卡由 `card_rules` 的逐卡规则真正接线。

为什么单独成模块（第五批之后的整理）：
  · 第二把尺（`receipt_execution_coverage`）与机器会话守卫（`match_session`）此前**各写一套**
    "哪些场上从句头已接线"的判据——第二把尺说金泽联队已接线，会话却仍拒绝打出指令。口径不同源
    会让读者看到"两把尺子各说一套"。
  · 因此把派生放在这里，两边都只消费它。

派生方式（**不写人工白名单**）：
  ① 遍历 `card_rules.rules_for_variant()` 里每条声明了 `text_pattern` 的规则，卡文含该 pattern ⇒ 候选；
  ② 该 kind 必须有**生产派发点**：构造事件与 `drain_events` 两步都要在引擎源码里真实存在
     （`CARD_RULE_DISPATCH_SITES` 逐条给出 file＋片段，测试会断言片段仍在——片段丢了立刻红）；
  ③ 规则可选声明 `serves(text)`（默认全命中）：只对**含已实现子句**的牌宣称接线；
  ④ 没有派发点的 kind **不算接线**，进 `undrained` 并带理由（宁缺勿错）。
"""
import pathlib

import card_rules

# kind → 生产派发证据（文件, 必须在文件里出现的源码片段）
CARD_RULE_DISPATCH_SITES = {
    # 轮 299：`m4a1`「友方因敌方弃牌时，抽取此牌」——弃牌出口（effect_lang 的两条弃牌写点都到这里）。
    'card_discarded': (('effect_lang.py', 'on_enemy_discard'),
                       ('effects_revealed_clause_batch.py', 'on_enemy_discard')),

    'act': (('actions.py', "Event('act'"),
            ('combat.py', "drain_events(action['event'])"),
            ('movement.py', "drain_events(action['event'])")),
    'deploy': (('actions.py', "Event('deploy'"),
               ('turn_flow.py', "drain_events(result['event'])")),
    'leave_board': (('actions.py', "Event('leave_board'"),
                    ('actions.py', 'self.drain_events(event)')),
    'turn_end': (('turn_flow.py', "Event('turn_end'"),
                 ('turn_flow.py', "drain_events(Event('turn_end'")),
    # goal 第 23 批：**完全修复事件**（`effect_lang._repair` 是唯一写入点）
    'repaired': (('effect_lang.py', "Event('repaired'"),
                 ('effect_lang.py', "drain_events(Event('repaired'")),
    # goal 第 25 批：**返回手中事件**（`effect_lang._bounce` 是唯一写入点）
    'returned_to_hand': (('effect_lang.py', "Event('returned_to_hand'"),
                         ('effect_lang.py', "drain_events(Event('returned_to_hand'")),
    # goal 第 26 批：**转换事件**（`effects_transform_batch._convert` 是唯一写入点）
    'convert': (('effects_transform_batch.py', "Event('convert'"),
                ('effects_transform_batch.py', "drain_events(Event('convert'")),
}


def _source(name):
    return (pathlib.Path(__file__).resolve().parent / name).read_text(encoding='utf-8')


def card_rule_layer(facts):
    """返回 (claims, undrained, unserved, evidence)。

    claims    卡 → {'kind', 'rules'}：逐卡规则已接线
    undrained 卡 → {'kind', 'rules', 'reason'}：规则在，但该 kind 在引擎里没有生产派发点
    unserved  卡 → {'kind', 'rules', 'reason'}：规则命中 text_pattern，但没实现该卡的句子
    evidence  kind → {'sites', 'registered', 'missing'}：派发点证据与缺失项
    """
    claims, undrained, unserved, evidence = {}, {}, {}, {}
    for kind, rules in (card_rules.rules_for_variant() or {}).items():
        # `text_pattern` 可以是**一个子串**，也可以是**多个子串的元组/list**（任一命中即候选）。
        # 多候选的用途：同一个头有几种语序（如「单位部署时」「单位加入或部署时」「单位部署或加入时」），
        # 用单个连续子串覆盖不了全部，而用太粗的标记（如「部署」）会把所有「部署：」卡扫进待办清单。
        entries = []
        for rule in rules:
            pattern = getattr(rule, 'text_pattern', '') or ''
            patterns = tuple(pattern) if isinstance(pattern, (tuple, list)) else (pattern,)
            patterns = tuple(item for item in patterns if item)
            if not patterns:
                continue
            entries.append((type(rule).__name__, patterns, getattr(rule, 'serves', None),
                            bool(getattr(rule, 'wide_pattern', False))))
        if not entries:
            continue
        sites = CARD_RULE_DISPATCH_SITES.get(kind)
        missing = []
        if not sites:
            missing.append('该 kind 未登记生产派发点')
        for filename, fragment in (sites or ()):
            if fragment not in _source(filename):
                missing.append('%s 里找不到 %s' % (filename, fragment))
        evidence[kind] = {'sites': [list(item) for item in (sites or ())],
                          'registered': bool(sites),
                          'missing': missing,
                          'wide_candidates': []}
        for card_id in facts.catalog.cards:
            text = facts.get(card_id).get('effect') or ''
            by_pattern = [(name, serves, wide) for name, patterns, serves, wide in entries
                          if any(pattern in text for pattern in patterns)]
            if not by_pattern:
                continue
            hit = [name for name, serves, _ in by_pattern if serves is None or serves(text)]
            missed = [(name, wide) for name, serves, wide in by_pattern
                      if serves is not None and not serves(text)]
            if missing:
                undrained[card_id] = {'kind': kind, 'rules': [row[0] for row in by_pattern],
                                      'reason': '逐卡规则存在，但该事件在引擎里没有生产派发点：'
                                                + '；'.join(missing)}
            elif hit:
                claims[card_id] = {'kind': kind, 'rules': hit}
            elif missed and all(wide for _, wide in missed):
                # 规则自己声明"我的 text_pattern 只是粗筛标记" → 不算缺口，只作待办清单
                evidence[kind]['wide_candidates'].append(card_id)
            elif missed:
                unserved[card_id] = {'kind': kind, 'rules': [row[0] for row in missed],
                                     'reason': '规则未实现该卡的句式/子句'
                                               '（不得只因共用 text_pattern 就计为接线）'}
    return claims, undrained, unserved, evidence


def wired_card_ids(facts):
    """逐卡规则层真正接线的卡号集合（供第二把尺与会话守卫共用）。"""
    return set(card_rule_layer(facts)[0])
