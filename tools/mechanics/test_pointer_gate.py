"""Negative test: prove the pointer gate actually fails when a work item's pointer goes stale.

A gate that has never failed is not evidence. This renames a delivered artifact that work items point at,
confirms the gate reports the dangling reference, then restores it -- and confirms the gate goes green
again. Nothing is left modified; the rename is undone in a finally block.
"""
import json, pathlib, subprocess, sys

ROOT = pathlib.Path('.')
TARGET = ROOT / 'docs/GATES.md'
RENAMED = ROOT / 'docs/GATES.md.renamed-for-gate-test'
PY = sys.executable


def run_gate():
    r = subprocess.run([PY, '-X', 'utf8', 'tools/mechanics/check_item_pointers.py', '--json'],
                       cwd=ROOT, capture_output=True, text=True, encoding='utf-8')
    payload = json.loads(r.stdout)
    return r.returncode, payload


def main():
    if not TARGET.exists():
        raise SystemExit('target %s does not exist; run gates.py --write first' % TARGET)
    try:
        TARGET.rename(RENAMED)
        code, payload = run_gate()
        dangling = [p for p in payload['problems'] if 'docs/GATES.md' in p]
        print('with the artifact renamed: exit=%d result=%s dangling_reported=%d'
              % (code, payload['result'], len(dangling)))
        for p in dangling[:3]:
            print('   ', p)
        assert code != 0 and payload['result'] == 'FAIL' and dangling, 'gate did not catch the dangling pointer'
    finally:
        if RENAMED.exists():
            RENAMED.rename(TARGET)
    code, payload = run_gate()
    print('after restore: exit=%d result=%s problems=%d' % (code, payload['result'], len(payload['problems'])))
    assert code == 0 and payload['result'] == 'PASS', 'gate did not go green again'
    print('NEGATIVE TEST PASS: the gate fails on a stale pointer and recovers when it is fixed')
    return 0


if __name__ == '__main__':
    sys.exit(main())
