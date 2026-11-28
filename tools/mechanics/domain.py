"""Single source of truth for every derived fact this module asserts, and for the pins that freeze them.

Two different things were being mixed together, which is why one owner sentence forced edits in eight
files:

  * INVARIANTS -- relationships that must hold no matter what the data says
    (parsed + unknown == clauses; answered + open == sub-items; source kinds sum to boundaries).
    These are *computed* and asserted as relationships. They never need editing.

  * PINS -- a deliberate freeze of a value at a moment, used to detect silent drift
    (cards == 1646). A pin is not a derivation: if it were read back from the same artifact it would
    compare the artifact with itself and detect nothing. Pins must therefore live in exactly ONE file --
    here -- so that a legitimate change is a single visible edit, and an illegitimate one fails loudly.

Everything else (verifiers, builders, renderers, tests) imports from this module instead of repeating a
literal. `fact_guard.py` enforces that mechanically.

Run: python -X utf8 tools/mechanics/domain.py            # show live facts, pins and any drift
"""
import json, pathlib, sys

ROOT = pathlib.Path('.')
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / 'provenance'))
import layout as _layout  # 版本派生路径唯一来源（换数据后按版本解析，不再写死 v218）
SEM = _layout.semantics_dir().relative_to(_layout.ROOT)
ART = ROOT / 'artifacts/mechanics'
LIB = _layout.library_path().relative_to(_layout.ROOT)
REPORTS = ROOT / 'data/mechanics/player-reports.json'
TRACE = ART / 'trace-scenarios.json'
CONTRACTS = ART / 'timing-contracts.json'
CLIENT_VERSION_MANIFEST = ART / 'client-version-2026-10-04/manifest.json'
HELP_ARTICLES = ART / 'sources/support-articles-v2.json'
SOURCED = ART / 'sourced-rules-verification.json'
U008_LEDGER = ART / 'u008-per-card-ledger.json'

# ------------------------------------------------------------------ PINS
# The only place in the repository where a frozen value may be written as a literal.
# Each pin names what it guards. Updating one is a deliberate act recorded with the reason.
# 版本切换：锚点按版本登记（PINS_BY_VERSION）。新版本未登记时，先用上一版锚点起步，
# `pin_drift()` 会把每个与事实不符的项全部报出来 ⇒ 必须逐项核对后登记（不允许静默沿用）。
PINS_218 = {
 'cards': 1646,
 'cards_with_effect_text': 1553,
 'clauses': 3923,
 'clauses_parsed_en': 1962,
 'clauses_parsed_zh': 1961,
 'clauses_unknown_en': 0,
 'clauses_unknown_zh': 0,
 'cards_numbers_disagree': 25,
 'cards_keywords_disagree': 39,
 'cards_negation_disagree': 19,
 'cards_cross_language_agree': 1489,
 'mechanisms': 92,
 'mechanism_status.documented': 40,
 'mechanism_status.partial': 12,
 'mechanism_status.card_text_only': 34,
 'mechanism_status.player_reported': 4,
 'mechanism_status.owner_reported': 2,
 'bindings': 6860,
 'relations': 391,
 'source_documents': 83,
 'official_sources': 76,
 'source_authority.official_public_document_snapshot': 76,
 'source_authority.archived_official_text_compilation': 1,
 'source_authority.official_online_api_pool': 3,
 'source_authority.user_supplied_rule_document': 1,
 'source_authority.user_supplied_client_encyclopedia': 1,
 'source_authority.player_report': 1,
 'player_report_sources': 1,
 'unit_type.infantry': 527,
 'unit_type.tank': 139,
 'unit_type.fighter': 141,
 'unit_type.bomber': 95,
 'unit_type.artillery': 57,
 'unit_type.order': 636,
 'unit_type.countermeasure': 51,
 'sources_captured': 83,
 'sources_not_found': 0,
 'documented_partial_interactions': 3,
 'help_articles': 56,
 'help_articles_declared_count': 56,
 'help_articles_merged_from': 2,
 'anchors_checked': 90,
 'clauses_landed': 15,
 'user_sources': 1,
 'client_sources': 1,
 'new_mechanisms': 3,
 'promoted': 1,
 'u008_cards': 1646,
 'u008_missing_english_effect': 93,
 'combat_semantics_complete': False,
 'game_version': 218,
 'gaps': 13,
 'answered_subitems': 36,
 'open_subitems': 22,
  'player_reports': 76,
 'trace_scenarios': 16,
 'timing_boundaries': 19,
 'timing_source_kind.official_report': 2,
 'timing_source_kind.rule_source_pending': 17,
 'timing_resolved': 0,
 'semantics_sha': '9d40dbc1c913',
 'client_version': '1.60.27292',
}

PINS_219 = dict(PINS_218)
PINS_219.update({
    'game_version': 219,
    'bindings': 6864,              # 轮 419：派生 219（6 条 en-EN 修订）重建后 bindings 6861→6864
    'semantics_sha': '25b41e03633e',
    # 轮 419：语义层文本来源换成派生 219（EN 含 6 条按官方公告落定的修订句）⇒ 子句与跨语言计数变化：
    # 子句 3923→3925、EN 可解析 1962→1964、关键词不一致 39→42、跨语言一致 1489→1486（unknown 仍为 0）
    'clauses': 3925,
    'clauses_parsed_en': 1964,
    'cards_keywords_disagree': 42,
    'cards_cross_language_agree': 1486,
    'unit_type.order': 637,        # 219：tactical_retreat 反制→指令
    'unit_type.countermeasure': 50,
    # 轮 423：所有者答复 PLAYER-077（支援线满了无法下单位）入库并重建机制库/时序契约 ⇒
    # 报告 76→77、时序边界 19→20（TB-13 转为 regression，新增 TB-20 承接效果侧）、official_report 2→3
    # 轮 423 第二批所有者答复：PLAYER-078（炮兵可上前线/被攻击可反击/轰炸机可打地面与总部）、
    # PLAYER-079（没有回放功能）⇒ 报告 77→79、边界 20→22（TB-15/TB-18 转 regression，新增 TB-21/TB-22）、
    # official_report 3→5、rule_source_pending 17→16、no_source 0→1
    # 轮 423 第三批：PLAYER-080 补齐 5×5 反击矩阵 ⇒ 报告 79→80、边界 22→23
    # （TB-21 转 regression，新增 TB-23 承接关键词特例）、official_report 5→6
    # PLAYER-081（2026-10-27：闪击在“加入”时也生效，不只部署）⇒ 报告 80→81
    # 轮 423：PLAYER-082（加入方式界定）⇒ 报告 81→82、机制 92→93（enter_battlefield）、
    # 已回答子项 36→37（U010 加入方式条）、owner_reported 机制 2→3
    'player_reports': 89,
    'mechanisms': 93,
    'answered_subitems': 47,   # 轮 423：U001/U007/U010/U011/U012 各补 1 条已答结论
    'open_subitems': 19,       # 轮 423：U006/U007/U012 已答子项移入 answered；U013 作为历史快照保留 1 条并由 current view 关闭
    'mechanism_status.owner_reported': 3,
    'timing_boundaries': 23,
    'timing_source_kind.official_report': 9,
    'timing_source_kind.rule_source_pending': 14,
})

PINS_BY_VERSION = {218: PINS_218, 219: PINS_219}
PIN_VERSION = _layout.game_version()
PINS_IS_FROZEN = PIN_VERSION in PINS_BY_VERSION
if PINS_IS_FROZEN:
    PINS = PINS_BY_VERSION[PIN_VERSION]
else:
    # 该版本还没有冻结锚点：按上一版起步（不许静默当正确——pin_drift 会逐项报出差异）
    PINS = dict(PINS_218)
    PINS['game_version'] = PIN_VERSION

PINS_NOTE = {
 'semantics_sha': 'content hash of data/mechanics/card-semantics-v218; a new build changes this line only',
 'timing_resolved': 'must stay 0 while no timing boundary has an official clause -- a non-zero value means '
                    'an owner reply was silently promoted to a rule',
 'clauses_unknown_en': 'clause extractor coverage; 0 means every official clause carries at least one label',
 'clauses_unknown_zh': 'clause extractor coverage; 0 means every official clause carries at least one label',
}


# ------------------------------------------------------------------ live facts
def library():
    return json.loads(LIB.read_text(encoding='utf-8'))


def semantics_sha():
    return (SEM / 'LATEST').read_text(encoding='utf-8').strip()


def semantics():
    return json.loads((SEM / f'summary-{semantics_sha()}.json').read_text(encoding='utf-8'))


def trace():
    return json.loads(TRACE.read_text(encoding='utf-8'))


def contracts():
    return json.loads(CONTRACTS.read_text(encoding='utf-8'))


def player_reports():
    return json.loads(REPORTS.read_text(encoding='utf-8'))['reports']


def client_version():
    return json.loads(CLIENT_VERSION_MANIFEST.read_text(encoding='utf-8'))['client_version']


def _json(path, default=None):
    try:
        return json.loads(path.read_text(encoding='utf-8'))
    except (OSError, json.JSONDecodeError):
        return default


def facts():
    """Every derived fact, read from its authoritative artifact. No literals."""
    lib, sem, tr, ct = library(), semantics(), trace(), contracts()
    c = lib['counts']
    boundaries = ct['boundaries']
    kinds = {}
    for b in boundaries:
        kinds[b['source_kind']] = kinds.get(b['source_kind'], 0) + 1
    statuses = {}
    for m in lib['mechanisms'].values():
        statuses[m['status']] = statuses.get(m['status'], 0) + 1
    authorities = {}
    for d in lib['sources'].values():
        a = str(d.get('authority') or 'unknown')
        authorities[a] = authorities.get(a, 0) + 1
    official = authorities.get('official_public_document_snapshot', 0)
    help_doc = _json(HELP_ARTICLES) or {}
    help_articles = help_doc.get('articles') or []
    sourced = _json(SOURCED) or {}
    u008 = _json(U008_LEDGER) or {}
    units = lib.get('unit_type_counts') or {}
    counts = lib.get('counts') or {}
    return {
        'cards': c['cards'],
        'cards_with_effect_text': sem['cards_with_effect_text'],
        'cards_without_effect_text': c['cards'] - sem['cards_with_effect_text'],
        'clauses': sem['clauses'],
        'clauses_parsed_en': sem['clauses_parsed_en'],
        'clauses_parsed_zh': sem['clauses_parsed_zh'],
        'clauses_unknown_en': sem['clauses_unknown_en'],
        'clauses_unknown_zh': sem['clauses_unknown_zh'],
        'cards_numbers_disagree': sem['cards_numbers_disagree'],
        'cards_keywords_disagree': sem['cards_keywords_disagree'],
        'cards_negation_disagree': sem['cards_negation_disagree'],
        'cards_cross_language_agree': sem['cards_cross_language_agree'],
        'mechanisms': c['mechanisms'],
        'mechanism_status.documented': statuses.get('documented', 0),
        'mechanism_status.partial': statuses.get('partial', 0),
        'mechanism_status.card_text_only': statuses.get('card_text_only', 0),
        'mechanism_status.player_reported': statuses.get('player_reported', 0),
        'mechanism_status.owner_reported': statuses.get('owner_reported', 0),
        'bindings': c['bindings'],
        'relations': c['relations'],
        'source_documents': c['source_documents'],
        # `official_sources` keeps the meaning it already had in recorded evidence: the official public
        # document snapshots. The other official-derived buckets are exposed separately so that widening
        # the definition later cannot silently change this number.
        'official_sources': official,
        **{'source_authority.' + k: v for k, v in authorities.items()},
        'player_report_sources': authorities.get('player_report', 0),
        'gaps': len(lib['unresolved']),
        'answered_subitems': sum(len(u.get('answered') or []) for u in lib['unresolved']),
        'open_subitems': sum(len(u.get('open_items') or []) for u in lib['unresolved']),
        'player_reports': len(player_reports()),
        'trace_scenarios': len(tr['scenarios']),
        'timing_boundaries': len(boundaries),
        **{'timing_source_kind.' + k: v for k, v in kinds.items()},
        'timing_resolved': sum(1 for b in boundaries if b['resolved']),
        'timing_open_subitems_covered': sum(len(v) for v in ct['coverage'].values()),
        'semantics_sha': semantics_sha(),
        'client_version': client_version(),
        # --- everything below was previously restated by hand in verifiers, docs or registry prose ---
        **{'unit_type.' + k: v for k, v in sorted(units.items())},
        'sources_captured': counts.get('sources_captured'),
        'sources_not_found': counts.get('sources_not_found'),
        'documented_partial_interactions': counts.get('documented_partial_interactions'),
        'help_articles': len(help_articles),
        'help_articles_declared_count': help_doc.get('count'),
        'help_articles_merged_from': len(help_doc.get('merged_from') or []),
        'anchors_checked': sourced.get('anchors_checked'),
        'clauses_landed': len(sourced.get('clauses_landed') or []),
        'user_sources': len(sourced.get('user_sources') or []),
        'client_sources': len(sourced.get('client_sources') or []),
        'new_mechanisms': len(sourced.get('new_mechanisms') or []),
        'promoted': len(sourced.get('promoted') or []),
        'u008_cards': u008.get('cards'),
        'u008_missing_english_effect': u008.get('missing_english_effect'),
        'combat_semantics_complete': bool(lib.get('complete_combat_semantics')),
        'game_version': lib.get('game_version'),
    }


# ------------------------------------------------------------------ invariants
def invariant_failures():
    """Relationships that must hold regardless of the values. These are never 'updated'."""
    bad = []
    lib, sem, ct, tr = library(), semantics(), contracts(), trace()
    f = facts()

    if f['cards_with_effect_text'] + f['cards_without_effect_text'] != f['cards']:
        bad.append('effect-text split does not reconstruct the card count')
    if sem['clauses_parsed_en'] + sem['clauses_parsed_zh'] + sem['clauses_unknown_en'] + sem['clauses_unknown_zh'] != sem['clauses']:
        bad.append('parsed + unknown does not reconstruct the clause count')
    if f['mechanism_status.documented'] + f['mechanism_status.partial'] + f['mechanism_status.card_text_only'] + \
       f['mechanism_status.player_reported'] + f['mechanism_status.owner_reported'] != f['mechanisms']:
        bad.append('mechanism status counts do not reconstruct the mechanism count')
    if sum(len(u.get('answered') or []) for u in lib['unresolved']) + \
       sum(len(u.get('open_items') or []) for u in lib['unresolved']) == 0:
        bad.append('gap ledger is empty on both ends')
    authority_total = sum(v for k, v in f.items() if k.startswith('source_authority.'))
    if authority_total != f['source_documents']:
        bad.append('source authority buckets (%d) do not reconstruct the source count (%d)'
                   % (authority_total, f['source_documents']))
    if f['help_articles'] != f['help_articles_declared_count']:
        bad.append('help-article list length (%s) disagrees with the capture file\'s own count (%s)'
                   % (f['help_articles'], f['help_articles_declared_count']))
    if f['sources_captured'] + f['sources_not_found'] != f['source_documents']:
        bad.append('captured + not_found does not reconstruct the source count')
    if f['u008_cards'] != f['cards']:
        bad.append('the per-card ledger covers %s cards but the library has %s' % (f['u008_cards'], f['cards']))
    for u in lib['unresolved']:
        if not u.get('open_items'):
            bad.append('%s is listed as a gap but has no open sub-item -- a closed gap must leave the ledger' % u['id'])
        if not u.get('answered'):
            bad.append('%s has no recorded answer' % u['id'])
    covered = sum(len(v) for v in ct['coverage'].values())
    expected_covered = f['open_subitems'] - sum(
        len(u.get('open_items') or []) for u in lib['unresolved'] if u['id'] in ct['non_timing_gaps'])
    if covered != expected_covered:
        bad.append('timing coverage %d does not match the open sub-items outside the non-timing gaps (%d)'
                   % (covered, expected_covered))
    for gap, items in ct['coverage'].items():
        for item, owners in items.items():
            ids = {b['id'] for b in ct['boundaries']}
            for o in owners:
                if o not in ids:
                    bad.append('coverage names unknown boundary %s' % o)
    for b in ct['boundaries']:
        if (b['source_kind'] == 'official_clause') != (b['resolved'] is True):
            bad.append('%s: resolved must be true exactly for official_clause' % b['id'])
        if b.get('officially_verified') is not False:
            bad.append('%s: officially_verified must stay false' % b['id'])
        if b.get('owner_answered'):
            if b['role'] != 'regression':
                bad.append('%s: an owner-answered row must be role=regression' % b['id'])
            if not b.get('unstated'):
                bad.append('%s: an owner-answered row must declare what the reply leaves unstated' % b['id'])
    ids = [b['id'] for b in ct['boundaries']]
    if len(ids) != len(set(ids)):
        bad.append('duplicate timing boundary id')
    scenario_ids = [s['id'] for s in tr['scenarios']]
    if len(scenario_ids) != len(set(scenario_ids)):
        bad.append('duplicate trace scenario id')
    if tr['client_version'] != client_version():
        bad.append('trace client_version disagrees with the recorded client manifest')
    if ct['client_version'] != client_version():
        bad.append('contract client_version disagrees with the recorded client manifest')
    for r in player_reports():
        if r.get('officially_verified') is not False:
            bad.append('%s: an owner report must never be officially_verified' % r['id'])
    return bad


def pin_drift():
    """Live facts that disagree with PINS. A non-empty result is either a real change to pin, or a bug."""
    live = facts()
    out = []
    for name, pinned in sorted(PINS.items()):
        if name not in live:
            out.append(dict(fact=name, pinned=pinned, live=None, why='pin has no live source'))
            continue
        if live[name] != pinned:
            out.append(dict(fact=name, pinned=pinned, live=live[name],
                            why=PINS_NOTE.get(name, '')))
    return out


def gate_summary():
    """Rendered gate record, so no verifier has to claim 'formal gates not configured' by hand."""
    g = _json(ART / 'gates.json')
    if not g:
        return '未执行'
    return '%d个门禁：%d通过%s' % (g.get('gates'), g.get('passed'),
                                  ('（失败：' + ','.join(g.get('failed') or []) + '）') if g.get('failed') else '')


def summary():
    return dict(facts=facts(), invariants_ok=not invariant_failures(),
                invariant_failures=invariant_failures(), pin_drift=pin_drift(),
                pins=len(PINS), pins_note=PINS_NOTE, gates=gate_summary())


if __name__ == '__main__':
    s = summary()
    print(json.dumps(dict(facts=s['facts'], invariants_ok=s['invariants_ok'],
                          invariant_failures=s['invariant_failures'],
                          pin_drift=s['pin_drift'], pins=s['pins']), ensure_ascii=False, indent=1))
    sys.exit(0 if s['invariants_ok'] and not s['pin_drift'] else 1)
