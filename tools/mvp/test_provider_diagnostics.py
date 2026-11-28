"""Provider-failure classification: every failure mode must name itself, not one vague message.

Covers the reply shapes that used to collapse into "模型响应必须包含可解析的JSON换卡对象",
plus the bounded recovery that is allowed only on provider-reported evidence.
"""
import io
import json
import unittest
from unittest.mock import patch
from urllib.error import HTTPError, URLError
from engine import InputError, ModelResponseError, ProviderError, model_call

URL = 'https://api.deepseek.com/chat/completions'


class FakeOpener:
    """Stands in for build_opener(); each call consumes the next queued outcome."""
    def __init__(self, outcomes):
        self.outcomes = list(outcomes)
        self.calls = []

    def open(self, request, timeout=None):
        self.calls.append({'body': json.loads(request.data), 'timeout': timeout})
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return _FakeResponse(outcome)


class _FakeResponse:
    def __init__(self, payload):
        self.payload = payload

    def read(self, size=None):
        if isinstance(self.payload, bytes):
            return self.payload
        return json.dumps(self.payload).encode()

    def __enter__(self):
        return self

    def __exit__(self, *exception):
        return False


def reply(content, finish='stop', extra_choice=None):
    choice = {'message': {'content': content}, 'finish_reason': finish}
    if extra_choice:
        choice.update(extra_choice)
    return {'choices': [choice], 'usage': {'total_tokens': 1}}


class ProviderDiagnosticsTests(unittest.TestCase):
    def profile(self):
        return {'url': URL, 'model': 'deepseek-flash', 'key': 'fixture-secret'}

    def call_with(self, outcomes, context=None):
        opener = FakeOpener(outcomes)
        with patch('engine.build_opener', return_value=opener):
            try:
                value = model_call(context or {}, self.profile())
                error = None
            except Exception as caught:  # classified below by the assertions
                value, error = None, caught
        return value, error, opener

    def assert_no_secret(self, error):
        self.assertNotIn('fixture-secret', str(error))
        self.assertNotIn('fixture-secret', repr(getattr(error, 'args', ())))

    # ---- transport and HTTP -------------------------------------------------

    def test_http_status_is_a_provider_error_with_hint(self):
        value, error, opener = self.call_with([HTTPError(URL, 401, 'failure', {}, io.BytesIO(b''))])
        self.assertIsNone(value)
        self.assertIsInstance(error, ProviderError)
        self.assertIsInstance(error, InputError)
        self.assertIn('HTTP 401', str(error))
        self.assertEqual(len(opener.calls), 1)
        self.assert_no_secret(error)

    def test_connection_failure_is_a_provider_error(self):
        value, error, opener = self.call_with([URLError('getaddrinfo failed')])
        self.assertIsInstance(error, ProviderError)
        self.assertIn('无法连接模型服务', str(error))
        self.assertEqual(len(opener.calls), 1)

    def test_oversized_response_is_rejected(self):
        value, error, opener = self.call_with([b'x' * 2_000_001])
        self.assertIsInstance(error, ModelResponseError)
        self.assertIn('过大', str(error))

    # ---- envelope shapes ----------------------------------------------------

    def test_non_json_envelope_names_the_envelope(self):
        value, error, opener = self.call_with([b'<html>gateway timeout</html>'])
        self.assertIsInstance(error, ModelResponseError)
        self.assertIn('HTTP响应不是JSON', str(error))
        self.assertEqual(len(opener.calls), 1)

    def test_missing_choices_reports_service_error_text(self):
        value, error, opener = self.call_with([{'error': {'message': 'model not found'}}])
        self.assertIsInstance(error, ModelResponseError)
        self.assertIn('未返回choices', str(error))
        self.assertIn('model not found', str(error))

    def test_empty_choices_list_is_rejected(self):
        value, error, opener = self.call_with([{'choices': []}])
        self.assertIsInstance(error, ModelResponseError)
        self.assertIn('未返回choices', str(error))

    def test_null_message_retries_then_reports_empty(self):
        value, error, opener = self.call_with([{'choices': [{'message': None, 'finish_reason': 'stop'}]},
                                              {'choices': [{'message': None, 'finish_reason': 'stop'}]},
                                              {'choices': [{'message': None, 'finish_reason': 'stop'}]}])
        self.assertIsInstance(error, InputError)
        self.assertIn('空内容', str(error))
        self.assertEqual(len(opener.calls), 3)

    def test_empty_content_retries_then_reports_empty(self):
        value, error, opener = self.call_with([reply('   '), reply(''), reply('')])
        self.assertIsInstance(error, InputError)
        self.assertIn('空内容', str(error))
        self.assertEqual(len(opener.calls), 3)
        self.assertTrue(opener.calls[1]['body']['messages'][1]['content'].endswith('不使用Markdown代码块。'))

    # ---- content shapes -----------------------------------------------------

    def test_unparseable_content_reports_truncated_text(self):
        value, error, opener = self.call_with([reply('当然可以，下面是分析：'), reply('当然可以，下面是分析：')])
        self.assertIsInstance(error, ModelResponseError)
        self.assertIn('不是完整JSON', str(error))
        self.assertIn('当然可以', str(error))
        self.assertEqual(len(opener.calls), 2)
        self.assert_no_secret(error)

    def test_json_array_content_is_reported_as_unparseable_object(self):
        value, error, opener = self.call_with([reply('[]')])
        self.assertIsNone(value)
        self.assertIsInstance(error, ModelResponseError)
        self.assertIn('不是JSON对象', str(error))
        self.assertEqual(len(opener.calls), 1)

    def test_json_object_content_is_returned(self):
        value, error, opener = self.call_with([reply('{"changes":[]}')])
        self.assertEqual(value, {'changes': []})
        self.assertIsNone(error)
        self.assertEqual(opener.calls[0]['body']['max_tokens'], 4096)
        self.assertEqual(opener.calls[0]['body']['thinking'], {'type': 'disabled'})
        self.assertEqual(opener.calls[0]['timeout'], 120)

    def test_trailing_second_document_keeps_the_first_object(self):
        """Measured live: a complete report followed by extra text must still be usable."""
        value, error, opener = self.call_with([reply('{"suggestions":[{"action":"a","reason":"b","expected":"c"}]}\n'
                                                     '{"note":"额外说明"}')])
        self.assertIsNone(error)
        self.assertEqual(list(value), ['suggestions'])
        self.assertEqual(len(opener.calls), 1)

    def test_fenced_json_object_is_accepted(self):
        value, error, opener = self.call_with([reply('```json\n{"changes":[]}\n```')])
        self.assertEqual(value, {'changes': []})
        self.assertIsNone(error)

    # ---- bounded recovery ---------------------------------------------------

    def test_truncated_json_is_retried_with_a_larger_budget(self):
        value, error, opener = self.call_with([reply('{"changes":[{"remove_id":"a"', 'length'),
                                                reply('{"changes":[]}')])
        self.assertEqual(value, {'changes': []})
        self.assertIsNone(error)
        self.assertEqual([call['body']['max_tokens'] for call in opener.calls], [4096, 8192])

    def test_cut_off_json_reported_as_stop_is_still_retried_larger(self):
        """Observed live: the provider can return a cut-off report with finish_reason=stop."""
        value, error, opener = self.call_with([reply('{"summary":"很长的一段中文说明，随即中断', 'stop'),
                                                reply('{"changes":[]}')])
        self.assertEqual(value, {'changes': []})
        self.assertEqual([call['body']['max_tokens'] for call in opener.calls], [4096, 8192])

    def test_cut_off_json_after_retry_names_the_budget_and_the_reason(self):
        value, error, opener = self.call_with([reply('{"summary":"中断', 'stop'), reply('{"summary":"中断', 'stop')])
        self.assertIsInstance(error, ModelResponseError)
        self.assertIn('疑似被输出长度截断', str(error))
        self.assertIn('4096→8192', str(error))
        self.assertEqual(len(opener.calls), 2)

    def test_truncation_after_retry_reports_the_token_budget(self):
        value, error, opener = self.call_with([reply('{"changes":[', 'length'), reply('{"changes":[', 'length')])
        self.assertIsInstance(error, ModelResponseError)
        self.assertIn('4096→8192', str(error))
        self.assertIn('输出长度上限截断', str(error))
        self.assertEqual(len(opener.calls), 2)

    def test_large_workflow_budget_is_not_retried_past_the_ceiling(self):
        value, error, opener = self.call_with([reply('{"cards":[', 'length')], {'task': 'build', 'workflow': True})
        self.assertIsInstance(error, ModelResponseError)
        self.assertIn('8192→8192', str(error))
        self.assertEqual(len(opener.calls), 1)
        self.assertEqual(opener.calls[0]['body']['max_tokens'], 8192)

    def test_understand_instruction_requires_axis_effect_and_concrete_slots(self):
        """The shipped prompt carries the wording that the A/B measured as most useful."""
        opener = FakeOpener([reply('{"summary":"s","axes":[],"pairs":[],"phases":[],"uncertainties":["x"]}')])
        with patch('engine.build_opener', return_value=opener):
            model_call({'task': 'understand'}, self.profile())
        instruction = opener.calls[0]['body']['messages'][0]['content']
        for phrase in ('强化主轴', '改变主轴', '不要给没有具体卡位的笼统建议', 'deck_plan'):
            self.assertIn(phrase, instruction)

    def test_instruction_suffix_is_opt_in(self):
        """The A/B hook must not change the shipped instruction unless it is passed."""
        opener = FakeOpener([reply('{"changes":[]}'), reply('{"changes":[]}')])
        with patch('engine.build_opener', return_value=opener):
            model_call({}, self.profile())
            model_call({}, self.profile(), instruction_suffix='额外要求')
        self.assertNotIn('额外要求', opener.calls[0]['body']['messages'][0]['content'])
        self.assertIn('额外要求', opener.calls[1]['body']['messages'][0]['content'])

    def test_understand_report_may_use_a_third_larger_budget(self):
        """The long understand report earns one more step (8192 -> 16384) when still truncated."""
        value, error, opener = self.call_with([reply('{"summary":"a', 'length'), reply('{"summary":"a', 'length'),
                                               reply('{"changes":[]}')], {'task': 'understand'})
        self.assertEqual(value, {'changes': []})
        self.assertEqual([call['body']['max_tokens'] for call in opener.calls], [4096, 8192, 16384])

    def test_retry_is_skipped_when_the_content_is_valid_json_of_the_wrong_shape(self):
        value, error, opener = self.call_with([reply('[1,2,3]'), reply('[1,2,3]')])
        self.assertIsInstance(error, ModelResponseError)
        self.assertIn('不是JSON对象', str(error))
        self.assertEqual(len(opener.calls), 1)

    def test_understand_ai_reports_the_real_failure_not_a_generic_500(self):
        """The service must answer with the classified reason instead of "内部错误"."""
        import threading
        from http.server import HTTPServer
        from pathlib import Path
        from urllib.request import Request, build_opener
        import server as server_module

        class Handler(server_module.Handler):
            def log_message(self, *args):
                pass

        catalog = server_module.CATALOG
        code_file = Path(__file__).resolve().parents[2] / 'artifacts/item-0001/example-code.txt'
        code = catalog.export(catalog.parse(code_file.read_text(encoding='utf-8')))
        failure = ModelResponseError('模型响应不是可解析的JSON对象（内容不是JSON（Expecting value））')
        stub = {'provenance': {'game_version': 218}, 'axes': [], 'pairs': [], 'matched_plans': [],
                'phases': [], 'unclassified': [], 'limitations': [], 'summary': 'stub',
                'strategy': {'label': 'stub', 'main_axis': 'stub', 'summary': 'stub', 'win_condition': 'stub'}}
        with patch('server.model_call', side_effect=failure), patch('server.understand', return_value=stub), \
             patch('server.LEARNING') as learning:
            learning.retrieve.return_value = {}
            httpd = HTTPServer(('127.0.0.1', 0), Handler)
            thread = threading.Thread(target=httpd.serve_forever, daemon=True)
            thread.start()
            try:
                origin = 'http://127.0.0.1:' + str(httpd.server_port)
                body = json.dumps({'code': code, 'mode': 'standard', 'goal': '', 'model_id': None}).encode()
                request = Request(origin + '/api/understand-ai', data=body,
                                  headers={'Content-Type': 'application/json',
                                           'Host': '127.0.0.1:' + str(httpd.server_port), 'Origin': origin})
                try:
                    with build_opener().open(request, timeout=30) as response:
                        status, payload = response.status, json.loads(response.read())
                except Exception as http_error:
                    status, payload = http_error.code, json.loads(http_error.read())
            finally:
                httpd.shutdown()
                httpd.server_close()
                thread.join()
        self.assertEqual(status, 422)
        self.assertEqual(payload.get('stage'), 'model_response')
        self.assertIn('不是', payload.get('error'))
        self.assertNotIn('内部错误', payload.get('error'))


class RefineRetryTests(unittest.TestCase):
    """A rejected AI report is a fixable model mistake: it must be told what was wrong."""

    def setUp(self):
        from engine import ROOT
        from engine import Catalog
        from understanding import analyze
        self.catalog = Catalog()
        self.deck = self.catalog.parse((ROOT / 'artifacts/item-0001/example-code.txt').read_text(encoding='utf-8'))
        self.local = analyze(self.catalog, self.deck, 'standard', '')
        self.ids = [e['card_id'] for e in self.deck['cards']]
        self.context = {'task': 'understand', 'goal': ''}

    def report(self, rows=None):
        return {'summary': '受控测试报告', 'axes': rows if rows is not None else
                [{'name': '受控轴', 'card_ids': self.ids[:2], 'description': '描述', 'conditions': '条件'}],
                'pairs': [], 'phases': [], 'uncertainties': ['时序未验证']}

    def test_hallucinated_ids_trigger_one_correction_with_the_reason(self):
        from understanding import refine
        accepted = []
        reminder = {}

        def call(context, profile, correction=None):
            accepted.append(True)
            if correction:
                reminder['text'] = correction
                return self.report()
            return self.report([{'name': '伪造轴', 'card_ids': ['not_in_deck'], 'description': 'x', 'conditions': 'y'}])

        result = refine(self.catalog, self.local, self.context, {'model': 'stub'}, call, self.deck)
        self.assertEqual(len(accepted), 2)
        self.assertIn('not_in_deck', reminder['text'])
        self.assertEqual(result['ai']['axes'][0]['name'], '受控轴')

    def test_persistent_contract_failure_reports_the_last_reason(self):
        from understanding import refine
        calls = []

        def call(context, profile, correction=None):
            calls.append(correction)
            return self.report([{'name': '伪造轴', 'card_ids': ['not_in_deck'], 'description': 'x', 'conditions': 'y'}])

        with self.assertRaises(InputError) as caught:
            refine(self.catalog, self.local, self.context, {'model': 'stub'}, call, self.deck)
        self.assertEqual(len(calls), 2)
        self.assertIn('第2次仍未通过程序校验', str(caught.exception))
        self.assertIn('not_in_deck', str(caught.exception))

    def test_missing_summary_names_the_field(self):
        from understanding import refine

        def call(context, profile, correction=None):
            broken = self.report()
            broken.pop('summary')
            return broken

        with self.assertRaises(InputError) as caught:
            refine(self.catalog, self.local, self.context, {'model': 'stub'}, call, self.deck)
        self.assertIn('summary', str(caught.exception))

    def test_oversized_axes_list_names_the_limit(self):
        from understanding import enrich
        rows = self.report()['axes'] * 9
        with self.assertRaises(InputError) as caught:
            enrich(self.catalog, self.local, self.report(rows), self.deck)
        self.assertIn('不超过8项', str(caught.exception))


if __name__ == '__main__':
    import unittest
    from engine import ROOT
    suite = unittest.TestSuite([unittest.defaultTestLoader.loadTestsFromTestCase(klass)
                                for klass in (ProviderDiagnosticsTests, RefineRetryTests)])
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    receipt = {'result': 'PASS' if result.wasSuccessful() else 'FAIL', 'test_groups': result.testsRun,
               'failures': len(result.failures), 'errors': len(result.errors),
               'scope': 'Provider-failure classification, bounded recovery and AI-report correction; no external model call',
               'records': ['HTTP status/connection failures name the provider stage',
                           'non-JSON envelope, missing choices, null message and empty content are distinguished',
                           'truncated JSON retries once with a larger output budget, then names the budget',
                           'the understand-AI route answers 422 with the classified reason, not a generic 500',
                           'a rejected AI report is re-asked once with the exact rejected card_id/field named'],
               'external_model_called': False}
    target = ROOT / 'artifacts/understanding/provider-diagnostics.json'
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(receipt, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(receipt, ensure_ascii=False))
    raise SystemExit(0 if result.wasSuccessful() else 1)
