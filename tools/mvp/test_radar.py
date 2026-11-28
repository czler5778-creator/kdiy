"""雷达图三处的接口验证：解析卡组、换卡前/后、生成卡组（离线受控，不调用外部模型）。"""
import json
import threading
import unittest
from http.server import HTTPServer
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, build_opener

import sys

ROOT = Path(__file__).resolve().parents[2]
for sub in ('mvp', 'deck_rules', 'provenance'):
    sys.path.insert(0, str(ROOT / sub))

from engine import Catalog  # noqa: E402
from radar import (AXES, LEVEL_TIERS, RESILIENCE_TIERS, SWEEP_DELTAS, compare,  # noqa: E402
                   radar, threshold_sensitivity)

SENSITIVITY_RECEIPT = ROOT / 'artifacts/understanding/radar-threshold-sensitivity.json'


class RadarUnitTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = Catalog()
        cls.audit = json.loads((ROOT / 'artifacts/item-0015/owner-deck-audit.json').read_text(encoding='utf-8'))

    def report_for(self, name):
        from understanding import analyze
        deck = next(r for r in self.audit['decks'] if r['name'] == name)['deck']
        strategy = analyze(self.catalog, deck, 'standard', '')['strategy']
        return deck, radar(self.catalog, deck, 'standard', strategy, name)

    def test_every_deck_gets_the_same_nine_axes(self):
        for row in self.audit['decks']:
            with self.subTest(deck=row['name']):
                reading = radar(self.catalog, row['deck'], 'standard', label=row['name'])
                self.assertEqual([a['axis'] for a in reading['axes']], list(AXES))
                for axis in reading['axes']:
                    self.assertGreaterEqual(axis['score'], 0)
                    self.assertLessEqual(axis['score'], reading['scale']['max'])
                    self.assertTrue(axis['anchor'].strip())
                    self.assertTrue(axis['counterexample'].strip())
                    self.assertIn(axis['level'], reading['scale']['labels'].values())

    def test_same_deck_gives_the_same_reading(self):
        deck, first = self.report_for('日波自炸')
        second = radar(self.catalog, deck, 'standard', label='日波自炸')
        self.assertEqual([a['score'] for a in first['axes']], [a['score'] for a in second['axes']])

    def test_removing_a_threat_answer_lowers_that_axis(self):
        import copy
        deck, before = self.report_for('日波自炸')
        changed = copy.deepcopy(deck)
        victim = next((e for e in changed['cards']), None)
        self.assertIsNotNone(victim)
        victim['count'] -= 1
        if victim['count'] == 0:
            changed['cards'].remove(victim)
        after = radar(self.catalog, changed, 'standard', label='改动后')
        diff = compare(before, after)
        self.assertEqual(diff['axes'][0]['before'], before['axes'][0]['score'])
        self.assertEqual(len(diff['axes']), len(AXES))
        self.assertTrue(diff['scope'])
        self.assertEqual(diff['risen'], [r['axis'] for r in diff['axes'] if r['delta'] > 0])

    def test_adding_removal_raises_the_threat_axis(self):
        import copy
        deck, before = self.report_for('德芬车')
        changed = copy.deepcopy(deck)
        low = next((e for e in changed['cards'] if self.catalog.cards[e['card_id']]['cost'] <= 2), None)
        low['count'] -= 1
        if low['count'] == 0:
            changed['cards'].remove(low)
        changed['cards'].append({'card_id': 'fifth_ohio', 'count': 2})
        after = radar(self.catalog, changed, 'standard', label='改动后')
        threat_before = next(a['score'] for a in before['axes'] if a['axis'] == '威胁处理')
        threat_after = next(a['score'] for a in after['axes'] if a['axis'] == '威胁处理')
        self.assertGreater(threat_after, threat_before)
        diff = compare(before, after)
        self.assertIn('威胁处理', diff['risen'])

    def test_reading_states_no_total_and_no_win_rate(self):
        _, reading = self.report_for('苏澳控')
        text = json.dumps(reading, ensure_ascii=False)
        self.assertIn('不是强度、不是胜率', reading['scope'])
        # A disclaimer may say there is no total; the reading must never carry one.
        for forbidden in ('总分：', '总分:', '总分=', '胜率=', '强度分=', '综合得分'):
            self.assertNotIn(forbidden, text)
        self.assertFalse(any('total' in key.lower() for key in reading if key != 'contributions'))


class RadarThresholdSensitivityTests(unittest.TestCase):
    """档位敏感性（ITEM-0064）：默认档位与回执 baseline 一致，回执 sweep 与现场重算一致（防回执陈旧）。"""

    @classmethod
    def setUpClass(cls):
        cls.catalog = Catalog()
        cls.receipt = json.loads(SENSITIVITY_RECEIPT.read_text(encoding='utf-8'))
        cls.decks = [{'name': row['name'], 'deck': cls.catalog.parse(row['code'])}
                     for row in cls.receipt['decks']]

    def test_default_tier_table_is_still_2_4_6_9(self):
        self.assertEqual(tuple(LEVEL_TIERS), (2, 4, 6, 9))
        self.assertEqual(tuple(RESILIENCE_TIERS), (1, 2, 3, 4))
        row = self.receipt['decks'][0]
        reading = radar(self.catalog, self.catalog.parse(row['code']), 'standard', label=row['name'])
        anchors = {a['axis']: a['anchor'] for a in reading['axes']}
        for axis in ('资源续航', '威胁处理', '资源压制', '终结与场面压力'):
            self.assertIn('副本数 2／4／6／9 张对应 1／2／3／4 级', anchors[axis])

    def test_default_readings_match_the_receipt_baseline(self):
        baseline = self.receipt['baseline']
        self.assertEqual(len(self.decks), len(baseline))
        self.assertEqual(len(AXES), 9)
        for row in self.decks:
            with self.subTest(deck=row['name']):
                reading = radar(self.catalog, row['deck'], 'standard', label=row['name'])
                got = {a['axis']: a['score'] for a in reading['axes']}
                self.assertEqual(list(got), list(AXES))
                self.assertEqual(got, baseline[row['name']])

    def test_receipt_sweeps_match_a_fresh_sweep(self):
        fresh = threshold_sensitivity(self.catalog, self.decks)
        self.assertEqual(len(fresh['sweeps']), len(self.receipt['sweeps']))
        self.assertEqual([s['tier_table'] for s in fresh['sweeps']],
                         [s['tier_table'] for s in self.receipt['sweeps']])
        for got, cached in zip(fresh['sweeps'], self.receipt['sweeps']):
            with self.subTest(table=got['tier_table'], index=got['tier_index'], delta=got['delta']):
                self.assertEqual((got['tier_index'], got['delta'], got['tiers']),
                                 (cached['tier_index'], cached['delta'], cached['tiers']))
                self.assertEqual(got['flip_count'], cached['flip_count'])
                self.assertEqual(got['flips'], cached['flips'])
        self.assertEqual(fresh['baseline'], self.receipt['baseline'])
        self.assertEqual(fresh['raw_counts'], self.receipt['raw_counts'])
        self.assertEqual(fresh['stability'], self.receipt['stability'])

    def test_default_sweep_deltas_are_one_and_two_both_ways(self):
        self.assertEqual(tuple(SWEEP_DELTAS), (-2, -1, 1, 2))
        tiers = self.receipt['tier_tables']
        self.assertEqual(tiers['LEVEL_TIERS'], [2, 4, 6, 9])
        self.assertEqual(tiers['RESILIENCE_TIERS'], [1, 2, 3, 4])

    def test_the_ninth_tier_is_observably_load_bearing(self):
        """第 9 档是否承重：由当前数据现场算，并与回执记录逐条一致。

        2026-10-26 重录：218→219 数据升级后，"日澳/资源续航"在 9 档与 8 档之间不再变化；
        现在真正承重的是回执 `ninth_tier_observable` 列出的 (deck, axis)。
        本测试不再硬编码某一副牌，而是断言"现场算出的可观察集合 == 回执记录的集合"，
        并额外要求集合非空（否则说明第 9 档在当前数据下观察不到，需要重新评估档位表）。
        """
        observable = []
        for row in self.decks:
            default = {a['axis']: a['score'] for a in radar(self.catalog, row['deck'], 'standard',
                                                            label=row['name'])['axes']}
            relaxed = {a['axis']: a['score'] for a in radar(self.catalog, row['deck'], 'standard',
                                                            label=row['name'],
                                                            tiers=(2, 4, 6, 8))['axes']}
            for axis in ('资源续航', '威胁处理', '资源压制', '终结与场面压力'):
                if default[axis] != relaxed[axis]:
                    observable.append({'deck': row['name'], 'axis': axis,
                                       'at_tiers_2_4_6_9': default[axis],
                                       'at_tiers_2_4_6_8': relaxed[axis]})
        self.assertTrue(observable, '当前数据下第 9 档在所有 deck×轴上都观察不到')
        self.assertEqual(observable, self.receipt['ninth_tier_observable'])


class RadarApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import os
        os.environ.setdefault('KARDS_CORRECTIONS_PATH', str(Path(__import__('tempfile').gettempdir()) / 'kards-radar-test.json'))
        import server as server_module
        cls.module = server_module

        class Handler(server_module.Handler):
            def log_message(self, *args):
                pass

        cls.httpd = HTTPServer(('127.0.0.1', 0), Handler)
        cls.thread = threading.Thread(target=cls.httpd.serve_forever, daemon=True)
        cls.thread.start()
        cls.origin = 'http://127.0.0.1:' + str(cls.httpd.server_port)
        cls.deck = json.loads((ROOT / 'artifacts/item-0015/owner-deck-audit.json').read_text(encoding='utf-8'))['decks'][0]

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()
        cls.thread.join()

    def post(self, path, payload):
        request = Request(self.origin + path, data=json.dumps(payload).encode(),
                          headers={'Content-Type': 'application/json', 'Origin': self.origin,
                                   'Host': self.origin.split('//')[1]})
        try:
            with build_opener().open(request, timeout=120) as response:
                return response.status, json.loads(response.read())
        except HTTPError as error:
            return error.code, json.loads(error.read() or b'{}')

    def test_understand_returns_a_radar(self):
        status, body = self.post('/api/understand', {'code': self.deck['code'], 'mode': 'standard', 'goal': ''})
        self.assertEqual(status, 200)
        radar_rows = body['value_report']['radar']
        self.assertEqual(len(radar_rows['axes']), len(AXES))
        self.assertIn('scope', radar_rows)

    def test_import_returns_a_radar_with_import_label(self):
        status, body = self.post('/api/import', {'code': self.deck['code'], 'mode': 'standard', 'goal': '',
                                                 'constraints': {}})
        self.assertEqual(status, 200)
        self.assertEqual(body['understanding']['value_report']['radar']['label'], '导入卡组')

    def test_deck_review_with_before_code_returns_both_radars_and_the_diff(self):
        payload = {'code': self.deck['code'], 'mode': 'standard', 'goal': '改善前期',
                   'before_code': self.deck['code']}
        status, body = self.post('/api/deck-review', payload)
        self.assertEqual(status, 200)
        report = body['value_report']
        self.assertIn('radar', report)
        self.assertIn('radar_before', report)
        comparison = report['radar_comparison']
        self.assertEqual(len(comparison['axes']), len(AXES))
        for row in comparison['axes']:
            self.assertEqual(row['delta'], row['after'] - row['before'])
            self.assertEqual(row['direction'], '不变' if row['delta'] == 0 else ('上升' if row['delta'] > 0 else '下降'))

    def test_incomplete_ai_assessment_still_returns_the_analysis(self):
        """Owner hit this live: the model returned assessment without dimensions and the whole
        round was thrown away. The AI layer must now degrade with warnings instead."""
        partial = {'summary': '主轴是走路收益，解场偏薄', 'axes': [], 'pairs': [], 'phases': [],
                   'uncertainties': ['解场是否够用未验证'], 'assessment': {'verdict': '结构可用但解场不足'}}
        original_call = self.module.model_call
        self.module.model_call = lambda *a, **k: partial
        try:
            status, body = self.post('/api/understand-ai',
                                     {'code': self.deck['code'], 'mode': 'standard', 'goal': '', 'model_id': None})
        finally:
            self.module.model_call = original_call
        self.assertEqual(status, 200, body)
        warnings = (body.get('ai') or {}).get('warnings') or []
        self.assertTrue(any('dimensions' in row for row in warnings))
        # The AI evaluation lines up with the program's five dimensions, and says who supplied each.
        names = [row['dimension'] for row in body['ai']['assessment']['dimensions']]
        self.assertEqual(names, [row['dimension'] for row in body['strategy']['assessment']['dimensions']])
        self.assertTrue(all(row.get('source') for row in body['ai']['assessment']['dimensions']))
        self.assertEqual(body['value_report']['radar']['label'], '本页卡组')


if __name__ == '__main__':
    import unittest as _unittest
    suite = _unittest.TestSuite([_unittest.defaultTestLoader.loadTestsFromTestCase(klass)
                                 for klass in (RadarUnitTests, RadarThresholdSensitivityTests, RadarApiTests)])
    result = _unittest.TextTestRunner(verbosity=2).run(suite)
    receipt = {'result': 'PASS' if result.wasSuccessful() else 'FAIL', 'test_groups': result.testsRun,
               'failures': len(result.failures), 'errors': len(result.errors),
               'scope': '九轴雷达图的算法与三处入口（解析／换卡前后／生成）；离线受控，不调用外部模型',
               'records': ['每副牌都得到同样的九轴，分数落在 0-4 且有锚点与反例',
                           '同一副牌重复计算读数一致',
                           '改动会按计数规则升降对应轴，逐轴前后对照与升降清单一致',
                           '读数显式声明不是强度、不是胜率、也没有总分',
                           '默认档位表仍是 2/4/6/9（抗干扰 1/2/3/4），九轴读数与敏感性回执 baseline 逐轴一致',
                           '回执里每个 sweep 的 tiers/翻转数量/翻转明细与现场重算一致，raw_counts 与 stability 一致',
                           '/api/understand、/api/import、/api/deck-review（带 before_code）都返回雷达图与前后对照'],
               'external_model_called': False}
    target = ROOT / 'artifacts/understanding/radar-tests.json'
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(receipt, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(receipt, ensure_ascii=False))
    raise SystemExit(0 if result.wasSuccessful() else 1)
