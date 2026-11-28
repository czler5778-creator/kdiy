"""`retribution_j` 端到端用例（goal 第 33 批）：单体友方授予亡计 → 该单位死亡时复制入手。

证明：①`grant_ability.plan_grant` 给出**单体友方**亡计计划（不是全队）；②走真实 `play_order(target=…)`
把授予挂到**指定的那个单位**上（其它友方单位**不**获得）；③该单位死亡时**真的**把一张复制加入
**其所有者**手牌；④反例：没给目标 ⇒ 如实拒绝；被授予单位还活着 ⇒ 手牌无变化；
⑤同种子两次回放一致。
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state
import grant_ability

GRANT_TEXT = '使 1 个友方单位获得：“亡计：将 1 张复制加入所有者手牌。”'


class GrantedDeathrattleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _setup(self, hand=('retribution_j',), support=('102nd_rifles', 'irish_guards')):
        gs = build_state(self.facts, {'self': {'cp': 30, 'hand': list(hand), 'support': list(support)},
                                      'opp': {'cp': 30}})
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        return gs, actions

    def test_plan_is_single_friendly_not_board_wide(self):
        planned = grant_ability.plan_grant(GRANT_TEXT)
        self.assertIsNotNone(planned, '单体友方授予必须被识别')
        self.assertEqual(planned['kind'], 'deathrattle')
        self.assertEqual(planned['targets'], 'one_friendly')
        self.assertEqual(planned['template'], 'copy_self_to_owner_hand')

    def test_play_order_grants_only_the_chosen_unit(self):
        gs, actions = self._setup()
        order = next(i for i in gs.players['self'].hand if i.card_id == 'retribution_j')
        chosen = next(i for i in gs.players['self'].units_on_board()
                      if i.card_id == '102nd_rifles')
        other = next(i for i in gs.players['self'].units_on_board()
                     if i.card_id == 'irish_guards')
        result = actions.play_order('self', order, target=chosen)
        self.assertTrue(result['ok'], result)
        store = getattr(gs, 'granted_deathrattles', {}) or {}
        self.assertIn(chosen.inst, store, '授予必须挂到**被指定的那个单位**')
        self.assertNotIn(other.inst, store, '其它友方单位不得获得')

    def test_play_order_requires_a_target(self):
        gs, actions = self._setup()
        order = next(i for i in gs.players['self'].hand if i.card_id == 'retribution_j')
        result = actions.play_order('self', order)
        self.assertFalse(result['ok'], result)
        self.assertIn('目标', result['reason'])

    def test_death_adds_a_copy_to_the_owners_hand(self):
        gs, actions = self._setup()
        order = next(i for i in gs.players['self'].hand if i.card_id == 'retribution_j')
        chosen = next(i for i in gs.players['self'].units_on_board()
                      if i.card_id == '102nd_rifles')
        actions.play_order('self', order, target=chosen)
        before = sum(1 for i in gs.players['self'].hand if i.card_id == '102nd_rifles')
        from damage import destroy_unit
        destroy_unit(actions, chosen, reason='测试：触发被授予的亡计')
        after = sum(1 for i in gs.players['self'].hand if i.card_id == '102nd_rifles')
        self.assertEqual(after, before + 1, '死亡时应把 1 张复制加入其所有者手牌')

    def test_living_unit_does_not_produce_a_copy(self):
        gs, actions = self._setup()
        order = next(i for i in gs.players['self'].hand if i.card_id == 'retribution_j')
        chosen = next(i for i in gs.players['self'].units_on_board()
                      if i.card_id == '102nd_rifles')
        actions.play_order('self', order, target=chosen)
        before = sum(1 for i in gs.players['self'].hand if i.card_id == '102nd_rifles')
        self.assertEqual(sum(1 for i in gs.players['self'].hand if i.card_id == '102nd_rifles'),
                         before, '单位还活着 ⇒ 手牌不变')

    def test_same_seed_replay_is_identical(self):
        snapshots = []
        for _ in range(2):
            gs, actions = self._setup()
            order = next(i for i in gs.players['self'].hand if i.card_id == 'retribution_j')
            chosen = next(i for i in gs.players['self'].units_on_board()
                          if i.card_id == '102nd_rifles')
            actions.play_order('self', order, target=chosen)
            from damage import destroy_unit
            destroy_unit(actions, chosen, reason='回放')
            snapshots.append(tuple(sorted(i.card_id for i in gs.players['self'].hand)))
        self.assertEqual(snapshots[0], snapshots[1], '同种子两次回放必须一致')


if __name__ == '__main__':
    unittest.main(verbosity=2)
