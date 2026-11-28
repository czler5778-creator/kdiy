"""Fault injection at the public evidence comparison seam, not rule proof."""
import copy
from pathlib import Path
import tempfile
import unittest

from client_compare import compare, digest


class ClientCompareTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.source = self.root / 'data/mechanics/report.txt'
        self.source.parent.mkdir(parents=True)
        self.source.write_text('independent recorded HQ readout: 17', encoding='utf-8')
        self.expected = {'schema': 1, 'case_id': 'HQ-1',
            'binding': {'pool_version': '218', 'pool_sha256': 'a' * 64,
                        'rules_sha256': 'b' * 64, 'client_version': None, 'mode': 'standard'},
            'initial': {'hq': 20}, 'actions': [{'kind': 'attack'}],
            'evidence': {'grade': 'owner_report', 'sources': [
                {'path': 'data/mechanics/report.txt', 'sha256': digest(self.source), 'anchor': 'HQ readout: 17'}]},
            'checkpoints': [{'step': 1, 'observed': {'hq': 17, 'events': ['act', 'damage'], 'outcome': None}}]}
        self.actual = {key: copy.deepcopy(value) for key, value in self.expected.items() if key != 'evidence'}

    def test_match_does_not_promote_owner_report(self):
        result = compare(self.expected, self.actual, root=self.root)
        self.assertTrue(result['matched'])
        self.assertFalse(result['officially_verified'])
        self.assertEqual(result['observed_fields'], 3)

    def test_damage_drift_has_step_and_path(self):
        self.actual['checkpoints'][0]['observed']['hq'] = 18
        result = compare(self.expected, self.actual, root=self.root)
        self.assertEqual(result['first_difference_step'], 1)
        self.assertEqual(result['differences'][0]['path'], ['hq'])
        self.assertEqual(result['differences'][0]['expected'], 17)

    def test_resource_type_and_event_order_are_significant(self):
        for changed in (17.0, True, None):
            with self.subTest(changed=changed):
                self.actual['checkpoints'][0]['observed']['hq'] = changed
                self.assertFalse(compare(self.expected, self.actual, root=self.root)['matched'])
        self.actual['checkpoints'][0]['observed']['hq'] = 17
        self.actual['checkpoints'][0]['observed']['events'].reverse()
        self.assertFalse(compare(self.expected, self.actual, root=self.root)['matched'])

    def test_null_and_missing_are_different(self):
        del self.actual['checkpoints'][0]['observed']['outcome']
        row = compare(self.expected, self.actual, root=self.root)['differences'][0]
        self.assertTrue(row['actual_missing'])
        self.assertIsNone(row['expected'])

    def test_version_mode_source_and_input_drift_rejected(self):
        for key, value in (('pool_version', '219'), ('mode', 'classic'), ('client_version', 'other'), ('rules_sha256', 'c' * 64)):
            with self.subTest(key=key):
                actual = copy.deepcopy(self.actual)
                actual['binding'][key] = value
                with self.assertRaises(ValueError):
                    compare(self.expected, actual, root=self.root)
        self.actual['actions'][0]['kind'] = 'other'
        with self.assertRaises(ValueError):
            compare(self.expected, self.actual, root=self.root)
        self.actual['actions'][0]['kind'] = 'attack'
        self.source.write_text('changed source', encoding='utf-8')
        with self.assertRaises(ValueError):
            compare(self.expected, self.actual, root=self.root)

    def test_missing_checkpoint_is_a_difference(self):
        self.actual['checkpoints'] = []
        self.assertFalse(compare(self.expected, self.actual, root=self.root)['matched'])

    def test_empty_partial_and_boolean_schema_rejected(self):
        for field, value in (('schema', True), ('checkpoints', []),
                             ('checkpoints', [{'step': 1, 'observed': {}}]),
                             ('checkpoints', [{'step': True, 'observed': {'hq': 17}}])):
            with self.subTest(field=field, value=value):
                expected = copy.deepcopy(self.expected)
                expected[field] = value
                with self.assertRaises(ValueError):
                    compare(expected, self.actual, root=self.root)

    def test_engine_and_diy_sources_prohibited(self):
        for path in ('tools/sim/example.py', '../outside.txt', 'DIY/example.txt'):
            with self.subTest(path=path):
                self.expected['evidence']['sources'][0]['path'] = path
                with self.assertRaises(ValueError):
                    compare(self.expected, self.actual, root=self.root)

    def test_client_grade_requires_raw_capture_and_version(self):
        self.expected['evidence']['grade'] = 'client_capture'
        with self.assertRaises(ValueError):
            compare(self.expected, self.actual, root=self.root)
        self.expected['binding']['client_version'] = '1.60.27292'
        self.actual['binding']['client_version'] = '1.60.27292'
        self.expected['evidence']['capture_method'] = 'recorded video, checkpoint transcription'
        with self.assertRaises(ValueError):
            compare(self.expected, self.actual, root=self.root)

    def test_valid_capture_is_hash_bound_but_not_automatically_authenticated(self):
        capture = self.root / 'artifacts/mechanics/capture.png'
        capture.parent.mkdir(parents=True)
        capture.write_bytes(b'synthetic fixture, not a client capture')
        self.expected['evidence'].update(grade='client_capture', capture_method='test fixture',
            captures=[{'path': 'artifacts/mechanics/capture.png', 'sha256': digest(capture)}])
        self.expected['binding']['client_version'] = 'fixture'
        self.actual['binding']['client_version'] = 'fixture'
        result = compare(self.expected, self.actual, root=self.root)
        self.assertTrue(result['matched'])
        self.assertTrue(result['client_capture_bound'])
        self.assertFalse(result['officially_verified'])
        capture.write_bytes(b'tampered')
        with self.assertRaises(ValueError):
            compare(self.expected, self.actual, root=self.root)

    def test_nonfinite_values_and_bad_capture_shape_rejected(self):
        self.actual['checkpoints'][0]['observed']['hq'] = float('nan')
        with self.assertRaises(ValueError):
            compare(self.expected, self.actual, root=self.root)
        self.actual['checkpoints'][0]['observed']['hq'] = 17
        self.expected['binding']['client_version'] = 'fixture'
        self.actual['binding']['client_version'] = 'fixture'
        self.expected['evidence'].update(grade='client_capture', capture_method='fixture', captures=[None])
        with self.assertRaises(ValueError):
            compare(self.expected, self.actual, root=self.root)


class ArchivedTerminalTests(unittest.TestCase):
    def test_terminal_scenarios_match_archived_reports_in_both_modes(self):
        from verify_client_compare import run_cases
        rows = run_cases()
        for row in rows:
            with self.subTest(case=row['expected']['case_id']):
                self.assertTrue(row['comparison']['matched'], row['comparison']['differences'])
                self.assertEqual(row['comparison']['evidence_grade'], 'owner_report')
                self.assertEqual(row['comparison']['evidence_authority'], 'official_report')
                self.assertTrue(row['comparison']['accepted_as_official_report'])
                self.assertFalse(row['comparison']['official_client_acceptance_required'])
                self.assertFalse(row['comparison']['officially_verified'])

    def test_report_entrypoint_resolves_current_anchors_without_old_refutations(self):
        import assumption_evidence
        report = assumption_evidence.build()
        self.assertTrue(report['self_checks']['every_citation_resolves'])
        entries = {entry['id']: entry for entry in report['assumptions']}
        self.assertEqual(entries['③']['verdict'], '所有者决策（未实测）')
        self.assertIsNone(entries['①b']['fix'])
        self.assertIsNone(entries['⑦']['fix'])
        self.assertFalse(report['officially_verified'])
        self.assertEqual(assumption_evidence.cite_report('PLAYER-026', 'version')['client_version'], '1.60.27292')


if __name__ == '__main__':
    unittest.main(verbosity=2)
