"""Current owner-directed evidence authority; provenance is kept separately."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def load(root=ROOT):
    return json.loads((root / 'platform/verification-scope.json').read_text(encoding='utf-8'))


def client_required(root=ROOT):
    return load(root)['official_client_acceptance']['enabled']


def report_authority(report, root=ROOT):
    policy = load(root)
    if str(report.get('source', '')).startswith('owner'):
        return policy['owner_reports']['authority']
    return report.get('authority', report.get('status', 'unknown'))
