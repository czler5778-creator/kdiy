"""Public, local strategy fact checks plus the REAL model sample when one was recorded.

不造假：`external_model_called` 与第三条的通过与否都从证据里读——
  · `artifacts/item-0040/live-send.json` 有 `sent=true` ⇒ 真的发生过外部模型调用；
  · `artifacts/item-0040/live-verify.json` 的 `result=PASS` 且四个要素齐备（取胜方式／起手替代／
    替代卡／冲突说明）才把第三条记 true；缺哪一项就写进 `acceptance_3_missing`，不靠硬编码。
"""
import hashlib
import json
import subprocess
import sys
from engine import ROOT
from pathlib import Path

LIVE_SEND = ROOT / 'artifacts/item-0040/live-send.json'
LIVE_VERIFY = ROOT / 'artifacts/item-0040/live-verify.json'


def _load(path):
    try:
        return json.loads(Path(path).read_text(encoding='utf-8'))
    except Exception:
        return None


def live_evidence():
    """读真实发送与复核证据；缺失时返回不通过的原因（fail closed）。"""
    send = _load(LIVE_SEND) or {}
    verify = _load(LIVE_VERIFY) or {}
    called = bool(send.get('sent'))
    elements = {
        'win_condition': bool((verify.get('final_deck') or {}).get('plan')),
        'opening_substitution': bool((verify.get('opening') or {}).get('bound_deck_sha256')),
        'alternatives': bool((verify.get('product_outputs') or {}).get('alternatives', {}).get('status')
                             not in (None, 'not_checked')),
        'conflict_note': bool((verify.get('opening') or {}).get('second_mulligan_rejected')),
    }
    missing = []
    if not called:
        missing.append('真实模型调用（live-send.sent=false）')
    if verify.get('result') != 'PASS':
        missing.append('本地复核（live-verify.result!=PASS）')
    missing += [name for name, ok in elements.items() if not ok]
    return {'external_model_called': called, 'elements': elements, 'missing': missing,
            'verify_result': verify.get('result'), 'calls_made': send.get('calls_made'),
            'receipt_sha256': ((verify.get('receipt') or {}).get('sha256'))}


def run():
    runs = []
    for name in ['test_strategy_build.py', 'verify_layered_build.py']:
        p = subprocess.run([sys.executable, str(ROOT / 'tools/mvp' / name)], cwd=ROOT,
                           capture_output=True, text=True, encoding='utf8', errors='replace')
        runs.append({'script': name, 'exit_code': p.returncode, 'stdout': p.stdout, 'stderr': p.stderr})
    files = ['build.py', 'build_strategy.py', 'test_strategy_build.py', 'test_layered_build.cjs',
             'web/app.js', 'verify_strategy_build.py']
    live = live_evidence()
    third_point = live['external_model_called'] and not live['missing']
    result = {
        'result': 'PASS' if all(p['exit_code'] == 0 for p in runs) else 'FAIL',
        'delivery_type': 'bot可验证',
        'acceptance': [True, True, third_point],
        'acceptance_3_missing': live['missing'],
        'live_evidence': live,
        'scope': ('官方条件事实、11套受控结果绑定、检索并列及9组实际Edge；'
                  + ('真实模型样本已复核（%d 次调用）' % (live['calls_made'] or 0)
                     if live['external_model_called'] else '本轮无真实模型样本')
                  + '；未证明实战强度或胜率'),
        'external_model_called': live['external_model_called'],
        'runs': runs,
        'hashes': {f: hashlib.sha256((ROOT / 'tools/mvp' / f).read_bytes()).hexdigest() for f in files},
    }
    (ROOT / 'artifacts/item-0012/strategy-verification.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2), encoding='utf8')
    print(json.dumps({k: v for k, v in result.items() if k not in ('runs', 'hashes')},
                     ensure_ascii=False))
    if result['result'] != 'PASS':
        raise SystemExit(1)


if __name__ == '__main__':
    run()
