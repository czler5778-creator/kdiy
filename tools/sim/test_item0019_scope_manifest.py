"""Independent checks for ITEM-0019 source slicing and version evidence isolation."""
import copy
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from contextlib import closing

from tools.sim import item0019_scope_manifest as scope
from tools.mechanics.domain import PINS


class ScopeManifestTests(unittest.TestCase):
    def _version_fixture(self, folder, game_version, reserved, attack_delta=0):
        folder.mkdir()
        ident = '1_infantry_regiment'
        source_card = copy.deepcopy(scope.load(scope.LIBRARY)['cards'][ident])
        source_card['raw']['reserved'] = reserved
        source_card['raw']['attack'] += attack_delta
        database = folder / 'official.sqlite3'
        with closing(sqlite3.connect(database)) as connection:
            connection.execute('CREATE TABLE cards (card_id TEXT PRIMARY KEY, raw_json TEXT NOT NULL)')
            connection.execute('INSERT INTO cards VALUES (?, ?)',
                               (ident, json.dumps({'json': source_card['raw']}, ensure_ascii=False)))
            connection.commit()
        profile = {'game_version': game_version, 'game_version_label': f'fixture-{game_version}',
                   'catalog_version': f'fixture-{game_version}-{reserved}',
                   'catalog_sha256': scope.digest(database),
                   'cards': {ident: {'collectible': True, 'reserved': reserved}}}
        profile_path = folder / 'profile.json'
        profile_path.write_text(json.dumps(profile, ensure_ascii=False), encoding='utf-8')
        library = {'game_version': game_version, 'profile_sha256': scope.digest(profile_path),
                   'input_database': database.relative_to(scope.ROOT).as_posix(),
                   'input_sha256': scope.digest(database), 'cards': {ident: source_card},
                   'bindings': [], 'relations': [], 'mechanisms': {}, 'unresolved': []}
        library_path = folder / 'library.json'
        library_path.write_text(json.dumps(library, ensure_ascii=False), encoding='utf-8')
        return scope.build(profile_path=profile_path, library_path=library_path)

    def test_quoted_commas_and_full_stops_do_not_split(self):
        text = '将「甲，乙。」加入手牌，抽 1 张牌。第二句；'
        sentences = scope.text_spans(text)
        self.assertEqual([text[a:b] for a, b in sentences],
                         ['将「甲，乙。」加入手牌，抽 1 张牌。', '第二句；'])
        first = scope.text_spans(text, sentences[0][0], '，,')
        first = [(a, min(b, sentences[0][1])) for a, b in first if a < sentences[0][1]]
        self.assertEqual([text[a:b] for a, b in first],
                         ['将「甲，乙。」加入手牌，', '抽 1 张牌。'])
        scope.assert_partition(text, sentences)
        scope.assert_partition(text, first, *sentences[0])

    def test_changed_input_blocks_evidence_reuse_even_if_cards_match(self):
        current = scope.build()
        queue = scope.review_queue(current)
        self.assertEqual(queue['counts']['sentences'], 1919)
        self.assertEqual(queue['counts']['multi_fragment'], 988)
        self.assertEqual({row['sentence_id'] for row in queue['rows']},
                         {row['id'] for row in current['sentences']})
        self.assertTrue(all(row['semantic_status'] == 'unverified' for row in queue['rows']))
        previous = copy.deepcopy(current)
        previous['inputs_sha256']['data/mechanics/library-v218.json'] = 'old-hash'
        difference = scope.compare(previous, current)
        self.assertEqual(difference['changed'], [])
        self.assertEqual(difference['changed_inputs'], ['data/mechanics/library-v218.json'])
        self.assertFalse(difference['evidence_reuse_allowed'])
        self.assertEqual(current['counts']['cards'], PINS['cards'])
        self.assertEqual(current['counts']['source_database_rows_verified'], PINS['cards'])
        self.assertEqual(current['counts']['whole_card_gaps_routed'], PINS['cards'])
        # PLAYER-044 grant_keyword now recognizes 冲击; three prior compile gaps land.
        self.assertEqual(current['counts']['compile_gaps_routed'], 442)
        self.assertEqual(sum('effect_text' in row['optional_empty_fields'] for row in current['cards']), 93)
        self.assertEqual(sum(bool(row['not_applicable_fields']) for row in current['cards']), 687)
        self.assertFalse(any('effect_text' in row['missing_fields'] for row in current['cards']))
        self.assertFalse(any(field in row['missing_fields'] for row in current['cards']
                             for field in row['not_applicable_fields']))
        self.assertEqual(current['counts']['unresolved_current'], 12)
        self.assertEqual(current['counts']['unresolved_current_open_questions'], 21)
        self.assertEqual(next(x for x in current['unresolved'] if x['id'] == 'U013')['scope_status'],
                         'historical_client_requirement_cancelled')
        self.assertEqual(current['counts']['modes'],
                         {'classic': 1517, 'standard': 954, 'derived': 129})
        for entry in current['sentences'] + current['candidate_clauses'] + current['common_rules'] + current['unresolved']:
            self.assertTrue(entry['next_action'] and entry['evidence_goal'])
            self.assertTrue(entry.get('owner') or entry.get('semantic_owner'))
            self.assertTrue(entry['case_owner'])
        for card in current['cards']:
            for entry in card['attributes'] + card['relations'] + card['mechanism_bindings'] + card['gaps']:
                self.assertTrue(entry['next_action'] and entry['evidence_goal'])
                self.assertTrue(entry['owner'] and entry['case_owner'])

    def test_mixed_rule_and_library_versions_are_rejected(self):
        profile = scope.load(scope.PROFILE)
        profile['game_version'] = 219
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'profile-219.json'
            path.write_text(json.dumps(profile, ensure_ascii=False), encoding='utf-8')
            with self.assertRaises(AssertionError):
                scope.build(profile_path=path, library_path=scope.LIBRARY)

    def test_two_coherent_versions_rebuild_and_report_mode_change(self):
        with tempfile.TemporaryDirectory(dir=scope.ROOT / 'scratch') as directory:
            root = Path(directory)
            old = self._version_fixture(root / 'old', 219, True)
            new = self._version_fixture(root / 'new', 220, False)
            difference = scope.compare(old, new)
            self.assertEqual(difference['added'], [])
            self.assertEqual(difference['removed'], [])
            self.assertEqual(difference['changed'],
                             [{'card_id': '1_infantry_regiment', 'fields': ['modes', 'source_raw']}])
            self.assertFalse(difference['evidence_reuse_allowed'])
            self.assertIn('game_version', difference['global_changes'])
            self.assertEqual(old['counts']['modes'].get('standard', 0), 0)
            self.assertEqual(new['counts']['modes']['standard'], 1)

    def test_source_stat_change_is_reported(self):
        with tempfile.TemporaryDirectory(dir=scope.ROOT / 'scratch') as directory:
            root = Path(directory)
            old = self._version_fixture(root / 'old', 219, False)
            new = self._version_fixture(root / 'new', 220, False, attack_delta=1)
            self.assertEqual(scope.compare(old, new)['changed'],
                             [{'card_id': '1_infantry_regiment', 'fields': ['source_raw']}])


if __name__ == '__main__':
    unittest.main()
