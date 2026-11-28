"""具名作用域授予（goal 轮 50）：`order_of_the_day`
「将 2 个“游击队员”加入支援阵线。使所有友方“游击队员”获得：“敌方指向或攻击本单位时，+1 花费。”」。

此前：整段尾句被 `strip_granted_abilities` 丢弃、且 `GRANT_BOARD_RE` 不认「友方“X”」形状 ⇒ **静默丢失**
（审计 `silent_loss`）。本批：`grant_ability.plan_grant_named_scope`（在原文里搜具名授予；**只接有已核对消费者的
内层**）＋`play_order` 挂到**牌名匹配**的友方单位＋`targeting_surcharge.surcharge_for` 改读授予文本。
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
import targeting_surcharge

CARD = 'order_of_the_day'
OTHER = '102nd_rifles'


class NamedScopeGrantTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _setup(self):
        gs = build_state(self.facts, {'self': {'cp': 30, 'hand': [CARD],
                                               'support': [OTHER]},
                                      'opp': {'cp': 30, 'support': ['irish_guards']}})
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def test_planner_accepts_the_named_shape_with_a_known_consumer(self):
        plan = grant_ability.plan_grant_named_scope(self.facts.get(CARD)['effect'].strip())
        self.assertIsNotNone(plan, '具名作用域授予必须被识别（此前整段静默丢弃）')
        self.assertEqual(plan['name_filter'], '游击队员')
        self.assertTrue(targeting_surcharge.SURCHARGE_RE.match(plan['inner']),
                        '内层必须命中已核对的消费者形状')
        # 反面：内层没有消费者时不接
        self.assertIsNone(grant_ability.plan_grant_named_scope(
            '使所有友方“游击队员”获得：“本单位造成伤害时，抽 1 张牌。”'))

    def test_grant_lands_only_on_the_named_units(self):
        gs, actions = self._setup()
        order = next(i for i in gs.players['self'].hand if i.card_id == CARD)
        result = actions.play_order('self', order)
        self.assertTrue(result['ok'], result)
        granted = (result.get('granted_tail') or {})
        self.assertEqual(granted.get('scope'), 'named')
        self.assertTrue(granted.get('granted'), '应至少有一个“游击队员”拿到授予')
        names = {self.facts.get(uid.split('#')[0])['name']
                 for uid in granted['granted']}
        for name in names:
            self.assertTrue(name.startswith('游击队员'), '只应挂到牌名匹配的单位：%s' % names)
        other = next(i for i in gs.players['self'].units_on_board() if i.card_id == OTHER)
        self.assertEqual(targeting_surcharge.surcharge_for(gs, other), 0,
                         '非具名单位不得获得加费（反例）')

    def test_the_surcharge_consumer_sees_the_granted_text(self):
        gs, actions = self._setup()
        order = next(i for i in gs.players['self'].hand if i.card_id == CARD)
        actions.play_order('self', order)
        named = [i for i in gs.players['self'].units_on_board()
                 if (self.facts.get(i.card_id)['name'] or '').startswith('游击队员')]
        self.assertTrue(named, '主句应真的加入“游击队员”')
        for unit in named:
            self.assertEqual(targeting_surcharge.surcharge_for(gs, unit), 1,
                             '指向/攻击该单位应 +1 花费（消费者读授予文本）')

    def test_without_the_order_no_surcharge(self):
        gs, _actions = self._setup()
        for unit in gs.players['self'].units_on_board():
            self.assertEqual(targeting_surcharge.surcharge_for(gs, unit), 0,
                             '未打出指令时不得有加费（反例）')

    def test_same_seed_replay_is_identical(self):
        snaps = []
        for _ in range(2):
            gs, actions = self._setup()
            order = next(i for i in gs.players['self'].hand if i.card_id == CARD)
            actions.play_order('self', order)
            snaps.append(tuple(sorted((i.card_id, targeting_surcharge.surcharge_for(gs, i))
                                      for i in gs.players['self'].units_on_board())))
        self.assertEqual(snaps[0], snaps[1])


if __name__ == '__main__':
    unittest.main(verbosity=2)
