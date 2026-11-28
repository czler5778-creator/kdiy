"""Source-bound named patch claims; no generic timing or v218 execution contract."""
import argparse
import json
from unittest.mock import patch
from datetime import datetime, timezone
from library import ROOT, ART, digest, load, write

OUT = ROOT / 'data/mechanics/named-patches.json'
CLAIMS = [
    ('P001', 'U001', 'timing', 'second one would not correctly trigger on the deployment',
     '两张 HIT THE DROP POINT 已激活时，第二张应能在敌方第二个单位部署时触发。',
     '不确定同一部署多反制排序、部署能力与致死先后。'),
    ('P002', 'U005', 'timing', 'unit converted into an Alpine unit',
     '已有山地单位在场时，HONORIFICS 等转化得到的山地单位应获得山地 +1/+1。',
     '不推广到其他光环或全部状态继承。'),
    ('P003', 'U005', 'timing', 'second Ki-45 DRAGON SLAYER also became Veteran',
     'SURVEIL 在手中转化产生的第二张 Ki-45 不应因另一张在场 Ki-45 已晋升而自动继承其老兵形态。',
     '不定义普通复制、转化对象身份或所有晋升条件。'),
    ('P004', 'U001', 'september-2026', 'destruction ability of the veteran [641st RIFLES]',
     '敌方回合中，老兵 641st RIFLES 与敌方单位均被摧毁时，前者摧毁能力应触发。',
     '不定义双方摧毁效果先后、同时总部致死或通用事件队列。'),
    ('P005', 'U005', 'september-2026', 'targeted by “Suppress” or “Take Control” abilities',
     '75th RIFLE REGIMENT 被敌方抑制或夺控能力选中时，其添加复制能力应触发。',
     '不定义复制属性、归属、抑制前后顺序或其他卡的同类触发。'),
]

def construct():
    library = load()
    records = []
    for key, gap, source, anchor, statement, limits in CLAIMS:
        document = library['sources'][source]
        raw = ART / 'sources' / document['source_file']
        assert digest(raw) == document['sha256'], 'SOURCE_DRIFT'
        text = (ART / 'sources' / (source + '.txt')).read_text(encoding='utf-8')
        assert text == document['text'], 'TEXT_DRIFT'
        assert anchor in text, (key, 'ANCHOR_MISSING')
        records.append(dict(id=key, gap=gap, status='documented_named_partial',
            statement=statement, limits=limits, source=source, url=document['url'],
            anchor=anchor, raw_sha256=document['sha256'], text_sha256=digest(ART/'sources'/(source+'.txt')),
            version_218_sync_verified=False, client_execution_verified=False,
            complete_timing_verified=False))
    return dict(schema_version=1, library_version=library['library_version'],
        card_snapshot_version=218, complete_combat_semantics=False, claims=records)

def query(key):
    saved = json.loads(OUT.read_text(encoding='utf-8'))
    assert saved == construct(), 'CLAIM_OR_SOURCE_DRIFT'
    claim = next((r for r in saved['claims'] if r['id'] == key), None)
    return dict(status='documented_named_partial' if claim else 'unknown', claim=claim,
        reason=None if claim else 'NO_NAMED_PATCH_CLAIM', complete_combat_semantics=False)

def verify():
    saved = json.loads(OUT.read_text(encoding='utf-8'))
    assert saved == construct()
    cases = []
    for key, *_ in CLAIMS:
        result = query(key)
        assert result['status'] == 'documented_named_partial'
        assert not result['claim']['version_218_sync_verified']
        assert not result['claim']['client_execution_verified']
        cases.append(dict(id=key, status=result['status']))
    for key in ['countermeasure+deployment', 'suppress+copy', 'P999']:
        assert query(key)['status'] == 'unknown'
        cases.append(dict(id=key, status='unknown'))
    # Rebuilding catches edited statements and evidence; missing generic claims remain unknown.
    assert all(not r['complete_timing_verified'] for r in saved['claims'])
    rejected = []
    for label, target, replacement in [
        ('source_hash', 'digest', lambda path: 'changed'),
        ('library_version', 'load', lambda: dict(load_original(), library_version='changed')),
    ]:
        load_original = load
        with patch.dict(query.__globals__, {target: replacement}):
            try:
                query('P001')
            except AssertionError:
                rejected.append(label)
            else:
                raise AssertionError('Drift accepted: ' + label)
    report = dict(result='PASS', verified_at=datetime.now(timezone.utc).isoformat(),
        named_claims=5, query_cases=cases, drift_rejected=rejected, library_version=saved['library_version'],
        source_hashes_verified=True, complete_combat_semantics=False,
        client_execution_verified=False, version_218_sync_verified=False,
        hashes={str(p.relative_to(ROOT)): digest(p) for p in [OUT, ROOT/'tools/mechanics/named_patches.py']})
    write(ART/'named-patches-verification.json', report)
    print(json.dumps(report, ensure_ascii=False))

if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('command', choices=['build', 'verify', 'claim'])
    parser.add_argument('key', nargs='?')
    args = parser.parse_args()
    if args.command == 'build': write(OUT, construct())
    elif args.command == 'verify': verify()
    else:
        result = query(args.key)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        raise SystemExit(2 if result['status'] == 'unknown' else 0)
