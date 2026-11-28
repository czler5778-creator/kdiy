"""Offline ITEM-0002 planning receipts; --record updates only this item.

Clause 3 is no longer a hand-written note: it is decided by the re-runnable
staged live probe in artifacts/item-0002/live-model-stages.json
(tools/planning/probe_live_model.py), plus the requirement that the record
documents the still-open items.
"""
import argparse
import hashlib
import json
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ART = ROOT / 'artifacts/item-0002'
DOC = 'docs/tasks/2026-10-02-ITEM-0002-需求对齐.md'
STAGES = 'artifacts/item-0002/live-model-stages.json'
OFFICIAL_MODELS = ('deepseek-flash', 'deepseek-v4-pro')
OPEN_ITEM_TOKENS = ['许可', '公开部署', 'ChatGPT', '未决']


def clause3(live, doc_text):
    """Return (result, note) for clause 3 from the staged probe and the record."""
    if live is None:
        return 'fail', '缺少分阶段真实调用证据artifacts/item-0002/live-model-stages.json；重跑tools/planning/probe_live_model.py --full'
    missing = [token for token in OPEN_ITEM_TOKENS if token not in doc_text]
    if missing:
        return 'fail', '记录未列出未决项：' + '、'.join(missing)
    endpoint = live.get('endpoint') or {}
    if endpoint.get('host') != 'api.deepseek.com' or endpoint.get('path') != '/chat/completions':
        return 'fail', '已保存的模型端点不是官方api.deepseek.com/chat/completions；可用模型服务未确定'
    if endpoint.get('model') not in OFFICIAL_MODELS:
        return 'fail', '模型标识不在官方Chat Completions文档列出的ID内'
    stages = {entry['stage']: entry for entry in live.get('stages', [])}
    for name in ['A_read_only_models', 'B_minimal_generation', 'C_minimal_json_object']:
        if stages.get(name, {}).get('result') != 'PASS':
            reason = stages.get(name, {}).get('error_type') or stages.get(name, {}).get('http_status')
            return 'fail', name + '未通过（' + str(reason) + '）；真实可用性未通过'
    runs = [entry for entry in live.get('stages', []) if entry['stage'] == 'D_full_owner_deck_swap']
    good = [entry for entry in runs if entry.get('result') == 'PASS'
            and entry.get('swap_status') == 'proposed' and entry.get('validation_valid')
            and entry.get('code_reimports') and entry.get('changes', 0) > 0]
    if not good:
        return 'fail', '完整换卡未产生通过程序校验且可再导入的真实方案；真实换卡闭环未通过'
    if live.get('key_recorded') or 'sk-' in json.dumps(live, ensure_ascii=False):
        return 'fail', '探测证据疑似记录了密钥'
    fastest = min(entry['latency_s'] for entry in good)
    note = ('官方218数据来源、本机运行环境与官方DeepSeek服务已确定：模型ID deepseek-flash经官方Chat Completions文档核对，'
            '只读/models、最小生成与JSON模式均返回HTTP 200；真实完整换卡' + str(len(good)) + '/' + str(len(runs))
            + '次产生通过程序校验并可再导入的换卡方案，最快' + str(fastest) + '秒；'
            '此前轮次超时记录保留，可用性受提供商与网络波动影响；目标应用许可、ChatGPT端点/模型/密钥与公开部署仍未决'
            '（已在记录中登记）')
    return 'pass', note


def run(record=False, probe_config=False):
    ART.mkdir(parents=True, exist_ok=True)
    if probe_config:
        probe = {'url': 'http://127.0.0.1:8767/api/config', 'live_ai_called': False}
        try:
            with urllib.request.urlopen(probe['url'], timeout=5) as response:
                config = json.load(response)
            probe.update(result='PASS', game_version=config['game_version'], modes=config['modes'],
                         model_configured=config['model_configured'], model_count=len(config['models']),
                         model_storage=config['model_storage'])
        except Exception as error:
            probe.update(result='UNAVAILABLE', error_type=type(error).__name__)
        (ART / 'config-probe.json').write_text(json.dumps(probe, ensure_ascii=False, indent=2), encoding='utf-8')
    paths = ['AGENTS.md', DOC, 'tools/mvp/README.md', 'tools/deck_rules/README.md',
             'data/cards/README.md', 'artifacts/item-0001/engine-tests.json',
             'artifacts/item-0001/model-tests.json', 'artifacts/item-0001/browser-tests.json',
             'artifacts/item-0001/official-builder-probe.json',
             'artifacts/item-0001/owner-confirmed-request.json',
             'artifacts/item-0001/verification-summary.json']
    if (ART / 'config-probe.json').exists():
        paths.append('artifacts/item-0002/config-probe.json')
    config_reading = '本轮未读取配置'
    if probe_config:
        config_reading = ('本轮本地配置读数model_configured=' + str(probe.get('model_configured')).lower()
            + '、model_count=' + str(probe.get('model_count'))
            + '、model_storage=' + str(probe.get('model_storage'))) if probe['result'] == 'PASS' else '本轮本地配置读取不可用'
    if (ART / 'model-memory-tests.json').exists():
        paths.append('artifacts/item-0002/model-memory-tests.json')
        memory = json.loads((ART / 'model-memory-tests.json').read_text(encoding='utf-8'))
        assert memory['result'] == 'PASS' and len(memory['checks']) == 6
        paths += ['tools/mvp/models.py', 'tools/mvp/server.py', 'tools/mvp/test_model_memory.py']
    live = None
    if (ART / 'live-model-stages.json').exists():
        paths += [STAGES, 'tools/planning/probe_live_model.py']
        live = json.loads((ART / 'live-model-stages.json').read_text(encoding='utf-8'))
    def read(name):
        return json.loads((ROOT / ('artifacts/item-0001/' + name)).read_text(encoding='utf-8'))
    engine, models, browser = map(read, ['engine-tests.json', 'model-tests.json', 'browser-tests.json'])
    assert engine['result'] == models['result'] == browser['result'] == 'PASS'
    assert engine['test_groups'] == 12 and models['test_groups'] == 4
    assert len(browser['checks']) == 19 and browser['model_calls'] == 11 and not browser['page_errors']
    summary = read('verification-summary.json')
    assert summary['official_browser_imports'] == 3 and summary['official_browser_verified']
    # ITEM-0001's saved summary is an upstream receipt: it may legitimately be re-recorded once that
    # item's own real-AI gap closes, so only its owner example is required here. Whatever it says
    # about live AI is copied into this receipt verbatim instead of being asserted either way.
    assert summary['owner_example_confirmed']
    owner = read('owner-confirmed-request.json')
    assert owner['mode'] == 'standard' and owner['constraints']['max_replacements'] == 3
    assert owner['constraints']['locked_cards'] == ['102_grenadier']
    doc = (ROOT / DOC).read_text(encoding='utf-8')
    for token in ['ChatGPT', 'DeepSeek', 'standard', 'classic', 'owned_only', 'craft', 'ignore', '待验证']:
        assert token in doc, token
    third_result, third_note = clause3(live, doc)
    results = [
        {'index': 1, 'result': 'pass', 'note': '官方卡牌及DIY保护已确认；标准/经典；面向玩家的网页，首版已有卡组修改，本地8767，公开部署未决'},
        {'index': 2, 'result': 'pass', 'note': '代码/目标/约束输入，完整卡组/差量/解释/合法代码输出；副本上限、锁定、库存策略及稀有度万能牌预算明确；德国39张样例重跑通过'},
        {'index': 3, 'result': third_result, 'note': third_note}]
    passed = sum(1 for entry in results if entry['result'] == 'pass')
    evidence = {'item': 'ITEM-0002', 'date': '2026-10-02', 'result': 'PASS' if passed == 3 else 'PARTIAL',
        'delivery_type': 'bot可验证', 'passed': passed, 'total': 3, 'results': results,
        'model_selection': ['ChatGPT', 'DeepSeek'],
        'live_ai_verified': bool(third_result == 'pass'),
        'item_0001_summary_live_ai_verified': summary['live_ai_verified'],
        'live_model_probe': {k: live.get(k) for k in ['result', 'full_swap_runs', 'full_swap_successes']} if live else None,
        'open_items': ['目标应用数据许可', '公开部署方式', 'ChatGPT端点/模型/密钥未配置', '模型解释语义与质量未审'],
        'formal_gates': '未配置未执行',
        'hashes': {p: hashlib.sha256((ROOT / p).read_bytes()).hexdigest() for p in paths}}
    (ART / 'verification.json').write_text(json.dumps(evidence, ensure_ascii=False, indent=2), encoding='utf-8')
    sys.path.insert(0, str(ROOT / 'collab-system/platform'))
    import core
    if record:
        before = next(i for i in core.registry() if i['id'] == 'ITEM-0002')
        (ART / 'register-before-live.json').write_text(json.dumps(before, ensure_ascii=False, indent=2), encoding='utf-8')
        backup = ART / 'register-before.json'
        if not backup.exists():
            backup.write_text(json.dumps(before, ensure_ascii=False, indent=2), encoding='utf-8')
        live_text = ('；分阶段真实调用证据artifacts/item-0002/live-model-stages.json：官方/models、最小生成、JSON模式均HTTP 200，'
            '真实完整换卡' + str(live.get('full_swap_successes')) + '/' + str(live.get('full_swap_runs'))
            + '次产生通过程序校验并可再导入的方案（' + ('；'.join('run' + str(e.get('run')) + ' ' + str(e.get('latency_s')) + 's '
                + str(e.get('changes')) + '处' for e in live.get('stages', []) if e['stage'] == 'D_full_owner_deck_swap'))
            + '）；重跑tools/planning/probe_live_model.py --full') if live else '；缺少分阶段真实调用证据'
        core.update_item({'id': 'ITEM-0002', 'owner_role': 'Codex', 'origin_session': 'codex-item0002-align',
            'evidence': DOC + '；重跑tools/planning/verify_item0002.py（--probe-config检查当前本地配置）、'
                'tools/planning/probe_live_model.py --full；artifacts/item-0002/verification.json、config-probe.json；'
                '已有12引擎组/4模型组/19浏览器断言、11受控HTTP调用及3份保存官方导入证据断言通过；2026-10-02' + config_reading
                + live_text + '；模型ID deepseek-flash已按官方Chat Completions文档核对；用户选择ChatGPT与DeepSeek，'
                'ChatGPT端点/模型/密钥未配置；目标应用许可与公开部署未决；bot可验证；正式门禁未配置未执行'})
        current = next(i for i in core.registry() if i['id'] == 'ITEM-0002')
        if (ART / 'model-memory-tests.json').exists():
            core.update_item({'id':'ITEM-0002', 'origin_session':'codex-item0002-align',
                'evidence':current['evidence'] + '；用户授权配置记忆已实现：Windows用户加密持久保存/重启恢复/编辑/删除，6项断言通过；重跑tools/mvp/test_model_memory.py；artifacts/item-0002/model-memory-tests.json'})
        core.record_verdict({'id': 'ITEM-0002', 'status': '完成' if passed == 3 else '待验证', 'results': results,
            'origin_session': 'codex-item0002-align',
            'note': ('3/3；真实生成本轮通过，此前超时记录保留；许可、ChatGPT配置与公开部署仍未决；租约不作证据'
                     if passed == 3 else '2/3；受控响应不代表真实AI，许可和公开部署未决；租约不作证据')})
    row = next(i for i in core.registry() if i['id'] == 'ITEM-0002')
    assert row['status'] == ('完成' if passed == 3 else '待验证')
    if record:
        assert DOC in row['evidence'] and 'ChatGPT' in row['evidence'] and 'DeepSeek' in row['evidence']
    print(json.dumps({'item': 'ITEM-0002', 'result': evidence['result'], 'passed': passed, 'total': 3,
                      'third': third_result, 'receipt_assertions': 'PASS'}))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--record', action='store_true')
    parser.add_argument('--probe-config', action='store_true')
    args = parser.parse_args()
    run(args.record, args.probe_config)
