# -*- coding: utf-8 -*-
"""时序若干边界的本地取证（条数以 domain.PINS["timing_boundaries"] 为准；ITEM-0043 / ITEM-0097 阶段 4.2）。

所有者 2026-10-26 指令：**先检查数据**，不认 unknown 为终局。
本模块只做"取证 harvest"，不替人下结论：

  对 `artifacts/mechanics/timing-contracts.json` 的每条边界（TB-01…），到**四类本地来源**里找候选：
    1. 所有者报告   `data/mechanics/player-reports.json`（76 条）
    2. 客户端百科   `artifacts/mechanics/sources/round2/help-articles-api.raw`（56 篇帮助文章）
    3. 官方公告     `artifacts/sim/full-pool-20261016/patch-218-219-evidence.json`（218↔219 差异与官方源）
    4. REAA 答复    `artifacts/item0091-reaa-client-evidence-v1/`（ANSWER / CONFIRMED-TABLE / statements / gaps）

判定口径（保守）：
  · 命中 = 出现**强关键词**（该边界的专有术语，1 个即可）或 ≥2 个弱关键词；
  · 命中只说明"这里有相关的字"，**不是**已证结论——产物里标 `needs_human_confirm`，
    必须由人读原文决定"该边界可否据此标定"；
  · 四类来源都无命中 → 记 `no_local_hits` 并列出查过哪些来源（这才是"确无"的可核对形态）。

跑：
  python -X utf8 tools/mechanics/timing_evidence.py --write   # 写 artifacts/audit/timing-evidence-423.json
  python -X utf8 tools/mechanics/timing_evidence.py           # 打印摘要
"""
import argparse
import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'tools' / 'mechanics'))
import domain  # noqa: E402  边界条数以 domain.PINS 为准，不在此写死
CONTRACTS = ROOT / 'artifacts' / 'mechanics' / 'timing-contracts.json'
REPORTS = ROOT / 'data' / 'mechanics' / 'player-reports.json'
HELP_RAW = ROOT / 'artifacts' / 'mechanics' / 'sources' / 'round2' / 'help-articles-api.raw'
OFFICIAL = ROOT / 'artifacts' / 'sim' / 'full-pool-20261016' / 'patch-218-219-evidence.json'
REAA_DIR = ROOT / 'artifacts' / 'item0091-reaa-client-evidence-v1'
OUT = ROOT / 'artifacts' / 'audit' / 'timing-evidence-423.json'

# 每条边界：(强关键词, 弱关键词)。强关键词取该边界的专有术语，避免"反制"这种到处都有的词单独触发。
KEYWORDS = {
    'TB-01': (['反制部署的反制', '类别优先', '优先级链'], ['反制', '部署']),
    'TB-02': (['激活顺序', '槽位顺序', '同时满足'], ['反制', '顺序']),
    'TB-03': (['亡计', '阵亡触发', '摧毁触发'], ['反制', '摧毁']),
    'TB-04': (['再授予', '冲击', 'shock'], ['一次性', '失去']),
    'TB-05': (['伏击', '反击'], ['被攻击', '伤害']),
    'TB-06': (['协力', '空牌库', '疲劳'], ['计数', '共用']),
    'TB-07': (['晋升', '老兵'], ['增益', '重置']),
    'TB-08': (['光环', '行动计数'], ['继承', '重算']),
    'TB-09': (['轨迹', '逐事件', '1.60.27292'], ['版本', '证据']),
    'TB-10': (['身份重置', '对象身份'], ['转换', '身份']),
    'TB-11': (['转换', '光环'], ['顺序', '触发']),
    'TB-12': (['随机', '权重'], ['候选', '分布']),
    'TB-13': (['满线', '支援线', '改投'], ['满', '失败']),
    'TB-14': (['归零', '同时'], ['胜负', '结算']),
    'TB-15': (['兵种', '矩阵'], ['约束', '移动']),
    'TB-16': (['operate twice', '攻击两次', '奋战'], ['移动', '攻击']),
    'TB-17': (['闪击', '等待回合', '重复授予'], ['授予', '行动']),
    'TB-18': (['1.60.27292', '证据文件哈希'], ['轨迹', '初始状态']),
    'TB-19': (['终局', '胜负判定'], ['归零', '检查时点']),
 'TB-20': (['支援线', '加入支援线'], ['满线', '改投', '支援阵线']),
}

STRIP = re.compile(r'<[^>]+>')


def _clip(text, limit=150):
    return re.sub(r'\s+', ' ', text or '')[:limit]


def corpora():
    rows = []
    reports = json.loads(REPORTS.read_text(encoding='utf-8'))['reports']
    for report in reports:
        text = ' '.join(str(report.get(key) or '') for key in
                        ('question', 'topic', 'original_answer', 'context', 'summary'))
        rows.append({'source': 'owner_report', 'id': report['id'], 'text': text})
    if HELP_RAW.exists():
        raw = json.loads(HELP_RAW.read_text(encoding='utf-8', errors='replace'))
        for article in raw.get('articles') or []:
            text = (article.get('title') or '') + ' ' + STRIP.sub(' ', article.get('body') or '')
            rows.append({'source': 'client_encyclopedia',
                         'id': str(article.get('id') or article.get('title')),
                         'text': text})
    if OFFICIAL.exists():
        data = json.loads(OFFICIAL.read_text(encoding='utf-8'))
        text = json.dumps({key: data.get(key) for key in
                           ('official_sources', 'summary', 'findings', 'en_text_findings', 'scope')},
                          ensure_ascii=False)
        rows.append({'source': 'official_announcement', 'id': 'patch-218-219', 'text': text})
    for name in ('ANSWER-to-kardsdiy-0091.md', 'CONFIRMED-TABLE-to-0091.md'):
        path = REAA_DIR / name
        if path.exists():
            rows.append({'source': 'reaa_answer', 'id': name,
                         'text': path.read_text(encoding='utf-8', errors='replace')})
    statements = REAA_DIR / 'statements.json'
    if statements.exists():
        data = json.loads(statements.read_text(encoding='utf-8'))
        rows.append({'source': 'reaa_statements', 'id': 'statements.json',
                     'text': json.dumps({'stats': data.get('stats'),
                                         'coverage_limit': data.get('coverage_limit')},
                                        ensure_ascii=False)})
    gaps = REAA_DIR / 'gaps.jsonl'
    if gaps.exists():
        for index, line in enumerate(gaps.read_text(encoding='utf-8').splitlines()[:400], 1):
            if line.strip():
                rows.append({'source': 'reaa_gaps', 'id': 'gap-%04d' % index, 'text': line})
    return rows


def match(boundary, docs):
    strong, weak = KEYWORDS.get(boundary['id'], ([], []))
    hits = []
    for doc in docs:
        matched = [word for word in strong if word and word in doc['text']]
        weak_matched = [word for word in weak if word and word in doc['text']]
        if not matched and len(weak_matched) < 2:
            continue
        position = 0
        for word in (matched or weak_matched):
            found = doc['text'].find(word)
            if found >= 0:
                position = found
                break
        snippet = _clip(doc['text'][max(0, position - 40):position + 110])
        hits.append({'source': doc['source'], 'id': doc['id'],
                     'matched': matched + weak_matched,
                     'snippet': snippet})
    by_source = {}
    for hit in hits:
        by_source.setdefault(hit['source'], 0)
        by_source[hit['source']] += 1
    return {'id': boundary['id'],
            'topic': boundary.get('topic') or boundary.get('judgement', '')[:40],
            'source_kind': boundary.get('source_kind'),
            'status': 'has_candidate_sources' if hits else 'no_local_hits',
            'needs_human_confirm': bool(hits),
            'by_source': by_source,
            'hits': hits[:12],
            'hit_count': len(hits)}


def report():
    contracts = json.loads(CONTRACTS.read_text(encoding='utf-8'))
    docs = corpora()
    boundaries = [match(boundary, docs) for boundary in contracts['boundaries']]
    checked = {
        'owner_report': len([doc for doc in docs if doc['source'] == 'owner_report']),
        'client_encyclopedia': len([doc for doc in docs if doc['source'] == 'client_encyclopedia']),
        'official_announcement': len([doc for doc in docs if doc['source'] == 'official_announcement']),
        'reaa': len([doc for doc in docs if doc['source'].startswith('reaa_')]),
    }
    with_hits = [row for row in boundaries if row['status'] == 'has_candidate_sources']
    without = [row['id'] for row in boundaries if row['status'] == 'no_local_hits']
    checks = {
        'boundaries_match_pins': len(boundaries) == domain.PINS['timing_boundaries'],
        'all_have_status': all(row['status'] in ('has_candidate_sources', 'no_local_hits')
                               for row in boundaries),
        'owner_reports_loaded': checked['owner_report'] >= 70,
        'help_articles_loaded': checked['client_encyclopedia'] >= 50,
        'official_loaded': checked['official_announcement'] >= 1,
        'reaa_loaded': checked['reaa'] >= 2,
        'no_hit_claims_evidence': all(not row['needs_human_confirm']
                                      for row in boundaries if row['status'] == 'no_local_hits'),
    }
    return {
        'schema': 1, 'task': 'timing-evidence', 'round': 423,
        'result': 'PASS' if all(checks.values()) else 'FAIL',
        'checks': checks,
        'corpora': checked,
        'summary': {'boundaries': len(boundaries),
                    'with_candidate_sources': len(with_hits),
                    'no_local_hits': len(without),
                    'no_local_hits_ids': without},
        'boundaries': boundaries,
        'limits': [
            '这是**取证 harvest**：命中只代表四类本地来源里出现了相关术语，不代表该边界已有可标定的证据',
            '候选必须人工读原文确认；被判"确无"的也只证明这四类本地区来源里没有，不等于官方不存在该规则',
            '关键词表是人工维护的（见 KEYWORDS），换词会改变命中，产物记录的是本次口径',
            '只读本地已归档来源，未现抓网络；官方站点/论坛的新资料不在本轮范围',
        ],
    }


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument('--write', action='store_true')
    args = parser.parse_args(argv)
    data = report()
    if args.write:
        OUT.parent.mkdir(parents=True, exist_ok=True)
        OUT.write_text(json.dumps(data, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    print(json.dumps({'result': data['result'], 'checks': data['checks'],
                      'corpora': data['corpora'], 'summary': data['summary'],
                      'by_boundary': {row['id']: {'status': row['status'],
                                                  'hits': row['hit_count'],
                                                  'sources': row['by_source']}
                                      for row in data['boundaries']}},
                     ensure_ascii=False, indent=1))
    return 0 if data['result'] == 'PASS' else 1


if __name__ == '__main__':
    sys.exit(main())
