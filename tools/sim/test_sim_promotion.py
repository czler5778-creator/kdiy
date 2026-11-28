"""L2 老兵晋升回归。

跑：python -X utf8 tools/sim/test_sim_promotion.py
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from facts import CardFacts  # noqa: E402
from promotion import Promotion, promotion_trigger, veteran_of, veteran_target  # noqa: E402
from scenario import build_state  # noqa: E402


class PromotionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.pairs = []
        for cid, attrs in cls.facts.raw_attributes.items():
            for attr in attrs:
                if isinstance(attr, str) and attr.startswith('BecomesVeteran:'):
                    cls.pairs.append((cid, attr.split(':', 1)[1]))

    def _inst(self, card_id):
        gs = build_state(self.facts, {'self': {'support': [card_id, None, None, None]}})
        return gs, gs.players['self'].support[0]

    def test_pool_has_promotions(self):
        self.assertGreater(len(self.pairs), 20, '卡池应有大量老兵晋升映射')

    def test_veteran_target_is_read_from_raw_attribute(self):
        base, vet = self.pairs[0]
        _, inst = self._inst(base)
        self.assertEqual(veteran_target(self.facts, inst), vet)

    def test_veteran_of_points_back_to_base(self):
        base, vet = self.pairs[0]
        if vet not in self.facts.catalog.cards:
            self.skipTest('老兵卡不在池中')
        _, inst = self._inst(vet)
        self.assertEqual(veteran_of(self.facts, inst), base)

    def test_promotion_switches_stats(self):
        base, vet = self.pairs[0]
        gs, inst = self._inst(base)
        before = inst.current_stats(self.facts)
        result = Promotion(gs).promote(inst)
        self.assertTrue(result['ok'], result.get('reason'))
        after = inst.current_stats(self.facts)
        self.assertEqual(after['base_attack'],
                         self.facts.get(vet)['attack'], '晋升后应使用老兵卡的攻击力')
        self.assertNotEqual((before['base_attack'], before['base_defense']),
                            (after['base_attack'], after['base_defense']),
                            '这张卡晋升后攻防应有变化')

    def test_promotion_preserves_damage(self):
        """已受伤的单位晋升后**保留伤害**（否则等于免费治疗，会改变胜负）。"""
        base, vet = self.pairs[0]
        gs, inst = self._inst(base)
        inst.damage = 1
        Promotion(gs).promote(inst)
        self.assertEqual(inst.damage, 1)

    def test_action_trigger_promotes_on_action(self):
        hits = [(b, v) for b, v in self.pairs
                if promotion_trigger(self.facts, type('X', (), {'card_id': b})())[0] == 'action']
        self.assertTrue(hits, '至少有一张"行动后升为老兵"的卡')
        base, vet = hits[0]
        gs, inst = self._inst(base)
        result = Promotion(gs).on_action(inst)
        self.assertIsNotNone(result)
        self.assertTrue(result['ok'])
        self.assertEqual(inst.card_id, vet)

    def test_turn_start_trigger_promotes_at_turn_start(self):
        gs = build_state(self.facts, {'self': {'support': [None, None, None, None]}})
        hits = [b for b, _ in self.pairs
                if promotion_trigger(self.facts,
                                     type('X', (), {'card_id': b})())[0] == 'turn_start']
        if not hits:
            self.skipTest('没有"回合开始时升为老兵"的卡')
        inst = gs.new_instance(hits[0], 'self', 'support')
        gs.players['self'].place(inst, 'support', 0)
        results = Promotion(gs).on_turn_start('self')
        self.assertTrue(results and results[0]['ok'])
        self.assertNotEqual(inst.card_id, hits[0])

    def test_unit_without_veteran_version_refuses(self):
        plain = next(cid for cid, attrs in self.facts.raw_attributes.items()
                     if not any(isinstance(a, str) and a.startswith('BecomesVeteran')
                                for a in attrs)
                     and self.facts.catalog.cards[cid].get('type') == 'infantry')
        gs, inst = self._inst(plain)
        result = Promotion(gs).promote(inst)
        self.assertFalse(result['ok'])
        self.assertIn('没有老兵版本', result['reason'])

    def test_unrecognized_trigger_does_not_promote(self):
        """触发条件无法识别时**不得擅自晋升**。"""
        for cid, _ in self.pairs:
            trigger, _ = promotion_trigger(self.facts,
                                           type('X', (), {'card_id': cid})())
            self.assertIn(trigger, ('action', 'turn_start', 'conditional', None))
        # on_action 只处理 action 触发
        unknown = next((cid for cid, _ in self.pairs
                        if promotion_trigger(self.facts,
                                             type('X', (), {'card_id': cid})())[0] == 'conditional'),
                       None)
        if unknown:
            gs, inst = self._inst(unknown)
            self.assertIsNone(Promotion(gs).on_action(inst), '条件触发不应在行动时晋升')
            self.assertEqual(inst.card_id, unknown)


if __name__ == '__main__':
    unittest.main(verbosity=2)
