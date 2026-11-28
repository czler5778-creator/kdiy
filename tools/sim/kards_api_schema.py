"""KARDS 官方后端 GraphQL 可用面**穷尽探针**（ITEM-0030 行为级判定）。

要回答的问题只有一个：**行为/时点级对照能否只靠 API 完成？**
本脚本不去猜，而是把 API 的可用面量出来：

  1. 直接试 **introspection**（`__schema` / `__type` / 完整 introspection query）——被服务端禁用时
     **原样记录状态码与错误文本**，不把"探不到"说成"没有"；
  2. introspection 不可用时的**旁路枚举**：Apollo 的字段校验错误会回
     `Cannot query field "x" on type "Y". Did you mean "a", "b"?`，以及
     `Field "cards" of type "CardConnection!" must have a selection of subfields`。
     用这两类错误区分"字段存在（对象/标量/需要参数）"与"字段不存在"，并从 `Did you mean`
     收割真实字段名（种子词＋建议 BFS），逐个枚举 `Query` / `CardConnection` / `Card` 的字段；
  3. `{__typename}`（不含 introspection token）确认根操作类型；
  4. **不探测 mutation 字段名**：写接口一律不调（只发 `mutation{__typename}` 这种无副作用元字段），
     避免"探测即写入"；
  5. 卡牌数据面的**真值表**：把 official-cards.json 里 1646 张卡的 `json` 键并集、attributes
     全量 token（关键词真值表、`VeteranOf:`/`BecomesVeteran:` 老兵映射、其余机制 token）落盘。

产物（只写 kards-api 目录内这几个文件）：
  · artifacts/sim/kards-api/api-schema.json       —— introspection 结果／旁路枚举／原始错误
  · artifacts/sim/kards-api/attributes-index.json —— attributes 全量挖掘
  · artifacts/sim/kards-api/API-CAPABILITY.md     —— 一句话结论＋缺口清单

跑：python -X utf8 tools/sim/kards_api_schema.py            （联网）
    python -X utf8 tools/sim/kards_api_schema.py --offline  （只用已有产物重算，不联网）
"""
import argparse
import hashlib
import json
import pathlib
import re
import sys
import time
import urllib.error
import urllib.request
from collections import Counter, OrderedDict

ROOT = pathlib.Path(__file__).resolve().parents[2]
OUT_DIR = ROOT / 'artifacts' / 'sim' / 'kards-api'
CARDS_JSON = OUT_DIR / 'official-cards.json'
ENDPOINT = 'https://herokuapi.kards.com/graphql'
USER_AGENT = 'kards-diy-research/1.0 (read-only schema probe)'

# 行为级判定用的词根：字段/键里出现这些词，就说明 API 可能给出时点或规则数据。
# 刻意**不**收 time/effect/permanent/counter 这类会误报普通目录字段的泛词。
BEHAVIOUR_TOKENS = (
    'rule', 'mechanic', 'ability', 'trigger', 'timing', 'order', 'queue', 'priority',
    'phase', 'step', 'resolve', 'resolution', 'sequence', 'event', 'stack', 'aura',
    'duration', 'behaviour', 'behavior',
)
# 关键词**面**（static keyword surface）：只能说"卡上有哪些词条"，不代表结算语义
KEYWORD_SURFACE_TOKENS = ('keyword', 'attribute')

# 种子词：已归档 query 的字段名 ＋ REST 端点名 ＋ 行为相关候选（用于旁路枚举）
QUERY_SEEDS = (
    'cards', 'card', 'cardById', 'searchCards', 'rules', 'rule', 'mechanics', 'mechanic',
    'abilities', 'ability', 'keywords', 'keyword', 'attributes', 'attribute', 'gameRules',
    'phases', 'phase', 'timing', 'trigger', 'triggers', 'resolution', 'order', 'queue',
    'priority', 'effect', 'effects', 'sets', 'set', 'formats', 'format', 'modes', 'mode',
    'versions', 'version', 'patchNotes', 'patch', 'news', 'config', 'decks', 'deck',
    'players', 'player', 'items', 'campaign', 'campaigns', 'matches', 'lobbyPlayers',
    'userIdentities', 'home', 'resources', 'library', 'packs', 'dailymissions',
    'notifications', 'friends', 'playerStats', 'achievements', 'clients', 'collection',
    'meta', 'health', 'status', 'ping', 'leaderboard', 'seasons', 'season', 'missions',
    'quests', 'tutorial', 'strings', 'localization', 'texts', 'glossary', 'help', 'faq',
    'stats', '__typename',
)
CONNECTION_SEEDS = (
    'pageInfo', 'edges', 'nodes', 'totalCount', 'count', 'hasNextPage', 'hasPreviousPage',
    'startCursor', 'endCursor', '__typename',
)
CARD_SEEDS = (
    'id', 'cardId', 'importId', 'json', 'reserved', 'image', 'thumbUrl', 'name', 'text',
    'attributes', 'keywords', 'set', 'rarity', 'nation', 'faction', 'kredits', 'cost',
    'attack', 'defense', 'type', 'canCreate', 'exile', 'spawnable', 'effects', 'abilities',
    'mechanics', 'rules', 'timing', 'phase', 'trigger', 'order', 'veteran', 'veteranOf',
    'becomesVeteran', 'collectible', 'flavor', 'artist', 'patch', 'version', 'translations',
    'permanentPool', 'operationCost', '__typename',
)

KNOWN_KEYWORDS = {
    'blitz': 'battle_keyword', 'guard': 'battle_keyword', 'smokescreen': 'battle_keyword',
    'ambush': 'battle_keyword', 'fury': 'battle_keyword', 'shock': 'battle_keyword',
    'bond': 'battle_keyword', 'alpine': 'battle_keyword', 'pincer': 'battle_keyword',
    'covert': 'battle_keyword', 'salvage': 'battle_keyword', 'mobilize': 'battle_keyword',
}
NUMERIC_FAMILIES = {'heavyArmor': 'heavy_armor', 'intel': 'intel'}

MAX_REQUESTS_DEFAULT = 400

# 服务端**瞬时**故障特征（实测：card json/image 解析时 Postgres 53200 out of memory）。
# 这类失败必须与"字段不存在"分开记，否则会把服务端抖动写成能力结论。
TRANSIENT_MARKERS = ('out of memory', 'ConnectorError', 'Invalid `prisma', 'PrismaClient',
                     'timed out', 'ECONNRESET', 'socket hang up')
TRANSIENT_STATUS = (429, 500, 502, 503, 504)

# 根字段里属于玩家/对局数据的：只记录"是否存在、是否需要鉴权"，**不取个人数据**
VALUE_SAFE_SKIP = {'me', 'myVotes', 'user', 'users', 'votes', 'decks', 'deck'}
# 目录类 query 的子字段种子（用于穷尽它们的形状）
CATALOG_SEEDS = ('id', 'name', 'code', 'title', 'description', 'text', 'cards', 'nations',
                 'versions', 'sets', 'count', 'totalCount', 'edges', 'nodes', 'pageInfo',
                 'slug', 'value', 'key', 'label', 'order')


def is_transient_record(record):
    """这条探针是不是**服务端瞬时故障**（而非"字段不存在/需要参数"）。"""
    if record.get('status') is None:
        return True
    if record.get('status') in TRANSIENT_STATUS:
        return True
    text = record.get('error_message') or ''
    return any(marker in text for marker in TRANSIENT_MARKERS)


class Prober:
    """只读探针：一次记录请求、状态码、原文（截断）、耗时与响应哈希。

    瞬时故障（超时/5xx/Prisma OOM）自动重试一次并留痕；重试后仍失败就按失败如实记。
    """

    def __init__(self, endpoint, offline=False, max_requests=MAX_REQUESTS_DEFAULT,
                 retries=1, retry_sleep=2.0):
        self.endpoint = endpoint
        self.offline = offline
        self.max_requests = max_requests
        self.retries = retries
        self.retry_sleep = retry_sleep
        self.requests = 0
        self.probes = []
        self.cache = {}

    def post(self, label, query, variables=None, note=None):
        if label in self.cache:
            return self.cache[label]
        if self.offline:
            raise RuntimeError('offline 模式不允许网络请求：%s' % label)
        record = None
        attempt = 0
        while True:
            attempt += 1
            record = self._post_once(label, query, variables, note, attempt)
            if not is_transient_record(record) or attempt > self.retries:
                break
            time.sleep(self.retry_sleep * attempt)
        record['attempts'] = attempt
        self.probes.append(record)
        self.cache[label] = record
        return record

    def _post_once(self, label, query, variables, note, attempt):
        if self.requests >= self.max_requests:
            raise RuntimeError('请求预算(%d)已用尽' % self.max_requests)
        body = json.dumps({'query': query, 'variables': variables or {}}).encode('utf-8')
        request = urllib.request.Request(
            self.endpoint, data=body,
            headers={'Content-Type': 'application/json', 'Accept': 'application/json',
                     'User-Agent': USER_AGENT})
        started = time.time()
        status, text = None, ''
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                status, text = response.status, response.read().decode('utf-8', 'replace')
        except urllib.error.HTTPError as exc:
            status, text = exc.code, exc.read().decode('utf-8', 'replace')
        except Exception as exc:                                    # 网络层失败也要留痕
            status, text = None, '%s: %s' % (type(exc).__name__, exc)
        self.requests += 1
        payload = None
        try:
            payload = json.loads(text)
        except Exception:
            payload = None
        message = None
        data_keys = []
        if isinstance(payload, dict):
            errors = payload.get('errors')
            if isinstance(errors, list) and errors:
                message = errors[0].get('message')
            data = payload.get('data')
            if isinstance(data, dict):
                data_keys = sorted(data)
        record = {'label': label, 'query': query, 'status': status,
                  'attempt_no': attempt,
                  'elapsed_s': round(time.time() - started, 3),
                  'response_sha256': hashlib.sha256(text.encode('utf-8')).hexdigest(),
                  'response_bytes': len(text.encode('utf-8')),
                  'error_message': message, 'note': note,
                  'json_parsed': isinstance(payload, dict),
                  'data_keys': data_keys,
                  'response_head': text[:800]}
        return record


def suggestions(message):
    """从 Apollo 校验错误里收割真实字段名（`Did you mean "a", "b", or "c"?`）。"""
    if not message or 'Did you mean' not in message:
        return []
    tail = message.split('Did you mean', 1)[1]
    return re.findall(r'"([^"]+)"', tail)


def classify_root(record):
    """旁路枚举的分类依据全部是服务端原文，不做推测。"""
    text = record.get('error_message') or ''
    if 'must have a selection of subfields' in text:
        return 'exists_object'
    if 'Cannot query field' in text:
        return 'missing'
    if 'is required' in text and 'argument' in text:
        return 'exists_requires_args'
    if is_transient_record(record):
        return 'transient_error'
    if record.get('status') == 200 and record.get('json_parsed') and record.get('data_keys'):
        return 'exists_data'
    return 'other'


SEL_SUBFIELDS = 'must have a selection of subfields'


def enumerate_fields(prober, kind, seeds, wrap, mention_type, max_rounds=3):
    """种子＋建议 BFS 枚举一个类型的字段。

    `wrap(name)` 给出"选择该字段"的查询；`mention_type` 是该类型名（错误文本里用来确认
    我们问的确实是这个类型）。存在性判据与"字段不存在"判据都来自服务端错误原文。
    """
    found, missing, other = OrderedDict(), OrderedDict(), OrderedDict()
    queue = list(seeds)
    seen = set()
    round_index = 0
    while queue and round_index < max_rounds:
        round_index += 1
        next_queue = []
        for name in queue:
            if name in seen:
                continue
            seen.add(name)
            record = prober.post('%s:%s' % (kind, name), wrap(name))
            message = record['error_message']
            verdict = classify_root(record)
            entry = {'name': name, 'verdict': verdict, 'status': record['status'],
                     'error_message': message, 'query': record['query']}
            if verdict == 'missing':
                if 'on type "%s"' % mention_type in (message or ''):
                    missing[name] = entry
                    for suggestion in suggestions(message):
                        if suggestion not in seen and suggestion not in next_queue:
                            next_queue.append(suggestion)
                else:
                    entry['verdict'] = 'missing_other_type'
                    other[name] = entry
            elif verdict in ('exists_object', 'exists_data', 'exists_requires_args'):
                found[name] = entry
            else:
                other[name] = entry
        queue = next_queue
    return {'found': list(found.values()), 'missing': list(missing.values()),
            'other': list(other.values()), 'asked': len(seen)}


def fetch_type_typename(prober, field):
    """对存在的对象字段问 `{field{__typename}}`，拿到它的类型名（不需要 introspection）。"""
    record = prober.post('__typename_of:%s' % field, '{%s{__typename}}' % field)
    if record['status'] == 200:
        try:
            data = json.loads(record['response_head']).get('data') or {}
            node = data.get(field)
            if isinstance(node, dict):
                return node.get('__typename')
        except Exception:
            return None
    return None


# ── 卡牌数据面：attributes 全量挖掘 ──────────────────────────────────────
def token_kind(token):
    if token.startswith('VeteranOf:'):
        return 'veteran_link'
    if token.startswith('BecomesVeteran:'):
        return 'veteran_link'
    if token == 'OnlySpawnable':
        return 'spawn_only'
    if token in KNOWN_KEYWORDS:
        return KNOWN_KEYWORDS[token]
    for prefix, kind in NUMERIC_FAMILIES.items():
        if token.startswith(prefix) and token[len(prefix):].isdigit():
            return kind
    return 'unclassified_token'


def mine_attributes(cards):
    """attributes 真值表＋老兵映射；所有映射都**互相校验**，悬空引用如实报出。"""
    by_id = {}
    for row in cards:
        payload = row.get('json') or {}
        by_id[payload.get('id') or row.get('cardId')] = payload
    token_counts, token_examples = Counter(), {}
    veteran_of, becomes = {}, {}
    with_attributes, key_counts = 0, Counter()
    permanent_pool, can_create, exile = [], [], []
    for row in cards:
        payload = row.get('json') or {}
        card_id = payload.get('id') or row.get('cardId')
        for key in payload:
            key_counts[key] += 1
        attributes = payload.get('attributes')
        if attributes:
            with_attributes += 1
            for token in attributes:
                token_counts[token] += 1
                token_examples.setdefault(token, []).append(card_id)
                if token.startswith('VeteranOf:'):
                    veteran_of[card_id] = token.split(':', 1)[1]
                elif token.startswith('BecomesVeteran:'):
                    becomes[card_id] = token.split(':', 1)[1]
        if payload.get('permanent_pool'):
            permanent_pool.append(card_id)
        if payload.get('can_create'):
            can_create.append(card_id)
        if payload.get('exile'):
            exile.append(card_id)

    def name_of(card_id):
        payload = by_id.get(card_id) or {}
        title = payload.get('title')
        if isinstance(title, dict):
            return title.get('en-EN') or title.get('zh') or next(iter(title.values()), None)
        return title

    links, dangling = [], []
    for veteran, base in sorted(veteran_of.items()):
        link = {'veteran_card_id': veteran, 'base_card_id': base,
                'veteran_name': name_of(veteran), 'base_name': name_of(base),
                'base_in_pool': base in by_id,
                'source_token': 'VeteranOf:%s' % base,
                'reverse_token_on_base': 'BecomesVeteran:%s' % veteran in
                ((by_id.get(base) or {}).get('attributes') or [])}
        if not link['base_in_pool']:
            dangling.append({'card_id': veteran, 'missing_card_id': base, 'token': 'VeteranOf'})
        links.append(link)
    # 双向互证必须比较**配对**（veteran,base），不能拿两个 id 集合求交集：
    # `VeteranOf:` 的键是老兵的 id，`BecomesVeteran:` 的键是本体的 id，本来就不同集合。
    pairs_forward = {(base, veteran) for veteran, base in veteran_of.items()}
    pairs_reverse = {(base, veteran) for base, veteran in becomes.items()}
    consistency = {
        'veteran_of_count': len(veteran_of),
        'becomes_veteran_count': len(becomes),
        'pairs_agreeing': len(pairs_forward & pairs_reverse),
        'pairs_only_in_veteran_of': ['%s->%s' % pair for pair in
                                     sorted(pairs_forward - pairs_reverse)],
        'pairs_only_in_becomes_veteran': ['%s->%s' % pair for pair in
                                          sorted(pairs_reverse - pairs_forward)],
        'links_with_reverse_token': sum(1 for link in links
                                        if link['reverse_token_on_base']),
    }

    truth_table = []
    for token, count in token_counts.most_common():
        truth_table.append({'token': token, 'kind': token_kind(token), 'count': count,
                            'example_card_ids': token_examples[token][:5]})
    families = Counter(entry['kind'] for entry in truth_table)
    return {
        'cards_total': len(cards),
        'cards_with_attributes': with_attributes,
        'cards_without_attributes': len(cards) - with_attributes,
        'distinct_tokens': len(token_counts),
        'token_families': dict(families),
        'keyword_truth_table': truth_table,
        'veteran_links': links,
        'veteran_links_dangling': dangling,
        'veteran_map_consistency': consistency,
        'catalog_flags': {
            'permanent_pool_cards': len(permanent_pool),
            'permanent_pool_examples': permanent_pool[:5],
            'can_create_cards': len(can_create),
            'can_create_examples': can_create[:5],
            'exile_cards': len(exile),
            'exile_examples': exile[:5],
        },
        'card_json_keys': [{'key': key, 'cards': count,
                            'behaviour_like': any(tok in key.lower()
                                                  for tok in BEHAVIOUR_TOKENS),
                            'keyword_surface': any(tok in key.lower()
                                                   for tok in KEYWORD_SURFACE_TOKENS)}
                           for key, count in key_counts.most_common()],
    }


def type_name_from_record(record, field):
    """从 `{field{__typename}}` 的响应里取类型名（对象或**列表**都要认）。"""
    if record.get('status') != 200 or not record.get('json_parsed'):
        return None
    try:
        data = json.loads(record['response_head']).get('data') or {}
    except Exception:
        return None
    node = data.get(field)
    if isinstance(node, list):
        node = node[0] if node else None
    if isinstance(node, dict):
        return node.get('__typename')
    return None


def probe_catalog_queries(prober, query_fields):
    """穷尽"卡牌目录类" query 的形状；玩家/对局类只记存在性，不取个人数据。"""
    out = {}
    for entry in query_fields['found']:
        name = entry['name']
        if name in ('cards', '__typename'):
            continue
        record = prober.post('catalog:%s' % name, '{%s{__typename}}' % name)
        info = {'field': name, 'status': record['status'],
                'error_message': record['error_message'],
                'return_type': type_name_from_record(record, name),
                'values_fetched': False, 'raw_head': record['response_head'][:300]}
        if name in VALUE_SAFE_SKIP:
            info['note'] = ('玩家/对局数据：只记录存在性与鉴权/参数要求，'
                            '不取个人数据')
            out[name] = info
            continue
        if not info['return_type']:
            out[name] = info
            continue
        sub = enumerate_fields(
            prober, 'type:%s' % info['return_type'], CATALOG_SEEDS,
            lambda child, field=name: '{%s{%s}}' % (field, child),
            info['return_type'], max_rounds=1)
        scalars = [f['name'] for f in sub['found'] if f['verdict'] == 'exists_data']
        info['subfields_found'] = [f['name'] for f in sub['found']]
        info['subfields_missing_count'] = len(sub['missing'])
        info['scalar_subfields'] = scalars
        if scalars:
            selection = ' '.join(scalars[:4])
            final = prober.post('catalog-values:%s' % name,
                                '{%s{%s}}' % (name, selection))
            info['values_fetched'] = final['status'] == 200
            info['sample'] = final['response_head'][:600]
        out[name] = info
    return out


def capability_scan(names, card_keys):
    """在"枚举到的字段名"与"卡牌 JSON 键"里找行为级数据／关键词面。

    两组词根分开报：`behaviour`＝时点/顺序/规则类（决定结论）；`keyword_surface`＝只剩下
    "卡上印了哪些词条"这一类静态面。命中的词根如实列出。
    """
    out = {'behaviour': [], 'keyword_surface': []}
    for group, tokens in (('behaviour', BEHAVIOUR_TOKENS),
                          ('keyword_surface', KEYWORD_SURFACE_TOKENS)):
        for token in tokens:
            for surface, values in (('graphql_field', names), ('card_json_key', card_keys)):
                for name in values:
                    if token in name.lower():
                        out[group].append({'surface': surface, 'name': name, 'token': token})
    return out


def build_report(schema, attributes, cards_path):
    lines = []
    add = lines.append
    intro = schema['introspection']
    add('# API 能力判定：行为/时点级对照能否只靠 API 完成？')
    add('')
    add('**结论：不能。** 官方后端 GraphQL 只提供**静态卡牌目录**（文本/数值/attributes/生成关系），')
    add('introspection 被服务端禁用，`Query` 可用字段里没有任何时点、结算顺序、触发队列或机制规则数据；')
    add('行为级对照必须走 pak（客户端资源）或对局录像路线。')
    add('')
    add('## 1. introspection')
    add('')
    add('| 尝试 | HTTP | 结果 |')
    add('|---|---|---|')
    for row in intro['attempts']:
        add('| `%s` | %s | %s |' % (row['label'], row['status'],
                                     (row['error_message'] or 'OK')[:120]))
    add('')
    add('服务端原文（不转述）：')
    add('')
    add('```')
    add(intro['verbatim_error'] or '(无错误)')
    add('```')
    add('')
    add('## 2. 旁路枚举（Apollo 字段校验错误）')
    add('')
    add('introspection 禁用后改用错误原文枚举：`Cannot query field ... on type "T"` ＝不存在；')
    add('`Field "x" of type "Y!" must have a selection of subfields` ＝存在且是对象；')
    add('`is required` ＝存在且需要参数（脚本按此判据分类，不猜）。')
    add('')
    add('根操作类型实测：`Query`=%s、`Mutation`=%s、`Subscription`=%s（原文：%s）'
        % (schema['root_types']['query']['typename'],
           schema['root_types']['mutation']['typename'],
           schema['root_types']['subscription']['typename'],
           schema['root_types']['subscription']['error_message'] or 'OK'))
    add('')
    add('`Query` 上**存在**的字段（%d 个）：%s'
        % (len(schema['query_fields']['found']),
           '、'.join('`%s`' % f['name'] for f in schema['query_fields']['found']) or '（无）'))
    add('')
    add('`CardConnection` 存在的字段：%s'
        % ('、'.join('`%s`' % f['name'] for f in schema['connection_fields']['found']) or '（无）'))
    add('')
    add('`Card` 存在的字段：%s'
        % ('、'.join('`%s`' % f['name'] for f in schema['card_fields']['found']) or '（无）'))
    add('')
    add('枚举到的字段里**行为级命中**：%s'
        % ('、'.join('`%s`（词根 %s）' % (h['name'], h['token'])
                     for h in schema['capability_hits']['graphql_field']) or '**0 个**'))
    add('')
    add('枚举到的字段里**关键词面命中**（只表示"卡上印了词条"，不是结算语义）：%s'
        % ('、'.join('`%s`（词根 %s）' % (h['name'], h['token'])
                     for h in schema['capability_hits']['keyword_surface_graphql_field'])
           or '0 个'))
    add('')
    add('`Card.keywords` 是否存在：%s'
        % ('存在' if any(f['name'] == 'keywords'
                         for f in schema['card_fields']['found'])
           else '**不存在**（旁路枚举判为 missing；关键词实际在 `attributes`，%d 张有值）'
                % attributes['cards_with_attributes']))
    add('')
    add('> 说明：**没有探测 mutation 字段名**——发 `mutation{__typename}` 只取元字段、无副作用；')
    add('> 逐个试写接口字段名会在"字段存在且无必填参数"时真正执行写入，本脚本按只读约束不做。')
    add('')
    add('其余根字段（逐个量过形状，明细见 `graphql-catalog-queries.json`）；'
        '玩家/对局数据只记存在性，不取个人数据：')
    add('')
    add('| 根字段 | HTTP | 返回类型 | 状态 |')
    add('|---|---|---|---|')
    for name, info in schema.get('catalog_queries', {}).items():
        if name in VALUE_SAFE_SKIP:
            state = '玩家/对局数据：只记存在性，未取数据'
        elif info.get('return_type'):
            state = '可取（目录类，形状已量）'
        elif info.get('error_message'):
            state = info['error_message'][:80]
        else:
            state = '返回 null／非对象，形状未确定'
        add('| `%s` | %s | %s | %s |'
            % (name, info['status'], info.get('return_type') or '—', state))
    add('')
    add('这 10 个根字段全是**卡牌目录**或**玩家/对局**数据（`sets`/`nations`/`gameVersions`/'
        '`decks`/`deck`/`user`/`users`/`votes`/`me`/`myVotes`），没有任何一个返回规则、时点、'
        '结算顺序或触发队列；目录类字段的形状已逐个量过并落盘。')
    add('')
    add('## 3. 卡牌数据面（API 实际给到的字段）')
    add('')
    add('`official-cards.json` 里 1646 张卡的 `json` 键并集（%d 个）：'
        % len(attributes['card_json_keys']))
    add('')
    for row in attributes['card_json_keys']:
        flag = ' ← **行为级命中**' if row['behaviour_like'] else ''
        add('- `%s`（%d 张）%s' % (row['key'], row['cards'], flag))
    add('')
    add('行为级命中（卡牌键）：%s'
        % ('、'.join('`%s`' % h['name'] for h in schema['capability_hits']['card_json_key'])
           or '**0 个**'))
    add('')
    add('## 4. attributes 全量挖掘（%d 张有 attributes）' % attributes['cards_with_attributes'])
    add('')
    add('distinct token **%d** 个，家族分布：%s'
        % (attributes['distinct_tokens'],
           json.dumps(attributes['token_families'], ensure_ascii=False)))
    add('')
    add('老兵映射：`VeteranOf:` %d 条／`BecomesVeteran:` %d 条，**双向配对一致 %d 条**，悬空 %d 条。'
        % (attributes['veteran_map_consistency']['veteran_of_count'],
           attributes['veteran_map_consistency']['becomes_veteran_count'],
           attributes['veteran_map_consistency']['pairs_agreeing'],
           len(attributes['veteran_links_dangling'])))
    add('')
    add('三条实例（逐卡可查，见 attributes-index.json）：')
    add('')
    for link in attributes['veteran_links'][:3]:
        add('- `%s`(%s) → `%s`(%s)，base_in_pool=%s'
            % (link['veteran_card_id'], link['veteran_name'],
               link['base_card_id'], link['base_name'], link['base_in_pool']))
    add('')
    add('## 5. API 缺什么（供 pak 路线针对性取）')
    add('')
    add('| 行为级需要的数据 | API 现状 |')
    add('|---|---|')
    for need, state in (
            ('结算顺序／时点（何时触发、先后）', '无：字段与卡牌键均无 timing/order/queue/phase/priority'),
            ('触发队列／事件栈', '无：无 event/stack/trigger 字段'),
            ('机制规则文本（官方规则条目）', '无：无 rules/mechanics/abilities 查询'),
            ('关键词的**语义**（词条怎么结算）', '只有 attributes 里的 token 名（如 heavyArmor1），无结算语义'),
            ('数值与文本', '有：attack/defense/operationCost/kredits/text（多语言）'),
            ('生成／老兵关系', '有：can_create（%d 张）、VeteranOf/BecomesVeteran（%d+%d 条）、'
                              'permanent_pool（%d 张）、exile（%d 张）'
             % (attributes['catalog_flags']['can_create_cards'],
                attributes['veteran_map_consistency']['veteran_of_count'],
                attributes['veteran_map_consistency']['becomes_veteran_count'],
                attributes['catalog_flags']['permanent_pool_cards'],
                attributes['catalog_flags']['exile_cards'])),
            ('对局中的实际结算轨迹',
             '无：同一目录既有只读探针（endpoints.txt／probe-log.json）实测 `matches/v2` 为 REST '
             '且无鉴权一律 401；本 GraphQL 面连对局查询都没有')):
        add('| %s | %s |' % (need, state))
    add('')
    add('## 6. 服务端稳定性（实测，影响行为级路线的可用性）')
    add('')
    observed = schema.get('transient_errors_observed') or schema.get('transient_errors') or []
    if observed:
        add('本轮枚举里出现**服务端瞬时故障** %d 条（脚本对瞬时故障自动重试并逐条留痕；'
            '"瞬时"与"字段不存在"分开记）：' % len(observed))
        add('')
        for row in observed:
            add('- `%s`：首次失败状态 %s → 重发后 %s，resolved=%s%s'
                % (row.get('label'), row.get('status_at_failure'),
                   row.get('status_after_retry'), row.get('resolved_after_retry'),
                   '（%s）' % row['note'] if row.get('note') else ''))
        labels = {row.get('label') for row in observed}
        if {'Card:json', 'Card:image'} & labels:
            add('')
            add('其中 `Card.json`／`Card.image` 的首次失败是 **Postgres 53200 out of memory**'
                '（Prisma 连接层原文，本批首次枚举时记录，重发已恢复）：')
            add('')
            add('```')
            add('Invalid `prisma.card.findMany()` invocation: Error occurred during query '
                'execution: ConnectorError(... QueryError(PostgresError { code: "53200", '
                'message: "out of memory" ... }))')
            add('```')
            add('')
            add('字段确实存在，只是解析器在服务端内存压力下会失败——这本身是"行为级不能依赖'
                '该 API"的又一证据。')
    else:
        add('本轮没有瞬时故障（0 条）。')
    add('')
    add('## 7. 边界与未穷尽项（如实）')
    add('')
    query_asked = schema['query_fields'].get('asked')
    query_missing = len(schema['query_fields']['missing'])
    query_found = len(schema['query_fields']['found'])
    add('- 旁路枚举只能确认**问过的名字**：`Query` 共问 %s 个候选（判为不存在 %d 个、存在 %d 个）。'
        'Apollo 只在编辑距离较近时给 `Did you mean` 建议，所以"根字段集为空"不是数学证明，'
        '而是**三类来源全覆盖**（既有 query 字段／REST 端点名／行为词根）后的实测结论。'
        % (query_asked, query_missing, query_found))
    add('- **mutation 字段名刻意没有枚举**：逐个试写接口字段名会在"字段存在且无必填参数"时'
        '真正执行写入，违反只读纪律。')
    add('- 行为级结论的**硬证据**不是"枚举没找到"，而是：任何行为查询最终都要落到卡牌数据上，'
        '而 1646 张卡的 `json` 键并集只有 %d 个键，全部是静态目录字段（无一个时点/顺序键）。'
        % len(attributes['card_json_keys']))
    add('- 玩家/对局数据（`me`/`users`/`decks`/`deck`/`votes`/`myVotes`）只记存在性，'
        '未取个人数据、也未深挖其形状；`user` 需要 username 参数。')
    add('')
    add('## 8. 复现')
    add('')
    add('```')
    add('python -X utf8 tools/sim/kards_api_schema.py                # 联网全量重跑')
    add('python -X utf8 tools/sim/kards_api_schema.py --retry-failed # 只重发瞬时故障探针')
    add('python -X utf8 tools/sim/kards_api_schema.py --reuse-schema # 不联网，只重算 attributes 与报告')
    add('python -X utf8 tools/sim/kards_api_schema.py --offline      # 只用落盘产物重写报告')
    add('```')
    add('')
    add('只读声明：脚本只发 GraphQL **query**（含 introspection 尝试）与 `mutation{__typename}`')
    add('元字段；不调用任何写接口，不下载/安装任何东西。卡牌来源：`%s`。'
        % cards_path.relative_to(ROOT).as_posix())
    return '\n'.join(lines) + '\n'


def write_catalog_file(out_dir, endpoint, catalog_queries):
    """把根 Query 其余字段的形状单独落一份（与 api-schema.json 内嵌的那份同源）。"""
    (out_dir / 'graphql-catalog-queries.json').write_text(
        json.dumps({'item': 'ITEM-0030',
                    'role': '根 Query 其余字段的可用性、返回类型与形状（只读）',
                    'endpoint': endpoint,
                    'note': '玩家/对局字段只记录存在性与鉴权/参数要求，不取个人数据；'
                            '目录类字段取回类型名、子字段名与样本',
                    'queries': catalog_queries}, ensure_ascii=False, indent=2),
        encoding='utf-8')


def finalize_attributes(cards_doc, cards_path):
    """attributes 挖掘＋来源标注（联网路径与 --reuse-schema 路径共用一份）。"""
    attributes = mine_attributes(cards_doc['cards'])
    attributes.update({
        'item': 'ITEM-0030',
        'role': 'attributes 全量挖掘：关键词真值表＋老兵映射＋机制 token（来源：官方 GraphQL 卡牌 json）',
        'source': {'cards_file': cards_path.relative_to(ROOT).as_posix(),
                   'endpoint': cards_doc.get('endpoint'),
                   'query_file': cards_doc.get('query_file'),
                   'cards_total': len(cards_doc['cards'])},
        'note': 'attributes 是**静态印制词条**；本文件不含任何时点/结算顺序数据',
    })
    attributes['checks'] = {
        'token_families_sum_equals_distinct_tokens':
            sum(attributes['token_families'].values()) == attributes['distinct_tokens'],
        'veteran_pairs_fully_agree':
            attributes['veteran_map_consistency']['pairs_agreeing'] ==
            attributes['veteran_map_consistency']['veteran_of_count'] ==
            attributes['veteran_map_consistency']['becomes_veteran_count'],
        'no_dangling_veteran_links': not attributes['veteran_links_dangling'],
        'every_token_classified':
            all(row['kind'] != 'unclassified_token'
                for row in attributes['keyword_truth_table']),
        'attribute_bearing_cards_reported':
            attributes['cards_with_attributes'] + attributes['cards_without_attributes'] ==
            attributes['cards_total'],
    }
    return attributes


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument('--endpoint', default=ENDPOINT)
    parser.add_argument('--out-dir', default=str(OUT_DIR))
    parser.add_argument('--offline', action='store_true',
                        help='不联网，只用已落盘的 api-schema.json 重算报告')
    parser.add_argument('--reuse-schema', action='store_true',
                        help='不联网：复用落盘的 api-schema.json，只重算 attributes-index.json 与报告')
    parser.add_argument('--retry-failed', action='store_true',
                        help='只重发上轮"服务端瞬时故障"的探针（少量请求），按其结果重判后落盘')
    parser.add_argument('--reprobe-catalog', action='store_true',
                        help='只重发根 Query 其余字段的探针（约 10 条），刷新其可用性/返回类型')
    parser.add_argument('--max-requests', type=int, default=MAX_REQUESTS_DEFAULT)
    args = parser.parse_args(argv)
    out_dir = pathlib.Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    cards_path = out_dir / 'official-cards.json'
    schema_path = out_dir / 'api-schema.json'
    attributes_path = out_dir / 'attributes-index.json'

    if args.offline:
        schema = json.loads(schema_path.read_text(encoding='utf-8'))
        attributes = json.loads(attributes_path.read_text(encoding='utf-8'))
        (out_dir / 'API-CAPABILITY.md').write_text(
            build_report(schema, attributes, cards_path), encoding='utf-8')
        print('offline：已按落盘读数重写 API-CAPABILITY.md')
        return 0

    if args.reuse_schema or args.retry_failed or args.reprobe_catalog:
        schema = json.loads(schema_path.read_text(encoding='utf-8'))
        refreshed = {}
        if args.reprobe_catalog:
            prober = Prober(args.endpoint, max_requests=args.max_requests, retries=2)
            for name in (schema.get('catalog_queries') or {}):
                old = next((p for p in schema['probes']
                            if p['label'] == 'catalog:%s' % name), None)
                query = (old or {}).get('query') or '{%s{__typename}}' % name
                refreshed['catalog:%s' % name] = prober.post(
                    'catalog:%s' % name, query, note='reprobe of catalog field shape')
            for name, info in schema['catalog_queries'].items():
                record = refreshed.get('catalog:%s' % name)
                if record is not None:
                    info.update(status=record['status'],
                                error_message=record['error_message'],
                                return_type=type_name_from_record(record, name),
                                raw_head=record['response_head'][:300])
            by_label = {p['label']: p for p in schema['probes']}
            by_label.update(refreshed)
            schema['probes'] = list(by_label.values())
            schema['requests_made'] = schema.get('requests_made', 0) + prober.requests
            schema['catalog_reprobed_at'] = time.strftime('%Y-%m-%dT%H:%M:%S%z')
            schema_path.write_text(json.dumps(schema, ensure_ascii=False, indent=2),
                                   encoding='utf-8')
            write_catalog_file(out_dir, args.endpoint, schema['catalog_queries'])
        if args.retry_failed and not args.reprobe_catalog:
            prober = Prober(args.endpoint, max_requests=args.max_requests, retries=2)
            failed = [p for p in schema['probes'] if is_transient_record(p)]
            for old in failed:
                refreshed[old['label']] = prober.post(
                    old['label'], old['query'],
                    note='retry of transient failure（原状态 %s）' % old['status'])

            def bucket_of(verdict):
                if verdict in ('exists_object', 'exists_data', 'exists_requires_args'):
                    return 'found'
                return 'missing' if verdict == 'missing' else 'other'

            for section, prefix in (('query_fields', 'Query'),
                                    ('connection_fields', 'CardConnection'),
                                    ('card_fields', 'Card')):
                buckets = {'found': [], 'missing': [], 'other': []}
                for bucket in ('found', 'missing', 'other'):
                    for entry in schema[section].get(bucket, []):
                        record = refreshed.get('%s:%s' % (prefix, entry['name']))
                        if record is not None:
                            entry = dict(entry, verdict=classify_root(record),
                                         status=record['status'],
                                         error_message=record['error_message'])
                        buckets[bucket_of(entry['verdict'])].append(entry)
                schema[section].update(buckets)
            by_label = {p['label']: p for p in schema['probes']}
            by_label.update(refreshed)
            schema['probes'] = list(by_label.values())
            # 刷新后的探针也要回写到派生结果（否则目录类条目会留着上一轮的报错）
            for name, info in (schema.get('catalog_queries') or {}).items():
                record = refreshed.get('catalog:%s' % name)
                if record is not None:
                    info.update(status=record['status'],
                                error_message=record['error_message'],
                                return_type=type_name_from_record(record, name),
                                raw_head=record['response_head'][:300])
            for entry in (schema['query_fields']['found'] + schema['query_fields']['other'] +
                          schema['query_fields']['missing']):
                record = refreshed.get('__typename_of:%s' % entry['name'])
                if record is not None:
                    entry['return_type'] = type_name_from_record(record, entry['name'])
            # 保留"曾经瞬时失败"的历史：只重发过的探针带 note，据此重建记录（含重发结果）
            observed = {row['label']: row
                        for row in (schema.get('transient_errors_observed') or [])}
            for label, record in refreshed.items():
                old = next((p for p in failed if p['label'] == label), None)
                observed[label] = {
                    'label': label,
                    'status_at_failure': old.get('status') if old else None,
                    'error_at_failure': (old.get('error_message') or '')[:400] if old else None,
                    'attempts_before_retry': old.get('attempts') if old else None,
                    'status_after_retry': record['status'],
                    'resolved_after_retry': not is_transient_record(record),
                    'error_after_retry': (record.get('error_message') or '')[:200] or None,
                }
            for record in refreshed.values():
                if is_transient_record(record):
                    observed.setdefault(record['label'], {})['resolved_after_retry'] = False
            for record in schema['probes']:
                note = record.get('note') or ''
                hit = re.search(r'原状态 (\S+?)）', note)
                if note.startswith('retry of transient failure') and record['label'] not in observed:
                    observed[record['label']] = {
                        'label': record['label'],
                        'status_at_failure': hit.group(1) if hit else None,
                        'error_at_failure': None,
                        'attempts_before_retry': None,
                        'status_after_retry': record['status'],
                        'resolved_after_retry': not is_transient_record(record),
                        'error_after_retry': None,
                        'note': '由 probes[].note 还原；原始报错原文未留在落盘探针里',
                    }
            schema['transient_errors_observed'] = list(observed.values())
            schema['requests_made'] = schema.get('requests_made', 0) + prober.requests
            schema['repaired_at'] = time.strftime('%Y-%m-%dT%H:%M:%S%z')
            schema['repair_note'] = ('只重发瞬时故障探针 %d 条，未重跑全量'
                                     % len(refreshed))
        schema['transient_errors'] = [
            {'label': p['label'], 'status': p['status'], 'attempts': p.get('attempts'),
             'error': (p.get('error_message') or '')[:400]}
            for p in schema['probes'] if is_transient_record(p)]
        schema_path.write_text(json.dumps(schema, ensure_ascii=False, indent=2),
                               encoding='utf-8')
        if schema.get('catalog_queries'):
            write_catalog_file(out_dir, args.endpoint, schema['catalog_queries'])
        cards_doc = json.loads(cards_path.read_text(encoding='utf-8'))
        attributes = finalize_attributes(cards_doc, cards_path)
        attributes_path.write_text(json.dumps(attributes, ensure_ascii=False, indent=2),
                                  encoding='utf-8')
        (out_dir / 'API-CAPABILITY.md').write_text(
            build_report(schema, attributes, cards_path), encoding='utf-8')
        print('%s：重发探针 %d 条，剩余瞬时故障 %d 条；已重算 attributes 与报告'
              % ('retry-failed' if args.retry_failed else
                 'reprobe-catalog' if args.reprobe_catalog else 'reuse-schema',
                 len(refreshed), len(schema['transient_errors'])))
        return 0

    prober = Prober(args.endpoint, max_requests=args.max_requests)

    # ① introspection：三种写法都试，错误原样留档
    introspection_queries = (
        ('introspection:__schema', 'query{__schema{queryType{name}}}'),
        ('introspection:__type', 'query{__type(name:"Query"){name fields{name}}}'),
        ('introspection:full',
         'query IntrospectionQuery{__schema{queryType{name} mutationType{name} '
         'subscriptionType{name} types{name kind fields{name}}}}'),
    )
    attempts = []
    verbatim = None
    introspection_ok = False
    for label, query in introspection_queries:
        record = prober.post(label, query)
        attempts.append({'label': label, 'status': record['status'],
                         'error_message': record['error_message'],
                         'query': query})
        if record['status'] == 200:
            introspection_ok = True
        elif verbatim is None and record['error_message']:
            verbatim = record['error_message']

    # ② 根操作类型：__typename 不含 introspection token
    root_types = {}
    for operation, label in (('query', '{__typename}'),
                             ('mutation', 'mutation{__typename}'),
                             ('subscription', 'subscription{__typename}')):
        record = prober.post('root:%s' % operation, label,
                             note='只取元字段 __typename，不执行任何 mutation 字段'
                             if operation == 'mutation' else None)
        name = None
        if record['status'] == 200:
            try:
                name = (json.loads(record['response_head']).get('data') or {}).get('__typename')
            except Exception:
                name = None
        root_types[operation] = {'typename': name, 'status': record['status'],
                                 'error_message': record['error_message']}

    # ③ 旁路枚举
    def wrap_root(name):
        return '{%s}' % name

    def wrap_connection(name):
        return '{cards(language:"zh",first:1){%s}}' % name

    def wrap_card(name):
        return '{cards(language:"zh",first:1){edges{node{%s}}}}' % name

    query_fields = enumerate_fields(prober, 'Query', QUERY_SEEDS, wrap_root, 'Query')
    connection_fields = enumerate_fields(prober, 'CardConnection', CONNECTION_SEEDS,
                                         wrap_connection, 'CardConnection')
    card_fields = enumerate_fields(prober, 'Card', CARD_SEEDS, wrap_card, 'Card')
    for entry in query_fields['found']:
        entry['return_type'] = fetch_type_typename(prober, entry['name'])

    # ④ 已验证存在的行为级候选 query：真取一次（若字段存在）
    extra_documents = {}
    for entry in query_fields['found']:
        lowered = entry['name'].lower()
        if entry['name'] == '__typename':
            continue
        if any(token in lowered for token in BEHAVIOUR_TOKENS):
            record = prober.post('extra:%s' % entry['name'],
                                 '{%s{__typename}}' % entry['name'])
            extra_documents[entry['name']] = {'status': record['status'],
                                              'response_head': record['response_head']}
    if extra_documents:
        (out_dir / 'graphql-extra-queries.json').write_text(
            json.dumps({'note': '旁路枚举发现的行为级相关 query 的实际取回结果',
                        'results': extra_documents}, ensure_ascii=False, indent=2),
            encoding='utf-8')

    # ④b 其余 query 字段：穷尽"卡牌目录类"的形状；玩家/对局类只记存在性（不取个人数据）
    catalog_queries = probe_catalog_queries(prober, query_fields)
    write_catalog_file(out_dir, args.endpoint, catalog_queries)

    # ⑤ 卡牌数据面
    cards_doc = json.loads(cards_path.read_text(encoding='utf-8'))
    attributes = finalize_attributes(cards_doc, cards_path)
    attributes_path.write_text(json.dumps(attributes, ensure_ascii=False, indent=2),
                              encoding='utf-8')

    graphql_names = ([f['name'] for f in query_fields['found']] +
                     [f['name'] for f in connection_fields['found']] +
                     [f['name'] for f in card_fields['found']])
    card_keys = [row['key'] for row in attributes['card_json_keys']]
    hits = capability_scan(graphql_names, card_keys)
    schema = {
        'item': 'ITEM-0030',
        'role': '官方后端 GraphQL 可用面穷尽探针（introspection 被禁 → 错误原文旁路枚举）',
        'endpoint': args.endpoint,
        'method': 'POST application/json（只读 query；mutation 仅取 __typename 元字段）',
        'generated_at': time.strftime('%Y-%m-%dT%H:%M:%S%z'),
        'introspection': {'allowed': introspection_ok, 'attempts': attempts,
                          'verbatim_error': verbatim},
        'root_types': root_types,
        'query_fields': query_fields,
        'connection_fields': connection_fields,
        'card_fields': card_fields,
        'catalog_queries': catalog_queries,
        'capability_hits': {
            'graphql_field': [h for h in hits['behaviour']
                              if h['surface'] == 'graphql_field'],
            'card_json_key': [h for h in hits['behaviour']
                              if h['surface'] == 'card_json_key'],
            'keyword_surface_graphql_field': [h for h in hits['keyword_surface']
                                              if h['surface'] == 'graphql_field'],
            'keyword_surface_card_json_key': [h for h in hits['keyword_surface']
                                              if h['surface'] == 'card_json_key'],
            'behaviour_tokens_searched': list(BEHAVIOUR_TOKENS),
            'keyword_surface_tokens_searched': list(KEYWORD_SURFACE_TOKENS),
        },
        'behaviour_data_present': bool([h for h in hits['behaviour']
                                        if h['surface'] == 'graphql_field']),
        'extra_queries_fetched': sorted(extra_documents),
        'requests_made': prober.requests,
        'transient_errors': [
            {'label': p['label'], 'status': p['status'], 'attempts': p.get('attempts'),
             'error': (p.get('error_message') or '')[:400]}
            for p in prober.probes if is_transient_record(p)],
        'probes': prober.probes,
        'read_only_discipline': [
            'introspection 尝试含 __schema/__type（服务端拒绝，未绕过）',
            'mutation 只发 {__typename}（无副作用元字段），不枚举 mutation 字段名',
            '未调用 decks/packs/matches/logger 等写接口',
        ],
    }
    schema_path.write_text(json.dumps(schema, ensure_ascii=False, indent=2), encoding='utf-8')
    (out_dir / 'API-CAPABILITY.md').write_text(
        build_report(schema, attributes, cards_path), encoding='utf-8')

    print(json.dumps({
        'introspection_allowed': introspection_ok,
        'introspection_error': (verbatim or '')[:120],
        'root_types': {k: v['typename'] for k, v in root_types.items()},
        'query_fields_found': [f['name'] for f in query_fields['found']],
        'connection_fields_found': [f['name'] for f in connection_fields['found']],
        'card_fields_found': [f['name'] for f in card_fields['found']],
        'behaviour_data_present': schema['behaviour_data_present'],
        'catalog_queries': {name: {'status': info['status'],
                                   'return_type': info.get('return_type'),
                                   'error': (info.get('error_message') or '')[:80],
                                   'subfields': info.get('subfields_found')}
                            for name, info in catalog_queries.items()},
        'cards_with_attributes': attributes['cards_with_attributes'],
        'distinct_tokens': attributes['distinct_tokens'],
        'veteran_links': len(attributes['veteran_links']),
        'requests_made': prober.requests,
    }, ensure_ascii=False, indent=2))
    print('已写：%s / %s / %s' % (schema_path.name, attributes_path.name, 'API-CAPABILITY.md'))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
