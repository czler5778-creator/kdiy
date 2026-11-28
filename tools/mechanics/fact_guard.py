"""Guard against restating a derived fact as a literal in authored code.

Why this exists: one owner sentence changed the gap breakdown and the same numbers were written in
eight files, so a single fact cost eight hand edits -- and one of them was silently wrong. domain.py is
now the only place a frozen value may appear; this guard keeps it that way mechanically instead of
relying on anyone remembering.

Detection is deliberately narrow so it stays trustworthy:
  * only `tools/**/*.py` (docs are dated log entries; artifacts/ is the historical record and must keep
    the value of the moment -- neither is rewritten by this guard)
  * only assertion-shaped lines (`assert`, `assertEqual`, ...)
  * only when the pinned literal also sits next to that fact's own keyword on the same line

A hit means: read the value from domain.PINS / domain.facts() instead, or add an EXCEPTIONS entry saying
why the literal is genuinely local.

Run: python -X utf8 tools/mechanics/fact_guard.py [--json]
"""
import argparse, json, pathlib, re, sys

ROOT = pathlib.Path('.')
sys.path.insert(0, str(ROOT / 'tools/mechanics'))
import domain

SCAN_ROOTS = ['tools']
SKIP_PARTS = {'__pycache__', 'versions', 'node_modules'}

# fact -> regex that must also appear on the line, so an unrelated 40 (e.g. a timeout) is not a hit
KEYWORDS = {
 'cards': r'\bcards?\b|卡',
 'cards_with_effect_text': r'effect_text|with_english|有英文|效果文本',
 'clauses': r'\bclauses?\b|从句',
 'mechanisms': r'\bmechanisms?\b|机制',
 'bindings': r'\bbindings?\b|绑定',
 'relations': r'\brelations?\b|关系',
 'source_documents': r'sources?\b|来源',
 'official_sources': r'official|官方',
 'gaps': r'\bgaps?\b|缺口',
 'answered_subitems': r'subitems?|子项',
 'open_subitems': r'subitems?|子项',
 'player_reports': r'player_reports?|报告',
 'trace_scenarios': r'scenarios?\b|场景',
 'timing_boundaries': r'boundar|边界',
 'timing_source_kind.owner_reported': r'owner_reported',
 'timing_source_kind.client_trace_pending': r'client_trace_pending',
 'timing_resolved': r'resolved',
 'mechanism_status.documented': r'documented',
 'mechanism_status.partial': r'partial',
 'mechanism_status.card_text_only': r'card_text_only|text_only',
 'semantics_sha': r'semantics_sha|content_sha256|sha',
}

ASSERTION = re.compile(r'\b(assert|assertEqual|assertIn|assertTrue|assertFalse|assertNotIn|assertIs)\b')

# A pin is only worth guarding when its literal is distinctive enough that a hit is meaningful.
# Values below this collide with unrelated integers (page sizes, limits, indices) and a fact without a
# KEYWORDS entry cannot be attributed to a line at all, so both are skipped rather than guessed at.
MIN_GUARDED_VALUE = 10

# file -> reason. A literal here is genuinely local to that file, not a restatement of the fact.
EXCEPTIONS = {
 'tools/mechanics/domain.py': 'definition site: this is where the pinned values live',
 'tools/mechanics/fact_guard.py': 'the guard itself names the patterns it looks for',
}


def scan():
    hits = []
    pins = domain.PINS
    for root in SCAN_ROOTS:
        for p in (ROOT / root).rglob('*.py'):
            if SKIP_PARTS & set(p.parts):
                continue
            rel = str(p.relative_to(ROOT)).replace('\\', '/')
            if rel in EXCEPTIONS:
                continue
            try:
                text = p.read_text(encoding='utf-8')
            except (UnicodeDecodeError, OSError):
                continue
            for lineno, line in enumerate(text.splitlines(), 1):
                if not ASSERTION.search(line):
                    continue
                for fact, value in pins.items():
                    if isinstance(value, str) or value < MIN_GUARDED_VALUE:
                        continue
                    kw = KEYWORDS.get(fact)
                    if not kw:
                        continue
                    if not re.search(r'(?<!\d)' + re.escape(str(value)) + r'(?!\d)', line):
                        continue
                    if not re.search(kw, line, re.I):
                        continue
                    hits.append(dict(file=rel, line=lineno, fact=fact, value=value,
                                     text=line.strip()[:130]))
    return hits


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--json', action='store_true')
    a = ap.parse_args()
    hits = scan()
    result = dict(result='PASS' if not hits else 'FAIL', pins=len(domain.PINS),
                  scanned_roots=SCAN_ROOTS, exceptions=sorted(EXCEPTIONS), duplicates=len(hits),
                  hits=hits)
    if a.json:
        print(json.dumps(result, ensure_ascii=False, indent=1))
    else:
        print('pins owned by domain.py: %d | restated in code: %d' % (len(domain.PINS), len(hits)))
        for h in hits:
            print('  %-46s %-34s %s' % (h['file'] + ':' + str(h['line']), h['fact'], h['text']))
        print(result['result'])
    return 0 if not hits else 1


if __name__ == '__main__':
    sys.exit(main())
