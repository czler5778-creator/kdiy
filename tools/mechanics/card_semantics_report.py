"""Render the per-card clause semantics report and expose the counts as an artifact."""
import collections, json, pathlib

ROOT = pathlib.Path('.')
import sys
sys.path.insert(0, str(ROOT / 'tools' / 'provenance'))
import layout as _layout
SEM = _layout.semantics_dir()
LATEST = (SEM / 'LATEST').read_text(encoding='utf-8').strip()
summary = json.loads((SEM / f'summary-{LATEST}.json').read_text(encoding='utf-8'))
rows = [json.loads(l) for l in (SEM / f'clauses-{LATEST}.jsonl').read_text(encoding='utf-8').splitlines()]

axis_cards = collections.Counter()
axis_clauses = collections.Counter()
trigger_cards = collections.Counter()
effect_cards = collections.Counter()
unknown_en, unknown_zh = [], []
for r in rows:
    axes, trig, eff = set(), set(), set()
    for c in (r.get('clauses') or []):
        axes.update(c['axes']); trig.update(t['label'] for t in c['triggers']); eff.update(e['label'] for e in c['effects'])
        if c['status'] == 'unknown': unknown_en.append((r['card_id'], c['text']))
    for c in (r.get('clauses_zh') or []):
        axes.update(c['axes']); trig.update(t['label'] for t in c['triggers']); eff.update(e['label'] for e in c['effects'])
        if c['status'] == 'unknown': unknown_zh.append((r['card_id'], c['text']))
    for a in axes: axis_cards[a] += 1
    for t in trig: trigger_cards[t] += 1
    for e in eff: effect_cards[e] += 1
    for c in (r.get('clauses') or []) + (r.get('clauses_zh') or []):
        for a in c['axes']: axis_clauses[a] += 1

lines = ['# 逐卡从句语义报告 · 官方 v218（card-clauses-v1）', '',
 f'- 来源：官方在线接口英文池 `{summary["source_en_sha"]}`＋中文池 `{summary["source_zh_sha"]}`（内容哈希 {LATEST}）',
 f'- 卡：{summary["cards"]}（有官方效果文本 {summary["cards_with_effect_text"]}，12 语言均无效果文本 {summary["cards_without_effect_text"]}）',
 f'- 从句：{summary["clauses"]}（英已解析 {summary["clauses_parsed_en"]} / 未知 {summary["clauses_unknown_en"]}；中已解析 {summary["clauses_parsed_zh"]} / 未知 {summary["clauses_unknown_zh"]}）',
 f'- 跨语言卡级校验：数字集合不一致 {summary["cards_numbers_disagree"]}、关键词集合不一致 {summary["cards_keywords_disagree"]}、否定存在性不一致 {summary["cards_negation_disagree"]}',
 '- 说明：标签是索引，不是可执行语义；unknown 从句保留官方原文，不做推断。', '',
 '## 轴分布（复用全池轴研究 pool-axes-v2.2 的词表）', '',
 '| 轴 | 涉及卡数 | 涉及从句数 |', '|---|---|---|']
for axis, n in axis_cards.most_common():
    lines.append(f'| {axis} | {n} | {axis_clauses[axis]} |')
lines += ['', '## 触发标签（卡数）', '', '| 触发 | 卡数 |', '|---|---|']
for k, n in trigger_cards.most_common():
    lines.append(f'| {k} | {n} |')
lines += ['', '## 效果标签（卡数）', '', '| 效果 | 卡数 |', '|---|---|']
for k, n in effect_cards.most_common():
    lines.append(f'| {k} | {n} |')
lines += ['', '## 未解析从句（抽样，保留原文）', '', '### 英文']
for cid, text in unknown_en[:25]:
    lines.append(f'- `{cid}`：{text[:160]}')
lines += ['', '### 中文']
for cid, text in unknown_zh[:25]:
    lines.append(f'- `{cid}`：{text[:160]}')
lines += ['', '## 跨语言不一致明细（真实差异候选）', '',
          '| 卡 | en 多出数字 | zh 多出数字 | en 关键词 | zh 关键词 |', '|---|---|---|---|---|']
n = 0
for r in rows:
    cl = r.get('cross_language') or {}
    if not cl:
        continue
    if not cl.get('numbers_agree') or not cl.get('keywords_agree') or not cl.get('negation_agree'):
        lines.append(f"| {r['card_id']} | {cl.get('extra_in_en')} | {cl.get('extra_in_zh')} | {cl.get('en_keywords')} | {cl.get('zh_keywords')} |")
        n += 1
        if n >= 40:
            break
report = SEM / f'report-{LATEST}.md'
report.write_text('\n'.join(lines) + '\n', encoding='utf-8')
print('wrote', report, len(lines), 'lines')
print('axis cards:', dict(axis_cards.most_common(16)))
print('top triggers:', trigger_cards.most_common(12))
print('top effects:', effect_cards.most_common(12))
