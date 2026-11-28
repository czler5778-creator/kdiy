"""Immutable local official-data releases and auditable reference-deck records."""
import hashlib
import json
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DEFAULT = ROOT / 'data/provenance'

def encoded(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode()

def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))

def immutable(folder, value):
    folder.mkdir(parents=True, exist_ok=True)
    raw = encoded(value)
    ident = hashlib.sha256(raw).hexdigest()
    path = folder / (ident + '.json')
    if path.exists():
        if path.read_bytes() != raw: raise ValueError('历史快照校验失败')
    else:
        with path.open('xb') as stream: stream.write(raw)
    return ident

def load(folder, ident):
    if not isinstance(ident, str) or len(ident) != 64 or any(c not in '0123456789abcdef' for c in ident):
        raise ValueError('无效快照ID')
    raw = (folder / (ident + '.json')).read_bytes()
    if hashlib.sha256(raw).hexdigest() != ident: raise ValueError('快照哈希不符')
    return json.loads(raw)

def capture(version, cards, source, captured_at, root=DEFAULT):
    if type(version) is not int or version < 1 or not cards or not source:
        raise ValueError('须提供官方版本、卡牌和来源')
    date.fromisoformat(captured_at)
    return immutable(Path(root)/'releases', {'game_version':version, 'cards':cards,
                     'source':source, 'captured_at':captured_at})

def difference(before, after, root=DEFAULT):
    a = load(Path(root)/'releases', before)['cards']
    b = load(Path(root)/'releases', after)['cards']
    changed = {k:{f:{'before':a[k].get(f), 'after':b[k].get(f)}
                  for f in sorted(set(a[k]) | set(b[k])) if a[k].get(f) != b[k].get(f)}
               for k in sorted(set(a)&set(b)) if a[k] != b[k]}
    value = {'before':before, 'after':after, 'added':sorted(set(b)-set(a)),
             'removed':sorted(set(a)-set(b)), 'changed':changed}
    immutable(Path(root)/'diffs', value)
    return value

def register(record, root=DEFAULT):
    fields = {'deck','date','game_version','release','mode','source','sample'}
    if set(record) != fields: raise ValueError('参考记录须显式提供卡组、日期、版本、快照、模式、来源和样本；未知填null')
    if record['date'] is not None: date.fromisoformat(record['date'])
    if record['game_version'] is not None and (type(record['game_version']) is not int or record['game_version'] < 1):
        raise ValueError('无效游戏版本')
    if record['mode'] not in ('standard','classic',None): raise ValueError('无效模式')
    if not isinstance(record['deck'],dict): raise ValueError('卡组须为结构化对象')
    if record['source'] is not None and (not isinstance(record['source'],str) or not record['source'].strip()):
        raise ValueError('来源须为非空文本或null')
    sample = record['sample']
    if sample is not None and (not isinstance(sample,dict) or set(sample) != {'count','kind','description'}
        or type(sample['count']) is not int or sample['count'] < 1
        or sample['kind'] not in ('construction','human_review','match')
        or not isinstance(sample['description'],str) or not sample['description'].strip()):
        raise ValueError('样本须有正整数count、证据类型和说明，未知填null')
    if record['release'] is not None:
        release = load(Path(root)/'releases',record['release'])
        if release['game_version'] != record['game_version']: raise ValueError('参考版本与快照不一致')
    return immutable(Path(root)/'references', record)

def context(release_id, mode, today=None, root=DEFAULT):
    release = load(Path(root)/'releases',release_id)
    today = today or date.today()
    records = []
    for path in sorted((Path(root)/'references').glob('*.json')):
        r = load(path.parent,path.stem)
        flags = ['unknown_'+f for f in ('date','game_version','release','mode','source','sample') if r[f] is None]
        if r['release'] != release_id or r['game_version'] != release['game_version']: flags.append('version_mismatch')
        if r['mode'] != mode: flags.append('mode_mismatch')
        if r['date']:
            age = (today-date.fromisoformat(r['date'])).days
            if age > 30: flags.append('expired')
            if age < 0: flags.append('future_date')
        records.append({'id':path.stem, **r, 'flags':flags, 'eligible':not flags})
    eligible = [r for r in records if r['eligible']]
    return {'release':release_id, 'game_version':release['game_version'], 'source':release['source'],
            'captured_at':release['captured_at'], 'references':eligible,
            'excluded_references':[{'id':r['id'],'flags':r['flags']} for r in records if not r['eligible']],
            'basis':'cards_rules_and_references' if eligible else 'cards_and_rules_only',
            'environment_strength':'unknown', 'measured_win_rate':None,
            'policy':'仅参考明确来源样本；不得从曲线、构筑分数或参考样本推导环境强度或实测胜率；无参考时仅依据卡牌与规则。30天过期为本地保守策略，不是官方更新周期。'}
