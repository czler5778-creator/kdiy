"""Topic audit: for each named open topic, cite what is answered and what is still unknown.

Reads only archived sources (player reports, owner documents, official help/pages) and writes
artifacts/mechanics/topic-audit.json with per-topic claims, evidence and residuals.
"""
import json, pathlib, re
from library import ROOT, ART, write

TOPICS = [
 dict(id='T1', title='反制之间的排序',
   report_ids=['PLAYER-013'],
   mechanism_ids=['countermeasure'],
   interaction_ids=['order+countermeasure'],
   searches=['two HIT THE DROP POINT countermeasures', 'activated Countermeasure',
             'countermeasure[^.]{0,120}(order|priority|first|simultaneous|both)', '反制[^。]{0,60}(顺序|同时|两个|先后)']),
 dict(id='T2', title='伏击与冲击同时存在时谁先',
   report_ids=['PLAYER-001'],
   mechanism_ids=['ambush', 'shock'],
   interaction_ids=['ambush+shock'],
   searches=['ambush[^.]{0,120}shock', 'shock[^.]{0,120}ambush', '伏击[^。]{0,60}冲击', '冲击[^。]{0,60}伏击']),
 dict(id='T3', title='同时致死的完整结算顺序',
   report_ids=['PLAYER-013', 'PLAYER-015', 'PLAYER-016'],
   mechanism_ids=['destruction', 'damage'],
   interaction_ids=[],
   searches=['同时[^。]{0,60}(消灭|摧毁|致死)', '既[^。]{0,40}伤害[^。]{0,40}又',
             'destro[^.]{0,120}(simultaneous|at the same time|both)']),
 dict(id='T4', title='终局检查时点与平局',
   report_ids=['PLAYER-010', 'PLAYER-020', 'PLAYER-026'],
   mechanism_ids=['hq_zero_rule', 'hq'],
   interaction_ids=[],
   searches=['immediately[^.]{0,120}(check|victory|resolve)', '归零[^。]{0,60}(判定|检查|立即)',
             '平局|draw game|both players lose']),
]

def corpus():
    out = []
    doc = ROOT / 'data/mechanics/用户游戏词条规则-2026-10-04.md'
    out.append(('owner-rule-document', 'user_supplied_rule_document', doc.read_text(encoding='utf-8')))
    man = json.loads((ART / 'client-encyclopedia-2026-10-04/manifest.json').read_text(encoding='utf-8'))
    out.append(('client-encyclopedia', 'user_supplied_client_encyclopedia',
                '\n'.join(e['name'] + '：' + e['text'] for e in man['entries'])))
    for f in sorted((ART / 'sources').glob('support-*.txt')) + sorted((ART / 'sources').glob('page-*.txt')):
        out.append((f.name, 'official', f.read_text(encoding='utf-8', errors='replace')))
    out.append(('archival-notes', 'archived_official_text_compilation',
                (ART / 'sources/archival-notes.txt').read_text(encoding='utf-8')))
    return out

def run():
    lib = json.loads((ROOT / 'data/mechanics/library-v218.json').read_text(encoding='utf-8'))
    reports = {r['id']: r for r in lib['player_reports']}
    mechs = lib['mechanisms']
    from library import query as lib_query
    def find_interaction(names):
        """Locate a registered interaction by its mechanism set."""
        want = sorted(names)
        return next((i for i in lib['interactions'] if sorted(i['mechanisms']) == want), None)
    sources = corpus()
    rows = []
    for t in TOPICS:
        claims, hits = [], []
        for rid in t['report_ids']:
            r = reports[rid]
            claims.append(dict(kind='owner_report', id=rid, game_version=r['game_version'],
                statement=r['statement'], original_answer=r.get('original_answer'),
                officially_verified=r['officially_verified']))
        for mid in t['mechanism_ids']:
            m = mechs[mid]
            claims.append(dict(kind='mechanism', id=mid, status=m['status'], statement=m['statement'], limits=m['limits']))
        for iid in t['interaction_ids']:
            i = find_interaction(iid.split('+'))
            if i is None:
                continue
            claims.append(dict(kind='interaction', id=i['id'], status=i['status'], statement=i['statement'], limits=i['limits']))
        for name, auth, text in sources:
            for pat in t['searches']:
                m = re.search(pat, text, re.I)
                if m:
                    s = max(0, m.start() - 90); e = min(len(text), m.end() + 130)
                    hits.append(dict(source=name, authority=auth, pattern=pat, excerpt=text[s:e].strip()))
                    break
        rows.append(dict(id=t['id'], title=t['title'], claims=claims, search_hits=hits))
    write(ART / 'topic-audit.json', dict(topics=rows,
        note='Per-topic evidence and search coverage over archived sources only; absence of a hit is recorded, not assumed.'))
    for r in rows:
        print(f"## {r['id']} {r['title']}")
        for c in r['claims']:
            if c['kind'] == 'owner_report':
                print(f"   [报告 {c['id']}] v={c['game_version']} | {c['statement']}")
            else:
                print(f"   [{c['kind']} {c['id']}] {c['status']} | {c['statement']}")
        print(f"   检索命中 {len(r['search_hits'])} 处: " + '; '.join(sorted({h['source'] for h in r['search_hits']})))

if __name__ == '__main__':
    run()
