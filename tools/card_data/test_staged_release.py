"""Staged-release mechanics: pointer resolution, generation rejection, staging inputs.

End-to-end success/failure/rollback is covered by `staged_release_drill.py` in an
isolated temporary root; these tests are the fast, write-free half:
  * layout only follows a *complete* generation that agrees with the pointer;
  * a broken/incomplete/tampered generation is refused, never silently downgraded;
  * staging refuses a non-content-addressed release and a partial text-source pair.
"""
import hashlib
import json
import pathlib
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'tools' / 'provenance'))
sys.path.insert(0, str(ROOT / 'tools' / 'card_data'))
import layout  # noqa: E402
import staged_release  # noqa: E402


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=1), encoding='utf-8')


class LayoutPointerTests(unittest.TestCase):
    def setUp(self):
        self._temp = tempfile.TemporaryDirectory()
        self.root = pathlib.Path(self._temp.name)
        (self.root / 'data/provenance').mkdir(parents=True)
        (self.root / 'artifacts/releases/generations').mkdir(parents=True)
        self._patches = [patch.object(layout, 'ROOT', self.root),
                         patch.object(layout, 'DEFAULT', self.root / 'data/provenance')]
        for item in self._patches:
            item.start()

    def tearDown(self):
        for item in self._patches:
            item.stop()
        self._temp.cleanup()

    def generation(self, name='gen-220-abcdef123456', version=220, release='r' * 64,
                   status='complete', game_version_meta=None):
        directory = self.root / layout.GENERATIONS_REL / name
        write_json(directory / 'generation.json',
                   {'schema': layout.GENERATION_SCHEMA, 'status': status, 'generation': name,
                    'game_version': version if game_version_meta is None else game_version_meta,
                    'release': release, 'bundle_sha256': 'b' * 64})
        write_json(directory / 'data/provenance/consumer.json',
                   {'game_version': version, 'release': release})
        return directory

    def pointer(self, name='gen-220-abcdef123456', version=220, release='r' * 64):
        write_json(self.root / 'data/provenance/active.json',
                   {'schema': layout.POINTER_SCHEMA, 'generation': name, 'game_version': version,
                    'release': release, 'bundle_sha256': 'b' * 64})

    def test_without_pointer_the_physical_layers_are_active(self):
        self.assertIsNone(layout.pointer())
        self.assertEqual(layout.layer_root(), self.root)

    def test_complete_generation_becomes_the_only_layer_root(self):
        directory = self.generation()
        self.pointer()
        self.assertEqual(layout.layer_root(), directory)
        self.assertEqual(layout.game_version(), 220)
        self.assertEqual(layout.consumer()['game_version'], 220)

    def test_incomplete_generation_is_refused(self):
        self.generation(status='incomplete')
        self.pointer()
        with self.assertRaises(ValueError):
            layout.layer_root()

    def test_pointer_and_generation_version_mismatch_is_refused(self):
        self.generation(version=220)
        self.pointer(version=221)
        with self.assertRaises(ValueError):
            layout.layer_root()

    def test_pointer_without_bundle_hash_is_refused(self):
        self.generation()
        write_json(self.root / 'data/provenance/active.json',
                   {'schema': layout.POINTER_SCHEMA, 'generation': 'gen-220-abcdef123456',
                    'game_version': 220, 'release': 'r' * 64})
        with self.assertRaises(ValueError):
            layout.pointer()

    def test_missing_generation_directory_is_refused(self):
        self.pointer(name='gen-220-missing')
        with self.assertRaises(ValueError):
            layout.layer_root()

    def test_reader_keeps_one_generation_across_pointer_switch(self):
        first = self.generation()
        second = self.generation(name='gen-221-fedcba654321', version=221)
        self.pointer()
        self.assertEqual(layout.profile_path(), first / 'data/rules/kards-v220.json')
        self.pointer(name=second.name, version=221)
        self.assertEqual(layout.live_pointer()['game_version'], 221)
        self.assertEqual(layout.profile_path(), first / 'data/rules/kards-v220.json')
        self.assertEqual(layout.pointer()['game_version'], 220)

    def test_single_pointer_read_selects_generation(self):
        first = self.generation()
        self.pointer()
        with patch.object(layout, 'live_pointer', side_effect=[layout.live_pointer(),
                                                              AssertionError('second pointer read')]):
            self.assertEqual(layout.active_generation(), first)


class GenerationRejectTests(unittest.TestCase):
    def setUp(self):
        self._temp = tempfile.TemporaryDirectory()
        self.root = pathlib.Path(self._temp.name)
        self._patch = patch.object(staged_release, 'GENERATIONS', self.root)
        self._patch.start()

    def tearDown(self):
        self._patch.stop()
        self._temp.cleanup()

    def make(self, files, status='complete', name='gen-220-deadbeef0000'):
        directory = self.root / name
        for rel, raw in files.items():
            path = directory / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(raw)
        write_json(directory / 'generation.json',
                   {'schema': layout.GENERATION_SCHEMA, 'status': status, 'generation': name,
                    'game_version': 220, 'release': 'r' * 64, 'file_count': len(files),
                    'files': {rel: hashlib.sha256(raw).hexdigest() for rel, raw in files.items()},
                    'bundle_sha256': 'b' * 64})
        return directory

    def test_tampered_layer_is_rejected(self):
        directory = self.make({'data/x.json': b'{"a":1}'})
        (directory / 'data/x.json').write_bytes(b'{"a":2}')
        with self.assertRaises(staged_release.StageError):
            staged_release._verify_generation(directory)

    def test_missing_layer_is_rejected(self):
        directory = self.make({'data/x.json': b'{"a":1}'})
        (directory / 'data/x.json').unlink()
        with self.assertRaises(staged_release.StageError):
            staged_release._verify_generation(directory)

    def test_incomplete_marker_is_rejected(self):
        directory = self.make({'data/x.json': b'{"a":1}'}, status='incomplete')
        with self.assertRaises(staged_release.StageError):
            staged_release._verify_generation(directory)

    def test_declared_bundle_hash_must_match(self):
        directory = self.make({'data/x.json': b'{"a":1}'})
        meta = json.loads((directory / 'generation.json').read_text(encoding='utf-8'))
        self.assertEqual(meta['file_count'], 1)
        # A generation without its own bundle cannot be verified as one version set.
        with self.assertRaises(staged_release.StageError):
            staged_release._verify_generation(directory)


class StagingInputTests(unittest.TestCase):
    def test_plan_rejects_missing_release(self):
        with self.assertRaises(staged_release.StageError):
            staged_release.plan('0' * 64)

    def test_plan_reads_the_current_release(self):
        result = staged_release.plan(layout.release_id())
        self.assertTrue(result['release_content_addressed'])
        self.assertEqual(result['game_version'], layout.game_version())
        self.assertGreater(result['cards'], 0)
        self.assertIn('activation', result)

    def test_text_sources_require_a_pair(self):
        with tempfile.TemporaryDirectory() as temp:
            with self.assertRaises(staged_release.StageError):
                staged_release.apply_text_sources(temp, {'version': 220, 'sources': ['only-one']})
            entry = staged_release.apply_text_sources(
                temp, {'version': 220, 'sources': ['a' * 12, 'b' * 12], 'provenance': 'declared'})
            self.assertEqual(entry['sources'], ['a' * 12, 'b' * 12])
            stored = json.loads((pathlib.Path(temp) / 'data/mechanics/text-sources-additions.json')
                                .read_text(encoding='utf-8'))
            self.assertEqual(stored['220']['provenance'], 'declared')


if __name__ == '__main__':
    unittest.main()
