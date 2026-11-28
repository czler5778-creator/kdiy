"""轮 197 守卫：三张"部署：若…"条件型部署效果（4th_brigade_nz／14th_brigade_nz／qf_40mm_mk_iii）。"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state
import damage

FILL = '4th_brigade_nz'
LEFT = '14th_brigade_nz'
COPY = 'qf_40mm_mk_iii'
FILLER = '101_infantry_regiment'


class Batch197Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _setup(self, hand=(), cp=40):
        gs = build_state(self.facts, {'self': {'cp': cp, 'slots': 6,
                                               'deck': ['102nd_rifles'] * 12, 'hand': list(hand)},
                                      'opp': {'cp': cp, 'slots': 6,
                                              'deck': ['102nd_rifles'] * 12}})
        gs.active = 'self'
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def _deploy(self, actions, gs, inst):
        result = actions.deploy('self', inst)
        actions.drain_events(result.get('event'))
        records = {row.get('template'): row for row in (getattr(gs, 'deploy_triggers', None) or [])}
        return result, records

    def _new(self, gs, card_id):
        inst = gs.new_instance(card_id, 'self', 'hand')
        gs.players['self'].hand.append(inst)
        return inst

    def test_fill_hand_to_three(self):
        gs, actions = self._setup(hand=[FILL])
        self.assertEqual(len(gs.players['self'].hand), 1)
        inst = gs.players['self'].hand[0]
        result, records = self._deploy(actions, gs, inst)
        self.assertTrue(result.get('ok'), result)
        self.assertIn('deploy_fill_hand_to', records)
        self.assertEqual(len(gs.players['self'].hand), 3, '手牌数 1 ⇒ 抽到 3')

    def test_fill_hand_does_nothing_above_threshold(self):
        gs, actions = self._setup(hand=[FILL, FILLER, FILLER, FILLER])
        inst = gs.players['self'].hand[0]
        before = len(gs.players['self'].hand)
        result, records = self._deploy(actions, gs, inst)
        self.assertTrue(result.get('ok'), result)
        self.assertEqual(len(gs.players['self'].hand), before - 1,
                         '反例：手牌 4（≥3）⇒ 不抽牌（只少掉部署的这张）')

    def test_leftmost_deploy_grants_slot(self):
        gs, actions = self._setup(hand=[LEFT, FILLER])
        before = gs.players['self'].slots
        inst = gs.players['self'].hand[0]
        result, records = self._deploy(actions, gs, inst)
        self.assertTrue(result.get('ok'), result)
        self.assertIn('deploy_leftmost_extra_cp_slot', records)
        self.assertEqual(gs.players['self'].slots, before + 1, '最左侧部署 ⇒ +1 槽')

    def test_non_leftmost_deploy_no_slot(self):
        gs, actions = self._setup(hand=[FILLER, LEFT])
        before = gs.players['self'].slots
        inst = gs.players['self'].hand[1]
        result, records = self._deploy(actions, gs, inst)
        self.assertTrue(result.get('ok'), result)
        self.assertIn('deploy_leftmost_extra_cp_slot', records)
        self.assertEqual(gs.players['self'].slots, before, '反例：非最左侧 ⇒ 不给槽')

    def test_copy_self_after_hq_damage(self):
        gs, actions = self._setup(hand=[COPY])
        damage.damage_hq(actions, 'opp', 2, source='测试')
        inst = gs.players['self'].hand[0]
        result, records = self._deploy(actions, gs, inst)
        self.assertTrue(result.get('ok'), result)
        self.assertIn('deploy_copy_self_if_hq_damaged', records)
        on_board = [u for u in gs.players['self'].units_on_board() if u.card_id == COPY]
        self.assertEqual(len(on_board), 2, '本回合对敌方总部造成过伤害 ⇒ 复制本单位')

    def test_no_copy_without_hq_damage(self):
        gs, actions = self._setup(hand=[COPY])
        inst = gs.players['self'].hand[0]
        result, records = self._deploy(actions, gs, inst)
        self.assertTrue(result.get('ok'), result)
        self.assertIn('deploy_copy_self_if_hq_damaged', records)
        on_board = [u for u in gs.players['self'].units_on_board() if u.card_id == COPY]
        self.assertEqual(len(on_board), 1, '反例：未造成总部伤害 ⇒ 不复制')


if __name__ == '__main__':
    unittest.main(verbosity=2)
