"""Stream the KARDS IoStore pak and harvest readable strings into a searchable archive.

Produces:
  artifacts/client/strings-<build>.jsonl   one record per harvested string (offset, kind, text)
  artifacts/client/strings-<build>.summary.json
Strings are kept verbatim with their file offset so any rule claim can be traced back to
the client container. Nothing is executed and nothing outside the workspace is written.
"""
import json, pathlib, re, sys, hashlib

PAK = pathlib.Path(r'E:\steamm\steamapps\common\KARDS\kards\Content\Paks\kards-Windows.pak')
OUT = pathlib.Path('artifacts/client')
CHUNK = 16 << 20
OVERLAP = 4096

ASCII_RUN = re.compile(rb'[\x20-\x7e]{8,}')
UTF16_RUN = re.compile(rb'(?:[\x20-\x7e\x80-\xff]\x00){4,}')

def harvest(version='1.60.27292', max_records=400000, min_zh=4):
    OUT.mkdir(parents=True, exist_ok=True)
    jsonl = OUT / f'strings-{version}.jsonl'
    counts = dict(ascii=0, utf16=0, zh=0)
    sha = hashlib.sha256()
    written = 0
    size = PAK.stat().st_size
    with open(PAK, 'rb') as f, open(jsonl, 'w', encoding='utf-8') as out:
        carry = b''
        pos = 0
        while written < max_records:
            buf = f.read(CHUNK)
            if not buf:
                break
            sha.update(buf)
            data = carry + buf
            base = pos - len(carry)
            for m in ASCII_RUN.finditer(data):
                text = m.group().decode('ascii', 'replace')
                if len(text) < 8:
                    continue
                out.write(json.dumps(dict(offset=base + m.start(), kind='ascii', text=text), ensure_ascii=False) + '\n')
                counts['ascii'] += 1; written += 1
                if written >= max_records: break
            if written < max_records:
                for m in UTF16_RUN.finditer(data):
                    raw = m.group()
                    text = raw.decode('utf-16-le', 'replace')
                    zh = sum(1 for ch in text if '\u4e00' <= ch <= '\u9fff')
                    if zh < min_zh and not re.search(r'[A-Za-z]{6,}', text):
                        continue
                    kind = 'utf16-zh' if zh >= min_zh else 'utf16'
                    out.write(json.dumps(dict(offset=base + m.start(), kind=kind, text=text), ensure_ascii=False) + '\n')
                    counts['utf16'] += 1
                    if kind == 'utf16-zh': counts['zh'] += 1
                    written += 1
                    if written >= max_records: break
            carry = data[-OVERLAP:]
            pos += len(buf)
    summary = dict(pak=str(PAK), pak_bytes=size, scanned_bytes=pos, sha256_of_scanned=sha.hexdigest(),
        records=written, counts=counts, jsonl=str(jsonl), note='Client-container strings, verbatim with offsets.')
    (OUT / f'strings-{version}.summary.json').write_text(json.dumps(summary, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(summary, ensure_ascii=False, indent=1))

if __name__ == '__main__':
    harvest(*(sys.argv[1:2] or []))
