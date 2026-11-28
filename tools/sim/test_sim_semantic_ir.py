"""Contract checks for authored semantic IR; examples are synthetic, not game rulings."""
import copy
import json
import unittest

from semantic_ir import SemanticError, access_contract, validate


TEXT = '抽 2 张牌。将本单位移至支援阵线。行动后，升为老兵。'
PLAYER = {'ref': 'controller', 'kind': 'player'}
SOURCE = {'ref': 'source', 'kind': 'unit'}
LIT = lambda n: {'op': 'literal', 'value': n}


def document(clause, effect, event='play'):
    start = TEXT.index(clause)
    return {'schema_version': 1, 'card_id': 'example', 'card_version': '218',
            'rules_version': 'rules-218',
            'source': {'clause': clause, 'start': start, 'end': start + len(clause)},
            'trigger': {'event': event, 'priority': 10, 'count_scope': 'unlimited',
                        'snapshot': 'event_after'},
            'effect': effect}


def check(doc):
    return validate(doc, card_text=TEXT, card_id='example',
                    card_version='218', rules_version='rules-218',
                    promotion_links={'example': 'example_vet'})


class SemanticIRTests(unittest.TestCase):
    def test_official_218_clauses_trace_to_real_cards(self):
        from facts import CardFacts
        facts = CardFacts()
        cases = (
            ('12th_guards_mechanised_vet', '升为老兵时，抽 2 张牌。', 'promoted',
             {'op': 'draw', 'target': PLAYER, 'value': LIT(2)}),
            ('1st_airlanding_brigade', '使前线 1 个单位撤退', 'deploy',
             {'op': 'retreat', 'target': {'ref': 'chosen', 'kind': 'unit'}}),
            ('102_grenadier', '行动后，升为老兵。', 'action_completed',
             {'op': 'promote', 'target': SOURCE,
              'veteran_card_id': '102_grenadier_vet'}),
        )
        for card_id, clause, event, effect in cases:
            with self.subTest(card_id=card_id):
                text = facts.get(card_id)['effect']
                start = text.index(clause)
                doc = {'schema_version': 1, 'card_id': card_id,
                       'card_version': '218', 'rules_version': 'rules-218',
                       'source': {'clause': clause, 'start': start,
                                  'end': start + len(clause)},
                       'trigger': {'event': event, 'priority': 10,
                                   'count_scope': 'unlimited',
                                   'snapshot': 'event_after'},
                       'effect': effect}
                links = {'102_grenadier': '102_grenadier_vet'}
                self.assertEqual(validate(doc, card_text=text, card_id=card_id,
                                          card_version='218', rules_version='rules-218',
                                          promotion_links=links), doc)
        self.assertIn('BecomesVeteran:102_grenadier_vet',
                      facts.get('102_grenadier')['attributes'])

    def test_draw_move_and_promotion_are_expressible_and_round_trip(self):
        cases = [
            document('抽 2 张牌。', {'op': 'draw', 'target': PLAYER, 'value': LIT(2)}),
            document('将本单位移至支援阵线。',
                     {'op': 'move', 'target': SOURCE, 'destination': 'support'}),
            document('行动后，升为老兵。',
                     {'op': 'promote', 'target': SOURCE,
                      'veteran_card_id': 'example_vet'}, 'action_completed'),
        ]
        for case in cases:
            with self.subTest(case=case['source']['clause']):
                self.assertEqual(check(case), json.loads(json.dumps(case)))

    def test_nested_negation_quantifier_sequence_and_random_selection(self):
        query = {'ref': 'query', 'kind': 'unit', 'side': 'enemy', 'zone': 'frontline'}
        case = document('抽 2 张牌。', {
            'op': 'if', 'condition': {'op': 'not', 'item': {'op': 'all', 'items': [
                {'op': 'exists', 'of': query},
                {'op': 'compare', 'left': {'op': 'count', 'of': query},
                 'relation': 'gt', 'right': LIT(2)}]}},
            'then': {'op': 'sequence', 'steps': [
                {'op': 'choose', 'options': query, 'count': 1},
                {'op': 'random', 'pool': query, 'count': 1},
                {'op': 'draw', 'target': PLAYER, 'value': LIT(2)}]}})
        self.assertEqual(check(case), case)

    def test_rejects_unknown_missing_illegal_target_and_version_mismatch(self):
        base = document('抽 2 张牌。', {'op': 'draw', 'target': PLAYER, 'value': LIT(2)})
        bad = []
        x = copy.deepcopy(base); x['effect']['op'] = 'teleport'; bad.append(x)
        x = copy.deepcopy(base); del x['effect']['value']; bad.append(x)
        x = copy.deepcopy(base); x['effect']['target'] = SOURCE; bad.append(x)
        x = copy.deepcopy(base); x['card_version'] = '219'; bad.append(x)
        x = copy.deepcopy(base); x['source']['start'] += 1; bad.append(x)
        x = copy.deepcopy(base); x['effect']['extra'] = True; bad.append(x)
        x = copy.deepcopy(base); x['effect']['target']['snapshot'] = 'event_before'; bad.append(x)
        for x in bad:
            with self.subTest(x=x):
                with self.assertRaises(SemanticError):
                    check(x)

    def test_access_contract_and_promotion_relation_rejection(self):
        doc = document('行动后，升为老兵。',
                       {'op': 'promote', 'target': SOURCE,
                        'veteran_card_id': 'example_vet'}, 'action_completed')
        with self.assertRaisesRegex(SemanticError, 'promotion relation'):
            validate(doc, card_text=TEXT, card_id='example',
                     card_version='218', rules_version='rules-218',
                     promotion_links={'example': 'wrong_vet'})
        contract = access_contract(check(doc))
        self.assertIn('target.card_definition', contract['reads'])
        self.assertIn('target.card_definition', contract['writes'])
        self.assertIn('event.snapshot.event_after', contract['reads'])


if __name__ == '__main__':
    unittest.main()
