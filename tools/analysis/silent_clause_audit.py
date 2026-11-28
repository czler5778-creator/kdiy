"""**静默丢句**审计（ITEM-0091，goal 轮 48）：找出"编译命中、但某段牌文被丢弃且永不执行"的卡。

为什么需要：这类缺陷**编译尺与执行尺都看不见**——牌文命中模板（计入 complete／打出即结算），
但 `effect_lang.strip_granted_abilities` 会把「获得：“…”」那段整段删掉；若授予规划器也不认它，
那段就永远不执行（轮 47 的 `maginot_line`／`on_the_horizon`、轮 48 的 `special_attack` 都属此类）。

判据（对每张含引号授予段的卡）：
  · `wired_tail`   ：主句之后有「，且：“…”」形状且 `plan_grant_tail` 认 ⇒ 已接（轮 47）；
  · `grant_path`   ：编译失败但 `plan_grant`／`plan_hq_grant` 认 ⇒ 走既有授予分支；
  · `refused`      ：编译失败且三者都不认 ⇒ **如实拒绝**（打出时返回"尚未接入"）；
  · `silent_loss`  ：编译**成功**且三者都不认 ⇒ **危险**：那段被丢弃且永不执行。

用法：
    python -X utf8 tools/analysis/silent_clause_audit.py                     # 打印分类与明细
    python -X utf8 tools/analysis/silent_clause_audit.py --json <out.json>   # 落盘（逐卡）
"""
import argparse
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'tools' / 'sim'))
import grant_ability  # noqa: E402
from effect_lang import compile_effect, strip_granted_abilities  # noqa: E402
from facts import CardFacts  # noqa: E402


def audit():
    facts = CardFacts()
    rows = []
    for cid in facts.catalog.cards:
        row = facts.get(cid)
        text = (row.get('effect') or '').strip()
        if not text or strip_granted_abilities(text) == text:
            continue
        compiled = compile_effect(text, row['type'])
        name = (compiled or {}).get('name')
        tail = grant_ability.plan_grant_tail(text)
        whole = grant_ability.plan(text) or grant_ability.plan_hq_grant(text)
        embedded = grant_ability.plan_embedded_grant(text)
        # goal 轮 50：具名作用域授予（「使所有友方“X”获得：“…”」）也是已接通道
        named = getattr(grant_ability, 'plan_grant_named_scope', lambda _t: None)(text)
        # goal 轮 58：**实例授予**（「…，获得：“亡计：…”」挂到主句刚创建的实例）也是已接通道
        inst_grant = getattr(grant_ability, 'plan_instance_grant', lambda _t: None)(text)
        if (name and tail is None and whole is None and embedded is None
                and named is None and inst_grant is None):
            verdict = 'silent_loss'
        elif (tail is not None or embedded is not None or named is not None
              or inst_grant is not None):
            verdict = 'wired_tail'
        elif name is None and whole is not None:
            verdict = 'grant_path'
        elif name is None:
            verdict = 'refused'
        else:
            verdict = 'other'
        rows.append({'card_id': cid, 'compiled': name, 'verdict': verdict, 'text': text})
    counts = {}
    for row in rows:
        counts[row['verdict']] = counts.get(row['verdict'], 0) + 1
    return rows, counts


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--json', default='')
    a = ap.parse_args()
    rows, counts = audit()
    payload = {'schema': 1,
               'basis': '含引号授予段（`strip_granted_abilities` 会删掉的那段）的逐卡判定',
               'counts': counts, 'rows': rows}
    if a.json:
        pathlib.Path(a.json).write_text(json.dumps(payload, ensure_ascii=False, indent=1),
                                        encoding='utf-8')
        print('已写', a.json)
    print('含引号授予段:', len(rows), '｜分类:', counts)
    for verdict in ('silent_loss', 'other'):
        for row in [r for r in rows if r['verdict'] == verdict]:
            print('  %-12s %-24s 编译=%-24s %s' % (verdict, row['card_id'], row['compiled'],
                                                  row['text'][:64]))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
