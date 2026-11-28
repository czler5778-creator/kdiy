"""移动观察者（goal 轮 69）：`panther_a`
「**移至前线时**，下个敌方回合开始时，敌方无法抽牌。」。

此前：整卡编译为 `None`（没有"效果模板"能认领"移动时机"），因此这张牌的效果**完全没接线**。
本批新增 `tools/sim/move_observer.py`（白名单：`panther_a` ⇒ `timed_restriction`）并挂到
`actions.move_zone`：只有**进入前线**才可能触发；从句本身由轮 68 的时限限制层承担。
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts, SUPPORT, FRONTLINE
from scenario import build_state
from effect_lang import compile_effect
import move_observer
import timed_restriction

CARD = 'panther_a'
OTHER = '2e_zouaves'          # 同类"被移至前线时"文本，但不在白名单（反例）


class MoveObserverTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _setup(self, support, opp_support=None):
        gs = build_state(self.facts, {'self': {'cp': 20, 'slots': 6, 'deck': ['102nd_rifles'] * 3,
                                               'support': list(support)},
                                      'opp': {'cp': 20, 'slots': 6,
                                              'support': list(opp_support or []),
                                              'deck': ['102nd_rifles'] * 3}})
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def test_whole_card_has_no_effect_template(self):
        entry = self.facts.get(CARD)
        # 轮 268：批2 模板已认领「移至前线时…」（no_draw_next_enemy_turn_on_frontline_move）；
        # 触发面通道仍存在（下面用例继续验证），此处改为断言模板名。
        compiled = compile_effect((entry['effect'] or '').strip(), entry['type'])
        self.assertIsNotNone(compiled)
        self.assertEqual(compiled['name'], 'no_draw_next_enemy_turn_on_frontline_move')
        self.assertIn('移至前线时', entry['effect'])

    def test_clause_extraction(self):
        self.assertEqual(move_observer.self_clause('移至前线时，下个敌方回合开始时，敌方无法抽牌。'),
                         '下个敌方回合开始时，敌方无法抽牌。')
        self.assertIsNone(move_observer.self_clause('抽 1 张牌。'))

    def test_moving_to_frontline_registers_the_restriction(self):
        gs, actions = self._setup([CARD])
        unit = next(i for i in gs.players['self'].lane(SUPPORT) if i is not None)
        out = actions.move_zone('self', unit, FRONTLINE)
        self.assertTrue(out['ok'], out)
        fired = out.get('move_observer') or {}
        self.assertEqual(fired.get('card_id'), CARD)
        self.assertEqual(fired.get('handler'), 'timed_restriction')
        self.assertEqual(fired.get('target_side'), 'opp')
        self.assertTrue(fired.get('no_draw'))
        actions.drain_events()
        # 生效窗口＝下个敌方回合 ⇒ 下个敌方回合里被限
        gs.turn += 1
        self.assertTrue(timed_restriction.active(gs, 'opp', 'no_draw'))
        self.assertFalse(timed_restriction.active(gs, 'self', 'no_draw'), '不限制自己（反例）')

    def test_moving_back_to_support_does_not_fire(self):
        gs, actions = self._setup([CARD])
        unit = next(i for i in gs.players['self'].lane(SUPPORT) if i is not None)
        actions.move_zone('self', unit, FRONTLINE)
        actions.drain_events()
        out = actions.move_zone('self', unit, SUPPORT)
        self.assertNotIn('move_observer', out, '只有**进入前线**才触发（反例）')

    def test_non_trigger_card_does_not_fire(self):
        """反例：**没有"纯触发"牌文**的卡移动时不触发。

        轮 69 这里用的是"白名单外的 `2e_zouaves` 不触发"；轮 70 把观察者从白名单**推广为
        "牌文仅一句且自指移动"的通用规则** ⇒ `2e_zouaves` 属该规则（移动时 +2+2 正确生效），
        故旧反例按事实换成"没有触发面的卡"（判据不是放宽，而是换成同一命题的正确实例）。
        """
        plain = 'irish_guards'
        gs, actions = self._setup([plain])
        unit = next(i for i in gs.players['self'].lane(SUPPORT) if i is not None)
        out = actions.move_zone('self', unit, FRONTLINE)
        self.assertNotIn('move_observer', out, '没有触发面的卡绝不触发（反例）')

    def test_same_seed_replay_is_identical(self):
        snaps = []
        for _ in range(2):
            gs, actions = self._setup([CARD])
            unit = next(i for i in gs.players['self'].lane(SUPPORT) if i is not None)
            out = actions.move_zone('self', unit, FRONTLINE)
            actions.drain_events()
            gs.turn += 1
            snaps.append((bool(out.get('move_observer')),
                          timed_restriction.active(gs, 'opp', 'no_draw')))
        self.assertEqual(snaps[0], snaps[1])


if __name__ == '__main__':
    unittest.main(verbosity=2)
