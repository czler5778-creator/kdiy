"""Rerun database evidence and check the published ITEM-0003 verdict."""
import json
import subprocess
import sys
import hashlib
import argparse
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
# The official pool size is owned by one place; asking mechanics' domain instead of repeating the
# number here is what keeps the two modules from drifting apart silently.
sys.path.insert(0, str(ROOT / 'tools' / 'mechanics'))
import domain as _domain
POOL_SIZE = _domain.PINS['cards']
parser = argparse.ArgumentParser()
parser.add_argument('--before-record', action='store_true')
args = parser.parse_args()
commands = [
    ['tools/card_data/official_database.py', 'verify', '--snapshot',
     'artifacts/item-0003/official-snapshot-2026-10-02', '--community',
     'artifacts/item-0003/snapshot-2026-10-02'],
    ['tools/card_data/version_audit.py', 'verify'],
    ['tools/card_data/mode_database.py', 'verify'],
]
for command_args in commands:
    subprocess.run([sys.executable, *command_args], cwd=ROOT, check=True, capture_output=True)
sys.path.insert(0, str(ROOT / 'collab-system/platform'))
import core
item = next(i for i in core.registry() if i['id'] == 'ITEM-0003')
contract = json.loads((ROOT / 'data/cards/item0003-acceptance.json').read_text(encoding='utf-8'))
assert contract['item'] == 'ITEM-0003' and contract['license_for_target_app_verified'] is False
assert contract['fallback_source'] == 'https://1939.kardsdecker.com/collection'
assert {'目标应用许可', '固定更新周期', '长期 ID 合约'} <= set(contract['unverified'])
license_path = ROOT / 'artifacts/item-0003/community-license.html'
license_text = license_path.read_text(encoding='utf-8')
assert 'noncommercial' in license_text and 'No unauthorized games or apps' in license_text
from database import load_snapshot
manifest, community = load_snapshot(ROOT / 'artifacts/item-0003/snapshot-2026-10-02')
assert manifest['source'] == 'https://1939.kardsdecker.com' and len(community) == POOL_SIZE
comparison = json.loads((ROOT / 'artifacts/item-0003/source-comparison.json').read_text(encoding='utf-8'))
assert comparison['official_only'] == comparison['community_only'] == []
if not args.before_record:
    assert item['status'] == '完成' and '3/3' in item['evidence']
    assert item['acceptance'] == contract['acceptance']
    assert 'mode-verification.json' in item['evidence']
mode = json.loads((ROOT / 'artifacts/item-0003/mode-verification.json').read_text(encoding='utf-8'))
assert mode['result'] == 'PASS' and mode['cards'] == POOL_SIZE
assert mode['metadata']['target_app_license_verified'] is False
result = {'result': 'PASS', 'commands': commands, 'cards': mode['cards'],
          'mode_counts': mode['mode_counts'], 'status': item['status'],
          'acceptance': {'1': 'pass', '2': 'pass', '3': 'pass'},
          'criteria': contract['acceptance'], 'owner_authorization': contract['authorization'],
          'license_snapshot_sha256': hashlib.sha256(license_path.read_bytes()).hexdigest(),
          'unverified': contract['unverified'], 'fallback_source': contract['fallback_source'],
          'scope': 'Offline assertions and registry readback; no license approval or live version claim',
          'formal_gates': 'not configured; not executed'}
target = 'closure-prerecord-verification.json' if args.before_record else 'recheck-verification.json'
(ROOT / 'artifacts/item-0003' / target).write_text(
    json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
print(json.dumps(result, ensure_ascii=True, indent=2))
