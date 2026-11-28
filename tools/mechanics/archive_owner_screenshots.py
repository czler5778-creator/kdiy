"""Archive the owner's three new screenshots (hash-bound) for later transcription."""
import hashlib, json, pathlib, shutil
from library import ROOT, ART, write

DIR = ART / 'client-screenshots-2026-10-04'
# paths as reported by the harness for this batch; missing ones are recorded, not invented
CANDIDATES = [
 ('battle-shock-vs-ambush', r'C:\Users\pc\.dsh\attachments\v1\objects\d5\d50d783d7d69d11e0377c96031e43a691c1e6757d15476e19341a65fc162d278'),
 ('battle-kredits-midgame', r'C:\Users\pc\.dsh\attachments\v1\objects\e5\e541ab1cf8e95291a924e05a62fd9c399e0db7a35ea6c7ecd94ecb1a49f2f2d1'),
 ('battle-orders-example', r'C:\Users\pc\.dsh\attachments\v1\objects\e2\e21cd172b95aeb0c1937532a3948e49a68a3b1ac601eefc9a6db0c68cac187a7'),
]

def run():
    DIR.mkdir(parents=True, exist_ok=True)
    rows = []
    for name, src in CANDIDATES:
        s = pathlib.Path(src); dest = DIR / (name + '.png')
        if not s.exists():
            rows.append(dict(name=name, archived=False, reason='source path not readable', expected_sha256=s.name[:8]))
            continue
        raw = s.read_bytes()
        if dest.exists():
            assert dest.read_bytes() == raw, 'Never overwrite a changed capture'
        else:
            shutil.copyfile(s, dest)
        rows.append(dict(name=name, archived=True, file=str(dest.relative_to(ROOT)).replace('\\', '/'),
            sha256=hashlib.sha256(raw).hexdigest(), bytes=len(raw)))
    write(DIR / 'manifest.json', dict(schema_version=1, received_date='2026-10-04',
        source='owner_supplied_client_screenshot', captures=rows,
        note='Raw captures archived+hashed on receipt. Transcription is added only after reading them; '
             'nothing is inferred from filenames.'))
    print(json.dumps(rows, ensure_ascii=False, indent=2))

if __name__ == '__main__':
    run()
