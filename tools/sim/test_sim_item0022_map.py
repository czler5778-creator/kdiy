"""Public map rejection and source-bound behavior checks for ITEM-0022."""
import copy
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / 'mechanics'))
from domain import PINS

from item0022_semantic_map import build_map
from item0019_scope_manifest import build
from receipt_item0022_promoted import run


class SemanticMapTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.manifest = build()
        cls.receipt = run(None)

    def test_receipt_marks_only_four_scoped_sentences(self):
        mapping = build_map(self.manifest, self.receipt)
        self.assertEqual(mapping['counts']['cards'], PINS['cards'])
        self.assertEqual(mapping['counts']['sentences'], 1919)
        self.assertEqual(mapping['counts']['scoped_validated_sentences'], 4)
        self.assertEqual(mapping['counts']['whole_cards_verified'], 0)
        self.assertTrue(all(not c['whole_card_verified'] for c in mapping['cards']))
        self.assertTrue(all(not c['no_additional_effect_verified'] for c in mapping['cards'] if c['empty_text']))

    def test_compilation_without_receipt_is_not_coverage(self):
        mapping = build_map(self.manifest)
        self.assertEqual(mapping['counts']['scoped_validated_sentences'], 0)
        self.assertEqual(mapping['counts']['unknown_sentences'], 1915)

    def test_changed_source_rejects_instead_of_guessing(self):
        manifest = copy.deepcopy(self.manifest)
        next(s for s in manifest['sentences'] if s['id'] == '7th_brigade_vet:sentence:1')['text'] = '升为老兵时，抽 3 张牌。'
        with self.assertRaisesRegex(ValueError, 'official text differs'):
            build_map(manifest)

    def test_missing_official_relation_rejects(self):
        manifest = copy.deepcopy(self.manifest)
        next(c for c in manifest['cards'] if c['card_id'] == '7th_brigade')['relations'] = []
        with self.assertRaisesRegex(ValueError, 'missing official promotion link'):
            build_map(manifest)

    def test_stale_code_receipt_rejects(self):
        receipt = copy.deepcopy(self.receipt)
        receipt['sim_source_sha256'] = '0' * 64
        with self.assertRaisesRegex(ValueError, 'source/version mismatch'):
            build_map(self.manifest, receipt)

    def test_missing_negative_case_rejects(self):
        receipt = copy.deepcopy(self.receipt)
        receipt['cases'][0]['negative_repeat']['ok'] = True
        with self.assertRaisesRegex(ValueError, 'case expectations not met'):
            build_map(self.manifest, receipt)

    def test_missing_owner_or_boundary_rejects(self):
        receipt = copy.deepcopy(self.receipt)
        receipt['cases'].pop(0)
        with self.assertRaisesRegex(ValueError, 'missing per-card cases'):
            build_map(self.manifest, receipt)


if __name__ == '__main__':
    unittest.main(verbosity=2)
