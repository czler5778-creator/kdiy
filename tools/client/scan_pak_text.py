"""Scan the KARDS IoStore container for embedded UTF-16/UTF-8 rule text (read-only, streaming).

The pak's inner files are Unreal packages, but localization/DataTable payloads keep their
strings readable, so a streaming scan can confirm what first-party text is inside without
implementing the full IoStore index.
"""
import json, pathlib, re, sys

PAK = pathlib.Path(r'E:\steamm\steamapps\common\KARDS\kards\Content\Paks\kards-Windows.pak')
PROBES = ['Headquarters', 'Ambush', 'Fury', 'Blitz', 'Smokescreen', 'Heavy Armor',
          'counterattack', 'Simultaneous', 'Fatigue', 'Kredit', 'Frontline', 'Support Line']
PROBES_ZH = ['总部', '伏击', '奋战', '闪击', '烟幕', '重甲', '前线', '支援阵线', '亡计', '压制']

def utf16le(term):
    return term.encode('utf-16-le')

def scan(limit=3):
    size = PAK.stat().st_size
    results = {t: [] for t in PROBES + PROBES_ZH}
    chunk = 8 << 20
    overlap = 256
    carry = b''
    with open(PAK, 'rb') as f:
        pos = 0
        while True:
            buf = f.read(chunk)
            if not buf:
                break
            data = carry + buf
            base = pos - len(carry)
            for term in PROBES:
                if len(results[term]) >= limit:
                    continue
                needle = term.encode('ascii')
                start = 0
                while len(results[term]) < limit:
                    i = data.find(needle, start)
                    if i < 0:
                        break
                    ctx = data[max(0, i - 60):i + len(needle) + 120]
                    results[term].append(dict(offset=base + i,
                        context=re.sub(rb'[^\x20-\x7e]', b'.', ctx).decode('ascii')))
                    start = i + 1
            for term in PROBES_ZH:
                if len(results[term]) >= limit:
                    continue
                needle = utf16le(term)
                start = 0
                while len(results[term]) < limit:
                    i = data.find(needle, start)
                    if i < 0:
                        break
                    ctx = data[max(0, i - 80):i + len(needle) + 160]
                    results[term].append(dict(offset=base + i,
                        context=ctx.decode('utf-16-le', 'replace')[:200]))
                    start = i + 1
            carry = data[-overlap:]
            pos += len(buf)
            if all(len(v) >= limit for v in results.values()):
                break
            if pos > size:
                break
    return dict(scanned_bytes=pos, total_bytes=size, results=results)

if __name__ == '__main__':
    print(json.dumps(scan(int(sys.argv[1]) if len(sys.argv) > 1 else 3), ensure_ascii=False, indent=1))
