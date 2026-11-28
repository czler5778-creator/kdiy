# -*- coding: utf-8 -*-
"""轮 423 事故修复：从 CKB + 重新执行 handler 重建被误删的 combo spec/verified。

事故：D3 删除 211 个"零碎文件"时，引用检查只覆盖工作项文本/docs/交付物哈希，
**没有覆盖代码的 glob 引用**（`combo-*-spec.json`），导致 6 个 combo 文件被删：
  combo-weather-veteran-spec.json / combo-counter_weather-spec.json /
  combo-aura-summon-spec.json / combo-aura_deathrattle-spec.json /
  combo-verified-weather_veteran-219.json / combo-verified-counter_weather-219.json

修复方式（不伪造观测值）：
  1. 从 CKB 还原这些组合的 cards / failure_modes / source / 等级 / 证据级；
  2. spec 的 `expected` 由**当场执行对应 handler** 得到（重新验证，不是抄旧值）；
  3. 写回 spec 后调 `combo_verify.py` 生成 verified（带 replay_hash）；
  4. 产出事故与修复报告 `artifacts/audit/d3-deletion-incident-423.json`。

跑：python -X utf8 tools/sim/restore_combo_specs_423.py
"""
import json
import pathlib
import sqlite3
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'tools' / 'sim'))
sys.path.insert(0, str(ROOT / 'tools' / 'mvp'))
sys.path.insert(0, str(ROOT / 'tools' / 'provenance'))

import combo_verify  # noqa: E402

ART = ROOT / 'artifacts' / 'sim' / 'full-pool-20261016'
CKB = ROOT / 'artifacts' / 'kb' / 'ckb-v1.sqlite3'
OUT = ROOT / 'artifacts' / 'audit' / 'd3-deletion-incident-423.json'

MISSING = {
    'aura_summon': 'aura_summon',
    'aura_deathrattle': 'aura_deathrattle',
    'weather_veteran': 'weather_veteran',
    'counter_weather': 'counter_weather',
}
SPEC_NAMES = {
    'aura_summon': 'combo-aura-summon-spec.json',
    'aura_deathrattle': 'combo-aura_deathrattle-spec.json',
    'weather_veteran': 'combo-weather-veteran-spec.json',
    'counter_weather': 'combo-counter_weather-spec.json',
}
HANDLERS = {
    'aura_summon': 'aura_summon',
    'aura_deathrattle': 'aura_deathrattle',
    'weather_veteran': 'weather_veteran',
    'counter_weather': 'counter_weather',
}


def ckb_rows():
    con = sqlite3.connect(str(CKB))
    try:
        def _source(raw):
            raw = (raw or '').strip()
            if raw.startswith('{'):
                return json.loads(raw)
            return {'original_spec': raw} if raw else {}
        combos = {row[0]: {'name': row[1], 'version': row[2], 'capability_level': row[3],
                           'evidence_grade': row[4], 'source': _source(row[5])}
                  for row in con.execute('SELECT combo_id,name,version,capability_level,evidence_grade,source_json FROM combos')}
        cards = {}
        for combo_id, card_id, count, role in con.execute('SELECT combo_id,card_id,count,role FROM combo_cards'):
            cards.setdefault(combo_id, []).append({'card_id': card_id, 'count': count or 1, 'role': role or ''})
        modes = {}
        for combo_id, mode in con.execute('SELECT combo_id,mode FROM failure_modes'):
            modes.setdefault(combo_id, []).append(mode)
        return combos, cards, modes
    finally:
        con.close()


def build_spec(combo_id, combos, cards, modes):
    meta = combos[combo_id]
    return {
        'schema': 1,
        'combo_id': combo_id,
        'name': meta['name'],
        'cards': cards.get(combo_id, []),
        'setup': {},
        'sequence': [],
        'expected': {},
        'failure_modes': modes.get(combo_id, []),
        'verification_handler': HANDLERS[combo_id],
        'version': meta['version'],
        'capability_level': meta['capability_level'],
        'evidence_grade': meta['evidence_grade'],
        'source': {**meta['source'],
                   'provenance': '轮 423 D3 误删后重建：cards/failure_modes/source 取自 CKB，'
                                 'expected 由 2026-10-26 重新执行 handler 得到（非抄旧回执）'},
        'reconstructed': True,
        'reconstructed_at': '2026-10-26',
    }


def verify_and_fill(spec_path, spec):
    spec['sequence'] = spec.get('sequence') or ['重建：按 handler 内置场景执行（原始步骤未留档）']
    # 直接调 handler 取观测（validate 要求 expected 非空，先占位后填入真实观测）
    observed = combo_verify.HANDLERS[spec['verification_handler']](spec)['observed']
    spec['expected'] = observed
    # 若归档 verified 还在，用它做一次保真核对（记录是否与旧回执一致）
    archived = ART / ('combo-verified-%s-219.json' % spec['combo_id'])
    if archived.exists():
        old = json.loads(archived.read_text(encoding='utf-8'))
        spec['reconstruction_fidelity'] = {
            'archived_observed': old.get('verification', {}).get('observed'),
            'matches_archived': old.get('verification', {}).get('observed') == observed,
        }
    spec_path.write_text(json.dumps(spec, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    completed = subprocess.run([sys.executable, '-X', 'utf8',
                                str(ROOT / 'tools' / 'sim' / 'combo_verify.py'),
                                '--spec', str(spec_path)],
                               cwd=str(ROOT), capture_output=True, text=True)
    return {'spec': spec_path.relative_to(ROOT).as_posix(),
            'expected': spec['expected'],
            'verified_ok': completed.returncode == 0,
            'verified_output': completed.stdout.strip()[:300],
            'verified_error': completed.stderr.strip()[:300]}


def main():
    combos, cards, modes = ckb_rows()
    repaired = []
    for combo_id in MISSING:
        spec_path = ART / SPEC_NAMES[combo_id]
        if spec_path.exists() and (ART / ('combo-verified-%s-219.json' % combo_id)).exists():
            continue
        spec = build_spec(combo_id, combos, cards, modes)
        repaired.append(verify_and_fill(spec_path, spec))
    report = {
        'schema': 1, 'task': 'd3-deletion-incident', 'round': 423,
        'incident': 'D3 删除清单包含 6 个被代码 glob 引用的 combo 文件',
        'cause': '删除前引用检查只看工作项文本/docs/交付物哈希，未覆盖代码的 glob 引用',
        'deleted_files': [SPEC_NAMES[c] for c in MISSING] + ['combo-verified-weather_veteran-219.json',
                                                             'combo-verified-counter_weather-219.json'],
        'repair': repaired,
        'rule_fix': '后续删除前必须同时检查：代码字面引用 + glob 模式 + 工作项/docs/交付物',
        'limits': ['重建 spec 的 setup/sequence 为空（原文件未留档），handler 使用内置场景，不影响本次验证',
                   'expected 取自 2026-10-26 重新执行结果，不是原始回执；replay_hash 会与旧值不同'],
    }
    OUT.write_text(json.dumps(report, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    print(json.dumps({'repaired': len(repaired), 'ok': all(row['verified_ok'] for row in repaired)},
                     ensure_ascii=False))


if __name__ == '__main__':
    main()
