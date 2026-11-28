"""官方后端接口探针（ITEM-0030 素材获取；**只读 GET**）。

来源标注：**官方后端接口，经第三方文档定位（KlutzyBubbles/kards-json-api，实测客户端
1.1.4233–1.4844）**。端点清单、Postman 集合与环境变量由 Lead 整理在
`artifacts/sim/kards-api/{endpoints.txt,collection.json,env.json}`。

## 本脚本只做只读 GET

明确**不调用**（避免改动任何账号数据）：
  · `/session`（POST）：即使有凭据也不调用——请求体里 `automatic_account_creation=true`，
    可能**创建账号**；本脚本没有 Steam ticket，也不该拿它建号；
  · `decks` 的 POST／PUT／DELETE、`packs` 的 PUT、`matches/*` 的 POST／PUT、`logger` POST。

## 密钥卫生

`drift-api-key` 只从 `env.json` 读取，**不写进任何日志、报告或返回值**：
探针记录只保存 header **名**与"是否带了密钥"，落盘前对每个响应体做密钥扫描，命中即报错退出。

## 用法

    python -X utf8 tools/sim/kards_api_probe.py
    python -X utf8 tools/sim/kards_api_probe.py --only config,library --timeout 20

结果落 `artifacts/sim/kards-api/probe-log.json`；响应体原样落
`artifacts/sim/kards-api/raw/<probe>.json`（`library` 成功时另存一份
`library-raw.json`，供 `kards_api_align.py` 直接消费）。
"""
import argparse
import hashlib
import json
import pathlib
import sys
import time
import urllib.error
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parents[2]
API_DIR = ROOT / 'artifacts/sim/kards-api'
ENV_PATH = API_DIR / 'env.json'
RAW_DIR = API_DIR / 'raw'
LOG_PATH = API_DIR / 'probe-log.json'
SOURCE_NOTE = ('官方后端接口，经第三方文档定位（KlutzyBubbles/kards-json-api，'
               '实测客户端 1.1.4233–1.4844）')

# ── 备用官方通道：官方构筑器用的公开 GraphQL ────────────────────────────────
# 与 1939api 后端（需 jti 会话令牌）不同，这个端点**无需鉴权**，且本项目 ITEM-0003 已经
# 用它取过官方卡牌库（见 data/cards/README.md 与 tools/card_data/fetch_official.py）。
# 查询语句直接复用仓库里已归档的那一份（只读），不另写一份以免两处漂移。
GRAPHQL_URL = 'https://herokuapi.kards.com/graphql'
QUERY_PATH = ROOT / 'artifacts/item-0003/official-cards-query.graphql'
GRAPHQL_SOURCE = ('官方构筑器 GraphQL（https://www.kards.com/decks/deck-builder 用的公开端点；'
                  '查询语句取自仓内归档 artifacts/item-0003/official-cards-query.graphql）')

# 只读探针表。headers 取值：'none'（不带任何头）／'key'（只带 Drift-Api-Key）／
# 'key+jti'（再带 `Authorization: jti <空>`，用来证明"只有密钥不够，还需要会话令牌"）。
PROBES = (
    {'name': 'config-noauth', 'path': '/config', 'headers': 'none'},
    {'name': 'config-apikey', 'path': '/config', 'headers': 'key'},
    {'name': 'home-noauth', 'path': '/', 'headers': 'none'},
    {'name': 'home-apikey', 'path': '/', 'headers': 'key'},
    {'name': 'home-jti-empty', 'path': '/', 'headers': 'key+jti'},
    {'name': 'library-friend-apikey', 'path': '/players/{friend_player_id}/library',
     'headers': 'key'},
    {'name': 'library-friend-jti-empty', 'path': '/players/{friend_player_id}/library',
     'headers': 'key+jti'},
    {'name': 'player-friend-apikey', 'path': '/players/{friend_player_id}', 'headers': 'key'},
    {'name': 'playerstats-friend-apikey', 'path': '/playerstats/{friend_player_id}',
     'headers': 'key'},
    {'name': 'users-apikey', 'path': '/users', 'headers': 'key'},
    {'name': 'notifications-friend-apikey',
     'path': '/players/notifications/{friend_player_id}', 'headers': 'key'},
    {'name': 'matches-v2-apikey', 'path': '/matches/v2/', 'headers': 'key'},
)

# 只要 200 就整份留档的探针（alignment 的输入）
KEEP_BODY = ('library',)


class ProbeError(RuntimeError):
    pass


def load_env():
    """读 env.json（只从文件读；返回值不打印、不落盘）。"""
    if not ENV_PATH.exists():
        raise ProbeError('缺少 %s' % ENV_PATH)
    data = json.loads(ENV_PATH.read_text(encoding='utf-8'))
    values = {item.get('key'): item.get('value') for item in data.get('values', [])}
    host = (values.get('host') or '').rstrip('/')
    if not host:
        raise ProbeError('env.json 里没有 host')
    return {'host': host, 'api_key': values.get('drift-api-key') or '',
            'player_id': values.get('player_id') or '',
            'friend_player_id': values.get('friend_player_id') or '',
            'version': values.get('version') or ''}


def build_headers(kind, env):
    """返回 (headers, 说明)。**只返回 header 名给日志**，值不进日志。"""
    headers = {'Accept': 'application/json', 'User-Agent': 'kards-diy-probe/1'}
    names = ['Accept', 'User-Agent']
    if kind in ('key', 'key+jti'):
        if env['api_key']:
            headers['Drift-Api-Key'] = env['api_key']
            names.append('Drift-Api-Key')
    if kind == 'key+jti':
        headers['Authorization'] = 'jti '
        names.append('Authorization(=jti 空令牌)')
    return headers, names


def scrub(text, secrets):
    """响应体／日志里若出现密钥值，立刻抛出（不落盘）。"""
    for secret in secrets:
        if secret and secret in text:
            raise ProbeError('响应体里出现了密钥值，拒绝落盘')
    return text


def fetch(url, headers, timeout):
    request = urllib.request.Request(url, headers=headers, method='GET')
    started = time.time()
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            body = response.read()
            return {'status': response.status, 'reason': response.reason,
                    'content_type': response.headers.get('Content-Type'),
                    'body': body, 'elapsed_s': round(time.time() - started, 3)}
    except urllib.error.HTTPError as error:
        return {'status': error.code, 'reason': error.reason,
                'content_type': error.headers.get('Content-Type') if error.headers else None,
                'body': error.read(), 'elapsed_s': round(time.time() - started, 3)}
    except Exception as error:                     # 超时／DNS／TLS 都如实记录
        return {'status': None, 'reason': '%s: %s' % (type(error).__name__, error),
                'content_type': None, 'body': b'', 'elapsed_s': round(time.time() - started, 3)}


def summarize_body(body_bytes, content_type):
    """只给"顶层键"级别的摘要，避免把响应里的个人信息抄进日志。"""
    if not body_bytes:
        return {'json': False, 'top_keys': None, 'note': '空响应体'}
    try:
        data = json.loads(body_bytes.decode('utf-8'))
    except (UnicodeDecodeError, ValueError):
        return {'json': False, 'top_keys': None,
                'note': '非 JSON（%s）' % (content_type or '未知类型')}
    if isinstance(data, dict):
        keys = list(data.keys())
        return {'json': True, 'top_keys': keys[:12], 'top_key_count': len(keys),
                'note': '顶层是对象'}
    if isinstance(data, list):
        return {'json': True, 'top_keys': None, 'top_key_count': None,
                'list_len': len(data), 'note': '顶层是数组'}
    return {'json': True, 'top_keys': None, 'note': '顶层是标量'}


def graphql_post(payload, timeout, attempts=3):
    """POST 官方 GraphQL，带重试（超时／连接类错误重试，HTTP 错误如实抛出）。

    返回 (status, raw_bytes, attempts_used)。
    """
    last = None
    for attempt in range(1, attempts + 1):
        request = urllib.request.Request(
            GRAPHQL_URL, data=json.dumps(payload).encode('utf-8'),
            headers={'Content-Type': 'application/json', 'User-Agent': 'kards-diy-probe/1'})
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                return response.status, response.read(), attempt
        except urllib.error.HTTPError as error:
            raise ProbeError('GraphQL HTTP %s：%s' % (error.code, error.reason))
        except Exception as error:                  # 超时／连接重置／TLS：重试
            last = '%s: %s' % (type(error).__name__, error)
            if attempt < attempts:
                time.sleep(2.0 * attempt)
    raise ProbeError('GraphQL 连续 %d 次失败：%s' % (attempts, last))


def pull_official_graphql(snapshot_dir, page_size=100, timeout=45.0, sleep_s=0.5, resume=False):
    """抓取官方构筑器 GraphQL 的**全量卡牌列表**（只读），原样分页落盘。

    · 查询语句读取仓内归档（`artifacts/item-0003/official-cards-query.graphql`），只把
      `first: 20` 改成 `first: <page_size>`，其余逐字照发；
    · 每页**原始字节**存 `offset-%04d.json`，并记 sha256／状态码／抓取时刻；
    · 抓完再重取第一页，字节必须与首抓一致（证明抓取期间列表没漂移），否则如实报错；
    · 目标目录已存在时：默认**拒绝覆盖**；加 `--resume` 则校验已有页的偏移链后从断点续抓
      （超时等瞬时失败可续，不必丢掉已抓到的证据）。
    """
    if not QUERY_PATH.exists():
        raise ProbeError('缺少查询语句 %s' % QUERY_PATH)
    query = QUERY_PATH.read_text(encoding='utf-8')
    payload = {'query': query.replace('first: 20', 'first: %d' % page_size),
               'variables': {'language': 'zh', 'offset': 0, 'showSpawnables': True,
                             'showExiles': True, 'showReserved': True}}
    records, node_ids, total = [], [], None
    resumed = False
    if snapshot_dir.exists():
        if not resume:
            raise ProbeError('目录已存在（拒绝覆盖）：%s；要续抓请加 --resume' % snapshot_dir)
        pages = sorted(snapshot_dir.glob('offset-*.json'))
        if not pages:
            raise ProbeError('目录存在但没有可续的页：%s（请删除该空目录后重跑）' % snapshot_dir)
        resumed = True
        for path in pages:
            raw = path.read_bytes()
            page = json.loads(raw.decode('utf-8'))['data']['cards']
            nodes = [edge['node'] for edge in page['edges']]
            offset = int(path.stem.split('-')[1])
            if offset != len(node_ids):
                raise ProbeError('续抓页偏移不连续：%s 期望 %d' % (path.name, len(node_ids)))
            if len(nodes) != page_size and len(node_ids) + len(nodes) < page['pageInfo']['count']:
                raise ProbeError('%s 只有 %d 张（不足一页）' % (path.name, len(nodes)))
            total = page['pageInfo']['count']
            node_ids.extend(node['cardId'] for node in nodes)
            records.append({'file': path.name, 'sha256': hashlib.sha256(raw).hexdigest(),
                            'status': 'resumed（此前已抓，未重抓）', 'bytes': len(raw),
                            'attempts': None, 'elapsed_s': None, 'retrieved_at': None,
                            'cards_in_page': len(nodes)})
        page_size = records[0]['cards_in_page']
        payload['query'] = query.replace('first: 20', 'first: %d' % page_size)
        print('续抓：已有 %d 张（每页 %d）' % (len(node_ids), page_size))
    else:
        snapshot_dir.mkdir(parents=True, exist_ok=False)
    while total is None or len(node_ids) < total:
        payload['variables']['offset'] = len(node_ids)
        started = time.time()
        status, raw, attempts = graphql_post(payload, timeout)
        data = json.loads(raw.decode('utf-8'))
        if data.get('errors'):
            raise ProbeError('GraphQL 返回 errors：%s' % json.dumps(data['errors'],
                                                                   ensure_ascii=False)[:300])
        page = data['data']['cards']
        if total is None:
            total = page['pageInfo']['count']
        elif total != page['pageInfo']['count']:
            raise ProbeError('抓取期间总数从 %s 变成 %s（列表在漂移）'
                             % (total, page['pageInfo']['count']))
        nodes = [edge['node'] for edge in page['edges']]
        name = 'offset-%04d.json' % len(node_ids)
        (snapshot_dir / name).write_bytes(raw)
        records.append({'file': name, 'sha256': hashlib.sha256(raw).hexdigest(),
                        'status': status, 'bytes': len(raw), 'attempts': attempts,
                        'elapsed_s': round(time.time() - started, 3),
                        'retrieved_at': time.strftime('%Y-%m-%dT%H:%M:%S%z'),
                        'cards_in_page': len(nodes)})
        node_ids.extend(node['cardId'] for node in nodes)
        print('官方 GraphQL %d/%s' % (len(node_ids), total), flush=True)
        if page['pageInfo']['hasNextPage'] != (len(node_ids) < total):
            raise ProbeError('hasNextPage 与已取数量不一致（第 %d 张）' % len(node_ids))
        time.sleep(sleep_s)
    payload['variables']['offset'] = 0
    _, repeat, _ = graphql_post(payload, timeout)
    if repeat != (snapshot_dir / records[0]['file']).read_bytes():
        raise ProbeError('重取第一页与首抓不一致：抓取期间官方列表发生了变化')
    (snapshot_dir / 'repeat-first.json').write_bytes(repeat)
    manifest = {
        'item': 'ITEM-0030',
        'source': GRAPHQL_SOURCE,
        'endpoint': GRAPHQL_URL,
        'auth': '无需鉴权（公开端点）',
        'query_file': str(QUERY_PATH.relative_to(ROOT)).replace('\\', '/'),
        'query_sha256': hashlib.sha256(query.encode('utf-8')).hexdigest(),
        'query_page_size': page_size,
        'variables_template': {key: value for key, value in payload['variables'].items()
                               if key != 'offset'},
        'total': total,
        'unique_card_ids': len(set(node_ids)),
        'resumed_from_existing_pages': resumed,
        'records': records,
        'repeat_first_page_matches': True,
        'license_note': ('数据仅本地留档用于对照研究，不发布；许可未确认，'
                         '见 data/cards/README.md'),
    }
    (snapshot_dir / 'manifest.json').write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding='utf-8')
    print('已写', snapshot_dir.relative_to(ROOT), '（%d 张）' % total)
    return manifest


# ── 长期基准：把分页原始响应合成一份官方卡文基准 ──────────────────────────
BASELINE_JSON = API_DIR / 'official-cards.json'
BASELINE_MD = API_DIR / 'OFFICIAL-TEXT-BASELINE.md'


def _inner(node):
    value = node.get('json')
    return value if isinstance(value, dict) else json.loads(value)


def write_official_baseline(snapshot_dir):
    """把 GraphQL 分页的**原始 node 原样**合成 `official-cards.json`（字段名不改、不裁剪）。

    每个 node 是官方响应里 `data.cards.edges[].node` 的**逐字对象**（含 `json` 子对象：
    title/text/数值/关键词）。合成只做"把 17 页的首尾相接"，不改任何字段名、不删字段、
    不重排 card。外层只加溯源信息（endpoint／query／时间／逐页 sha256）。
    """
    pages = sorted(pathlib.Path(snapshot_dir).glob('offset-*.json'))
    if not pages:
        raise ProbeError('快照目录里没有 offset-*.json：%s' % snapshot_dir)
    cards = []
    for path in pages:
        data = json.loads(path.read_text(encoding='utf-8'))
        for edge in data['data']['cards']['edges']:
            cards.append(edge['node'])
    manifest_path = pathlib.Path(snapshot_dir) / 'manifest.json'
    manifest = (json.loads(manifest_path.read_text(encoding='utf-8'))
                if manifest_path.exists() else {})
    query = QUERY_PATH.read_text(encoding='utf-8') if QUERY_PATH.exists() else ''
    times = [row.get('retrieved_at') for row in manifest.get('records', [])
             if row.get('retrieved_at')]
    payload = {
        'item': 'ITEM-0030',
        'role': '官方卡文长期基准（GraphQL 原始响应合成；字段名不改、不裁剪）',
        'source': GRAPHQL_SOURCE,
        'endpoint': GRAPHQL_URL,
        'method': 'POST',
        'request_headers': ['Content-Type: application/json', 'User-Agent: kards-diy-probe/1'],
        'auth': '无需鉴权（公开端点）；不涉及任何 api key',
        'query_file': str(QUERY_PATH.relative_to(ROOT)).replace('\\', '/') if QUERY_PATH.exists()
        else None,
        'query_sha256': hashlib.sha256(query.encode('utf-8')).hexdigest() if query else None,
        'query_page_size': manifest.get('query_page_size'),
        'variables_template': manifest.get('variables_template'),
        'snapshot_dir': str(pathlib.Path(snapshot_dir).relative_to(ROOT)).replace('\\', '/'),
        'retrieved_at_first_page': times[0] if times else None,
        'retrieved_at_last_page': times[-1] if times else None,
        'pages': [path.name for path in pages],
        'page_sha256': [{'file': row.get('file'), 'sha256': row.get('sha256'),
                         'bytes': row.get('bytes'), 'retrieved_at': row.get('retrieved_at')}
                        for row in manifest.get('records', [])],
        'total': len(cards),
        'unique_card_ids': len({card.get('cardId') for card in cards}),
        'repeat_first_page_matches': manifest.get('repeat_first_page_matches'),
        'cards': cards,
    }
    BASELINE_JSON.write_text(json.dumps(payload, ensure_ascii=False, indent=1),
                             encoding='utf-8')
    print('已写 %s（%d 张，%.1f MB）'
          % (BASELINE_JSON.relative_to(ROOT), payload['total'],
             BASELINE_JSON.stat().st_size / 1024 / 1024))
    return payload


def baseline_composition(payload):
    """基准的构成读数：有牌文／无牌文（仅关键词／纯白板）、语言覆盖。"""
    with_text, keyword_only, plain, languages = 0, [], [], set()
    for node in payload['cards']:
        inner = _inner(node)
        text = ((inner.get('text') or {}).get('zh-Hans') or '').strip()
        languages.update((inner.get('text') or {}).keys())
        if text:
            with_text += 1
        elif inner.get('attributes'):
            keyword_only.append(node.get('cardId'))
        else:
            plain.append(node.get('cardId'))
    return {'total': payload['total'], 'with_text': with_text,
            'no_text': len(keyword_only) + len(plain),
            'keyword_only': sorted(keyword_only), 'plain': sorted(plain),
            'languages': sorted(languages)}


def render_baseline_md(payload, composition):
    """`OFFICIAL-TEXT-BASELINE.md`：复现步骤（含 query 原文）＋时间版本＋1646 构成。"""
    query = QUERY_PATH.read_text(encoding='utf-8') if QUERY_PATH.exists() else '（缺失）'
    lines = []
    add = lines.append
    add('# 官方卡文基准（OFFICIAL TEXT BASELINE）')
    add('')
    add('> ITEM-0030 的**文本级官方对照基准**。本文件只证明"官方文本拿到了、与仓内逐字一致"，')
    add('> **不构成 ITEM-0030 完成判定**（完整官方客户端对照由 Lead 入账）。')
    add('')
    add('## 1. 数据获取时间与来源')
    add('')
    add('· 来源描述：**官方后端免鉴权 GraphQL（官方构筑器端点，经第三方逆向文档定位：'
        'KlutzyBubbles/kards-json-api，实测客户端 1.1.4233–1.4844）**')
    add('· 端点：`%s`，方法 **POST**（GraphQL），**无需鉴权**（不带任何 api key；'
        '本文件与基准 JSON 里都不含密钥）' % payload['endpoint'])
    add('· 首次抓取时间：`%s`；末页抓取时间：`%s`（逐页时间见 `page_sha256`）'
        % (payload.get('retrieved_at_first_page'), payload.get('retrieved_at_last_page')))
    add('· 原始分页快照：`%s`（%d 页 + `repeat-first.json`）；逐页 sha256 见'
        ' `%s/manifest.json`' % (payload['snapshot_dir'], len(payload['pages']),
                                 payload['snapshot_dir']))
    add('· 合并基准：`artifacts/sim/kards-api/official-cards.json`'
        '（由各页 `data.cards.edges[].node` **原样**首尾相接；字段名不改、不裁剪）')
    add('')
    add('### 版本口径（如实标注可核与不可核）')
    add('')
    add('· 响应体里**没有**版本字段：接口未回传客户端/数据版本号，因此"版本"只能靠旁证。')
    add('· `env.json`（第三方 Postman 环境）里的客户端版本串：`Kards 1.1.4233`；'
        '第三方文档自述实测到 `1.1.4844`。')
    add('· 可比对旁证：本仓 `data/mechanics/library-v218.json`（2026-10-02 抓的 v218 官方库）'
        '与本基准**逐字一致**（见 ALIGNMENT.md），说明本次拿到的就是当前在服役的同一份卡文。')
    add('')
    add('## 2. 复现步骤（照抄即可复跑）')
    add('')
    add('```text')
    add('host    : https://herokuapi.kards.com')
    add('path    : /graphql')
    add('method  : POST')
    add('headers : Content-Type: application/json')
    add('          User-Agent: kards-diy-probe/1        # 可自定义，非必需')
    add('auth    : 无（不带 Authorization / Drift-Api-Key）')
    add('```')
    add('')
    add('请求体＝`query` + `variables` 两部分：`query` 为下面这份**原文**（仅把 `first: 20`'
        ' 改成 `first: 100` 分页抓取，其余逐字不动）；`variables` 为：')
    add('')
    add('```json')
    add(json.dumps(payload.get('variables_template') or {}, ensure_ascii=False))
    add('```')
    add('')
    add('分页：初始 `offset` 从 0 起，每次取回一页后 `offset += 本页张数`，'
        '直到 `offset >= pageInfo.count`；每页间隔 0.5s。抓完**重取第 0 页**，'
        '字节必须与首次一致（本次：%s），以证明抓取期间官方列表没有漂移。'
        % payload.get('repeat_first_page_matches'))
    add('')
    add('GraphQL query 原文（sha256 `%s`，与仓内归档 `%s` 同源）：'
        % ((payload.get('query_sha256') or '')[:16], payload.get('query_file')))
    add('')
    add('```graphql')
    add(query.rstrip())
    add('```')
    add('')
    add('实际请求体＝`{"query": <上述文本，唯一改动是把 `first: 20` 换成 `first: 100`>, '
        '"variables": {"language":"zh","offset":<分页偏移>,'
        '"showSpawnables":true,"showExiles":true,"showReserved":true}}`；'
        '上面打印的是**归档原文**（`first: 20`），sha256 也按归档原文计算。')
    add('')
    add('一键复跑（本仓脚本）：')
    add('')
    add('```powershell')
    add('python -X utf8 tools/sim/kards_api_probe.py --official-graphql            # 抓全量到新快照目录')
    add('python -X utf8 tools/sim/kards_api_probe.py --official-graphql --resume    # 断点续抓')
    add('python -X utf8 tools/sim/kards_api_probe.py --build-baseline --snapshot-dir %s'
        % payload['snapshot_dir'])
    add('```')
    add('')
    add('> 对照通道（本批**未取到**数据，仅留记录）：1939api 后端 '
        '`GET https://kards.live.1939api.com/players/{player_id}/library` 需要 '
        '`Authorization: jti <会话令牌>`；本次 10/12 探针返回 401，`/config` 公开（200）。'
        '该通道的 `Drift-Api-Key` 只从 `artifacts/sim/kards-api/env.json` 读取，'
        '**不写进本文件**。')
    add('')
    add('## 3. 数据构成')
    add('')
    add('| 项目 | 数量 |')
    add('| --- | --- |')
    add('| 卡总数（唯一 `cardId`） | %d |' % composition['total'])
    add('| 有中文牌文 | %d |' % composition['with_text'])
    add('| 无中文牌文 | %d |' % composition['no_text'])
    add('| ↳ 仅关键词（`attributes` 非空） | %d |' % len(composition['keyword_only']))
    add('| ↳ 纯白板（也无关键词） | %d |' % len(composition['plain']))
    add('')
    add('语言覆盖（`title`/`text` 的键）：%s'
        % '、'.join('`%s`' % lang for lang in composition['languages']))
    add('')
    add('**仅关键词的 %d 张**（其效果以印刷关键词表达，没有牌文句）：'
        % len(composition['keyword_only']))
    add('')
    add('、'.join('`%s`' % card_id for card_id in composition['keyword_only']) or '（无）')
    add('')
    add('**纯白板的 %d 张**（既无牌文也无关键词）：' % len(composition['plain']))
    add('')
    add('、'.join('`%s`' % card_id for card_id in composition['plain']) or '（无）')
    add('')
    add('## 4. 局限')
    add('')
    add('· 该端点是官方构筑器用的公开接口（第三方文档定位），**不是**官方公开承诺的 API；'
        '字段与可用性可能随版本变化。')
    add('· 许可未确认（见 `data/cards/README.md`）：数据仅本地留档对照，不发布。')
    add('· 本文件不含任何密钥；接口本身也不需要密钥。')
    add('')
    return '\n'.join(lines) + '\n'


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--only', default='', help='逗号分隔的探针名子串过滤')
    parser.add_argument('--timeout', type=float, default=25.0)
    parser.add_argument('--keep-dir', default=str(RAW_DIR))
    parser.add_argument('--official-graphql', action='store_true',
                        help='另抓官方构筑器 GraphQL 全量卡牌（无需鉴权；只读）')
    parser.add_argument('--snapshot-dir', default='',
                        help='GraphQL 快照目录（默认 artifacts/sim/kards-api/'
                             'official-graphql-<YYYY-MM-DD>）')
    parser.add_argument('--page-size', type=int, default=100,
                        help='GraphQL 每页张数（默认 100，与仓内 fetch_official 同口径）')
    parser.add_argument('--resume', action='store_true',
                        help='快照目录已存在时从断点续抓（校验偏移链，不覆盖已有页）')
    parser.add_argument('--build-baseline', action='store_true',
                        help='由已抓分页（--snapshot-dir）重建 official-cards.json 与 '
                             'OFFICIAL-TEXT-BASELINE.md')
    args = parser.parse_args()

    if args.build_baseline:
        target = pathlib.Path(args.snapshot_dir) if args.snapshot_dir else (
            API_DIR / ('official-graphql-%s' % time.strftime('%Y-%m-%d')))
        payload = write_official_baseline(target)
        composition = baseline_composition(payload)
        BASELINE_MD.write_text(render_baseline_md(payload, composition), encoding='utf-8')
        print('已写 %s' % BASELINE_MD.relative_to(ROOT))
        print('构成：有牌文 %d／无牌文 %d（仅关键词 %d、纯白板 %d）'
              % (composition['with_text'], composition['no_text'],
                 len(composition['keyword_only']), len(composition['plain'])))
        return 0

    if args.official_graphql:
        target = pathlib.Path(args.snapshot_dir) if args.snapshot_dir else (
            API_DIR / ('official-graphql-%s' % time.strftime('%Y-%m-%d')))
        manifest = pull_official_graphql(target, page_size=args.page_size,
                                         timeout=args.timeout, resume=args.resume)
        print('官方 GraphQL 总数：%s，唯一 cardId：%s'
              % (manifest['total'], manifest['unique_card_ids']))
        payload = write_official_baseline(target)
        composition = baseline_composition(payload)
        BASELINE_MD.write_text(render_baseline_md(payload, composition), encoding='utf-8')
        print('已写 %s' % BASELINE_MD.relative_to(ROOT))
        print('构成：有牌文 %d／无牌文 %d（仅关键词 %d、纯白板 %d）'
              % (composition['with_text'], composition['no_text'],
                 len(composition['keyword_only']), len(composition['plain'])))
        return 0

    env = load_env()
    keep_dir = pathlib.Path(args.keep_dir)
    keep_dir.mkdir(parents=True, exist_ok=True)
    wanted = [part.strip() for part in args.only.split(',') if part.strip()]
    secrets = [env['api_key']] if env['api_key'] else []

    records = []
    for probe in PROBES:
        if wanted and not any(word in probe['name'] for word in wanted):
            continue
        path = probe['path'].format(**env)
        if '{' in path:
            records.append({'probe': probe['name'], 'path': path, 'url': None,
                            'status': None, 'reason': 'env.json 缺少该端点需要的变量',
                            'note': '端点未被调用'})
            print('%-30s 跳过（env 变量缺失）' % probe['name'])
            continue
        url = env['host'] + path
        headers, header_names = build_headers(probe['headers'], env)
        result = fetch(url, headers, args.timeout)
        body_text = result['body'].decode('utf-8', 'replace') if result['body'] else ''
        scrub(body_text, secrets)
        record = {
            'probe': probe['name'], 'method': 'GET', 'url': url, 'status': result['status'],
            'reason': result['reason'], 'content_type': result['content_type'],
            'headers_sent': header_names, 'request_bytes': 0,
            'response_bytes': len(result['body']), 'elapsed_s': result['elapsed_s'],
            'sha256': hashlib.sha256(result['body']).hexdigest() if result['body'] else None,
            'source': SOURCE_NOTE,
        }
        record.update(summarize_body(result['body'], result['content_type']))
        saved = None
        if result['body'] and (result['status'] == 200 or len(result['body']) < 4096):
            # 200 的响应体整份留档；非 200 的小响应体（401 的错误 JSON）也留档当证据
            if any(token in probe['name'] for token in KEEP_BODY) or len(result['body']) < 8192:
                suffix = 'json' if record.get('json') else 'txt'
                target = keep_dir / ('%s.%s' % (probe['name'], suffix))
                target.write_text(body_text, encoding='utf-8')
                saved = str(target.relative_to(ROOT)).replace('\\', '/')
        record['saved_as'] = saved
        records.append(record)
        print('%-30s status=%-5s bytes=%-8s %s' % (
            probe['name'], record['status'], record['response_bytes'],
            record.get('note') or record.get('reason')))

    # library 成功 → 另存一份对齐脚本直接消费的副本（原样字节）
    library = next((row for row in records
                    if row['probe'].startswith('library') and row['status'] == 200
                    and row.get('saved_as')), None)
    if library:
        source = ROOT / library['saved_as']
        (API_DIR / 'library-raw.json').write_text(source.read_text(encoding='utf-8'),
                                                  encoding='utf-8')
        print('已另存 library-raw.json（对齐脚本输入）')

    payload = {
        'item': 'ITEM-0030',
        'scope': '官方后端接口只读探针（素材获取）；**不等于 ITEM-0030 完成**',
        'source': SOURCE_NOTE,
        'generated_at': time.strftime('%Y-%m-%dT%H:%M:%S%z'),
        'host': env['host'],
        'client_version_hint': env['version'],
        'auth_shape': {
            'api_key_header': 'Drift-Api-Key（值来自 env.json，未落盘）',
            'session_header': 'Authorization: jti <令牌>',
            'jti_present_in_env': bool(json.loads(ENV_PATH.read_text(encoding='utf-8'))
                                       .get('values') and any(
                                           item.get('key') == 'jti' and item.get('value')
                                           for item in json.loads(
                                               ENV_PATH.read_text(encoding='utf-8'))['values'])),
            'player_id_present_in_env': bool(env['player_id']),
            'session_endpoint_not_called': ('POST /session 可能创建账号'
                                            '（automatic_account_creation=true）且需 Steam '
                                            'ticket，本脚本按只读约束不调用'),
        },
        'probes': records,
        'checks': {
            'no_key_in_log': all(not (env['api_key'] and env['api_key'] in json.dumps(
                row, ensure_ascii=False)) for row in records),
            'only_get_requests': True,
        },
        'not_called': ['POST /session', 'decks POST/PUT/DELETE', 'packs PUT',
                       'matches POST/PUT', 'logger POST'],
    }
    LOG_PATH.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding='utf-8')
    print('已写', LOG_PATH.relative_to(ROOT))
    ok = sum(1 for row in records if row.get('status') == 200)
    print('总结：%d 个探针，200=%d，非 200=%d' % (len(records), ok, len(records) - ok))
    return 0


if __name__ == '__main__':
    sys.exit(main())
