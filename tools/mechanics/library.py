"""Offline, deterministic, source-bound KARDS mechanics knowledge library."""
import argparse,collections,hashlib,json,re,sqlite3,sys
from pathlib import Path
import domain as _domain
import verification_policy
from catalog import RULES,PATTERNS,UNRESOLVED,INTERACTIONS
ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/'data/mechanics'; ART=ROOT/'artifacts/mechanics'
sys.path.insert(0,str(ROOT/'tools/provenance'))
import layout as _layout  # 版本派生路径唯一来源：换数据后按版本命名，不再写死 v218
LIB=_layout.library_path(); DB=_layout.library_db_path(); INDEX=_layout.library_index_path()
PROFILE=_layout.profile_path()
DATABASE=_layout.database_path()
def digest(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def source_path(source):
    """Official snapshots live under artifacts/mechanics/sources; archived local evidence
    (user rule document, client encyclopedia manifest) uses a repository-relative path."""
    name=source['source_file']
    candidate=ART/'sources'/name
    return candidate if candidate.exists() else ROOT/name
def encoded(x): return json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':'))
def write(p,x): p.write_text(json.dumps(x,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
def construct():
    from client_encyclopedia import load_entries, MANIFEST
    from catalog import UNITS
    sources=json.loads((ART/'sources/documents.json').read_text(encoding='utf-8'))
    sources['player-reports']={'title':'用户官方报告（适用版本以各条报告为准）','url':'local:data/mechanics/player-reports.json',
        'source_file':'data/mechanics/player-reports.json','sha256':digest(OUT/'player-reports.json'),
        'text':'','updated_at':None,'availability':'captured','authority':'player_report',
        'version_218_sync_verified':False,'current_authority':'official_report','client_reverification_required':False}
    rules=json.loads(encoded(RULES))
    interactions=json.loads(encoded(INTERACTIONS))
    for r in rules+interactions:
        for e in r['evidence']:
            assert sources[e['source']]['availability']=='captured'
            if sources[e['source']]['authority']=='player_report': continue
            assert e['anchor'].lower() in sources[e['source']]['text'].lower(), (r['id'],e)
    units=json.loads(encoded(UNITS))
    for u in units.values():
        for e in u['evidence']:
            assert e['anchor'].lower() in sources[e['source']]['text'].lower(), e
    database=DATABASE  # 由绑定解析（不许 glob 撞上另一个版本的库）
    conn=sqlite3.connect(f'{database.as_uri()}?mode=ro',uri=True)
    cards={}; bindings=[]; relations=[]; attributes=collections.Counter()
    profile=json.loads(PROFILE.read_text(encoding='utf-8'))
    ids={r['id'] for r in rules}
    aliases={'BecomesVeteran':'veteran','VeteranOf':'veteran','heavyArmor':'heavyArmor','OnlySpawnable':None}
    for card_id,raw_json in conn.execute('select card_id,raw_json from cards order by card_id'):
        raw=json.loads(raw_json); card=raw['json']; text=card.get('text',{}); attrs=card.get('attributes') or []
        cards[card_id]={'id':card_id,'name':card.get('title',{}),'type':card.get('type'),'nation':card.get('faction'),
            'text':text,'attributes':attrs,'collectible':profile['cards'][card_id]['collectible'],
            'effect_interpretation':'unparsed','raw':card}
        if card.get('type') in ids:
            bindings.append(dict(card_id=card_id,mechanism=card['type'],kind='official_type',evidence=card['type'],semantic_verified=False))
        for attr in attrs:
            base=re.sub(r'\d+$','',attr.split(':')[0]); attributes[base]+=1
            mid=aliases.get(base,base)
            if mid is not None:
                assert mid in ids,(base,card_id)
                bindings.append(dict(card_id=card_id,mechanism=mid,kind='official_attribute',evidence=attr,semantic_verified=False))
            if ':' in attr and base in ('BecomesVeteran','VeteranOf'):
                relations.append(dict(card_id=card_id,kind=base,target=attr.split(':',1)[1]))
        creates=card.get('can_create') or []
        if not isinstance(creates,list): raise ValueError('Unexpected can_create type')
        for target in creates: relations.append(dict(card_id=card_id,kind='can_create',target=target))
        english=text.get('en-EN') or ''
        for mid,pattern in PATTERNS.items():
            match=re.search(pattern,english,re.I)
            if match: bindings.append(dict(card_id=card_id,mechanism=mid,kind='text_candidate',
                evidence=match.group(),span=list(match.span()),semantic_verified=False))
    conn.close()
    for r in rules:
        if r['status']=='card_text_only':
            sample=next((b for b in bindings if b['mechanism']==r['id']),None)
            # Append: a client-encyclopedia citation may already be present for this term.
            if sample: r['evidence'].append(dict(card_id=sample['card_id'],anchor=sample['evidence'],game_version=_layout.game_version()))
    missing=[r for r in relations if r['target'] not in cards]
    counts={'cards':len(cards),'cards_with_english_effect':sum(bool(c['text'].get('en-EN')) for c in cards.values()),
        'mechanisms':len(rules),'documented_rules':sum(r['status']=='documented' for r in rules),
        'partial_rules':sum(r['status']=='partial' for r in rules),'text_only_rules':sum(r['status']=='card_text_only' for r in rules),
        'bindings':len(bindings),'relations':len(relations),'missing_relation_targets':len(missing),
        'raw_attribute_families':dict(sorted(attributes.items())),'unparsed_cards':len(cards),
        'unknown_topics':len(UNRESOLVED),'documented_partial_interactions':len(interactions),'source_documents':len(sources),
        'sources_captured':sum(d['availability']=='captured' for d in sources.values()),
        'sources_not_found':sum(d['availability']=='not_found' for d in sources.values())}
    reports=json.loads((OUT/'player-reports.json').read_text(encoding='utf-8'))['reports']
    type_counts=collections.Counter(c['type'] for c in cards.values())
    for uid in units:
        units[uid]['official_type']=uid in type_counts
        units[uid]['card_count']=type_counts.get(uid,0)
        units[uid]['semantic_verified']=False
    payload=dict(schema_version=2,game_version=_layout.game_version(),scope=['standard','classic'],player_reports=reports,
        status='partial_knowledge_library',complete_combat_semantics=False,
        cards=cards,mechanisms={r['id']:r for r in rules},bindings=bindings,relations=relations,
        units=units,unit_type_counts=dict(sorted(type_counts.items())),
        interactions=interactions,unresolved=live_unresolved(),unresolved_relations=missing,counts=counts,
        sources=sources,input_database=str(database.relative_to(ROOT)).replace('\\','/'),
        input_sha256=digest(database),catalog_sha256=digest(Path(__file__).with_name('catalog.py')),
        builder_sha256=digest(Path(__file__)),source_extractor_sha256=digest(Path(__file__).with_name('sources.py')),
        profile_sha256=digest(PROFILE))
    payload['client_encyclopedia']=load_entries()
    client_by_mechanism=collections.defaultdict(list)
    for entry in payload['client_encyclopedia']:
        for mechanism in entry['mechanisms']: client_by_mechanism[mechanism].append(entry['id'])
    for r in rules:
        # Client encyclopedia rows are user-supplied, version-unknown evidence; they are
        # attached per mechanism but never rewrite the official statement or status.
        r['client_evidence']=client_by_mechanism.get(r['id'],[])
        if r.get('player_report_ids'):
            r['player_reports']=[dict(id=p['id'],statement=p['statement'],game_version=p['game_version'],
                officially_verified=p['officially_verified'], authority=verification_policy.report_authority(p),
                accepted_as_official_report=verification_policy.report_authority(p)=='official_report') for p in reports if p['id'] in r['player_report_ids']]
    payload['client_encyclopedia_manifest_sha256']=digest(MANIFEST) if MANIFEST.exists() else None
    payload['client_encyclopedia_reader_sha256']=digest(Path(__file__).with_name('client_encyclopedia.py'))
    payload['library_version']=hashlib.sha256(encoded(payload).encode()).hexdigest()
    return payload
def build():
    payload=construct(); OUT.mkdir(exist_ok=True)
    # Staging replacement only within owned output paths; never modify card database.
    tmp=DB.with_suffix('.tmp.sqlite3')
    if tmp.exists(): tmp.unlink()
    c=sqlite3.connect(tmp)
    for table,key,items in [('cards','id',payload['cards'].values()),('mechanisms','id',payload['mechanisms'].values())]:
        c.execute(f'create table {table}(id text primary key, json text not null)')
        c.executemany(f'insert into {table} values (?,?)',((v[key],encoded(v)) for v in items))
    c.execute('create table bindings(card_id text, mechanism text, kind text, json text)')
    c.executemany('insert into bindings values(?,?,?,?)',((v['card_id'],v['mechanism'],v['kind'],encoded(v)) for v in payload['bindings']))
    c.execute('create index bindings_card on bindings(card_id)'); c.execute('create index bindings_mechanism on bindings(mechanism)')
    for table in ('relations','unresolved','sources','player_reports','interactions','client_encyclopedia','units'):
        c.execute(f'create table {table}(json text not null)')
        values=payload[table].values() if isinstance(payload[table],dict) else payload[table]
        c.executemany(f'insert into {table} values(?)',((encoded(v),) for v in values))
    c.execute('create table metadata(json text not null)'); c.execute('insert into metadata values(?)',(encoded({k:payload[k] for k in ('game_version','library_version','counts','complete_combat_semantics')}),))
    c.commit(); c.close(); tmp.replace(DB); write(LIB,payload)
    INDEX.write_text(render(payload),encoding='utf-8')
    history=OUT/'versions';history.mkdir(exist_ok=True)
    archive=history/(payload['library_version']+'.json')
    if archive.exists():assert json.loads(archive.read_text(encoding='utf-8'))==payload
    else:write(archive,payload)
    write(ART/'build-summary.json',dict(result='PASS',library_version=payload['library_version'],counts=payload['counts'],complete_combat_semantics=False))
    print(json.dumps(payload['counts'],ensure_ascii=False))
def load(): return json.loads(LIB.read_text(encoding='utf-8'))
SEM=_layout.semantics_dir()
def semantics_latest():
    """Load the newest per-card clause semantics build (content-hash named)."""
    latest=SEM/'LATEST'
    if not latest.exists(): return None,None
    sha=latest.read_text(encoding='utf-8').strip()
    summary=json.loads((SEM/f'summary-{sha}.json').read_text(encoding='utf-8'))
    return sha,summary
def live_unresolved():
    """U008 must quote the clause-index counts of the build it ships with.

    Those counts live in the content-hash-named semantics summary, so the ledger entry is derived here
    instead of hard-coded in catalog.py -- a hard-coded count silently went stale once already.
    """
    sha,summary=semantics_latest()
    out=[]
    for u in UNRESOLVED:
        u=dict(u)
        if u['id']=='U008' and sha and summary:
            unk=summary['clauses_unknown_en']+summary['clauses_unknown_zh']
            u['answered']=[a for a in u.get('answered',[]) if 'card-clauses-v1' not in a]+[
                '逐卡从句索引实时计数：%d条从句（英%d/中%d已解析，未匹配%d），%d张卡全覆盖（%s，%s）' % (
                    summary['clauses'],summary['clauses_parsed_en'],summary['clauses_parsed_zh'],unk,
                    summary['cards'],summary['version'],sha)]
            u['open_items']=[o for o in u.get('open_items',[]) if '未匹配从句' not in o and '覆盖率' not in o]+[
                ('未匹配从句为0（当前%d）：任何新增未匹配都必须补模式而不是留白' % unk) if unk==0 else
                ('未匹配从句%d条尚未命中任何标签，须逐条补模式' % unk)]
            u['evidence']=list(u.get('evidence',[]))+[str(SEM.relative_to(ROOT)).replace(chr(92), '/') + '/summary-%s.json' % sha]
        out.append(u)
    return out
def semantics_card(card_id):
    """Return one card's clause semantics, or None when the card has no effect text."""
    sha,_=semantics_latest()
    if not sha: return None
    path=SEM/f'clauses-{sha}.jsonl'
    with open(path,encoding='utf-8') as f:
        for line in f:
            row=json.loads(line)
            if row['card_id']==card_id: return row
    return None
def render(d):
    lines=['# 对战机制索引 · 卡池版本%s' % _layout.game_version(),'',
           '这是局部规则与全卡池检索知识库；完整结算语义仍待验证。词法标签不能替代效果理解。','',
           '| ID | 机制 | 证据等级 | 陈述 | 边界与缺口 | 来源 | 客户端词条证据 |','|---|---|---|---|---|---|---|']
    for r in d['mechanisms'].values():
        links=[]
        for e in r['evidence']:
            if 'source' in e:links.append('['+e['source']+']('+d['sources'][e['source']]['url']+')')
            else:links.append('卡牌 '+e['card_id'])
        client=','.join(r.get('client_evidence') or []) or '—'
        lines.append('| '+' | '.join([r['id'],r['name'],r['status'],r['statement'],r['limits'],','.join(links),client]).replace('\n',' ')+' |')
    lines+=['','## 已获官方局部说明的交互','']+[f"- {i['id']} {i['condition']}：{i['statement']} 边界：{i['limits']}" for i in d['interactions']]
    lines+=['','## 五兵种约束矩阵（官方/客户端条文，版本未知项单列）','',
            '| 兵种 | %s卡数 | 已核实约束 | 未核实边界 |' % _layout.game_version(),'|---|---|---|---|']
    for uid,u in d['units'].items():
        lines.append('| '+' | '.join([uid,u['name'],str(u['card_count']),'；'.join(u['constraints']),u['limits']]).replace('\n',' ')+' |')
    lines+=['','## 未决问题（含已答子项与仍缺子项）','']
    for u in d['unresolved']:
        lines.append(f"- {u['id']} {u['topic']}：{u['reason']}")
        if u.get('answered'): lines.append('  - 已答：' + '；'.join(u['answered']))
        if u.get('open_items'): lines.append('  - 仍缺：' + '；'.join(u['open_items']))
        if u.get('evidence'): lines.append('  - 依据：' + '、'.join(u['evidence']))
    lines+=['','## 用户提供的游戏百科截图（版本未知，不与%s自动同步）' % _layout.game_version(),'']
    lines += [f"- {e['name']}：{e['text']} 来源：{e['image']}；不是实际对局结算证据。" for e in d.get('client_encyclopedia',[])]
    lines+=['','## 玩家报告（版本未提供，不是官方或可重跑对局证据）','']
    lines +=[f"- {r['id']}：{r['statement']}" for r in d['player_reports']]
    return '\n'.join(lines)+'\n'
def verify():
    saved=load(); rebuilt=construct(); assert saved==rebuilt,'JSON differs from reproducible build'
    assert INDEX.read_text(encoding='utf-8')==render(saved)
    for d in saved['sources'].values(): assert digest(source_path(d))==d['sha256']
    for e in saved.get('client_encyclopedia',[]): assert digest(ROOT/e['image'])==e['image_sha256']
    assert len(saved['cards'])==_domain.PINS['cards']
    assert not saved['unresolved_relations'],saved['unresolved_relations']
    c=sqlite3.connect(f'{DB.as_uri()}?mode=ro',uri=True)
    assert c.execute('pragma integrity_check').fetchone()[0]=='ok'
    for table in ('cards','mechanisms'):
        assert {id:json.loads(raw) for id,raw in c.execute(f'select id,json from {table}')}==saved[table]
    for table in ('bindings','relations','unresolved','sources','player_reports','interactions','client_encyclopedia','units'):
        actual=[json.loads(row[0]) for row in c.execute(f'select json from {table}')]
        expected=list(saved[table].values()) if isinstance(saved[table],dict) else saved[table]
        assert actual==expected,table
    assert json.loads(c.execute('select json from metadata').fetchone()[0])['library_version']==saved['library_version']
    c.close()
    sha,summary=semantics_latest()
    if summary:
        assert summary['cards']==len(saved['cards']),(summary['cards'],len(saved['cards']))
        import card_semantics as _cs_verify
        assert summary['source_en_sha']==_cs_verify.EN_SHA and summary['source_zh_sha']==_cs_verify.ZH_SHA
        assert (SEM/f"clauses-{sha}.jsonl").exists()
    report=dict(result='PASS',library_version=saved['library_version'],counts=saved['counts'],
        semantics_version=(summary or {}).get('version'),semantics_sha=sha,
        semantic_completeness='NOT VERIFIED',source_hashes='PASS',json_rebuild='PASS',sqlite_full_compare='PASS')
    write(ART/'verification.json',report); print(json.dumps(report,ensure_ascii=False))
def query(kind,key=None):
    d=load(); base=dict(game_version=d['game_version'],library_version=d['library_version'],complete_combat_semantics=False)
    if kind=='audit':
        open_items=sum(len(u.get('open_items') or []) for u in d['unresolved'])
        answered=sum(len(u.get('answered') or []) for u in d['unresolved'])
        return dict(base,counts=d['counts'],unresolved=d['unresolved'],
            gap_summary=dict(gaps=len(d['unresolved']),answered_subitems=answered,open_subitems=open_items),
            u008=dict(cards=len(d['cards']),
                with_english_effect=sum(bool(c['text'].get('en-EN')) for c in d['cards'].values()),
                missing_english_effect=sum(not c['text'].get('en-EN') for c in d['cards'].values()),
                all_unparsed=all(c['effect_interpretation']=='unparsed' for c in d['cards'].values())))
    if kind=='card':
        if key not in d['cards']: return dict(base,status='unknown',reason='UNKNOWN_CARD',id=key)
        return dict(base,status='indexed_not_interpreted',card=d['cards'][key],
            bindings=[b for b in d['bindings'] if b['card_id']==key],relations=[r for r in d['relations'] if r['card_id']==key])
    if kind=='mechanism':
        client_evidence=[e for e in d.get('client_encyclopedia',[]) if key in e['mechanisms']]
        if key not in d['mechanisms']:
            if client_evidence:
                return dict(base,status='client_documented_partial',id=key,client_evidence=client_evidence,
                    version_218_sync_verified=False,unresolved=[])
            return dict(base,status='unknown',reason='UNKNOWN_MECHANISM',id=key)
        r=d['mechanisms'][key]; evidence=[]
        for e in r['evidence']:
            evidence.append(dict(e,url=d['sources'][e['source']]['url']) if 'source' in e else e)
        return dict(base,status=r['status'],mechanism=r,evidence=evidence,client_evidence=client_evidence,
            player_reports=[p for p in d['player_reports'] if key in p['mechanisms']],
            candidate_cards=sorted({b['card_id'] for b in d['bindings'] if b['mechanism']==key}),
            unresolved=[u for u in d['unresolved'] if key in u['mechanisms']])
    if kind=='semantics':
        sha,summary=semantics_latest()
        if not sha: return dict(base,status='unknown',reason='NO_SEMANTICS_BUILD')
        if key is None:
            return dict(base,status=summary['version'],clause_summary={k:v for k,v in summary.items()
                if k.startswith('clauses') or k.startswith('cards')},content_sha256=sha)
        row=semantics_card(key)
        if row is None: return dict(base,status='unknown',reason='UNKNOWN_CARD',id=key)
        if not row.get('effect_text_present'):
            return dict(base,status='no_effect_text',card=key,note='官方12语言均无该卡效果文本')
        return dict(base,status='indexed_not_executable',card=key,clauses_en=row['clause_count_en'],
            clause_count_zh=row['clause_count_zh'],clauses=row['clauses'],clauses_zh=row['clauses_zh'],
            cross_language=row['cross_language'],semantics_version=summary['version'],
            note='从句标签是从官方双语文本抽取的索引，不是可执行语义；unknown 从句保留原文')
    if kind=='unit':
        if key is None:
            return dict(base,status='documented_partial' if d['units'] else 'unknown',unit_type_counts=d['unit_type_counts'],
                units={k:dict(name=v['name'],card_count=v['card_count'],limits=v['limits']) for k,v in d['units'].items()},
                complete_battle_matrix=False)
        if key not in d['units']:
            return dict(base,status='unknown',reason='UNKNOWN_UNIT_TYPE',id=key)
        return dict(base,status='documented_partial',unit=key,units=d['units'][key],
            official_type_counts={k:v for k,v in d['unit_type_counts'].items() if k==key},
            player_reports=[p for p in d['player_reports'] if key in p['mechanisms']],
            complete_battle_matrix=False,client_execution_verified=False)
    if kind=='interaction':
        names=(key or '').split('+')
        reports=[r for r in d['player_reports'] if set(names)<=set(r['mechanisms'])]
        claims=[r for r in d['interactions'] if sorted(names)==sorted(r['mechanisms'])]
        if claims:
            claims=json.loads(encoded(claims))
            actual_status=claims[0]['status'] if len(claims)==1 else 'documented_partial'
            for claim in claims:
                for e in claim['evidence']:e['url']=d['sources'][e['source']]['url']
            return dict(base,status=actual_status,mechanisms=names,claims=claims,player_reports=reports,
                unresolved=[u for u in d['unresolved'] if set(names)&set(u['mechanisms'])])
        return dict(base,status='player_reported' if reports else 'unknown',reason='INTERACTION_ORDER_NOT_VERIFIED',mechanisms=names,player_reports=reports,
            known_components=[query('mechanism',n)['status'] for n in names],
            unresolved=[u for u in d['unresolved'] if set(names)&set(u['mechanisms'])])
    raise ValueError(kind)
_provenance_query = query

def query(kind, key=None):
    result = _provenance_query(kind, key)
    result['verification_policy'] = verification_policy.load()
    import current_rules
    current = current_rules.build(load())
    result['current_rules'] = current_rules.query(key, load())['rules'] if key else [r for r in current['rules'] if not r['superseded_by']]
    result['historical_rulings'] = [r for r in current['rules'] if r['superseded_by']]
    if kind=='mechanism' and result.get('status')=='unknown' and result['current_rules']:
        result['provenance_status']='unknown'
        result['status']='official_report'
        result.pop('reason',None)
        result['accepted_as_official_report']=True
    result['current_unresolved'] = [g for g in current['current_unresolved'] if kind=='audit' or g['id'] in {u['id'] for u in result.get('unresolved', [])}]
    result['current_open_subitems'] = sum(len(g['open_items']) for g in result['current_unresolved'])
    result['unresolved_scope'] = '历史快照；当前缺口以current_unresolved为准，当前裁定以current_rules为准'
    result['current_source_hashes'] = current['source_hashes']
    reports = result.get('player_reports', []) or result.get('mechanism', {}).get('player_reports', [])
    if result.get('status') in ('player_reported', 'owner_reported') and reports and all(verification_policy.report_authority(p)=='official_report' for p in reports):
        result['provenance_status'] = result['status']
        result['status'] = 'official_report'
        result['accepted_as_official_report'] = True
    return result

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('command',choices=['build','verify','audit','card','mechanism','interaction','unit','semantics']);p.add_argument('key',nargs='?');a=p.parse_args()
    if a.command=='build': build()
    elif a.command=='verify': verify()
    else:
        result=query(a.command,a.key); print(json.dumps(result,ensure_ascii=False,indent=2))
        if result.get('status') in ('unknown','player_reported'):sys.exit(2)
