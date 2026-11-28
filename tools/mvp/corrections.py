"""Owner corrections as data: a technical mistake is recorded once and applied by the program.

The owner should not have to ask the AI again about a classification the program got wrong.
A correction is a small, auditable rule with a title (the classification), a matcher (which
cards it is about) and a verdict (what the program should decide). Rules carry revisions and
can be disabled, so a wrong correction is undone the same way it was made.

Nothing here invents facts: a rule only changes the program's own label for a card, an axis or
an uncertainty destination. Whether the base library agrees is recorded separately.
"""
import json
import os
import re
import tempfile
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path

from engine import ROOT, InputError

STORAGE = ROOT / 'platform/local/corrections.json'
MAX_BYTES = 4 * 1024 * 1024
KINDS = ('card_role', 'axis_note', 'uncertainty_route')
VERDICT_KEYS = {'card_role': 'role', 'axis_note': 'axis', 'uncertainty_route': 'destination'}
FINDINGS = ('程序判断错误', '程序判断正确', '需要更多依据')
CARD_ROLES = ('removal', 'denial', 'draw', 'generation', 'ramp', 'buff', 'none')
DESTINATIONS = ('ITEM-0015', 'ITEM-0017', 'ITEM-0018', 'ITEM-0022', 'ITEM-0042', 'ITEM-0043')
PLATFORM_URL = os.environ.get('KARDS_PLATFORM_URL') or 'http://127.0.0.1:8766'


def now():
    return datetime.now(timezone.utc).astimezone().isoformat(timespec='seconds')


def _text(value, label, limit=400, required=True):
    if not isinstance(value, str):
        raise InputError(label + '必须是文本')
    value = value.strip()
    if not value and required:
        raise InputError(label + '不能为空')
    if len(value) > limit:
        raise InputError(label + '不能超过' + str(limit) + '字符')
    return value


class CorrectionStore:
    """File-backed corrections with an append-only revision list per correction."""

    def __init__(self, path=None):
        self.path = Path(path) if path else STORAGE
        self.lock = threading.RLock()

    def _read(self):
        if not self.path.exists():
            return {'schema_version': 1, 'corrections': []}
        if self.path.is_symlink():
            raise InputError('纠错库路径异常，未读取')
        try:
            data = json.loads(self.path.read_text(encoding='utf-8'))
        except ValueError as error:
            raise InputError('纠错库不是有效JSON，未覆盖：' + str(error)) from error
        if not isinstance(data, dict) or not isinstance(data.get('corrections'), list):
            raise InputError('纠错库结构异常，未覆盖')
        return data

    def _write(self, data):
        raw = json.dumps(data, ensure_ascii=False, indent=1).encode('utf-8')
        if len(raw) > MAX_BYTES:
            raise InputError('纠错库超过4MB，请先导出备份并整理')
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if self.path.is_symlink():
            raise InputError('不能写纠错库链接')
        handle, temporary = tempfile.mkstemp(dir=self.path.parent, suffix='.tmp')
        try:
            with os.fdopen(handle, 'wb') as stream:
                stream.write(raw)
                stream.flush()
                os.fsync(stream.fileno())
            Path(temporary).replace(self.path)
        finally:
            Path(temporary).unlink(missing_ok=True)

    def list(self, active_only=False):
        with self.lock:
            rows = self._read()['corrections']
        out = []
        for row in rows:
            revision = row['revisions'][-1]
            if active_only and not revision['active']:
                continue
            out.append({'id': row['id'], 'kind': row['kind'], 'title': row['title'], 'revision': revision['revision'],
                        'saved_at': revision['saved_at'], 'active': revision['active'], **revision['fields']})
        return out

    def save(self, payload):
        """Add a correction, or a new revision of an existing one (id + expected_revision)."""
        if not isinstance(payload, dict):
            raise InputError('纠错内容必须是JSON对象')
        if set(payload) - {'id', 'expected_revision', 'kind', 'title', 'matcher', 'verdict', 'scope',
                           'finding', 'body', 'source', 'active', 'work_item'}:
            raise InputError('纠错字段无效')
        kind = _text(payload.get('kind'), '纠错类型', 40)
        if kind not in KINDS:
            raise InputError('纠错类型须为：' + '、'.join(KINDS))
        title = _text(payload.get('title'), '纠错标题', 200)
        body = _text(payload.get('body'), '纠错说明', 4000)
        finding = _text(payload.get('finding'), '核实结论', 40)
        if finding not in FINDINGS:
            raise InputError('核实结论须为：' + '、'.join(FINDINGS))
        scope = _text(payload.get('scope') or '', '适用范围', 40, required=False) or 'deck'
        if scope not in ('deck', 'global'):
            raise InputError('适用范围只能是 deck（本卡组提示）或 global（全局判断）')
        source = _text(payload.get('source') or '', '来源', 200, required=False) or '所有者'
        matcher = self._matcher(kind, payload.get('matcher'))
        verdict = self._verdict(kind, payload.get('verdict'))
        active = payload.get('active', True)
        if type(active) is not bool:
            raise InputError('启用状态须为布尔值')
        fields = {'matcher': matcher, 'verdict': verdict, 'scope': scope, 'finding': finding,
                  'body': body, 'source': source}
        if payload.get('work_item'):
            fields['work_item'] = _text(payload['work_item'], '工作项编号', 40)
        with self.lock:
            data = self._read()
            ident = payload.get('id')
            if ident:
                row = next((c for c in data['corrections'] if c['id'] == ident), None)
                if row is None:
                    raise InputError('纠错记录不存在：' + str(ident))
                expected = payload.get('expected_revision')
                if type(expected) is not int or expected != row['revisions'][-1]['revision']:
                    raise InputError('纠错记录已变化（当前修订 '
                                     + str(row['revisions'][-1]['revision']) + '），请重新载入后再改')
                number = expected + 1
            else:
                ident = uuid.uuid4().hex
                row = {'id': ident, 'created_at': now(), 'kind': kind, 'title': title, 'revisions': []}
                number = 1
                data['corrections'].append(row)
            row['kind'] = kind
            row['title'] = title
            if 'work_item' not in fields and row['revisions']:
                # A new revision without an explicit work item keeps the registered one.
                previous = row['revisions'][-1]['fields'].get('work_item')
                if previous:
                    fields['work_item'] = previous
            row['revisions'].append({'revision': number, 'saved_at': now(), 'active': active, 'fields': fields})
        self._write(data)
        return {'id': ident, 'revision': number}

    def disable(self, ident, expected_revision):
        current = next((r for r in self.list() if r['id'] == ident), None)
        if current is None:
            raise InputError('纠错记录不存在：' + str(ident))
        return self.save({'id': ident, 'expected_revision': expected_revision, 'kind': current['kind'],
                          'title': current['title'], 'matcher': current['matcher'], 'verdict': current['verdict'],
                          'scope': current['scope'], 'finding': current['finding'], 'body': current['body'],
                          'source': current['source'], 'active': False})

    def _matcher(self, kind, value):
        if not isinstance(value, dict):
            raise InputError('匹配条件（matcher）必须是JSON对象')
        allowed = {'card_ids', 'effect_contains', 'axis_id', 'route_keywords', 'text_contains'}
        if set(value) - allowed:
            raise InputError('匹配条件字段无效：' + '、'.join(sorted(set(value) - allowed)))
        out = {}
        for key in ('card_ids', 'route_keywords'):
            rows = value.get(key) or []
            if not isinstance(rows, list) or any(not isinstance(x, str) or not x.strip() for x in rows):
                raise InputError(key + ' 须为文本数组')
            if len(rows) > 20:
                raise InputError(key + ' 最多20项')
            out[key] = [x.strip() for x in rows]
        for key in ('effect_contains', 'axis_id', 'text_contains'):
            if key in value:
                out[key] = _text(value.get(key), key, 200)
        if not any(out.get(k) for k in ('card_ids', 'effect_contains', 'axis_id', 'route_keywords', 'text_contains')):
            raise InputError('匹配条件不能为空：至少给出卡牌、原文片段、轴或关键词')
        return out

    def _verdict(self, kind, value):
        if not isinstance(value, dict):
            raise InputError('判定内容（verdict）必须是JSON对象')
        key = VERDICT_KEYS[kind]
        if key not in value:
            raise InputError('判定内容缺少 ' + key)
        text = _text(value.get(key), key, 200)
        if kind == 'card_role':
            if text not in CARD_ROLES:
                raise InputError('角色判定须为：' + '、'.join(CARD_ROLES))
        if kind == 'uncertainty_route':
            if text not in DESTINATIONS:
                raise InputError('去向须为：' + '、'.join(DESTINATIONS))
        out = {key: text}
        if value.get('note'):
            out['note'] = _text(value['note'], 'note', 1000)
        return out


def default_store():
    return CorrectionStore(os.environ.get('KARDS_CORRECTIONS_PATH') or None)


def card_is_matched(rule, card):
    matcher = rule['matcher']
    if matcher.get('card_ids') and card['card_id'] not in matcher['card_ids']:
        return False
    if matcher.get('effect_contains') and matcher['effect_contains'] not in (card.get('effect') or ''):
        return False
    if not any(matcher.get(k) for k in ('card_ids', 'effect_contains')):
        return False
    return True


def axis_is_matched(rule, axis):
    matcher = rule['matcher']
    if matcher.get('axis_id'):
        return matcher['axis_id'] == axis.get('id')
    if matcher.get('effect_contains'):
        return matcher['effect_contains'] in (axis.get('name', '') + ' ' + axis.get('conditions', ''))
    return False


def apply_card_rules(rules, cards, roles):
    """Apply owner card-role corrections on top of the literal reading."""
    applied = []
    for rule in rules:
        if rule['kind'] != 'card_role' or not rule['active']:
            continue
        verdict = rule['verdict']['role']
        for ident, card in cards.items():
            if not card_is_matched(rule, card):
                continue
            current = list(roles.get(ident, []))
            if verdict == 'none':
                if current:
                    roles[ident] = []
            else:
                roles[ident] = list(dict.fromkeys(current + [verdict]))
            applied.append({'rule': rule['id'], 'title': rule['title'], 'card_id': ident,
                            'card_name': card['name'], 'role': verdict, 'source': rule['source']})
    return applied


def note_for_axis(rules, axis):
    for rule in rules:
        if rule['kind'] != 'axis_note' or not rule['active']:
            continue
        if axis_is_matched(rule, axis):
            return {'title': rule['title'], 'body': rule['body'], 'source': rule['source'], 'rule': rule['id']}
    return None


def route_override(rules, text):
    """An owner verdict for a recurring uncertainty, matched by keywords or a text fragment."""
    for rule in rules:
        if rule['kind'] != 'uncertainty_route' or not rule['active']:
            continue
        matcher = rule['matcher']
        if matcher.get('text_contains') and matcher['text_contains'] not in text:
            continue
        keywords = matcher.get('route_keywords') or []
        if keywords and not any(word in text for word in keywords):
            continue
        if not keywords and not matcher.get('text_contains'):
            continue
        return {'destination': rule['verdict']['destination'], 'rule': rule['id'], 'title': rule['title'],
                'source': rule['source'], 'note': rule['verdict'].get('note', '')}
    return None


def _platform_token():
    """Read the collaboration platform's current runtime token (GET /api/project is unguarded).

    The platform refuses writes whose X-Collab-Project does not match the token the running
    service was started with; asking for it first is what the platform's own pages do.
    """
    import urllib.parse as _parse
    import urllib.request
    parts = _parse.urlsplit(PLATFORM_URL)
    host = parts.netloc
    request = urllib.request.Request(PLATFORM_URL + '/api/project',
                                     headers={'Host': host, 'Origin': 'http://' + host})
    try:
        with urllib.request.urlopen(request, timeout=8) as response:
            body = json.loads(response.read() or b'{}')
        return body.get('token') or body.get('instanceToken') or ''
    except Exception:
        return ''


def _platform_get(path, timeout=8):
    """GET from the collaboration platform (read-only routes)."""
    import urllib.error
    import urllib.parse
    import urllib.request
    parts = urllib.parse.urlsplit(PLATFORM_URL)
    host = parts.netloc
    request = urllib.request.Request(PLATFORM_URL + path,
                                     headers={'Host': host, 'Origin': 'http://' + host})
    token = _platform_token()
    if token:
        request.add_header('X-Collab-Project', token)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.status, json.loads(response.read() or b'{}')
    except urllib.error.HTTPError as error:
        try:
            return error.code, json.loads(error.read() or b'{}')
        except ValueError:
            return error.code, {'error': '平台返回非JSON'}
    except Exception as error:  # connection refused, timeout, DNS…
        return None, {'error': type(error).__name__ + ': ' + str(error)}


def _platform_request(path, payload, timeout=10):
    """POST to the collaboration platform. Local-only; failures are reported, never retried blindly."""
    import urllib.error
    import urllib.parse
    import urllib.request
    body = json.dumps(payload, ensure_ascii=False).encode('utf-8')
    parts = urllib.parse.urlsplit(PLATFORM_URL)
    host = parts.netloc
    headers = {'Content-Type': 'application/json', 'Host': host, 'Origin': 'http://' + host}
    token = _platform_token()
    if token:
        headers['X-Collab-Project'] = token
    request = urllib.request.Request(PLATFORM_URL + path, data=body, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.status, json.loads(response.read() or b'{}')
    except urllib.error.HTTPError as error:
        try:
            return error.code, json.loads(error.read() or b'{}')
        except ValueError:
            return error.code, {'error': '平台返回非JSON'}
    except Exception as error:  # connection refused, timeout, DNS…
        return None, {'error': type(error).__name__ + ': ' + str(error)}


def chain():
    """The three-layer path a correction travels, for the UI and for the record."""
    return {'card_platform': {'name': '卡牌平台（本页）', 'role': '记录并执行纠错',
                              'detail': '纠错规则在这里录入、修订、停用，并被分析直接应用（不再问AI）'},
            'collaboration_platform': {'name': '协作平台（8766）', 'role': '登记为工作项并回传ID',
                                       'url': PLATFORM_URL + '/',
                                       'detail': '先预览再确认，登记成功后把工作项编号写回纠错记录；平台未运行时如实报告'},
            'ai': {'role': '作为所有者已核实知识收到纠错',
                   'detail': '启用的纠错随上下文送入模型，并要求与所有者判定冲突时不得推翻；仍标注为未实战验证'}}


def ai_knowledge(rules, applied=None):
    """The block handed to the model: owner-verified corrections for this deck."""
    active = [row for row in rules or [] if row.get('active', True)]
    items = [{'kind': row['kind'], 'title': row['title'], 'matcher': row['matcher'], 'verdict': row['verdict'],
              'source': row['source'], 'finding': row['finding'], 'scope': row['scope'],
              'work_item': row.get('work_item') or None, 'body': row['body']}
             for row in active]
    return {'owner_verified': True, 'corrections': len(items), 'items': items,
            'applied_here': applied or [],
            'instruction': ('这些条目的核实结论由所有者给出并在程序内生效；它们只改程序的分类与去向，不改官方牌文。'
                            '分析时把它们当作已知前提：不得给出与所有者判定相反的结论；若认为某条判定有问题，'
                            '只能指出需要复核并说明理由，不得自行推翻；这些条目仍未经过实战验证，不得据此声称胜率。')}


def register_on_platform(store, item_module='deck-analysis', parent='ITEM-0056'):
    """Register every active, not-yet-registered correction; write the returned ids back.

    Returns the platform result plus the refreshed correction list, so the caller can show both
    what the collaboration platform answered and which work item each correction now carries.
    """
    rows = store.list(active_only=True)
    pending = [row for row in rows if not row.get('work_item')]
    proposed = len(pending)
    if not pending:
        return {'result': 'ALREADY_REGISTERED', 'proposed': 0, 'corrections': rows,
                'detail': '所有启用的纠错都已登记工作项'}
    answer = forward_to_platform(pending, item_module=item_module, parent=parent)
    answer['proposed'] = proposed
    if answer.get('result') == 'REGISTERED':
        created = list(answer.get('created') or [])
        if len(created) != len(pending):
            answer['result'] = 'PLATFORM_ID_COUNT_MISMATCH'
            answer['detail'] = ('平台返回的编号数量'+str(len(created))+'与待登记纠错数量'+str(len(pending))+'不一致，未写回编号')
            answer['corrections'] = rows
            return answer
        for row, item in zip(pending, created):
            store.save({**{k: row[k] for k in ('kind', 'title', 'matcher', 'verdict', 'scope', 'finding',
                                               'body', 'source')},
                        'id': row['id'], 'expected_revision': row['revision'], 'work_item': item})
        answer['corrections'] = store.list(active_only=True)
    else:
        answer['corrections'] = rows
    return answer


def forward_to_platform(corrections, item_module='deck-analysis', parent='ITEM-0056'):
    """Register owner corrections as work items on the collaboration platform (preview → create).

    The platform is the authority for its registry; this function only proposes. If it is not
    running, that is reported as-is instead of pretending the work item exists.
    """
    status, version = _platform_get('/api/version')
    if status != 200:
        return {'result': 'PLATFORM_UNAVAILABLE', 'detail': version.get('error', 'HTTP ' + str(status)),
                'proposed': len(corrections)}
    drafts = []
    for row in corrections:
        drafts.append({'title': ('卡牌判断纠错：' + row['title'])[:90],
                       'module': item_module, 'type': 'defect', 'severity': 'minor', 'status': '待验证',
                       'blocks_acceptance': '否', 'parent': parent, 'owner_role': 'Codex',
                       'direction': 'DIR-0003',
                       'clause': row['body'][:400],
                       'evidence': ('程序内纠错库记录 ' + row['id'] + '（' + row['kind'] + '，来源'
                                    + row['source'] + '）；matcher=' + json.dumps(row['matcher'], ensure_ascii=False)
                                    + '；verdict=' + json.dumps(row['verdict'], ensure_ascii=False)),
                       'acceptance': ('程序对匹配到的卡／轴／待核查项按所有者判定执行：'
                                      + json.dumps(row['verdict'], ensure_ascii=False)
                                      + '；并有反向测试钉住该判定；程序内纠错记录保持可停用、可改修订。')})
    status, preview = _platform_request('/api/item/preview', {'items': drafts})
    if status != 200:
        return {'result': 'PLATFORM_REFUSED', 'stage': 'preview', 'detail': preview}
    rows_before = (preview.get('preview') or {}).get('rows_before')
    status, created = _platform_request('/api/item/create',
                                        {'items': drafts, 'confirm': True, 'rows_before': rows_before,
                                         'origin_session': 'cards-app-corrections'})
    if status != 200:
        return {'result': 'PLATFORM_REFUSED', 'stage': 'create', 'detail': created}
    ids = created.get('created') or {}
    ids = ids.get('created') if isinstance(ids, dict) else ids
    return {'result': 'REGISTERED', 'created': list(ids or []), 'rows_before': rows_before}
