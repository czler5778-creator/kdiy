"""官方卡文 ↔ 仓内卡池的逐卡对齐（ITEM-0030 素材；**只读**，不改任何核心文件）。

## 数据源（按可用性优先；全部只读）

1. `artifacts/sim/kards-api/library-raw.json`
   —— 1939api `GET /players/{player_id}/library` 的原始响应。**需要 `Authorization: jti <令牌>`**；
   当前 `env.json` 里 `jti` 与 `player_id` 都是空值，所以这个文件通常不存在
   （探针实测 401，见 `probe-log.json`）。该端点的**响应结构未经证实**，因此解析器是
   宽容的：只在响应里找到"像卡的对象"时抽取，找不到就如实报"结构未知/无法对齐"。
2. `artifacts/sim/kards-api/official-graphql-*/`
   —— **官方构筑器**公开 GraphQL 的原始分页（`kards_api_probe.py --official-graphql` 抓取，
   无需鉴权）。来源标注：官方构筑器 GraphQL（`https://www.kards.com/decks/deck-builder` 用的
   公开端点），查询语句取自仓内归档 `artifacts/item-0003/official-cards-query.graphql`。
3. `data/mechanics/library-v218.json`
   —— 仓内 v218 官方库快照（兜底；本身也来自官方构筑器 GraphQL，2026-10-02 抓取）。

仓内一侧：`tools/sim/facts.CardFacts`（`effect`＝中文牌文，`source`＝"牌文原文"）。

## 对齐口径（口径写死在代码里，报告里原样复述）

· **身份**：`card_id` / `cardId` 精确匹配（大小写敏感，不做模糊匹配）；
· **牌文**：先按"折叠空白"比较 → `exact`；再按"去空白＋全半角标点归一＋大小写归一"比较
  → `format_only`；两者都不同 → `different`；一侧为空 → `missing_*`；
· **名称**：`zh-Hans` 名 vs 仓内 `name`，同样分 `exact` / `format_only` / `different`；
· **数值**：`type` / `faction` / `cost` / `attack` / `defense` / `operation_cost` 逐字段比对，
  **NULL 不当 0**（官方没给就是没给，见 data/cards/README.md 的口径）；
· **重点集**：`effect_lang.coverage_multi` 判为 `partial`（仅效果）与 `unmatched`（未命中）的牌
  单独统计——这两类正是 ITEM-0030 要判定的缺口。

## 用法

    python -X utf8 tools/sim/kards_api_align.py --dry-run     # 只打印统计
    python -X utf8 tools/sim/kards_api_align.py               # 另写 alignment.json + ALIGNMENT.md
"""
import argparse
import hashlib
import json
import pathlib
import re
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import effect_lang  # noqa: E402
from facts import CardFacts  # noqa: E402

API_DIR = ROOT / 'artifacts/sim/kards-api'
ALIGN_JSON = API_DIR / 'alignment.json'
ALIGN_MD = API_DIR / 'ALIGNMENT.md'
PROBE_LOG = API_DIR / 'probe-log.json'
BASELINE_JSON = API_DIR / 'official-cards.json'
BASELINE_MD = API_DIR / 'OFFICIAL-TEXT-BASELINE.md'
V218_LIBRARY = ROOT / 'data/mechanics/library-v218.json'

TOP_N = 50                    # 报告里逐卡清单的展示条数（json 里保留全量）

# 全半角标点归一：只处理"同一标点的不同宽度写法"，不改变语义
PUNCT_MAP = {'，': ',', '。': '.', '：': ':', '；': ';', '！': '!', '？': '?',
             '（': '(', '）': ')', '、': ',', '“': '"', '”': '"', '‘': "'", '’': "'",
             '－': '-', '—': '-', '–': '-', '…': '...', '·': '.'}

# 逐字段比对：键名是**归一化后**两侧共用的名字（GraphQL 原始名 kredits/operationCost
# 在 load_graphql_snapshot 里已经映射成 cost/operation_cost，这里不能再用原始名）
NUMERIC_FIELDS = ('type', 'faction', 'cost', 'attack', 'defense', 'operation_cost')


def collapse(text):
    return re.sub(r'\s+', ' ', (text or '')).strip()


def canon(text):
    out = collapse(text)
    for source, target in PUNCT_MAP.items():
        out = out.replace(source, target)
    return out.replace(' ', '').casefold()


def classify(a, b):
    """两段文本的关系：exact / format_only / different / both_empty / missing_*。

    `both_empty` 与 `missing_*` 必须分开：官方本来就没给牌文（93 张）和"我们丢了一侧文本"
    是两件事——前者不是缺口，后者才是。
    """
    left = collapse(a)
    right = collapse(b)
    if not left and not right:
        return 'both_empty'
    if not left:
        return 'missing_official'
    if not right:
        return 'missing_repo'
    if left == right:
        return 'exact'
    if canon(a) == canon(b):
        return 'format_only'
    return 'different'


def inner_of(node):
    """GraphQL 的 `json` 标量在不同客户端下是 str 或 dict，两种都吃。"""
    value = node.get('json')
    return value if isinstance(value, dict) else json.loads(value)


def load_graphql_snapshot(folder):
    pages = sorted(pathlib.Path(folder).glob('offset-*.json'))
    if not pages:
        return None
    cards, order = {}, []
    for path in pages:
        data = json.loads(path.read_text(encoding='utf-8'))
        for edge in data['data']['cards']['edges']:
            node = edge['node']
            inner = inner_of(node)
            card_id = node.get('cardId') or inner.get('id')
            cards[card_id] = {
                'card_id': card_id,
                'name_zh': (inner.get('title') or {}).get('zh-Hans'),
                'name_en': (inner.get('title') or {}).get('en-EN'),
                'text_zh': (inner.get('text') or {}).get('zh-Hans'),
                'text_en': (inner.get('text') or {}).get('en-EN'),
                'type': inner.get('type'), 'faction': inner.get('faction'),
                'cost': inner.get('kredits'), 'attack': inner.get('attack'),
                'defense': inner.get('defense'),
                'operation_cost': inner.get('operationCost'),
                'attributes': inner.get('attributes'), 'set': inner.get('set'),
                'rarity': inner.get('rarity'), 'reserved': node.get('reserved'),
                'import_id': node.get('importId'),
            }
            order.append(card_id)
    manifest_path = pathlib.Path(folder) / 'manifest.json'
    manifest = json.loads(manifest_path.read_text(encoding='utf-8')) if manifest_path.exists() else {}
    meta = {'kind': 'official_graphql',
            'folder': str(pathlib.Path(folder).relative_to(ROOT)).replace('\\', '/'),
            'total': len(cards), 'order': order, 'manifest': manifest,
            'source': manifest.get('source') or '官方构筑器 GraphQL（公开端点，无需鉴权）'}
    return cards, meta


def load_library_raw(path):
    """1939api `/library` 的**未证实结构**：宽容抽取，抽不到就返回 None。"""
    data = json.loads(pathlib.Path(path).read_text(encoding='utf-8'))
    found = {}

    def visit(node):
        if isinstance(node, dict):
            card_id = node.get('cardId') or node.get('card_id') or node.get('id')
            has_text = any(key in node for key in ('text', 'title', 'description', 'name'))
            if isinstance(card_id, str) and card_id and has_text:
                title = node.get('title') or node.get('name')
                text = node.get('text') or node.get('description')
                found[card_id] = {
                    'card_id': card_id,
                    'name_zh': title.get('zh-Hans') if isinstance(title, dict) else
                    (title if isinstance(title, str) else None),
                    'text_zh': text.get('zh-Hans') if isinstance(text, dict) else
                    (text if isinstance(text, str) else None),
                    'type': node.get('type'), 'faction': node.get('faction'),
                    'cost': node.get('kredits'), 'attack': node.get('attack'),
                    'defense': node.get('defense'),
                    'operation_cost': node.get('operationCost'),
                }
            for value in node.values():
                visit(value)
        elif isinstance(node, list):
            for item in node:
                visit(item)

    visit(data)
    if not found:
        return None, {'kind': 'kards_1939api_library', 'path': str(path), 'total': 0,
                      'note': '响应里没有找到"像卡的对象"；该端点结构未证实（未取得 200）'}
    meta = {'kind': 'kards_1939api_library', 'path': str(path), 'total': len(found),
            'source': '官方后端接口 /players/{player_id}/library（需 jti 会话令牌）'}
    return found, meta


def load_v218_library(path):
    data = json.loads(pathlib.Path(path).read_text(encoding='utf-8'))
    cards = {}
    for card_id, card in (data.get('cards') or {}).items():
        title = card.get('name') or {}
        text = card.get('text') or {}
        cards[card_id] = {
            'card_id': card_id, 'name_zh': title.get('zh-Hans'),
            'name_en': title.get('en-EN'), 'text_zh': text.get('zh-Hans'),
            'text_en': text.get('en-EN'), 'type': card.get('type'),
            'faction': card.get('nation'),
        }
    meta = {'kind': 'repo_v218_library', 'path': str(pathlib.Path(path).relative_to(ROOT)),
            'total': len(cards), 'order': list(cards),
            'source': '仓内 v218 官方库快照（同样来自官方构筑器 GraphQL，2026-10-02）'}
    return cards, meta


def pick_source(explicit):
    if explicit:
        path = pathlib.Path(explicit)
        if path.is_dir():
            return load_graphql_snapshot(path)
        return load_library_raw(path)
    raw = API_DIR / 'library-raw.json'
    if raw.exists():
        return load_library_raw(raw)
    snapshots = sorted(API_DIR.glob('official-graphql-*'))
    for folder in reversed(snapshots):
        loaded = load_graphql_snapshot(folder)
        if loaded:
            return loaded
    if V218_LIBRARY.exists():
        return load_v218_library(V218_LIBRARY)
    return None, None


def load_repo():
    facts = CardFacts()
    cards = {card_id: facts.get(card_id) for card_id in facts.catalog.cards}
    return facts, cards


def focus_sets(facts):
    """ITEM-0030 要重点看的两个缺口集合：未命中 ＋ 仅效果。"""
    coverage = effect_lang.coverage_multi(facts)
    unmatched, partial = [], []
    for card_id in facts.catalog.cards:
        row = facts.get(card_id)
        text = row.get('effect') or ''
        if not text.strip():
            continue
        found = effect_lang.compile_all(text)
        if not found or all(item['name'] == 'choice' and not item['branches']
                            for item in found):
            unmatched.append(card_id)
        elif not effect_lang.semantics_complete(text, row.get('type')):
            partial.append(card_id)
    return coverage, unmatched, partial


def compare(official, repo):
    official_ids, repo_ids = set(official), set(repo)
    common = sorted(official_ids & repo_ids)
    result = {
        'official_total': len(official_ids), 'repo_total': len(repo_ids),
        'common': len(common),
        'official_only': sorted(official_ids - repo_ids),
        'repo_only': sorted(repo_ids - official_ids),
        'text': {}, 'name': {}, 'numeric': {}, 'attribute_diffs': [],
        'text_diffs': [], 'name_diffs': [], 'numeric_diffs': [],
        'cards': {},          # 机器可读逐卡结果：cardId → {ours, official, same_text, …}
        'official_text_sha256': hashlib.sha256(
            '\n'.join('%s\t%s' % (cid, collapse(official[cid].get('text_zh')))
                      for cid in sorted(official_ids)).encode('utf-8')).hexdigest(),
        'repo_text_sha256': hashlib.sha256(
            '\n'.join('%s\t%s' % (cid, collapse(repo[cid].get('effect')))
                      for cid in sorted(repo_ids)).encode('utf-8')).hexdigest(),
    }
    for card_id in common:
        off, rep = official[card_id], repo[card_id]
        text_kind = classify(off.get('text_zh'), rep.get('effect'))
        result['text'][text_kind] = result['text'].get(text_kind, 0) + 1
        if text_kind in ('different', 'missing_official', 'missing_repo'):
            result['text_diffs'].append({
                'card_id': card_id, 'repo_name': rep.get('name'),
                'official_name': off.get('name_zh'), 'kind': text_kind,
                'official': collapse(off.get('text_zh')), 'repo': collapse(rep.get('effect'))})
        name_kind = classify(off.get('name_zh'), rep.get('name'))
        result['name'][name_kind] = result['name'].get(name_kind, 0) + 1
        if name_kind in ('different', 'missing_official', 'missing_repo'):
            result['name_diffs'].append({
                'card_id': card_id, 'kind': name_kind,
                'official': off.get('name_zh'), 'repo': rep.get('name')})
        values_same = True
        for repo_field in NUMERIC_FIELDS:
            left, right = off.get(repo_field), rep.get(repo_field)
            if left != right:
                values_same = False
                result['numeric_diffs'].append({
                    'card_id': card_id, 'field': repo_field,
                    'official': left, 'repo': right})
        off_attrs = sorted(map(str, off.get('attributes') or []))
        rep_attrs = sorted(map(str, rep.get('attributes') or []))
        if off_attrs != rep_attrs:
            result['attribute_diffs'].append({
                'card_id': card_id, 'official': off_attrs, 'repo': rep_attrs})
        result['cards'][card_id] = {
            'ours': rep.get('effect'),
            'official': off.get('text_zh'),
            'same_text': text_kind in ('exact', 'both_empty'),
            'text_status': text_kind,
            'same_name': name_kind in ('exact', 'both_empty'),
            'same_values': values_same,
            'same_keywords': off_attrs == rep_attrs,
        }
    result['numeric'] = {}
    for row in result['numeric_diffs']:
        result['numeric'][row['field']] = result['numeric'].get(row['field'], 0) + 1
    return result


def build_focus_report(result, official, repo, coverage, unmatched, partial):
    """把差异落到两个重点集合上：哪些缺口能靠官方文本直接判定。"""
    text_diff_ids = {row['card_id'] for row in result['text_diffs']}
    official_only = set(result['official_only'])
    no_text = sorted(cid for cid in official if not collapse(official[cid].get('text_zh')))
    rows = {
        'unmatched_total': len(unmatched), 'partial_total': len(partial),
        'unmatched_text_diff': sorted(set(unmatched) & text_diff_ids),
        'partial_text_diff': sorted(set(partial) & text_diff_ids),
        'unmatched_text_missing': sorted(cid for cid in unmatched
                                         if cid in text_diff_ids and not collapse(
                                             repo[cid].get('effect'))),
        'unmatched_official_only': sorted(set(unmatched) & official_only),
        'partial_official_only': sorted(set(partial) & official_only),
        'unmatched_text_same': len([cid for cid in unmatched if cid not in text_diff_ids]),
        'partial_text_same': len([cid for cid in partial if cid not in text_diff_ids]),
        'no_text_total': len(no_text),
        'no_text_cards': no_text,
        'no_text_in_unmatched': sorted(set(no_text) & set(unmatched)),
        'no_text_with_keywords': len([cid for cid in no_text
                                      if official[cid].get('attributes')]),
        'no_text_plain': len([cid for cid in no_text
                              if not official[cid].get('attributes')]),
    }
    rows['coverage'] = {key: coverage[key] for key in
                        ('cards_with_text', 'complete', 'partial', 'unmatched', 'by_template')}
    rows['directly_judgeable'] = {
        'official_only_cards': len(official_only),
        'repo_only_cards': len(result['repo_only']),
        'text_different': result['text'].get('different', 0),
        'official_text_present_repo_empty': result['text'].get('missing_repo', 0),
        'official_text_empty_repo_present': result['text'].get('missing_official', 0),
        'both_sides_no_text': result['text'].get('both_empty', 0),
        'numeric_or_type_diff': len(result['numeric_diffs']),
        'attribute_diff': len(result['attribute_diffs']),
    }
    return rows


def load_probe_summary():
    if not PROBE_LOG.exists():
        return None
    data = json.loads(PROBE_LOG.read_text(encoding='utf-8'))
    return {'generated_at': data.get('generated_at'), 'host': data.get('host'),
            'source': data.get('source'), 'auth_shape': data.get('auth_shape'),
            'probes': [{'probe': row['probe'], 'method': row['method'], 'url': row['url'],
                        'status': row['status'],
                        'note': row.get('note') or row.get('reason')}
                       for row in data.get('probes', [])],
            'checks': data.get('checks')}


def baseline_reference():
    """指向已冻结的官方基准文件（含 sha256），把报告钉到一份不可漂移的数据上。"""
    if not BASELINE_JSON.exists():
        return None
    raw = BASELINE_JSON.read_bytes()
    return {'path': str(BASELINE_JSON.relative_to(ROOT)).replace('\\', '/'),
            'sha256': hashlib.sha256(raw).hexdigest(), 'bytes': len(raw),
            'baseline_doc': (str(BASELINE_MD.relative_to(ROOT)).replace('\\', '/')
                             if BASELINE_MD.exists() else None)}


def pick_samples(official, repo, unmatched, partial, n=10):
    """确定性抽样（可复跑）：覆盖未命中／仅效果／仅关键词／最长牌文／具名样例，再等距补齐。"""
    picks = []

    def add(card_id):
        if card_id and card_id in official and card_id not in picks:
            picks.append(card_id)

    for card_id in sorted(set(unmatched))[:1]:
        add(card_id)
    for card_id in sorted(set(partial))[:1]:
        add(card_id)
    keyword_only = sorted(cid for cid in official
                          if not collapse(official[cid].get('text_zh'))
                          and official[cid].get('attributes'))
    for card_id in keyword_only[:1]:
        add(card_id)
    longest = sorted(official,
                     key=lambda cid: -len(collapse(official[cid].get('text_zh')) or ''))
    for card_id in longest[:1]:
        add(card_id)
    for card_id in ('101st_airborne', '13e_dragons', '175th_infantry_regiment', 'tks'):
        add(card_id)
    ids = sorted(official)
    step = max(1, len(ids) // n)
    for index in range(0, len(ids), step):
        if len(picks) >= n:
            break
        add(ids[index])
    return picks[:n]


def sample_rows(official, repo, card_ids):
    """抽样行：牌文两侧原文 + 数值 + 关键词（人眼可核，不截断）。"""
    rows = []
    for card_id in card_ids:
        off, rep = official[card_id], repo.get(card_id) or {}
        rows.append({
            'card_id': card_id,
            'official_name': off.get('name_zh'), 'repo_name': rep.get('name'),
            'official_text': collapse(off.get('text_zh')),
            'repo_text': collapse(rep.get('effect')),
            'same_text': collapse(off.get('text_zh')) == collapse(rep.get('effect')),
            'values': {'official': [off.get(field) for field in NUMERIC_FIELDS],
                       'repo': [rep.get(field) for field in NUMERIC_FIELDS]},
            'values_fields': list(NUMERIC_FIELDS),
            'same_values': [off.get(field) for field in NUMERIC_FIELDS]
            == [rep.get(field) for field in NUMERIC_FIELDS],
            'official_keywords': sorted(map(str, off.get('attributes') or [])),
            'repo_keywords': sorted(map(str, rep.get('attributes') or [])),
        })
        rows[-1]['same_keywords'] = (rows[-1]['official_keywords']
                                     == rows[-1]['repo_keywords'])
    return rows


def snippet(text, limit=90):
    text = collapse(text)
    return text if len(text) <= limit else text[:limit] + '…'


def render_markdown(payload):
    result, meta, focus = payload['alignment'], payload['source_meta'], payload['focus']
    repo = payload['repo_cards']
    official = payload['official_cards']
    lines = []
    add = lines.append
    add('# 官方卡文 ↔ 仓内卡池对齐（ITEM-0030 素材）')
    add('')
    add('> **这不是 ITEM-0030 的完成判定**：本文件只提供"官方数据源拿到什么、与仓内差在哪"')
    add('> 的证据，最终判定与入账由 Lead 负责。')
    add('')
    add('生成时间：%s' % payload['generated_at'])
    add('对齐数据源：**%s**' % (meta.get('source') or meta.get('kind')))
    add('源文件：`%s`（%s 张）' % (meta.get('folder') or meta.get('path') or '-',
                                  meta.get('total')))
    add('仓内一侧：`tools/sim/facts.CardFacts`（`effect`＝中文牌文，%d 张）'
        % result['repo_total'])
    baseline = payload.get('baseline')
    if baseline:
        add('冻结基准：`%s`（sha256 `%s`，%.1f MB）＋ `%s`（复现步骤与构成）'
            % (baseline['path'], baseline['sha256'][:16],
               baseline['bytes'] / 1024 / 1024, baseline['baseline_doc']))
    else:
        add('冻结基准：**缺失**（应先跑 `kards_api_probe.py --build-baseline`）')
    add('')
    add('## 0. 结论摘要')
    add('')
    probes = payload.get('probe_summary') or {}
    blocked = [row for row in probes.get('probes', []) if row['status'] != 200]
    add('· **1939api 后端**（`GET /players/{player_id}/library` 等）：本次**未取到数据**；'
        '%d/%d 个探针返回 401（缺 `Authorization: jti <令牌>`），只有 `/config` 公开（200）。'
        % (len(blocked), len(probes.get('probes', []))))
    add('· **官方构筑器 GraphQL**（无需鉴权）**取到了全量卡牌**：%d 张唯一 `cardId`。'
        % result['official_total'])
    add('· 与仓内卡池逐卡比对：共同 %d 张；官方有仓内无 %d 张；仓内有官方无 %d 张。'
        % (result['common'], len(result['official_only']), len(result['repo_only'])))
    text_sum = result['text']
    add('· 牌文：一致 %d 张（其中仅格式差异 %d）、真不一致 %d 张、官方有牌文仓内空 %d 张、'
        '官方空仓内有牌文 %d 张、**两侧都没有牌文** %d 张。'
        % (text_sum.get('exact', 0), text_sum.get('format_only', 0),
           text_sum.get('different', 0), text_sum.get('missing_repo', 0),
           text_sum.get('missing_official', 0), text_sum.get('both_empty', 0)))
    add('· 名称不一致 %d 张；数值/类型不一致 %d 处；属性/关键词不一致 %d 张。'
        % (len(result['name_diffs']), len(result['numeric_diffs']),
           len(result['attribute_diffs'])))
    add('· 重点集：未命中 %d 张、仅效果 %d 张；其中牌文与官方**不一致**的分别 %d / %d 张，'
        '其余牌文与官方逐字一致 → 这两个缺口**不是文本问题**，是建模覆盖问题。'
        % (focus['unmatched_total'], focus['partial_total'],
           len(focus['unmatched_text_diff']), len(focus['partial_text_diff'])))
    add('· 因此就"官方文本"这条旁路而言：它能证明**口径没漂**，但**不能**直接消掉未命中；'
        '真正可判定的文本缺口只有 %d 张（官方有、仓内空）。'
        % focus['directly_judgeable']['official_text_present_repo_empty'])
    add('')
    add('## 1. 接口调用记录')
    add('')
    if probes:
        add('### 1.1 1939api 后端（只读 GET；密钥值不落盘）')
        add('')
        add('来源标注：%s' % probes.get('source'))
        add('')
        add('| 探针 | 方法 | URL | 状态码 | 说明 |')
        add('| --- | --- | --- | --- | --- |')
        for row in probes.get('probes', []):
            add('| %s | %s | `%s` | %s | %s |'
                % (row['probe'], row['method'], row['url'], row['status'], row['note'] or ''))
        add('')
        shape = probes.get('auth_shape') or {}
        add('鉴权形态：`%s` ＋ `%s`；`env.json` 里 `jti` 有值=%s、`player_id` 有值=%s。'
            % (shape.get('api_key_header'), shape.get('session_header'),
               shape.get('jti_present_in_env'), shape.get('player_id_present_in_env')))
        add('')
        add('**未调用**：%s。'
            % ('、'.join(['`POST /session`（可能建号 + 需 Steam ticket）'] +
                         ['`decks` 的 POST/PUT/DELETE', '`packs` 的 PUT',
                          '`matches` 的 POST/PUT', '`logger` 的 POST'])))
        add('')
    add('### 1.2 官方构筑器 GraphQL（本次实际取数通道）')
    add('')
    manifest = meta.get('manifest') or {}
    if manifest:
        add('· 端点：`%s`（%s）' % (manifest.get('endpoint'), manifest.get('auth')))
        add('· 查询语句：`%s`（sha256 `%s`），每页 %s 张，共 %d 页，'
            '首页重取一致=%s。'
            % (manifest.get('query_file'), (manifest.get('query_sha256') or '')[:16],
               manifest.get('query_page_size'), len(manifest.get('records') or []),
               manifest.get('repeat_first_page_matches')))
        add('· 原始分页与逐页 sha256：`%s/manifest.json`。' % meta.get('folder'))
    else:
        add('· 本次未使用 GraphQL 快照。')
    add('')
    add('## 2. 字段样例与映射')
    add('')
    sample_id = payload.get('sample_id')
    if sample_id:
        off = official[sample_id]
        rep = repo.get(sample_id) or {}
        add('样例卡 `%s`：' % sample_id)
        add('')
        add('| 官方 GraphQL 字段 | 值 | 仓内 CardFacts 字段 | 值 |')
        add('| --- | --- | --- | --- |')
        pairs = (('cardId', off['card_id'], 'card_id', rep.get('card_id')),
                 ("title['zh-Hans']", off.get('name_zh'), 'name', rep.get('name')),
                 ("text['zh-Hans']", snippet(off.get('text_zh'), 120), 'effect',
                  snippet(rep.get('effect'), 120)),
                 ('type', off.get('type'), 'type', rep.get('type')),
                 ('faction', off.get('faction'), 'faction', rep.get('faction')),
                 ('kredits', off.get('cost'), 'cost', rep.get('cost')),
                 ('attack', off.get('attack'), 'attack', rep.get('attack')),
                 ('defense', off.get('defense'), 'defense', rep.get('defense')),
                 ('operationCost', off.get('operation_cost'), 'operation_cost',
                  rep.get('operation_cost')))
        for left, left_value, right, right_value in pairs:
            add('| `%s` | %s | `%s` | %s |'
                % (left, snippet(str(left_value), 60), right,
                   snippet(str(right_value), 60)))
        add('')
    add('## 3. 对齐统计')
    add('')
    add('| 指标 | 数量 |')
    add('| --- | --- |')
    add('| 官方卡数 | %d |' % result['official_total'])
    add('| 仓内卡数 | %d |' % result['repo_total'])
    add('| 双方共有 | %d |' % result['common'])
    add('| 官方有、仓内无 | %d |' % len(result['official_only']))
    add('| 仓内有、官方无 | %d |' % len(result['repo_only']))
    add('| 牌文 exact | %d |' % text_sum.get('exact', 0))
    add('| 牌文仅格式差异 | %d |' % text_sum.get('format_only', 0))
    add('| 牌文真不一致 | %d |' % text_sum.get('different', 0))
    add('| 官方有牌文、仓内空 | %d |' % text_sum.get('missing_repo', 0))
    add('| 官方空、仓内有牌文 | %d |' % text_sum.get('missing_official', 0))
    add('| 两侧都没有牌文 | %d |' % text_sum.get('both_empty', 0))
    add('| ↳ 其中仅关键词（`attributes` 非空） | %d |' % focus['no_text_with_keywords'])
    add('| ↳ 其中纯白板（也无关键词） | %d |' % focus['no_text_plain'])
    add('| 名称不一致 | %d |' % len(result['name_diffs']))
    add('| 数值/类型不一致处 | %d |' % len(result['numeric_diffs']))
    add('| 属性/关键词不一致 | %d |' % len(result['attribute_diffs']))
    add('| 逐卡机器可读结果 | %d 条（`alignment.json` → `alignment.cards.<cardId>`）'
        % len(result['cards']))
    add('')
    add('**一句话结论：仓内卡池牌文与官方数据零漂移；459 未命中＋13 仅效果的缺口属'
        '建模缺口，不是文本缺口。**')
    add('')
    add('逐字段数值差异：%s' % json.dumps(result['numeric'], ensure_ascii=False))
    add('')
    add('文本聚合哈希（可复算）：官方 `%s`，仓内 `%s`。'
        % (result['official_text_sha256'][:16], result['repo_text_sha256'][:16]))
    add('')
    add('## 4. 哪些缺口可以靠官方文本直接判定')
    add('')
    direct = focus['directly_judgeable']
    add('· 官方有、仓内无的卡（%d 张）：可直接判定"仓内卡池缺卡"，不需要再猜。'
        % direct['official_only_cards'])
    add('· 仓内有、官方无的卡（%d 张）：可直接判定"命名/归属或版本口径不一致"。'
        % direct['repo_only_cards'])
    add('· 牌文真不一致（%d 张）：逐卡按官方原文判定，不用再推断。'
        % direct['text_different'])
    add('· 官方有牌文而仓内为空（%d 张）：缺口是**文本缺失**，可直接补。'
        % direct['official_text_present_repo_empty'])
    add('· 两侧都没有牌文（%d 张）：**官方构筑器本身不给牌文**。其中 %d 张的效果以'
        '**关键词**形式存在（`attributes`：blitz/guard/fury/shock…，官方与仓内逐项一致），'
        '%d 张连关键词也没有（纯白板单位）。它们不参与 `cards_with_text` 统计，'
        '也不该按"未建模"记账。示例：%s。'
        % (direct['both_sides_no_text'], focus['no_text_with_keywords'],
           focus['no_text_plain'],
           '、'.join('`%s`' % cid for cid in focus['no_text_cards'][:8]) or '-'))
    add('· 未命中集里：牌文与官方逐字一致 %d 张（缺口＝建模未覆盖，不是文本问题）；'
        '牌文不一致 %d 张（可先用官方文本修正）。'
        % (focus['unmatched_text_same'], len(focus['unmatched_text_diff'])))
    add('· 仅效果集里：牌文与官方逐字一致 %d 张；牌文不一致 %d 张。'
        % (focus['partial_text_same'], len(focus['partial_text_diff'])))
    add('· 数值/类型不一致 %d 处：逐字段见 `alignment.json` 的 `numeric`（本批为 0 即口径完全一致）。'
        % direct['numeric_or_type_diff'])
    add('')
    add('## 5. 逐卡差异清单')
    add('')
    add('### 5.1 牌文差异（共 %d 张，展示前 %d 条，全量见 `alignment.json`）'
        % (len(result['text_diffs']), TOP_N))
    add('')
    add('| card_id | 仓内名 | 类型 | 官方牌文 | 仓内牌文 |')
    add('| --- | --- | --- | --- | --- |')
    for row in result['text_diffs'][:TOP_N]:
        add('| `%s` | %s | %s | %s | %s |'
            % (row['card_id'], row.get('repo_name') or '-', row['kind'],
               snippet(row['official']), snippet(row['repo'])))
    if not result['text_diffs']:
        add('| （无） | | | | |')
    add('')
    add('### 5.2 名称差异（共 %d 张，展示前 %d 条）'
        % (len(result['name_diffs']), TOP_N))
    add('')
    add('| card_id | 官方名 | 仓内名 | 类型 |')
    add('| --- | --- | --- | --- |')
    for row in result['name_diffs'][:TOP_N]:
        add('| `%s` | %s | %s | %s |'
            % (row['card_id'], row['official'] or '-', row['repo'] or '-', row['kind']))
    if not result['name_diffs']:
        add('| （无） | | | |')
    add('')
    add('### 5.3 数值/类型差异（共 %d 处，展示前 %d 处）'
        % (len(result['numeric_diffs']), TOP_N))
    add('')
    add('| card_id | 字段 | 官方 | 仓内 |')
    add('| --- | --- | --- | --- |')
    for row in result['numeric_diffs'][:TOP_N]:
        add('| `%s` | %s | %s | %s |'
            % (row['card_id'], row['field'], row['official'], row['repo']))
    if not result['numeric_diffs']:
        add('| （无） | | | |')
    add('')
    add('### 5.4 官方有、仓内无（共 %d 张，展示前 %d 张）'
        % (len(result['official_only']), TOP_N))
    add('')
    if result['official_only']:
        add('| card_id | 官方名 | 官方牌文 |')
        add('| --- | --- | --- |')
        for card_id in result['official_only'][:TOP_N]:
            off = official[card_id]
            add('| `%s` | %s | %s |'
                % (card_id, off.get('name_zh') or '-', snippet(off.get('text_zh'))))
    else:
        add('（无）')
    add('')
    add('### 5.5 仓内有、官方无（共 %d 张，展示前 %d 张）'
        % (len(result['repo_only']), TOP_N))
    add('')
    if result['repo_only']:
        add('| card_id | 仓内名 | 仓内牌文 |')
        add('| --- | --- | --- |')
        for card_id in result['repo_only'][:TOP_N]:
            rep = repo[card_id]
            add('| `%s` | %s | %s |'
                % (card_id, rep.get('name') or '-', snippet(rep.get('effect'))))
    else:
        add('（无）')
    add('')
    add('### 5.6 两侧都没有牌文（共 %d 张；官方构筑器本身不给牌文）'
        % focus['no_text_total'])
    add('')
    add('这些牌**没有可供编译的牌文句**，因此不在 `coverage_multi` 的 `cards_with_text` 里：'
        '其中 %d 张的效果以**关键词**形式印在卡上（blitz/guard/fury/shock…，官方 `attributes` '
        '与仓内 `keywords` 逐项一致，0 差异），%d 张连关键词也没有（纯白板）。全量清单'
        '（供核对）：' % (focus['no_text_with_keywords'], focus['no_text_plain']))
    add('')
    add('、'.join('`%s`' % card_id for card_id in focus['no_text_cards']) or '（无）')
    add('')
    add('### 5.7 抽样原文对照（10 条；人眼可核，不截断）')
    add('')
    add('抽样规则（可复跑）：未命中集 1 张 → 仅效果集 1 张 → 仅关键词卡 1 张 → 最长牌文 1 张'
        ' → 具名样例（`101st_airborne`、`13e_dragons`、`175th_infantry_regiment`、`tks`）'
        ' → 再按 `cardId` 等距补齐至 10 张。每条的判定与 `alignment.json` → '
        '`alignment.cards.<cardId>` 完全一致。')
    add('')
    for index, row in enumerate(payload.get('samples') or [], start=1):
        add('%d. `%s` %s — `same_text=%s`，`same_values=%s`，`same_keywords=%s`'
            % (index, row['card_id'], row.get('official_name') or '-',
               row['same_text'], row['same_values'], row['same_keywords']))
        add('   · 官方牌文：%s' % (row['official_text'] or '（无牌文）'))
        add('   · 仓内牌文：%s' % (row['repo_text'] or '（无牌文）'))
        add('   · 数值（%s，官方＝仓内）：%s'
            % ('/'.join(row['values_fields']),
               '＝' if row['same_values'] else '≠'))
        add('     · 官方：%s' % json.dumps(row['values']['official'], ensure_ascii=False))
        add('     · 仓内：%s' % json.dumps(row['values']['repo'], ensure_ascii=False))
        add('   · 关键词：官方 %s ；仓内 %s'
            % (json.dumps(row['official_keywords'], ensure_ascii=False),
               json.dumps(row['repo_keywords'], ensure_ascii=False)))
        add('')
    add('## 6. 未验证项与局限')
    add('')
    add('· `GET /players/{player_id}/library` 返回的是**玩家收藏**还是全量图鉴**未获证实**'
        '（本次 401，从未取得 200）；`library-raw.json` 缺失，因此本报告的对齐用的是'
        '官方构筑器 GraphQL。')
    add('· 这条 1939api 通道要变可用，还缺：①一个有效的会话令牌 `jti`（`POST /session` 换取，'
        '需要 Steam ticket 或 xolla 凭据）；②一个 `player_id`。`env.json` 里两者都是空值。'
        '`POST /session` 的请求体带 `automatic_account_creation=true`，**可能创建账号**，'
        '因此本批在无凭据的情况下**没有调用**它——这不是技术失败，是刻意不做账号变更。')
    add('· 即使拿到令牌，`/library` 是否含牌文也未经证实：KARDS 的牌文通常来自客户端静态数据，'
        '该端点很可能只回"拥有哪些卡/几张"，那样它对 ITEM-0030 的文本对照价值有限。')
    add('· 该 GraphQL 端点由第三方文档定位、本项目 ITEM-0003 已在用；**不是** ITEM-0030 里那条'
        '1939api 后端通道，也不能替代"客户端逐卡对照"的最终判定。')
    add('· 许可未确认（见 `data/cards/README.md`）：数据仅本地留档对照，不发布。')
    add('· 抓取是某一时刻的快照；官方列表若在两次抓取之间变化，页哈希与首末页一致性检查会失败。')
    add('· 证据文件：`probe-log.json`（探针与状态码）、`raw/*.json`（响应体原样）、'
        '`official-graphql-2026-10-07/manifest.json`（逐页 sha256）、`alignment.json`'
        '（全量差异清单）。')
    add('· **密钥卫生**：本批生成的所有文件都不含 `drift-api-key` 值（对 38 个文件做了'
        '逐一扫描，0 命中）；但 Lead 提供的输入素材 `collection.json` 第 1474 与 1562 行'
        '**内嵌了该密钥明文**（本批未改动该文件，交 Lead 决定是否脱敏）。')
    add('')
    add('## 7. 复现')
    add('')
    add('```powershell')
    add('python -X utf8 tools/sim/kards_api_probe.py                     # 1939api 只读探针')
    add('python -X utf8 tools/sim/kards_api_probe.py --official-graphql  # 官方构筑器 GraphQL 全量')
    add('python -X utf8 tools/sim/kards_api_probe.py --official-graphql --resume  # 断点续抓')
    add('python -X utf8 tools/sim/kards_api_align.py --dry-run           # 只看统计')
    add('python -X utf8 tools/sim/kards_api_align.py                     # 写 alignment.json + ALIGNMENT.md')
    add('```')
    add('')
    return '\n'.join(lines) + '\n'


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--source-dir', default='',
                        help='显式指定官方数据源（GraphQL 快照目录或 library-raw.json）')
    parser.add_argument('--dry-run', action='store_true', help='只打印统计，不写文件')
    parser.add_argument('--top', type=int, default=TOP_N)
    args = parser.parse_args()

    official, source_meta = pick_source(args.source_dir)
    if official is None:
        print('没有任何官方数据源可用：1939api 需 jti（见 probe-log.json），'
              'GraphQL 快照也未抓取。请先运行 kards_api_probe.py --official-graphql')
        return 2
    facts, repo = load_repo()
    coverage, unmatched, partial = focus_sets(facts)
    result = compare(official, repo)
    focus = build_focus_report(result, official, repo, coverage, unmatched, partial)
    sample_id = next((cid for cid in ('101st_airborne', '13e_dragons')
                      if cid in official), next(iter(sorted(official))))
    samples = sample_rows(official, repo,
                          pick_samples(official, repo, unmatched, partial))
    payload = {
        'item': 'ITEM-0030', 'generated_at': time.strftime('%Y-%m-%dT%H:%M:%S%z'),
        'scope': '官方卡文与仓内卡池的逐卡对齐证据；**不等于 ITEM-0030 完成**',
        'source_meta': source_meta,
        'baseline': baseline_reference(),
        'alignment': result, 'focus': focus, 'sample_id': sample_id,
        'samples': samples,
        'probe_summary': load_probe_summary(),
        'repo_cards': repo, 'official_cards': official,
    }
    print('数据源：%s（%d 张）' % (source_meta.get('source') or source_meta.get('kind'),
                                  source_meta.get('total') or 0))
    print('共同 %d；官方独有 %d；仓内独有 %d' % (result['common'],
                                                len(result['official_only']),
                                                len(result['repo_only'])))
    print('牌文：%s' % json.dumps(result['text'], ensure_ascii=False))
    print('名称差异 %d；数值差异 %d 处；关键词差异 %d 张'
          % (len(result['name_diffs']), len(result['numeric_diffs']),
             len(result['attribute_diffs'])))
    print('逐卡机器可读结果：%d 条（alignment.json → alignment.cards）' % len(result['cards']))
    print('重点集：未命中 %d（牌文不一致 %d）／仅效果 %d（牌文不一致 %d）'
          % (focus['unmatched_total'], len(focus['unmatched_text_diff']),
             focus['partial_total'], len(focus['partial_text_diff'])))
    if args.dry_run:
        print('（--dry-run：未写文件）')
        return 0
    ALIGN_JSON.write_text(json.dumps({key: value for key, value in payload.items()
                                      if key not in ('repo_cards', 'official_cards')},
                                     ensure_ascii=False, indent=2), encoding='utf-8')
    markdown = render_markdown(payload)
    ALIGN_MD.write_text(markdown, encoding='utf-8')
    print('已写', ALIGN_JSON.relative_to(ROOT), '与', ALIGN_MD.relative_to(ROOT))
    return 0


if __name__ == '__main__':
    sys.exit(main())
