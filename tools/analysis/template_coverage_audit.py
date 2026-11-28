"""**模板覆盖审计**（ITEM-0091 轮 60）：找出"同一段牌文被**多个**模板命中"的卡，并列出胜者与落选者。

**本轮实测结论**：221 张卡被 ≥2 个模板命中；其中 **52 张**的"第一句另有模板"（＝候选）。
**已知局限（下一轮要修）**：报告**没有匹配跨度**，因此无法自动区分两类——
  · **多句**：胜者正确处理第一句，落选者管后面的句子（`anders_army` 等，本轮已由"额外句执行器"覆盖）；
  · **错模板**：胜者来自**从句/后面的从句**，而第一句另有更贴的模板（`7075_aluminium` 就是这一类：
    第一句「将 3 张“X”加入手中」本该 `add_named_to_hand`，胜者却是「，使其花费为 0」的 `set_cost_zero`）。
**下一步**：给 `effect_lang._matches` 的记录加上**命中跨度**（start/end），本审计即可按
"胜者跨度是否覆盖第一句"自动分桶，把 52 张压到真正的错模板集合。


背景：轮 58 的 `7075_aluminium` 属于"更宽的模板抢走更具体形状"——`set_cost_zero`/`add_named_to_hand`
命中了「使其花费为 0」/「将 N 张“X”加入手中」片段，于是整卡的主动效果（加入 3 张 + 置 0 + 授予尾句）
被静默简化。这类缺陷两把尺都看不见（编译计数与执行计数都不变），只能靠**逐卡看多命中**。

判据（逐卡）：
  · 用 `effect_lang._matches(text)` 取**全部**命中模板；
  · 按 `effect_order()` 取胜者（与 `compile_effect` 同口径）；
  · 对落选者，用"**消费了多少结构**"做具体度代理——
      `named`（返回里带 card_name/items/name）、`scoped`（带 filter/attribute/scopes）、`plain`（其它）。
  · **可疑**＝落选者比胜者**更结构化**（named > scoped > plain）。
只做报告，不改任何行为；可疑清单供逐张人工核实（审计的价值在于列出来，不在于自动判定）。
"""
import argparse
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'tools' / 'sim'))
import re  # noqa: E402
import effect_lang  # noqa: E402
from facts import CardFacts  # noqa: E402

NAMED_KEYS = ('card_name', 'items', 'name')
SCOPED_KEYS = ('filter', 'attribute', 'scopes', 'count', 'value', 'cost', 'faction', 'who', 'scope')
# **具体形态**（名字里带这些片段的模板＝具名/复合/多子句）
SPECIFIC_MARKERS = ('named', '_then_', 'conjunction', 'combo', 'set_and', 'multi', 'battlefield')
# **通用单句**（历史宽模板；当它们赢下"含具名或多句"的牌文时最可疑）
BROAD_TEMPLATES = frozenset({
    'set_cost_zero', 'add_named_to_hand', 'draw', 'lose_cp', 'grant_cp', 'grant_cp_slot',
    'damage_any_unit', 'self_buff', 'aoe_buff_friendly', 'bounce_to_hand', 'suppress',
    'grant_keyword', 'destroy_target', 'damage_hq', 'promote', 'cost_delta'})
QUOTED_RE = __import__('re').compile(r'[“"][^”"]{1,24}[”"]')


def _specificity(row):
    if row is None:
        return -1, 'unmatched'
    keys = set(row)
    if keys & set(NAMED_KEYS):
        return 2, 'named'
    if keys & set(SCOPED_KEYS):
        return 1, 'scoped'
    return 0, 'plain'


def audit():
    facts = CardFacts()
    order = list(effect_lang.effect_order())
    rank = {name: i for i, name in enumerate(order)}
    rows = []
    for cid in facts.catalog.cards:
        card = facts.get(cid)
        text = (card.get('effect') or '').strip()
        if not text:
            continue
        hits = effect_lang._matches(text)
        if len(hits) < 2:
            continue
        by_name = {h['name']: h for h in hits}
        winner = None
        for name in order:
            if name in by_name:
                winner = name
                break
        if winner is None:
            continue
        wscore, wkind = _specificity(by_name[winner])
        losers = []
        for name, row in by_name.items():
            if name == winner:
                continue
            lscore, lkind = _specificity(row)
            losers.append({'template': name, 'kind': lkind, 'score': lscore,
                           'order_rank': rank.get(name, 10**6)})
        # **两类要分开**（本轮实测）：
        #   · 多句：胜者正确处理**第一句**，落选者管后面的句子 ⇒ 交给 `multi_sentence_audit`；
        #   · **错模板**：胜者来自**后面的从句**，而**第一句另有模板**（`7075_aluminium` 就是这样：
        #     第一句「将 3 张…加入手中」本该 `add_named_to_hand`，胜者却是第二句的 `set_cost_zero`）。
        # 只有后者才是本审计要找的缺陷；前者的正确性由多句执行器负责。
        sentences = [s.strip() for s in re.split(r'(?<=。)', text) if s.strip()]
        first = sentences[0] if sentences else ''
        first_compiled = None
        if first and first != text:
            try:
                first_compiled = effect_lang.compile_effect(first, card.get('type'))
            except Exception:                                 # noqa: BLE001
                first_compiled = None
        first_name = (first_compiled or {}).get('name')
        wrong_template = (first_name is not None and first_name != winner
                          and bool(QUOTED_RE.search(text) or len(sentences) >= 2))
        suspects = [l for l in losers if l['score'] > wscore]
        if wrong_template:
            for loser in losers:
                if loser['template'] == first_name:
                    suspects.append(dict(loser, reason='第一句的模板 vs 胜者来自后面的从句'))
        rows.append({'card_id': cid, 'type': card.get('type'), 'winner': winner,
                     'winner_kind': wkind, 'matched': sorted(by_name),
                     'losers': sorted(losers, key=lambda r: r['order_rank']),
                     'suspects': suspects, 'text': text})
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--json', default='')
    a = ap.parse_args()
    rows = audit()
    multi = len(rows)
    sus = [r for r in rows if r['suspects']]
    payload = {'schema': 1,
               'basis': '同一牌文被 ≥2 个模板命中；可疑＝落选者比胜者更结构化（named>scoped>plain）',
               'multi_hit_cards': multi, 'suspect_cards': len(sus), 'rows': rows}
    if a.json:
        pathlib.Path(a.json).write_text(json.dumps(payload, ensure_ascii=False, indent=1),
                                        encoding='utf-8')
        print('已写', a.json)
    print('多命中卡:', multi, '｜**错模板候选（第一句另有模板）**:', len(sus))
    for row in sus[:20]:
        print('  %-26s 胜者=%-26s(%s) 更具体的落选者=%s' % (
            row['card_id'], row['winner'], row['winner_kind'],
            ', '.join('%s(%s)' % (l['template'], l['kind']) for l in row['suspects'])))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
