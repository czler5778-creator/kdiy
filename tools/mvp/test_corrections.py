"""HTTP-level checks for the owner-correction interface (offline, isolated storage).

The suite covers the three-layer path: 卡牌平台 records the correction → optional registration
on the 协作平台 → the correction reaches the AI as owner-verified knowledge.
"""
import json
import os
import tempfile
import threading
import unittest
from http.server import HTTPServer
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, build_opener

sys_path_ready = False


def _ensure_path():
    global sys_path_ready
    if not sys_path_ready:
        import sys
        root = Path(__file__).resolve().parents[1]
        for sub in ('mvp', 'deck_rules', 'provenance'):
            sys.path.insert(0, str(root / sub))
        sys_path_ready = True


class CorrectionApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.store_path = Path(tempfile.gettempdir()) / 'kards-corrections-test.json'
        cls.store_path.unlink(missing_ok=True)
        os.environ['KARDS_CORRECTIONS_PATH'] = str(cls.store_path)
        # Tests must never append rows to the owner's collaboration registry: point the middle
        # layer at a closed port so the unavailable path is what gets exercised here.
        cls.previous_platform = os.environ.get('KARDS_PLATFORM_URL')
        os.environ['KARDS_PLATFORM_URL'] = 'http://127.0.0.1:1'
        import server as server_module
        cls.module = server_module
        cls.code = (Path(__file__).resolve().parents[2] / 'artifacts/item-0001/example-code.txt').read_text(
            encoding='utf-8').strip()

        class Handler(server_module.Handler):
            def log_message(self, *args):
                pass

        cls.httpd = HTTPServer(('127.0.0.1', 0), Handler)
        cls.thread = threading.Thread(target=cls.httpd.serve_forever, daemon=True)
        cls.thread.start()
        cls.origin = 'http://127.0.0.1:' + str(cls.httpd.server_port)

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()
        cls.thread.join()
        cls.store_path.unlink(missing_ok=True)
        os.environ.pop('KARDS_CORRECTIONS_PATH', None)
        if cls.previous_platform is None:
            os.environ.pop('KARDS_PLATFORM_URL', None)
        else:
            os.environ['KARDS_PLATFORM_URL'] = cls.previous_platform

    def post(self, path, payload):
        request = Request(self.origin + path, data=json.dumps(payload).encode(),
                          headers={'Content-Type': 'application/json', 'Origin': self.origin,
                                   'Host': self.origin.split('//')[1]})
        try:
            with build_opener().open(request, timeout=60) as response:
                return response.status, json.loads(response.read())
        except HTTPError as error:
            return error.code, json.loads(error.read() or b'{}')

    def get(self, path):
        request = Request(self.origin + path, headers={'Origin': self.origin,
                                                       'Host': self.origin.split('//')[1]})
        with build_opener().open(request, timeout=60) as response:
            return response.status, json.loads(response.read())

    def test_catalogue_lists_the_vocabulary(self):
        status, body = self.get('/api/corrections')
        self.assertEqual(status, 200)
        self.assertIn('removal', body['vocabulary']['roles'])
        self.assertIn('denial', body['vocabulary']['roles'])
        self.assertIn('ITEM-0043', body['vocabulary']['destinations'])
        self.assertIn('chain', body)

    def test_save_edit_disable_roundtrip(self):
        status, body = self.post('/api/corrections/save', {
            'kind': 'card_role', 'title': '返回手牌判为断水', 'finding': '程序判断错误', 'scope': 'global',
            'source': '所有者', 'body': '返回手牌不处理场上威胁。',
            'matcher': {'card_ids': ['wolfpack']}, 'verdict': {'role': 'denial'}})
        self.assertEqual(status, 200)
        ident = body['saved']['id']
        self.assertEqual(body['saved']['revision'], 1)

        status, body = self.post('/api/corrections/save', {
            'id': ident, 'expected_revision': 1, 'kind': 'card_role', 'title': '返回手牌判为断水（含弃牌）',
            'finding': '程序判断错误', 'scope': 'global', 'source': '所有者', 'body': '补充弃牌也算断水。',
            'matcher': {'card_ids': ['wolfpack', 'km_admiral_hipper']}, 'verdict': {'role': 'denial'}})
        self.assertEqual(status, 200)
        self.assertEqual(body['saved']['revision'], 2)

        status, body = self.post('/api/corrections/disable', {'id': ident, 'expected_revision': 2})
        self.assertEqual(status, 200)
        row = next(r for r in body['corrections'] if r['id'] == ident)
        self.assertFalse(row['active'])
        self.assertEqual(row['revision'], 3)

    def test_stale_revision_is_refused(self):
        status, body = self.post('/api/corrections/save', {
            'kind': 'card_role', 'title': '并发检查', 'finding': '程序判断错误', 'scope': 'global',
            'body': 'x', 'matcher': {'card_ids': ['wolfpack']}, 'verdict': {'role': 'denial'}})
        ident = body['saved']['id']
        status, body = self.post('/api/corrections/save', {
            'id': ident, 'expected_revision': 99, 'kind': 'card_role', 'title': '并发检查', 'finding': '程序判断错误',
            'scope': 'global', 'body': 'x', 'matcher': {'card_ids': ['wolfpack']}, 'verdict': {'role': 'denial'}})
        self.assertEqual(status, 400)
        self.assertIn('已变化', body['error'])

    def test_illegal_role_is_refused_with_the_allowed_values(self):
        status, body = self.post('/api/corrections/save', {
            'kind': 'card_role', 'title': '错误角色', 'finding': '程序判断错误', 'body': 'x',
            'matcher': {'card_ids': ['wolfpack']}, 'verdict': {'role': '不存在的角色'}})
        self.assertEqual(status, 400)
        self.assertIn('角色判定', body['error'])

    def test_empty_matcher_is_refused(self):
        status, body = self.post('/api/corrections/save', {
            'kind': 'card_role', 'title': '空匹配', 'finding': '程序判断错误', 'body': 'x',
            'matcher': {}, 'verdict': {'role': 'denial'}})
        self.assertEqual(status, 400)
        self.assertIn('匹配条件不能为空', body['error'])

    def test_registration_on_the_collaboration_platform_is_reported_honestly(self):
        """The middle layer may be down; the answer must say so instead of inventing an item id."""
        self.post('/api/corrections/save', {
            'kind': 'card_role', 'title': '用于登记的纠错', 'finding': '程序判断错误', 'scope': 'global',
            'body': 'x', 'matcher': {'card_ids': ['wolfpack']}, 'verdict': {'role': 'denial'}})
        status, body = self.post('/api/corrections/register', {})
        self.assertEqual(status, 200)
        self.assertIn(body['result'], ('REGISTERED', 'PLATFORM_UNAVAILABLE', 'PLATFORM_REFUSED',
                                       'ALREADY_REGISTERED', 'PLATFORM_ID_COUNT_MISMATCH'))
        self.assertIn('proposed', body)
        if body['result'] == 'REGISTERED':
            self.assertTrue(body['created'])
            self.assertTrue(all(item['work_item'] for item in body['corrections']))
        elif body['result'] not in ('ALREADY_REGISTERED',):
            self.assertIn('detail', body)

    def test_chain_view_reports_all_three_layers(self):
        status, body = self.get('/api/corrections')
        chain = body['chain']
        self.assertEqual(chain['card_platform']['role'], '记录并执行纠错')
        self.assertEqual(chain['collaboration_platform']['role'], '登记为工作项并回传ID')
        self.assertEqual(chain['ai']['role'], '作为所有者已核实知识收到纠错')
        self.assertIn('url', chain['collaboration_platform'])

    def test_understand_ai_receives_the_corrections_as_owner_verified_knowledge(self):
        """Layer 3: the correction must actually be in the payload the model receives."""
        captured = {}
        stub = {'provenance': {'game_version': 218}, 'axes': [], 'pairs': [], 'matched_plans': [],
                'phases': [], 'unclassified': [], 'limitations': [], 'summary': 'stub',
                'strategy': {'label': 'stub', 'main_axis': 'stub', 'summary': 'stub', 'win_condition': 'stub',
                             'corrections_applied': []}}

        def fake_model_call(context, profile=None, reminder=None, instruction_suffix=None):
            captured['context'] = context
            return {'summary': 's', 'axes': [], 'pairs': [], 'phases': [], 'uncertainties': ['x'],
                    'strategy': {'label': 'l', 'main_axis': 'm', 'summary': 's', 'win_condition': 'w'},
                    'assessment': {'verdict': 'v', 'dimensions': [{'dimension': 'd', 'level': 'l', 'evidence': 'e'}]},
                    'suggestions': []}

        self.post('/api/corrections/save', {
            'kind': 'card_role', 'title': '返回手牌判为断水', 'finding': '程序判断错误', 'scope': 'global',
            'source': '所有者', 'body': '返回手牌属于断水。', 'matcher': {'effect_contains': '返回手牌'},
            'verdict': {'role': 'denial'}})
        original_call, original_understand = self.module.model_call, self.module.understand
        self.module.model_call = fake_model_call
        self.module.understand = lambda *a, **k: stub
        try:
            status, body = self.post('/api/understand-ai',
                                     {'code': self.code, 'mode': 'standard', 'goal': '', 'model_id': None})
        finally:
            self.module.model_call, self.module.understand = original_call, original_understand
        self.assertEqual(status, 200)
        knowledge = (captured.get('context') or {}).get('owner_corrections')
        self.assertIsNotNone(knowledge, 'AI context must carry owner_corrections')
        self.assertTrue(knowledge['owner_verified'])
        self.assertGreaterEqual(knowledge['corrections'], 1)
        self.assertIn('不得自行推翻', knowledge['instruction'])

    def test_analysis_reports_zero_applications_when_nothing_matches(self):
        """A recorded correction that matches no card must not be claimed as applied."""
        self.module.CORRECTIONS.save({'kind': 'card_role', 'title': '只针对狼群战术', 'finding': '程序判断错误',
                                      'scope': 'global', 'body': 'x', 'matcher': {'card_ids': ['wolfpack']},
                                      'verdict': {'role': 'denial'}})
        status, body = self.post('/api/understand', {'code': self.code, 'mode': 'standard', 'goal': ''})
        self.assertEqual(status, 200)
        plan = body['strategy']
        self.assertIn('corrections_applied', plan)
        cards = {c['card_id'] for c in body.get('cards') or []}
        if 'wolfpack' in cards:
            self.assertTrue(any(row['role'] == 'denial' for row in plan['corrections_applied']))
            self.assertIn('已应用所有者纠错', plan['basis'])
        else:
            self.assertEqual(plan['corrections_applied'], [])
            self.assertNotIn('已应用所有者纠错', plan['basis'])


class CorrectionApplicationTests(unittest.TestCase):
    """The correction is applied by the program, and reaches the AI as owner-verified knowledge."""

    @classmethod
    def setUpClass(cls):
        _ensure_path()
        from engine import Catalog
        from corrections import CorrectionStore
        cls.catalog = Catalog()
        cls.store_path = Path(tempfile.gettempdir()) / 'kards-corrections-apply-test.json'
        cls.store_path.unlink(missing_ok=True)
        cls.store = CorrectionStore(cls.store_path)

    @classmethod
    def tearDownClass(cls):
        cls.store_path.unlink(missing_ok=True)

    def classic_deck_with(self, include):
        from engine import validate
        limits = {'Standard': 4, 'Limited': 3, 'Special': 2, 'Elite': 1}
        cards = []
        for ident in include:
            card = self.catalog.cards[ident]
            cards.append({'card_id': ident, 'count': min(limits[card['rarity']], 2)})
        total = sum(c['count'] for c in cards)
        for ident in sorted(self.catalog.cards):
            if total >= 39:
                break
            card = self.catalog.cards[ident]
            if ident in include or not card['collectible'] or card['cost'] is None:
                continue
            if card['rarity'] == 'Elite' and not card['reserved']:
                continue
            if 'Germany' not in {card['faction'], card['exile']}:
                continue
            take = min(limits[card['rarity']], 39 - total)
            if take <= 0:
                continue
            cards.append({'card_id': ident, 'count': take})
            total += take
        deck = {'main': 'Germany', 'ally': None, 'hq': self.catalog.profile['nations']['Germany']['hq'],
                'cards': cards}
        check = validate({'game_version': 218, 'mode': 'classic', 'deck': deck, 'constraints': {}},
                         self.catalog.profile)
        return deck if check['valid'] else None

    def test_owner_role_rule_changes_the_next_analysis(self):
        from understanding import analyze
        deck = self.classic_deck_with(['wolfpack', 'km_admiral_hipper'])
        if deck is None:
            self.skipTest('no valid classic deck could be assembled for the fixture cards')
        before = analyze(self.catalog, deck, 'classic')['strategy']
        self.assertEqual(before['corrections_applied'], [])
        self.store.save({'kind': 'card_role', 'title': '狼群战术只算断水', 'finding': '程序判断错误',
                         'scope': 'global', 'source': '所有者', 'body': '返回手牌属于断水。',
                         'matcher': {'card_ids': ['wolfpack']}, 'verdict': {'role': 'none'}})
        rules = self.store.list(active_only=True)
        after = analyze(self.catalog, deck, 'classic', corrections=rules)['strategy']
        self.assertTrue(any(row['card_id'] == 'wolfpack' for row in after['corrections_applied']))
        self.assertIn('已应用所有者纠错', after['basis'])

    def test_uncertainty_route_override_wins_and_says_so(self):
        from understanding import route_uncertainties
        self.store.save({'kind': 'uncertainty_route', 'title': '这类问题归人评',
                         'finding': '需要更多依据', 'scope': 'global', 'source': '所有者',
                         'body': '依靠单一来源的稳定性只能人评。',
                         'matcher': {'route_keywords': ['稳定性']}, 'verdict': {'destination': 'ITEM-0015'}})
        rules = self.store.list(active_only=True)
        routed = route_uncertainties(['减费链依赖单一来源，稳定性未验证'], 'AI', corrections=rules)
        row = routed['items'][0]
        self.assertEqual(row['category'], '所有者已判定')
        self.assertEqual(row['destination'], 'ITEM-0015')
        self.assertIn('owner_rule', row)

    def test_corrections_reach_the_ai_payload_as_owner_verified_knowledge(self):
        from corrections import ai_knowledge
        self.store.save({'kind': 'card_role', 'title': '狼群战术只算断水', 'finding': '程序判断错误',
                         'scope': 'global', 'source': '所有者', 'body': '返回手牌属于断水。',
                         'matcher': {'card_ids': ['wolfpack']}, 'verdict': {'role': 'denial'}})
        self.store.save({'kind': 'uncertainty_route', 'title': '这类问题归人评', 'finding': '需要更多依据',
                         'scope': 'global', 'source': '所有者', 'body': '靠单一来源的稳定性只能人评。',
                         'matcher': {'route_keywords': ['稳定性']}, 'verdict': {'destination': 'ITEM-0015'}})
        knowledge = ai_knowledge(self.store.list(active_only=True))
        self.assertEqual(knowledge['corrections'], 2)
        self.assertTrue(all(row['source'] for row in knowledge['items']))
        self.assertIn('owner_verified', knowledge)
        self.assertTrue(knowledge['owner_verified'])
        self.assertIn('不得自行推翻', knowledge['instruction'])



class CorrectionRegistrationSuccessTests(unittest.TestCase):
    """轮 423：补上验收第 4 点的**成功路径**（原来只测到 PATFORM_UNAVAILABLE 分支）。

    用 mock 模拟平台 preview→create 返回成功，验证：
      ① 写回 work_item 编号；② 再次登记返回 ALREADY_REGISTERED（不重复提交）；
      ③ preview 被调用时带 rows_before，create 带 confirm=True（两步确认）；
      ④ 平台返回编号数量不符时如实报 PLATFORM_ID_COUNT_MISMATCH 且不写回。
    """
    def setUp(self):
        _ensure_path()
        import corrections
        self.corrections = corrections
        self.tmp = tempfile.TemporaryDirectory()
        self.store = corrections.CorrectionStore(str(Path(self.tmp.name) / 'corrections.json'))
        self.row = self.store.save({'kind': 'card_role', 'title': '成功路径纠错',
                                   'finding': '程序判断错误', 'scope': 'global',
                                   'body': '测试主体', 'matcher': {'card_ids': ['wolfpack']},
                                   'verdict': {'role': 'denial'}})

    def tearDown(self):
        self.tmp.cleanup()

    def _mock(self, created_ids, preview_rows=0):
        calls = []

        def fake_get(path, timeout=8):
            calls.append(('get', path))
            return 200, {'name': 'test-platform'}

        def fake_request(path, payload, timeout=10):
            calls.append((path, payload))
            if path == '/api/item/preview':
                return 200, {'preview': {'rows_before': preview_rows}}
            # 平台真实返回形态：created 是工作项编号字符串列表（core.create_items 的 created[0]）
            return 200, {'created': list(created_ids)}

        return calls, fake_get, fake_request

    def test_registered_path_writes_back_ids_and_is_idempotent(self):
        calls, fake_get, fake_request = self._mock(['ITEM-0999'])
        from unittest import mock
        with mock.patch.object(self.corrections, '_platform_get', fake_get), \
                mock.patch.object(self.corrections, '_platform_request', fake_request):
            answer = self.corrections.register_on_platform(self.store)
            self.assertEqual(answer['result'], 'REGISTERED')
            self.assertTrue(answer['created'])
            rows = self.store.list(active_only=True)
            self.assertTrue(all(row.get('work_item') for row in rows), rows)
            second = self.corrections.register_on_platform(self.store)
        self.assertEqual(second['result'], 'ALREADY_REGISTERED')
        preview = [call for call in calls if call[0] == '/api/item/preview']
        create = [call for call in calls if call[0] == '/api/item/create']
        self.assertEqual(len(preview), 1)
        self.assertEqual(len(create), 1)
        self.assertEqual(create[0][1].get('confirm'), True)
        self.assertIn('rows_before', create[0][1])

    def test_id_count_mismatch_is_reported_and_not_written_back(self):
        calls, fake_get, fake_request = self._mock([])
        from unittest import mock
        with mock.patch.object(self.corrections, '_platform_get', fake_get), \
                mock.patch.object(self.corrections, '_platform_request', fake_request):
            answer = self.corrections.register_on_platform(self.store)
        self.assertEqual(answer['result'], 'PLATFORM_ID_COUNT_MISMATCH')
        self.assertFalse(any(row.get('work_item') for row in self.store.list(active_only=True)))


if __name__ == '__main__':
    import json as _json
    import unittest as _unittest
    suite = _unittest.TestSuite([_unittest.defaultTestLoader.loadTestsFromTestCase(klass)
                                 for klass in (CorrectionApiTests, CorrectionApplicationTests,
                                            CorrectionRegistrationSuccessTests)])
    result = _unittest.TextTestRunner(verbosity=2).run(suite)
    receipt = {'result': 'PASS' if result.wasSuccessful() else 'FAIL', 'test_groups': result.testsRun,
               'failures': len(result.failures), 'errors': len(result.errors),
               'scope': '纠错接口、程序内应用、待核查去向覆盖、三级链路与AI投递、登记成功路径（mock 平台）；离线，且不写协作平台登记册',
               'records': ['纠错可记录／改修订／停用，过期修订与非法角色被拒，空匹配被拒',
                           '命中纠错的分析会列出应用明细并把"已应用所有者纠错"写进依据',
                           '不匹配时不得声称已应用',
                           '待核查问题命中纠错后类别为"所有者已判定"并按判定归类',
                           '协作平台不可用或拒绝时如实报告，不伪造工作项编号',
                           'AI 上下文确实带上 owner_corrections，且包含不得自行推翻所有者的约束'],
               'external_model_called': False,
               'collaboration_platform_written': False,
               'registration_success_path': 'mock preview→create：写回编号、重复提交 ALREADY_REGISTERED、数量不符不写回'}
    target = Path(__file__).resolve().parents[2] / 'artifacts/understanding/corrections-tests.json'
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(_json.dumps(receipt, ensure_ascii=False, indent=2), encoding='utf-8')
    print(_json.dumps(receipt, ensure_ascii=False))
    raise SystemExit(0 if result.wasSuccessful() else 1)
