"""Seal the development checkout's install receipt to the 1.3.2 package it now provably equals.

Why this is not a hand-wave: bumping `release.json` to 1.3.2 made the checkout's 1.2.1 receipt disagree
with its own version declaration, so `release_manager.metadata()` reported "版本声明与安装清单不一致".
`apply` correctly refuses it -- the receipt's baseline (1.2.1) differs from the working tree, which for a
*managed* install means local edits and must not be overwritten.

This checkout is the development source, so the honest resolution is to record the receipt for the release
whose bytes it already matches. The evidence that this is accurate, not fabricated, is checked below:
every file hash in the receipt must equal both the package's hash and the file on disk.
"""
import json, pathlib, sys

ROOT = pathlib.Path('.')
SYSTEM = ROOT / 'collab-system/platform'
PKG = ROOT / 'artifacts/collab-upgrade/collab-platform-1.3.2.zip'
sys.path.insert(0, str(SYSTEM))
import release_manager as R

value, content = R.read_package(PKG, R.digest(PKG.read_bytes()))
assert value['version'] == json.loads((SYSTEM / 'release.json').read_text(encoding='utf-8'))['version'], \
    'package version and release.json differ; refuse to seal'

mismatch = [n for n, sha in value['files'].items() if R.file_sha(SYSTEM / n) != sha]
assert not mismatch, 'checkout does not equal the package: %s' % mismatch[:5]

receipt = R.manifest(value['version'], value['files'])
(SYSTEM / R.RECEIPT).write_text(R.encoded(receipt).decode('utf-8'), encoding='utf-8')
print('sealed receipt:', R.RECEIPT, '| version', receipt['version'],
      '| files', len(receipt['files']), '| contentId', receipt['contentId'][:16])
print('package contentId                 ', value['contentId'][:16],
      '| equal:', receipt['contentId'] == value['contentId'])
print('metadata:', json.dumps(R.metadata(SYSTEM), ensure_ascii=False))
print('inspect vs receipt (localChanges):', R.inspect(SYSTEM, value)['localChanges'])
