"""轮 194 守卫：jade_division 条件子句（本单位攻击力≥10 才获得守护）。"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state
import used_card_face
import receipt_execution_coverage as receipt
import combat_keywords

JADE = 'jade_division'
PLAIN = '101_infantry_regiment'


class Batch194Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        import effect_lang
        def _playable(card_id):
            row = cls.facts.get(card_id)
            text = (row.get('effect') or '').strip()
            if any(word in text for word in ('若', '如果', '否则', '抉择', '开发', '选择', '从“')):
                return None
            compiled = effect_lang.compile_effect(text, 'order')
            if compiled is None or compiled.get('requires_target'):
                return None
            return card_id
        cls.japan_card = next(cid for cid in sorted(cls.facts.catalog.cards)
                              if (cls.facts.get(cid).get('faction') or '') == 'Japan'
                              and cls.facts.get(cid).get('type') == 'order' and _playable(cid))
        cls.other_card = next(cid for cid in sorted(cls.facts.catalog.cards)
                              if (cls.facts.get(cid).get('faction') or '') == 'Germany'
                              and cls.facts.get(cid).get('type') == 'order' and _playable(cid))


    def _setup(self, support_self=()):
        gs = build_state(self.facts, {'self': {'cp': 40, 'slots': 12,
                                               'deck': ['102nd_rifles'] * 12,
                                               'support': list(support_self)},
                                      'opp': {'cp': 40, 'slots': 12,
                                              'deck': ['102nd_rifles'] * 12}})
        gs.active = 'self'
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def _play(self, actions, gs, card_id):
        inst = gs.new_instance(card_id, 'self', 'hand')
        gs.players['self'].hand.append(inst)
        result = actions.play_order('self', inst)
        actions.drain_events(result.get('event'))
        return result

    def test_clause_split_keeps_condition_together(self):
        plan = used_card_face.plan((self.facts.get(JADE).get('effect') or '').strip())
        clauses = used_card_face.body_clauses(plan['body'])
        self.assertEqual(clauses, ['获得 +1+1', '若攻击力不小于 10，获得守护'])

    def test_jade_is_wired(self):
        text = (self.facts.get(JADE).get('effect') or '').strip()
        self.assertIsNotNone(used_card_face.fully_covered(self.facts, text))
        rows = {row['card_id']: row['state'] for row in receipt.audit(self.facts)['rows']}
        self.assertEqual(rows[JADE], '使用牌触发已接线')

    def test_jade_grants_guard_when_attack_high(self):
        gs, actions = self._setup(support_self=[JADE])
        jade = next(i for i in gs.players['self'].units_on_board() if i.card_id == JADE)
        jade.attack_delta += 9
        result = self._play(actions, gs, self.japan_card)
        self.assertTrue(result.get('ok'), result)
        combat = combat_keywords
        self.assertTrue(combat.has_keyword(self.facts, jade, 'guard'), '攻击≥10 ⇒ 获得守护')

    def test_jade_no_guard_below_threshold_and_not_triggered_by_other_nation(self):
        gs, actions = self._setup(support_self=[JADE])
        jade = next(i for i in gs.players['self'].units_on_board() if i.card_id == JADE)
        result = self._play(actions, gs, self.japan_card)
        self.assertTrue(result.get('ok'), result)
        self.assertFalse(combat_keywords.has_keyword(self.facts, jade, 'guard'),
                         '反例：攻击力 <10 ⇒ 不加守护（但仍获得 +1+1）')
        # 非日本牌 ⇒ 整个触发面不响应
        gs2, actions2 = self._setup(support_self=[JADE])
        jade2 = next(i for i in gs2.players['self'].units_on_board() if i.card_id == JADE)
        base = jade2.current_stats(self.facts, gs2)['attack']
        result2 = self._play(actions2, gs2, self.other_card)
        self.assertTrue(result2.get('ok'), result2)
        self.assertEqual(jade2.current_stats(self.facts, gs2)['attack'], base,
                         '反例：非日本牌不触发')


if __name__ == '__main__':
    unittest.main(verbosity=2)
