"""Re-point work items whose evidence names program files by a path that no longer resolves.

Found by the pointer gate: ITEM-0032/0036/0037/0038 refer to `platform/verify_closure_system.py` and
friends, while the program has lived at `collab-system/platform/` since the install was separated from the
project. The references were written before that move and were never re-pointed -- exactly the drift
RULE-L4-0002 exists to catch.

The repair is mechanical and verifiable: a token is rewritten only when the literal path does not exist and
the same file *does* exist under the program directory.
"""
import re, sys, pathlib

ROOT = pathlib.Path('.')
sys.path.insert(0, str(ROOT / 'collab-system/platform'))
import core

PROGRAM = ROOT / 'collab-system/platform'
TOKEN = re.compile(r'(?<![\w/.-])platform/([A-Za-z0-9_.\-]+\.[A-Za-z0-9]+)')


def main():
    fixed, checked = [], 0
    for item in core.registry():
        changes = {}
        for field in ('clause', 'evidence', 'acceptance'):
            text = item.get(field) or ''
            if 'platform/' not in text:
                continue
            checked += 1

            def repl(m):
                name = m.group(1)
                literal = ROOT / 'platform' / name
                moved = PROGRAM / name
                if literal.exists() or not moved.exists():
                    return m.group(0)
                return 'collab-system/platform/' + name

            new = TOKEN.sub(repl, text)
            if new != text:
                changes[field] = new
        if changes:
            core.update_item(dict(id=item['id'], origin_session='codex-item0017-screenshots', **changes))
            fixed.append((item['id'], sorted(changes)))
    print('items with platform/ references:', checked)
    print('re-pointed:', len(fixed))
    for iid, fields in fixed:
        print('  ', iid, fields)
    audit = core.followup_audit()
    print('audit passed:', audit['passed'], audit['issues'])


if __name__ == '__main__':
    main()
