"""Regenerate collab-system/MANIFEST.json from the files a release would actually ship.

The manifest is the install's own record of program bytes; it must be produced the same way
`portable.bundle` selects files, or an install would carry a manifest that disagrees with its contents.
"""
import hashlib, json, pathlib

SYSTEM = pathlib.Path('collab-system/platform')
OUT = pathlib.Path('collab-system/MANIFEST.json')
TOP_SUFFIX = {'.py', '.js', '.cjs', '.css', '.html', '.md'}


def shipped():
    for p in sorted(SYSTEM.iterdir()):
        if p.is_file() and p.suffix in TOP_SUFFIX:
            yield p, 'platform/' + p.name
    for name in ('data.schema.json', 'release.json', 'upgrade-contract.json'):
        p = SYSTEM / name
        if p.exists():
            yield p, 'platform/' + name
    l4 = SYSTEM / 'l4'
    if l4.is_dir():
        for p in sorted(l4.iterdir()):
            if p.is_file() and p.suffix in {'.py', '.md', '.json'}:
                yield p, 'platform/l4/' + p.name


def main():
    manifest = {name: hashlib.sha256(p.read_bytes()).hexdigest() for p, name in shipped()}
    OUT.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    l4 = [k for k in manifest if k.startswith('platform/l4/')]
    print('files:', len(manifest), '| l4 files:', len(l4))
    for k in sorted(l4):
        print('  ', k)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
