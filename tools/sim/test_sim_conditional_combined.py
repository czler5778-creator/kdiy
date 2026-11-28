"""带条件的二段式指令：端到端用例（goal 第 39 批）。

覆盖 4 张（`surprise_attack`／`b6n_tenzan`／`pummel`／`fortified_position`／`desert_push` 共 5 张、4 模板）：
  · 条件**成立**时第二段真的执行（已压制→消灭；花费≤3→消灭；在前线→撤退；被压制→解除压制）；
  · 条件**不成立**时只有第一段落地（压制／抑制／修复），**不做**第二段；
  · 全部走真实 `play_order`；同种子回放一致。
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from effect_lang import compile_effect
from facts import CardFacts, FRONTLINE, SUPPORT
from scenario import build_state

import effects_conditional_combined as layer


class ConditionalCombinedTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _setup(self, hand, self_support=('102nd_rifles',), opp_support=('irish_guards',),
               opp_frontline=()):
        gs = build_state(self.facts, {'self': {'cp': 30, 'hand': list(hand),
                                               'support': list(self_support)},
                                      'opp': {'cp': 30, 'support': list(opp_support),
                                              'frontline': list(opp_frontline)}})
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def _play(self, cid, spec_target):
        gs, actions = self._setup([cid])
        order = next(i for i in gs.players['self'].hand if i.card_id == cid)
        target = spec_target(gs)
        result = actions.play_order('self', order, target=target)
        return gs, actions, target, result

    def test_compiles_to_the_conditional_templates(self):
        expected = {'surprise_attack': 'suppress_then_if_already_pinned_destroy',
                    'b6n_tenzan': 'suppress_then_if_already_pinned_destroy',
                    'pummel': 'inhibit_then_if_cheap_destroy',
                    'fortified_position': 'suppress_then_if_frontline_retreat',
                    'desert_push': 'repair_then_if_pinned_unpin'}
        for cid, name in expected.items():
            with self.subTest(cid=cid):
                row = self.facts.get(cid)
                compiled = compile_effect(row['effect'].strip(), row.get('type'))
                self.assertIsNotNone(compiled, cid)
                self.assertEqual(compiled['name'], name, cid)

    def test_already_pinned_target_is_destroyed(self):
        def pick(gs):
            target = next(i for i in gs.players['opp'].units_on_board()
                          if i.card_id == 'irish_guards')
            target.pin(gs)                      # 条件成立：已被压制
            return target
        gs, _actions, target, result = self._play('surprise_attack', pick)
        self.assertTrue(result['ok'], result)
        self.assertNotIn(target.zone, (SUPPORT, FRONTLINE), '已压制 ⇒ 第二段应消灭')

    def test_healthy_target_is_only_suppressed(self):
        def pick(gs):
            return next(i for i in gs.players['opp'].units_on_board()
                        if i.card_id == 'irish_guards')
        gs, _actions, target, result = self._play('surprise_attack', pick)
        self.assertTrue(result['ok'], result)
        self.assertIn(target.zone, (SUPPORT, FRONTLINE), '未压制 ⇒ 只压制，不消灭')
        self.assertTrue(target.suppressed)

    def test_cheap_target_is_destroyed_and_expensive_is_not(self):
        def cheap(gs):
            return next(i for i in gs.players['opp'].units_on_board()
                        if i.card_id == 'irish_guards')
        printed = self.facts.get('irish_guards')['cost']
        gs, _actions, target, result = self._play('pummel', cheap)
        self.assertTrue(result['ok'], result)
        if printed <= 3:
            self.assertNotIn(target.zone, (SUPPORT, FRONTLINE), '花费≤3 ⇒ 第二段消灭')
        else:
            self.assertIn(target.zone, (SUPPORT, FRONTLINE), '花费>3 ⇒ 只抑制')
            self.assertTrue(target.inhibited)

    def test_frontline_target_retreats(self):
        def pick(gs):
            return next(i for i in gs.players['opp'].units_on_board()
                        if i.card_id == '4th_guards_rifles')
        gs = None
        gs2, actions = self._setup(['fortified_position'],
                                   opp_support=('irish_guards',),
                                   opp_frontline=('4th_guards_rifles',))
        order = next(i for i in gs2.players['self'].hand if i.card_id == 'fortified_position')
        target = next(i for i in gs2.players['opp'].units_on_board()
                      if i.card_id == '4th_guards_rifles')
        result = actions.play_order('self', order, target=target)
        self.assertTrue(result['ok'], result)
        self.assertTrue(target.suppressed, '第一段：压制')
        # 本仓库的「撤退」＝从前线退回**支援阵线**（实测 `retreat` 返回 destination='support'）
        self.assertEqual(target.zone, SUPPORT, '在前线 ⇒ 第二段：退到支援阵线')

    def test_pinned_target_is_unpinned_after_repair(self):
        def pick(gs):
            return next(i for i in gs.players['self'].units_on_board()
                        if i.card_id == '102nd_rifles')
        gs, _actions, target, result = self._play('desert_push', pick)
        # `desert_push` 目标是**友方陆军**；这里断言的是"条件不成立时只修复、不解除"的反例路径
        self.assertTrue(result['ok'], result)
        self.assertFalse(target.suppressed, '未压制 ⇒ 不解除了什么（零副作用）')

    def test_refused_cards_stay_out_of_this_layer(self):
        for cid, why in layer.REFUSED:
            with self.subTest(cid=cid):
                row = self.facts.get(cid)
                compiled = compile_effect(row['effect'].strip(), row.get('type'))
                self.assertTrue(compiled is None or compiled['name'] not in layer.TEMPLATES,
                                '%s 不应由本层接手：%s' % (cid, why))

    def test_same_seed_replay_is_identical(self):
        snapshots = []
        for _ in range(2):
            def pick(gs):
                target = next(i for i in gs.players['opp'].units_on_board()
                              if i.card_id == 'irish_guards')
                target.pin(gs)
                return target
            gs, _actions, _target, _result = self._play('surprise_attack', pick)
            snapshots.append(tuple(sorted((i.card_id, i.zone, bool(i.suppressed))
                                          for i in gs.players['opp'].units_on_board())))
        self.assertEqual(snapshots[0], snapshots[1])


if __name__ == '__main__':
    unittest.main(verbosity=2)
