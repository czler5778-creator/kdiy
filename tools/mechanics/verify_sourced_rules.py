"""ITEM-0017 increment: bind already-archived user/client definitions to mechanisms.

Re-runnable checks only. Quoted anchors must exist in the archived file whose SHA256
the library records, the official source count stays separate from user-supplied
evidence, and no boundary text claims client execution or v218 synchronization.
"""
import hashlib
import json
import sys
from datetime import datetime, timezone
import domain
from library import ROOT, ART, LIB, SEM, construct, digest, load, query, source_path, write
P=domain.PINS

SESSION = 'codex-item0017-sourced-rules'
NEXT = {
 'U001': '“指令→已激活反制检查→触发并弃置”已证实；下一步核实两个反制同时满足条件、反制与部署触发/摧毁触发的相对顺序，保存版本化动作和逐事件预期',
 'U002': '伏击“每轮首次被攻击先造成伤害、本轮用过则按普通攻击结算”、冲击“攻击单位后移除”已有官方/客户端条文；下一步核实伏击与冲击同时存在时谁先、再授予冲击、同时致死与连锁终局',
 'U003': '空牌库递增有官方来源、士气伤害不可减少或转移有客户端词条；下一步核实羁绊与空牌库是否共用计数、额外抽牌递增时点及计数器重置，保存连续伤害序列',
 'U004': '老兵花费攻防重置及清除既有伤害按词条定义已采用，不再作为待用户确认问题；下一步核实钳击、行动计数和光环继承，并补版本化客户端对照',
 'U005': '抑制最大防御力/行动费重置与隐蔽未揭示行动费1已入主库；下一步核实普通复制、光环、对象身份与触发先后，补版本化执行证据，不重复问PLAYER-014场景',
 'U006': '满手自动弃牌已有官方条目；下一步核实小候选池是否重复、随机权重及满支援线的失败/改投行为，保存边界案例',
 'U007': '五兵种约束矩阵已按官方/客户端条文建立并绑定218类型计数，资源项已入主库；下一步补齐初始总部防御的一手来源与回合/终局流程，并记录反击矩阵剩余例外',
 'U008': '依ITEM-0021语义模型在ITEM-0022逐卡逐子句核实；93英文缺失不得视为无能力',
 'U009': '官网旧how-to-play“operate twice”与专门帮助/客户端词条“攻击两次”并存；下一步核实是否允许第二次操作改为移动，并保存冲突来源',
 'U010': '官方已明确步兵“移动或攻击”、坦克“先移动再攻击”、闪击仅部署回合一次；下一步核对非闪击单位等待回合与重复授予闪击，保存版本化案例',
 'U011': '指令与已激活反制的检查顺序已由官网与帮助条目证实；下一步核实两个反制同时满足条件、反制与部署/摧毁触发的排序',
 'U012': '总部初始防御20与双方同时归零判负仍只有玩家报告；下一步从官方/客户端条文或具名对局记录核实，并保存总部防御上限与胜利判定',
 'U013': '已准备逐条客户端对照所需字段（版本、初始状态、动作、逐事件结果）；当前无客户端且外网抓取不可用，下一步在可获得客户端或网络的环境执行并保存轨迹',
}


CURRENT_NEXT_ACTION = 'Codex复用已归档报告中与本条场景直接匹配的结论，不重复询问；未被来源覆盖的边界明确列出，继续可执行实现与本地验证；不等待客户端。'
# The previous table is retained as historical context; current routing follows the owner's scope decision.
from current_rules import next_actions
NEXT = next_actions()

def selected_sources(library, mechanisms):
    keys, seen = [], set()
    for mid in mechanisms:
        rule = library['mechanisms'].get(mid)
        if not rule:
            continue
        for e in rule['evidence']:
            key = e.get('source')
            if key and key not in seen:
                seen.add(key)
                keys.append(key)
    return keys


def run(record=False):
    rebuilt = construct()
    assert rebuilt == load(), 'JSON differs from reproducible build'
    library = load()
    counts = library['counts']
    assert counts['cards'] == P['cards'] and counts['relations'] == P['relations'] and not library['unresolved_relations']
    assert counts['source_documents'] == P['source_documents'] and counts['sources_captured'] == P['source_documents']
    assert counts['mechanisms'] == P['mechanisms'] and counts['documented_rules'] == P['mechanism_status.documented']
    assert counts['partial_rules'] == P['mechanism_status.partial'] and counts['text_only_rules'] == P['mechanism_status.card_text_only']
    assert counts['bindings'] == P['bindings'] and counts['documented_partial_interactions'] == 3
    assert library['complete_combat_semantics'] is False and library['game_version'] == P['game_version']  # 219 迁移：按版本锚点判定

    # per-card clause semantics build (ITEM-0017-b, aligned with the ITEM-0022 DSL facets)
    from library import semantics_latest
    sem_sha, sem = semantics_latest()
    assert sem_sha == P['semantics_sha'], sem_sha
    assert sem['cards'] == P['cards'] and sem['cards_with_effect_text'] == P['cards_with_effect_text']
    assert sem['cards_without_effect_text'] == domain.facts()['cards_without_effect_text']
    assert sem['clauses'] == P['clauses'] and sem['clauses_unknown_en'] == P['clauses_unknown_en'] \
        and sem['clauses_unknown_zh'] == P['clauses_unknown_zh']
    assert sem['clauses_parsed_en'] + sem['clauses_parsed_zh'] == sem['clauses']
    assert sem['cards_numbers_disagree'] == P['cards_numbers_disagree']
    assert sem['cards_keywords_disagree'] == P['cards_keywords_disagree'] and sem['cards_negation_disagree'] == P['cards_negation_disagree']
    # every flagged cross-language difference must already carry a decided cause (no human triage residue)
    import json as _json, pathlib as _pathlib
    _sheet = _json.loads((SEM /
                          f'difference-review-sheet-{sem_sha}.json').read_text(encoding='utf-8'))
    assert _sheet['residual_unknown'] == 0 and 'needs_human' not in _sheet['verdict_counts']
    assert sem['axes_clause_counts']['high_operation'] > 0 and sem['axes_clause_counts']['veteran'] > 0
    # 1. Quoted anchors resolve against the archived bytes of the cited file.
    anchors = 0
    for rule in library['mechanisms'].values():
        for e in rule['evidence']:
            if 'source' not in e:
                continue
            source = library['sources'][e['source']]
            path = source_path(source)
            assert hashlib.sha256(path.read_bytes()).hexdigest() == source['sha256'], e
            assert e['anchor'].lower() in path.read_text(encoding='utf-8').lower(), (rule['id'], e)
            anchors += 1
    # 2. User/client evidence stays explicitly non-official and unsynchronized.
    authorities = {k: v['authority'] for k, v in library['sources'].items()}
    official = [k for k, a in authorities.items() if a == 'official_public_document_snapshot']
    user = [k for k, a in authorities.items() if a == 'user_supplied_rule_document']
    client = [k for k, a in authorities.items() if a == 'user_supplied_client_encyclopedia']
    assert len(official) == P['official_sources'] and user == ['user-rule-document-2026-10-04'] \
        and client == ['client-encyclopedia-2026-10-04']
    players = [k for k, a in authorities.items() if a == 'player_report']
    assert players == ['player-reports']
    for key in user + client + players:
        assert library['sources'][key]['version_218_sync_verified'] is False
    # 2b. Archived official help clauses that the catalog previously left open.
    blitz = query('mechanism', 'blitz_deploy_mode')
    assert blitz['status'] == 'documented'
    assert 'move and attack' in blitz['mechanism']['statement'] or '先移动再攻击' in blitz['mechanism']['statement']
    assert library['sources']['support-360026414011']['authority'] == 'official_public_document_snapshot'
    assert query('interaction', 'order+countermeasure')['status'] == 'documented'
    assert query('mechanism', 'hq_defense_report')['status'] == 'official_report'
    assert query('mechanism', 'hq_defense_report')['evidence'][0]['source'] == 'player-reports'
    assert query('mechanism', 'frontline_control')['status'] == 'documented'
    assert query('mechanism', 'countermeasure_deploy_refund')['status'] == 'documented'
    assert query('mechanism', 'order_delay')['status'] == 'documented'
    # 2d. Round-2 captures (official help center API through the OS HTTP stack).
    for mid in ('draw_out_of_turn', 'countermeasure_lock', 'deployment_suppression', 'surrender', 'deck_composition', 'start_hand'):
        assert query('mechanism', mid)['status'] == 'documented', mid
    assert 'no countermeasures will trigger' in query('mechanism', 'countermeasure_lock')['mechanism']['evidence'][0]['anchor']
    assert 'no deployment effects will trigger' in query('mechanism', 'deployment_suppression')['mechanism']['evidence'][0]['anchor']
    assert library['sources']['support-900001547843']['url'].endswith('Drawing-cards-out-of-turn')
    assert 'headquarter can be guarded' in library['mechanisms']['guard']['evidence'][0]['anchor']
    assert library['sources']['support-360026757171']['authority'] == 'official_public_document_snapshot'
    assert query('mechanism', 'hq_defense_report')['status'] == 'official_report'
    # Official help center has no HQ starting-defense clause: the search is archived, not assumed.
    assert (ART / 'sources/round2/search-initial-en.json').exists()
    assert (ART / 'sources/round2/search-hq-en.json').exists()
    # 2c. Unit constraint matrix is bound to official type counts, never to semantics.
    assert library['unit_type_counts'] == {
        name: P['unit_type.' + name]
        for name in ('artillery', 'bomber', 'countermeasure', 'fighter', 'infantry',
                     'order', 'tank')}  # 219 迁移：按版本锚点，不再写死 636
    assert len(library['units']) == 5
    assert all(u['official_type'] and u['card_count'] > 0 and not u['semantic_verified'] for u in library['units'].values())
    assert query('unit', 'bomber')['official_type_counts'] == {'bomber': P['unit_type.bomber']}
    assert query('unit', 'navy')['reason'] == 'UNKNOWN_UNIT_TYPE'
    assert query('unit')['complete_battle_matrix'] is False
    # 3. The resource mechanic now carries an official statement plus both user sources.
    kredits = query('mechanism', 'kredits')
    assert kredits['status'] == 'documented'
    sources = {e['source'] for e in kredits['evidence']}
    assert sources == {'vocabulary', 'client-encyclopedia-2026-10-04', 'user-rule-document-2026-10-04'}, sources
    vocabulary = next(e for e in kredits['evidence'] if e['source'] == 'vocabulary')
    assert vocabulary['url'] == 'https://decks.kards.com/vocabulary'
    assert 'natural 12 Kredit maximum' in library['sources']['vocabulary']['text']
    assert '12为自然上限、24为槽位硬上限' in kredits['mechanism']['limits']
    assert query('mechanism', 'morale_damage')['status'] == 'partial'
    assert query('mechanism', 'battlelines')['status'] == 'card_text_only'
    assert query('mechanism', 'battlelines')['client_evidence']
    assert query('mechanism', 'excess_damage')['status'] == 'partial'
    assert query('interaction', 'kredits+fatigue')['status'] == 'unknown'
    assert [e['id'] for e in query('mechanism', 'control')['client_evidence']] == ['CLIENT-control']
    assert [e['id'] for e in query('mechanism', 'hq')['client_evidence']] == ['CLIENT-hq']
    assert [e['id'] for e in query('mechanism', 'pincer')['client_evidence']] == ['CLIENT-pincer']
    assert query('mechanism', 'deck')['status'] == 'client_documented_partial'
    documented = [r['id'] for r in library['mechanisms'].values() if r.get('client_evidence')]
    assert len(documented) == 45, documented
    user_bound = [r['id'] for r in library['mechanisms'].values() if r.get('user_document_evidence')]
    assert len(user_bound) == 28, user_bound
    # 4. The unresolved register keeps the named core gaps, with resolved scopes narrowed.
    assert [u['id'] for u in library['unresolved']] == ['U%03d' % i for i in range(1, 14)]
    assert len(library['unresolved']) == P['gaps']
    assert all(g['id'] in NEXT for g in library['unresolved'])
    resource_gap = next(u for u in library['unresolved'] if u['id'] == 'U007')
    assert '硬上限24' in resource_gap['reason'] and '初始总部防御' in resource_gap['reason']
    assert next(u for u in library['unresolved'] if u['id'] == 'U009')['reason'].count('客户端词条') == 1
    # 5. Gap audit is regenerated from the library revision, not hand-edited.
    audit_path = ART / 'item0017-gap-audit.json'
    audit = json.loads(audit_path.read_text(encoding='utf-8'))
    by_id = {g['id']: g for g in audit['gaps']}
    for gap in library['unresolved']:
        row = by_id.get(gap['id'])
        if row is None:
            # A newly registered gap starts with no source review; this script never claims one.
            row = dict(id=gap['id'], player_report_ids=[])
            audit['gaps'].append(row)
            by_id[gap['id']] = row
        row['topic'] = gap['topic']
        row['reason'] = gap['reason']
        row['mechanisms'] = gap['mechanisms']
        row['status'] = 'unresolved'
        reviewed = selected_sources(library, gap['mechanisms'])
        row['reviewed_saved_sources'] = [dict(id=k, url=library['sources'][k]['url'],
            sha256=library['sources'][k]['sha256']) for k in reviewed]
        row['scope'] = ('These documents support only local statements; review did not establish a complete current mechanism contract. '
            'Not proof that no official answer exists.') if reviewed else 'No saved-source review recorded yet; gap registered from the mechanism library.'
    audit['gaps'] = [by_id['U%03d' % i] for i in range(1, len(library['unresolved']) + 1)]
    u007 = by_id['U007']
    u007['continuation_note'] = ('2026-10-04增量：资源项（每回合+1至12、回合开始调整至槽数、槽位硬上限24）已由用户词条文档与客户端百科记录并进入主库；'
        '初始总部防御、五兵种完整移动/反击矩阵及回合/终局流程仍未决。')
    u003 = by_id['U003']
    u003['continuation_note'] = ('2026-10-04增量：空牌库递增收官方来源与客户端“不可减少或转移”定义；羁绊与空牌库是否共用计数器仍未决；'
        '“羁绊造成士气伤害”属官方命名口径，不加推测。')
    audit['library_version'] = library['library_version']
    audit['counts'] = {k: counts[k] for k in ('mechanisms', 'documented_rules', 'partial_rules', 'text_only_rules', 'source_documents')}
    audit['sourced_rules_increment'] = dict(date='2026-10-04', entry='tools/mechanics/verify_sourced_rules.py',
        added={'morale_damage': 'partial', 'excess_damage': 'partial', 'battlelines': 'card_text_only'},
        promoted={'kredits': 'text_only->documented (official vocabulary source plus user/client records)'},
        anchors_checked=anchors, client_bound_mechanisms=len(documented),
        note='User-supplied definitions are quoted through their own file hash; no client execution or v218 synchronization is claimed.')
    write(audit_path, audit)
    # 6. Machine-readable index stays in sync with the mechanism table.
    index_text = (ROOT / 'data/mechanics/机制索引.md').read_text(encoding='utf-8')
    assert index_text.count('\n| ') >= 72
    for mid in ('morale_damage', 'kredits', 'battlelines'):
        assert '| ' + mid + ' |' in index_text
    report = dict(item='ITEM-0017', result='PARTIAL', passed=2, total=3,
        verified_at=datetime.now(timezone.utc).isoformat(), library_version=library['library_version'],
        acceptance=dict(one='fail', two='pass', three='pass'),
        scope='Bind already-archived user-supplied definitions to mechanisms; re-runnable anchor, hash, status and register checks only.',
        counts=counts, anchors_checked=anchors, official_sources=len(official), user_sources=user, client_sources=client,
        client_bound_mechanisms=len(documented), user_bound_mechanisms=len(user_bound),
        new_mechanisms=['morale_damage', 'excess_damage', 'battlelines'],
        promoted=['kredits'],
        clauses_landed=['blitz_deploy_mode', 'frontline_control', 'hq_ceiling', 'countermeasure_deploy_refund', 'order_delay',
            'hq_defense_report', 'units_taxonomy', 'order+countermeasure', 'ambush_refresh',
            'draw_out_of_turn', 'countermeasure_lock', 'deployment_suppression', 'surrender', 'deck_composition', 'start_hand'],
        capture_rounds={'round1_help_articles': 22, 'round2_help_articles': 56,
            'canonical_help_source': 'artifacts/mechanics/sources/support-articles-v2.json',
            'round2_pages': ['how-to-play', 'kards-resources', 'kards-faq'],
            'fetch_route': 'OS HTTP stack (Invoke-WebRequest) after web_fetch could not reach kards.com'},
        unit_type_counts=library['unit_type_counts'],
        unresolved=[u['id'] for u in library['unresolved']],
        owner_answers=[dict(id='PLAYER-015', topic='同时被消灭的亡计同时生效且生效时不算离场'),
            dict(id='PLAYER-016', topic='同时致死两者互不影响'), dict(id='PLAYER-017', topic='被攻击会反击；轰炸机/炮兵攻击炮兵时不反击；反击触发受伤类效果'),
            dict(id='PLAYER-018', topic='复制为白板（自身效果保留）'), dict(id='PLAYER-019', topic='总部初始防御20'),
            dict(id='PLAYER-020', topic='双方总部同时归零时当前回合方输'), dict(id='PLAYER-021', topic='所有数值上限99'),
            dict(id='PLAYER-027', topic='两个反制被同一事件同时满足时按激活顺序触发'),
            dict(id='PLAYER-028', topic='冲击可以无视伏击'), dict(id='PLAYER-029', topic='亡计同时结算'),
            dict(id='PLAYER-030', topic='非同时归零时谁归零谁输'),
            dict(id='PLAYER-031', topic='部署事件内顺序：针对部署的反制→部署效果→其他反制（不推广到摧毁触发）')],
        owner_answers_evidence_level='official_report_by_owner; client_reverification_not_required; original provenance preserved',
        not_verified=['complete source-backed timing semantics',
            'v218 synchronization of user sources', 'complete timing queue',
            'endgame tie possibility and check timing (owner answered who loses, not whether a draw exists)',
            'countermeasure vs destruction/Death-effect ordering (the deployment half is owner-reported only, never extrapolated)',
            'per-card effect semantics', 'unreported semantic boundaries only; owner reports already accepted as official'],
        formal_gates=domain.gate_summary(), recorded=record,
        # forward slashes only: a recorded key must be a stable repo-relative path, not a Windows one
        hashes={str(p.relative_to(ROOT)).replace('\\','/'): digest(p) for p in [ROOT / 'tools/mechanics/catalog.py',
            ROOT / 'tools/mechanics/sources.py', ROOT / 'tools/mechanics/library.py',
            ROOT / 'tools/mechanics/test_library.py', ROOT / 'tools/mechanics/verify_sourced_rules.py',
            LIB, ROOT / 'data/mechanics/机制索引.md', ROOT / 'artifacts/mechanics/item0017-gap-audit.json']})
    import current_rules
    report['current_knowledge']=current_rules.verify()
    if record:
        current_rules.record_verdict(SESSION)
    write(ART / 'sourced-rules-verification.json', report)
    print(json.dumps({k: v for k, v in report.items() if k not in ('hashes', 'counts')}, ensure_ascii=False))


if __name__ == '__main__':
    run('--record' in sys.argv)
