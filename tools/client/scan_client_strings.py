"""Scan the KARDS client binaries for rule/mechanic strings (read-only).

The client embeds keyword help text, UI strings and effect descriptions; extracting them
gives first-party wording without needing the pak index. Nothing is executed.
"""
import json, pathlib, re, sys

ROOT = pathlib.Path(r'E:\steamm\steamapps\common\KARDS')
TARGETS = [
    ROOT / 'kards/Binaries/Win64/kards-Win64-Shipping.exe',
    ROOT / 'kards/Content/Paks/kards-Windows.pak',
]
TERMS = {
 'hq': ['Headquarters', 'HQ', 'Headquarter'],
 'counterattack': ['counterattack', 'counter-attack', 'retaliation', 'counter attack'],
 'ordering': ['Simultaneous', 'simultaneously', 'trigger order', 'activation order', 'priority'],
 'ambush': ['Ambush', 'ambush'],
 'shock': ['Shock'],
 'destroy': ['Destruction', 'Destroyed', 'destroyed'],
 'fatigue': ['Fatigue', 'Morale Damage', 'morale damage'],
 'kredits': ['Kredit', 'kredit'],
}

def ascii_strings(data, minlen=4):
    for m in re.finditer(rb'[\x20-\x7e]{%d,}' % minlen, data):
        yield m.start(), m.group().decode('ascii', 'replace')

def scan(path, limit_per_term=6, max_bytes=None):
    data = path.read_bytes() if max_bytes is None else path.read_bytes()[:max_bytes]
    found = {k: [] for k in TERMS}
    for off, s in ascii_strings(data, 4):
        for key, words in TERMS.items():
            if any(w in s for w in words):
                if len(found[key]) < limit_per_term:
                    found[key].append(dict(offset=off, text=s[:300]))
    return found

def main():
    which = sys.argv[1] if len(sys.argv) > 1 else 'exe'
    path = TARGETS[0] if which == 'exe' else TARGETS[1]
    print('scanning', path, flush=True)
    res = scan(path, 8) if which == 'exe' else {k: [] for k in TERMS}
    print(json.dumps(res, ensure_ascii=False, indent=1))

if __name__ == '__main__':
    main()
