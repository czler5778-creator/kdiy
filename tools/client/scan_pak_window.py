"""Windowed scan of the KARDS pak: seek to a byte range and harvest strings (read-only)."""
import argparse, json, pathlib, re, sys

PAK = pathlib.Path(r'E:\steamm\steamapps\common\KARDS\kards\Content\Paks\kards-Windows.pak')
ASCII_RUN = re.compile(rb'[\x20-\x7e]{6,}')
UTF16_RUN = re.compile(rb'(?:[\x20-\x7e\x80-\xff]\x00){4,}')

def scan(start, length, want=None, limit=80, chunk=8 << 20):
    want = [w for w in (want or []) if w]
    hits, zh_samples, ascii_count, utf16_count = [], [], 0, 0
    with open(PAK, 'rb') as f:
        f.seek(start)
        remaining = length
        pos = start
        carry = b''
        while remaining > 0:
            buf = f.read(min(chunk, remaining))
            if not buf:
                break
            remaining -= len(buf)
            data = carry + buf
            base = pos - len(carry)
            for m in ASCII_RUN.finditer(data):
                ascii_count += 1
                text = m.group().decode('ascii', 'replace')
                if want and any(w in text for w in want) and len(hits) < limit:
                    hits.append(dict(offset=base + m.start(), kind='ascii', text=text[:400]))
            for m in UTF16_RUN.finditer(data):
                utf16_count += 1
                text = m.group().decode('utf-16-le', 'replace')
                zhs = sum(1 for ch in text if '\u4e00' <= ch <= '\u9fff')
                if zhs >= 4 and len(zh_samples) < limit:
                    zh_samples.append(dict(offset=base + m.start(), kind='utf16-zh', text=text[:400]))
                if want and any(w in text for w in want) and len(hits) < limit:
                    hits.append(dict(offset=base + m.start(), kind='utf16', text=text[:400]))
            carry = data[-4096:]
            pos += len(buf)
    return dict(start=start, length=length, ascii_runs=ascii_count, utf16_runs=utf16_count,
        hits=hits, zh_samples=zh_samples)

if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--start', type=int, required=True)
    ap.add_argument('--length', type=int, default=64 << 20)
    ap.add_argument('--want', nargs='*', default=[])
    ap.add_argument('--limit', type=int, default=40)
    a = ap.parse_args()
    res = scan(a.start, a.length, a.want, a.limit)
    print(json.dumps(res, ensure_ascii=False, indent=1)[:12000])
