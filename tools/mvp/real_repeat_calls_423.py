# -*- coding: utf-8 -*-
"""ITEM-0055 第 4 点：真实服务重复调用的稳定性读数。

两次**完全相同的请求**（同一 URL/模型/消息）→ 记录两次的错误类别与文案是否一致。
默认用一个不存在的模型名制造服务端错误（不消耗正常额度），也可 --model 指定正常模型做成功路径对照。
不打印/不落盘 key。

跑：
  KARDS_AI_KEY=... python -X utf8 tools/mvp/real_repeat_calls_423.py
产物：artifacts/audit/real-repeat-calls-423.json
"""
import argparse
import json
import os
import pathlib
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'tools' / 'mvp'))
sys.path.insert(0, str(ROOT / 'tools' / 'provenance'))

from engine import InputError, ModelResponseError, ProviderError, model_call  # noqa: E402

OUT = ROOT / 'artifacts' / 'audit' / 'real-repeat-calls-423.json'


def one_call(url, model, key):
    profile = {'url': url, 'model': model, 'key': key}
    context = {'deck': '测试用最小上下文', 'task': '重复调用稳定性检查', 'mode': 'standard'}
    started = time.perf_counter()
    try:
        model_call(context, profile)
        return {'ok': True, 'elapsed': round(time.perf_counter() - started, 2)}
    except ProviderError as error:
        return {'ok': False, 'kind': 'ProviderError', 'message': str(error),
                'elapsed': round(time.perf_counter() - started, 2)}
    except ModelResponseError as error:
        return {'ok': False, 'kind': 'ModelResponseError', 'message': str(error),
                'elapsed': round(time.perf_counter() - started, 2)}
    except InputError as error:
        return {'ok': False, 'kind': 'InputError', 'message': str(error),
                'elapsed': round(time.perf_counter() - started, 2)}


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument('--url', default=os.environ.get('KARDS_AI_URL') or 'https://api.deepseek.com/chat/completions')
    parser.add_argument('--model', default='deepseek-chat')
    parser.add_argument('--invalid-model', default='kards-no-such-model-423')
    args = parser.parse_args(argv)
    key = os.environ.get('KARDS_AI_KEY', '')
    if not key:
        print('缺少 KARDS_AI_KEY', file=sys.stderr)
        return 2
    runs = []
    for attempt in (1, 2):
        result = one_call(args.url, args.invalid_model, key)
        result['attempt'] = attempt
        runs.append(result)
    same_kind = runs[0].get('kind') == runs[1].get('kind')
    same_message = runs[0].get('message') == runs[1].get('message')
    payload = {
        'schema': 1, 'task': 'real-repeat-calls', 'round': 423,
        'url': args.url, 'model_for_error_path': args.invalid_model,
        'runs': runs,
        'same_kind': same_kind, 'same_message': same_message,
        'no_false_unknown': all(('未知' not in (run.get('message') or '')) for run in runs),
        'result': 'PASS' if (same_kind and same_message and runs[0].get('ok') is False) else 'FAIL',
        'scope': '同一请求（同一 URL/模型/上下文）连续两次；错误路径用不存在的模型制造，不消耗正常额度',
        'limits': ['只验证两次请求的错误分类与文案一致，不证明服务端长期稳定',
                   '错误路径使用无效模型名；若要成功路径对照，可另跑 --model 正常模型'],
    }
    OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    print(json.dumps({'result': payload['result'], 'same_kind': same_kind,
                      'same_message': same_message, 'kinds': [run.get('kind') for run in runs],
                      'messages': [ (run.get('message') or '')[:80] for run in runs]}, ensure_ascii=False))
    return 0 if payload['result'] == 'PASS' else 1


if __name__ == '__main__':
    sys.exit(main())
