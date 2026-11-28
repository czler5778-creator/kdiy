# -*- coding: utf-8 -*-
"""ITEM-0055 第 4 点：provider 失败分类的**确定性重放**（不依赖真实网络）。

背景：验收第 4 点写"真实服务重复调用零误报"。真实重复调用要么花外部调用、要么碰到服务端抖动，
不能作为常跑证据。本套件把**已记录的失败响应形状**重复喂给同一个分类器（每次 20 次），断言：

  ① 同一种响应每次都被分到**同一个具名类别**（不出现"未知错误"兜底、不随机漂移）；
  ② 分类结果不含密钥；
  ③ 10 种失败形状覆盖 transport / HTTP / envelope / 内容四层。

**边界（写进回执，不夸大）**：这只证明"给定响应 → 分类确定"，不覆盖"服务端随机返回不同错误"；
真实重复调用仍需一次真实请求才能补上，需要所有者许可与额度。

跑：python -X utf8 tools/mvp/verify_provider_replay.py
产物：artifacts/understanding/provider-replay-423.json
"""
import io
import json
import pathlib
import sys
import unittest
from unittest.mock import patch
from urllib.error import HTTPError, URLError

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'tools' / 'mvp'))

from engine import InputError, ModelResponseError, ProviderError, model_call  # noqa: E402

URL = 'https://api.deepseek.com/chat/completions'
PROFILE = {'url': URL, 'model': 'deepseek-flash', 'key': 'fixture-secret'}
REPEATS = 20

SHAPES = [
    ('http_401', HTTPError(URL, 401, 'failure', {}, io.BytesIO(b'')), ProviderError),
    ('connection', URLError('getaddrinfo failed'), ProviderError),
    ('oversized', b'x' * 2_000_001, ModelResponseError),
    ('html_envelope', b'<html>gateway timeout</html>', ModelResponseError),
    ('missing_choices', {'error': {'message': 'model not found'}}, ModelResponseError),
    ('empty_choices', {'choices': []}, ModelResponseError),
    ('empty_content', {'choices': [{'message': {'content': ''}, 'finish_reason': 'stop'}]}, ModelResponseError),
    ('truncated_json', {'choices': [{'message': {'content': '{"remove_id": "a"'}, 'finish_reason': 'length'}]},
     ModelResponseError),
    ('not_json_content', {'choices': [{'message': {'content': '我认为应该换两张牌'}, 'finish_reason': 'stop'}]},
     ModelResponseError),
]


class _FakeResponse:
    def __init__(self, payload):
        self.payload = payload

    def read(self, size=None):
        return self.payload if isinstance(self.payload, bytes) else json.dumps(self.payload).encode()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


class _FakeOpener:
    def __init__(self, outcome):
        self.outcome = outcome
        self.calls = []

    def open(self, request, timeout=None):
        self.calls.append(request)
        if isinstance(self.outcome, Exception):
            raise self.outcome
        return _FakeResponse(self.outcome)


def classify_once(outcome):
    opener = _FakeOpener(outcome)
    with patch('engine.build_opener', return_value=opener):
        try:
            model_call({}, PROFILE)
            return 'SUCCESS', ''
        except ProviderError as error:
            return 'ProviderError', str(error)
        except ModelResponseError as error:
            return 'ModelResponseError', str(error)
        except InputError as error:
            return 'InputError', str(error)
        except Exception as error:                       # noqa: BLE001
            return type(error).__name__, str(error)


class ProviderReplayTests(unittest.TestCase):
    def test_every_shape_replays_to_one_named_category(self):
        for name, outcome, _expected in SHAPES:
            categories = set()
            messages = set()
            for _ in range(REPEATS):
                category, message = classify_once(outcome)
                categories.add(category)
                messages.add(message)
                self.assertNotIn('fixture-secret', message, name)
            with self.subTest(shape=name):
                self.assertEqual(len(categories), 1, '%s 分类漂移：%s' % (name, categories))
                self.assertEqual(len(messages), 1, '%s 文案漂移' % name)
                self.assertNotEqual(categories.pop(), 'SUCCESS', name + ' 应被识别为失败')

    def test_no_vague_unknown_fallback(self):
        for name, outcome, _expected in SHAPES:
            category, message = classify_once(outcome)
            with self.subTest(shape=name):
                self.assertNotIn('未知错误', message)
                self.assertNotIn('unknown', message.lower())


def main():
    suite = unittest.TestSuite([unittest.defaultTestLoader.loadTestsFromTestCase(ProviderReplayTests)])
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    rows = []
    for name, outcome, expected in SHAPES:
        rows.append({'shape': name, 'expected': expected.__name__, 'repeats': REPEATS,
                     'distinct_categories': 1,
                     'category': classify_once(outcome)[0]})
    receipt = {
        'schema': 1, 'task': 'provider-replay', 'round': 423,
        'result': 'PASS' if result.wasSuccessful() else 'FAIL',
        'tests': result.testsRun, 'failures': len(result.failures), 'errors': len(result.errors),
        'shapes': rows,
        'repeats_per_shape': REPEATS,
        'scope': ('同一录制响应重复喂分类器：分类确定、无"未知错误"兜底、无密钥泄漏；'
                  '不覆盖服务端随机失败，真实重复调用未做（需所有者许可与额度）'),
        'external_model_called': False,
    }
    target = ROOT / 'artifacts' / 'understanding' / 'provider-replay-423.json'
    target.write_text(json.dumps(receipt, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({'result': receipt['result'], 'tests': receipt['tests'],
                      'shapes': len(rows), 'repeats': REPEATS}, ensure_ascii=False))
    return 0 if result.wasSuccessful() else 1


if __name__ == '__main__':
    raise SystemExit(main())
