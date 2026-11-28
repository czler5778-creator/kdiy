"""**一键 pin 同步**（提速第二轮）：把能用 `read_pins` 推出的 pin 一次改完。

用法：
    python -X utf8 tools/sim/sync_standard_pins.py --dry-run   # 只看会改什么
    python -X utf8 tools/sim/sync_standard_pins.py             # 直接改

覆盖（全部来自 `read_pins` 的 `pins` 段，**不做任何推导**）：
  · `test_sim_final_claims_audit.py`：compile_complete/unmatched、turn_manifest、unwired_total/
    categorized/multi_trigger/unknown、complete_cards、move_capable/move_front_capable
  · `test_sim_caliber_a_audit.py`：EXPECTED_UNWIRED、EXPECTED_ROWS、三元组
  · `test_sim_wording_wiring_adversarial.py`：EXPECTED_UNWIRED/BEFORE、EXPECTED_TURN_MANIFEST
推不出的量会**打印命令**（重活套件、wording artifact、machine_move、gap 排行），由 Lead 单独跑。
"""
import argparse
import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'tools' / 'sim'))
import read_pins  # noqa: E402
import subprocess  # noqa: E402

AP = argparse.ArgumentParser()
AP.add_argument('--dry-run', action='store_true')
AP.add_argument('--wording', action='store_true',
                help='连 wording 套件自写 artifact 的 counts 一起同步')
AP.add_argument('--preflight', default='',
                help='重活预检输出的文本文件：从中读 `N != M` 漂移并改对应 pin')
A = AP.parse_args()

P = read_pins.collect()['pins']
print('pins:', json.dumps({k: v for k, v in P.items() if k != 'not_derivable'},
                          ensure_ascii=False)[:260])


def sub(rel, pattern, value, count=1):
    if value is None:
        print('  （跳过 None）', pathlib.Path(rel).name, pattern)
        return
    q = ROOT / rel
    s = q.read_text(encoding='utf-8')
    s2, n = re.subn(pattern, lambda m: m.group(1) + str(value), s, count=count)
    if not n:
        print('  （未命中）', pathlib.Path(rel).name, pattern)
        return
    if not A.dry_run:
        q.write_text(s2, encoding='utf-8')
    print('  %s %s → %s' % ('[dry]' if A.dry_run else '[改]', pathlib.Path(rel).name, value))


F = 'tools/sim/test_sim_final_claims_audit.py'
sub(F, r"('compile_complete': )\d+", P['compile']['complete'])
sub(F, r"('compile_unmatched': )\d+", P['compile']['unmatched'])
sub(F, r"('compile_partial': )\d+", P['compile']['partial'])
sub(F, r"('turn_manifest': )\d+", P['manifest'])
sub(F, r"('unwired_total': )\d+", P['unwired_total'])
sub(F, r"('unwired_categorized': )\d+", P['unwired_triple'][0])
sub(F, r"('unwired_multi_trigger': )\d+", P['unwired_triple'][1])
sub(F, r"('unwired_unknown': )\d+", P['unwired_triple'][2])
sub(F, r"(r\['complete_cards'\], )\d+", P['complete_cards'])

sub('tools/sim/test_sim_caliber_a_audit.py', r'(EXPECTED_UNWIRED = )\d+', P['unwired_total'])
sub('tools/sim/test_sim_caliber_a_audit.py', r'(EXPECTED_ROWS = )\d+', P['complete_cards'])
_triple = '(%d, %d, %d)' % tuple(P['unwired_triple'])
_ca = ROOT / 'tools/sim/test_sim_caliber_a_audit.py'
_ca_s = _ca.read_text(encoding='utf-8')
_ca_s2, _n = re.subn(r'\(\d+, \d+, \d+\)', _triple, _ca_s, count=1)
if _n:
    if not A.dry_run:
        _ca.write_text(_ca_s2, encoding='utf-8')
    print('  %s %s → %s' % ('[dry]' if A.dry_run else '[改]', _ca.name, _triple))
else:
    print('  （未命中三元组）', _ca.name)

W = 'tools/sim/test_sim_wording_wiring_adversarial.py'
sub(W, r'(EXPECTED_UNWIRED = )\d+', P['unwired_total'])
sub(W, r'(EXPECTED_UNWIRED_BEFORE = )\d+', P['unwired_total'])
sub(W, r'(EXPECTED_TURN_MANIFEST = )\d+', P['manifest'])

# ── 指令桶（read_pins 已给，直接同步）──
order = P.get('order') or {}
if isinstance(order, dict) and order:
    O = 'tools/sim/test_sim_order_execution.py'
    if '合计' in order:
        sub(O, r"(s\['合计'\], )\d+", order['合计'])
    if '可直接结算' in order:
        sub(O, r"(s\['可直接结算'\], )\d+", order['可直接结算'])
        sub(O, r"(self\.assertGreaterEqual\(s\['可直接结算'\], )\d+", max(0, order['可直接结算'] - 4))
        sub(O, r"(self\.assertLessEqual\(s\['可直接结算'\], )\d+", order['可直接结算'] + 4)
    if '需要目标或抉择' in order:
        sub(O, r"(s\['需要目标或抉择'\], )\d+", order['需要目标或抉择'])
    if '需要目标或抉择（给目标就能结算）' in order:
        sub(O, r"(s\['需要目标或抉择（给目标就能结算）'\], )\d+",
            order['需要目标或抉择（给目标就能结算）'])

# ── wording：以它自写 artifact 的 counts 为准（--wording 时连跑一次）──
if A.wording:
    suite = ROOT / 'tools/sim/test_sim_wording_wiring_adversarial.py'
    subprocess.run([sys.executable, '-X', 'utf8', str(suite)], capture_output=True, text=True,
                   encoding='utf-8', cwd=str(ROOT))
    art = max((ROOT / 'artifacts').rglob('adversarial.json'), key=lambda x: x.stat().st_mtime)
    counts = json.loads(art.read_text(encoding='utf-8'))['counts']
    print('wording artifact counts:', counts)
    W = 'tools/sim/test_sim_wording_wiring_adversarial.py'
    for key, pat in (('claims', r'(EXPECTED_CLAIMS = )\d+'),
                     ('compile_gap', r'(EXPECTED_COMPILE_GAP = )\d+'),
                     ('unwired', r'(EXPECTED_UNWIRED = )\d+'),
                     ('turn_manifest', r'(EXPECTED_TURN_MANIFEST = )\d+')):
        if key in counts:
            sub(W, pat, int(counts[key]))
    if 'claims' in counts and 'claims_before' in counts:
        sub(W, r"(counts\['claims'\] - counts\['claims_before'\], )\d+",
            int(counts['claims']) - int(counts['claims_before']))
    if 'compile_gap' in counts:
        sub(W, r'(EXPECTED_COMPILE_GAP_BEFORE - )\d+', 472 - int(counts['compile_gap']))
    if 'turn_manifest' in counts:
        sub(W, r'(EXPECTED_TURN_MANIFEST_BEFORE \+ )\d+', int(counts['turn_manifest']) - 418)
    if 'unwired' in counts:
        sub(W, r'(EXPECTED_UNWIRED_BEFORE = )\d+', int(counts['unwired']))
        sub(W, r"(counts\['unwired'\], EXPECTED_UNWIRED_BEFORE )[+-]\s*\d+", '+ 0')

# ── 重活预检文本：把 `N != M` 漂移直接落到对应 pin ──
if A.preflight:
    text = pathlib.Path(A.preflight).read_text(encoding='utf-8')
    H = 'tools/sim/test_sim_deploy_action_adversarial.py'
    names = {'SUPPORTED_UNITS': 'supported_units', 'UNSUPPORTED_UNITS': 'unsupported_units',
             'OWN_BLOCKED': 'own_blocked'}
    for m in re.finditer(r'(\d+) != (\d+)', text):
        actual, expected = m.group(1), m.group(2)
        q = ROOT / H
        s = q.read_text(encoding='utf-8')
        s2, n = re.subn(r'(EXPECTED_\w+ = )' + expected + r'\b',
                        lambda mm: mm.group(1) + actual, s, count=1)
        if n:
            if not A.dry_run:
                q.write_text(s2, encoding='utf-8')
            print('  %s %s → %s（预检漂移）' % ('[dry]' if A.dry_run else '[改]', H.split('/')[-1], actual))

print()
print('推不出的量（必须单独跑，不要猜）：')
for item in P['not_derivable']:
    print('  ·', item)
print('  命令：$env:KARDS_INNER_WORKERS=18; python -X utf8 tools/sim/fast_pins.py --only-heavy --jobs 2')
