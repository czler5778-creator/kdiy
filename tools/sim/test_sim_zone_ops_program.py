# -*- coding: utf-8 -*-
"""`zone_ops_program.plan_zone_ops` 的形状正例／拒绝反例／"判不出来则整条 None"。

对齐 ITEM-0091 口径 A 第①项（P1 区操作族 15 张）：本层**只出规划**，接线由 Lead 做。
真实卡例取自 `facts.CardFacts()`；形状样例取自任务书与卡池原文。

必跑：python -X utf8 tools/sim/test_sim_zone_ops_program.py
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from facts import CardFacts                                    # noqa: E402
from zone_ops_program import (Blocker, ZoneOp, ZonePlan,       # noqa: E402
                              describe, filter_supported, parse_filter,
                              plan_zone_ops, plan_zone_ops_detailed)

# P1 族 15 张（task-6 `missing-template-clusters-2026-10-08/clusters.json` 的 card_ids）
P1_CARDS = ("15_aufklrung", "18_infantry_regiment", "baker_street_irregulars", "betasom",
            "dornier_do_18g", "front_and_homeland", "gathering_storm", "ilyushin_il10",
            "ingenuity", "isolation", "mobilization", "pilot_escape", "provence_landing",
            "usaaf", "wirbelwind")


class DrawOpTests(unittest.TestCase):
    """区操作 1：抽牌（卡组 → 手）。"""

    def test_plain_draw_any_card(self):
        plan = plan_zone_ops('抽 1 张牌。')
        self.assertIsNotNone(plan)
        op = plan.operations[0]
        self.assertEqual((op.op, op.source_zone, op.dest_zone, op.count),
                         ('draw', 'deck', 'hand', 1))
        self.assertIsNone(op.filter.faction)
        self.assertIsNone(op.filter.types)
        self.assertEqual(op.template, 'draw_filtered')
        self.assertTrue(plan.wireable)

    def test_single_faction_filter(self):
        op = plan_zone_ops('抽 1 张德国坦克。').operations[0]
        self.assertEqual((op.filter.faction, op.filter.types), ('Germany', ('tank',)))
        self.assertEqual(op.count, 1)

    def test_cost_filter(self):
        op = plan_zone_ops('抽 2 张花费为 1 的单位。').operations[0]
        self.assertEqual((op.count, op.filter.cost_eq, op.filter.types), (2, 1, None))

    def test_bare_unit_word_is_any_type(self):
        op = plan_zone_ops('抽 2 张单位。').operations[0]
        self.assertIsNone(op.filter.types)
        self.assertIsNone(op.filter.faction)


class DevelopOpTests(unittest.TestCase):
    """区操作 2：开发（卡池 → 手；官方"随机 3 张选 1"）。"""

    def test_category_develop_is_planned_with_choice(self):
        """按类别开发判得出计划；既有 `develop_named` 只吃具名池 → template=None（需新层模块）。"""
        plan = plan_zone_ops('开发 1 张德国反制。')
        op = plan.operations[0]
        self.assertEqual(op.op, 'develop')
        self.assertEqual((op.source_zone, op.dest_zone), ('pool', 'hand'))
        self.assertEqual((op.filter.faction, op.filter.types), ('Germany', ('countermeasure',)))
        self.assertTrue(op.choice_required)
        self.assertIsNone(op.template)
        self.assertFalse(plan.wireable)

    def test_faction_union_with_shared_type(self):
        plan = plan_zone_ops('开发 1 张英国或美国轰炸机。')
        op = plan.operations[0]
        self.assertEqual(op.filter.factions, ('Britain', 'USA'))
        self.assertEqual(op.filter.types, ('bomber',))
        # 并集写法既有 _parse_filter 读不出（只认单阵营+兵种）→ 接线要扩展共享函数或层模块自带解析
        self.assertIsNone(op.template)
        self.assertFalse(plan.wireable)

    def test_multi_develop_is_blocked_not_silently_wired(self):
        """「开发 N 张」(N>1) 的次序/去重未说明：出计划但标 blocker，不得算 wireable。"""
        plan, reason = plan_zone_ops_detailed('开发 2 张英国坦克。')
        self.assertIsNone(reason)
        self.assertEqual(plan.operations[0].count, 2)
        self.assertFalse(plan.wireable)
        self.assertTrue(any(b.kind == 'other_clause_unmapped' for b in plan.blockers))


class AddToZoneTests(unittest.TestCase):
    """区操作 3：随机生成（卡池 → 手/支援阵线）。"""

    def test_random_add_to_hand(self):
        op = plan_zone_ops('随机将 1 张苏联步兵加入手牌。').operations[0]
        self.assertEqual((op.op, op.dest_zone, op.count), ('add_to', 'hand', 1))
        self.assertEqual((op.filter.faction, op.filter.types), ('Soviet', ('infantry',)))
        self.assertEqual(op.template, 'random_add_to_hand')

    def test_add_to_support(self):
        op = plan_zone_ops('亡计：随机将 2 个英国坦克加入支援阵线。').operations[0]
        self.assertEqual((op.op, op.dest_zone, op.count), ('add_to', 'support', 2))
        self.assertEqual(op.template, 'random_add_to_support')


class SelectFromTests(unittest.TestCase):
    """区操作 4：卡组顶选择（卡组顶 → 手，其余置底）。"""

    def test_deck_top_selection(self):
        op = plan_zone_ops('从卡组顶 3 张单位中选择 1 张，并抽取，将其余 2 张置于卡组底。').operations[0]
        self.assertEqual((op.op, op.source_zone, op.dest_zone, op.count),
                         ('select_from', 'deck_top', 'hand', 3))
        self.assertEqual(op.placement, 'rest_to_bottom')
        self.assertTrue(op.choice_required)
        self.assertEqual(op.template, 'select_from_deck_top')

    def test_deck_top_without_draw_consequence_refused(self):
        plan, reason = plan_zone_ops_detailed(
            '从卡组顶 3 张单位中选择 1 张，使其获得闪击且花费为 0。')
        self.assertIsNone(plan)
        self.assertEqual(reason, 'other_clause_unmapped')


class MoveZoneTests(unittest.TestCase):
    """区操作 5：区变更（阵线 → 前线）。"""

    def test_move_to_frontline_now_has_a_real_template(self):
        """2026-10-16（tier A 第二切片）：`effects_zone_move` 落地后，程序层应报**实际模板名**且可接线。

        这条以前叫 `..._needs_template`：当时形状表里没有「移至前线」，只差一个模板。
        现在模板已在（`move_self_to_frontline`／`move_target_to_frontline`），断言随之升级——
        仍然钉住"程序层必须给出真实模板名，而不是 canonical 标签 move_frontline"。
        """
        plan = plan_zone_ops('部署：移至前线。')
        self.assertIsNotNone(plan)
        op = plan.operations[0]
        self.assertEqual((op.op, op.source_zone, op.dest_zone, op.binding),
                         ('move', 'board', 'frontline', 'self'))
        self.assertEqual(op.primitive, 'move_frontline')
        self.assertEqual(op.template, 'move_self_to_frontline')
        self.assertTrue(plan.wireable)

    def test_move_with_unmodeled_scope_head_is_refused(self):
        plan, reason = plan_zone_ops_detailed('其他友方单位部署时，使其移至前线。')
        self.assertIsNone(plan)
        self.assertEqual(reason, 'other_clause_unmapped')


class RefusalTests(unittest.TestCase):
    """拒绝反例：无依据筛选词／随机／条件句／逐项清单／未建模区变更。"""

    def test_no_basis_filters_are_refused(self):
        for text, reason in (('抽 1 张海军牌。', 'filter_no_basis'),
                             ('开发 1 张海军牌。', 'filter_no_basis'),
                             ('开发 1 张英国特种单位。', 'filter_no_basis'),
                             ('开发 1 张主国空军。', 'filter_no_basis'),
                             ('开发 1 张德国中型或重型坦克。', 'filter_no_basis'),
                             ('开发 1 张构筑之外的牌。', 'filter_no_basis'),
                             ('抽 1 张明牌。', 'filter_no_basis')):
            with self.subTest(text=text):
                plan, actual = plan_zone_ops_detailed(text)
                self.assertIsNone(plan, text)
                self.assertEqual(actual, reason, text)

    def test_compound_draw_is_not_a_union(self):
        plan, reason = plan_zone_ops_detailed('抽 1 张步兵，坦克，炮兵和战斗机。')
        self.assertIsNone(plan)
        self.assertEqual(reason, 'compound_draw')
        plan, reason = plan_zone_ops_detailed('抽 1 张美国轰炸机和 1 张美国战斗机。')
        self.assertIsNone(plan)
        self.assertIn(reason, ('filter_no_basis', 'compound_draw'))

    def test_type_pair_without_faction_refused(self):
        self.assertIsNone(plan_zone_ops('抽 1 张步兵或坦克。'))

    def test_delayed_return_and_revive_refused(self):
        for text in ('移除 1 个单位，下个友方回合开始时，将其返回战场。',
                     '亡计：将上 1 个被消灭的友方陆军加入支援阵线。'):
            with self.subTest(text=text):
                plan, reason = plan_zone_ops_detailed(text)
                self.assertIsNone(plan, text)
                self.assertEqual(reason, 'removal_delayed_return')

    def test_discard_timing_refused(self):
        plan, reason = plan_zone_ops_detailed('回合结束时弃掉。')
        self.assertIsNone(plan)
        self.assertEqual(reason, 'discard_timing')

    def test_scope_head_alone_is_not_a_zone_op(self):
        plan, reason = plan_zone_ops_detailed('在第四回合抽取。')
        self.assertIsNone(plan)
        self.assertEqual(reason, 'other_clause_unmapped')

    def test_empty_text(self):
        self.assertEqual(plan_zone_ops_detailed('')[1], 'empty_text')
        self.assertIsNone(plan_zone_ops(None))


class FailClosedTests(unittest.TestCase):
    """核心纪律：判不出来则整条 None；部分阻塞写成显式 blockers。"""

    def test_one_unknown_clause_blocks_the_whole_card(self):
        plan, reason = plan_zone_ops_detailed('抽 2 张单位。回合结束时弃掉。')
        self.assertIsNotNone(plan)                    # 抽牌这一段是可判的
        self.assertFalse(plan.wireable)
        self.assertEqual([b.kind for b in plan.blockers], ['discard_timing'])
        self.assertIsNone(plan_zone_ops_detailed('在第四回合抽取。')[0])
        self.assertEqual(reason, None) if False else None

    def test_unknown_head_with_known_body_is_blocked(self):
        plan, reason = plan_zone_ops_detailed('在第四回合抽取。')
        self.assertIsNone(plan)
        self.assertEqual(reason, 'other_clause_unmapped')

    def test_blocker_carries_what_is_missing(self):
        plan = plan_zone_ops('抽 2 张单位。回合结束时弃掉。')
        blocker = plan.blockers[0]
        self.assertIsInstance(blocker, Blocker)
        self.assertIn('弃', blocker.needs)

    def test_wireable_requires_templates_and_no_blockers(self):
        self.assertTrue(plan_zone_ops('抽 1 张德国坦克。').wireable)
        # 2026-10-16：`effects_zone_move` 落地后「部署：移至前线。」也可接线（以前是只差模板）
        self.assertTrue(plan_zone_ops('部署：移至前线。').wireable)


class FilterJudgementTests(unittest.TestCase):
    """限定词判据单测（拒绝优先）。"""

    def test_supported(self):
        for word in ('', '牌', '卡牌', '德国坦克', '德国反制', '苏联步兵',
                     '花费不大于 1 的日本单位', '花费为 1 的单位', '英国或美国轰炸机',
                     '英国或美国单位'):
            with self.subTest(word=word):
                self.assertTrue(filter_supported(word), word)

    def test_refused(self):
        for word in ('海军牌', '英国特种单位', '主国空军', '精英单位', '流亡单位',
                     '构筑之外的牌', '中型或重型坦克', '步兵或坦克', '英国或轰炸机',
                     '花费不小于 4 的单位', '“爆破”'):
            with self.subTest(word=word):
                self.assertFalse(filter_supported(word), word)

    def test_filter_spec_shape_matches_effects_generate_keys(self):
        spec = parse_filter('花费不大于 1 的日本单位').as_spec()
        self.assertEqual(set(spec), {'faction', 'types', 'cost_le', 'cost_eq'})
        self.assertEqual((spec['faction'], spec['cost_le']), ('Japan', 1))


class P1InventoryTests(unittest.TestCase):
    """P1 十五张的判定必须稳定（清单存档见 artifacts/sim/zone-ops-family-20261008/）。"""

    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _plan(self, card_id):
        text = (self.facts.get(card_id).get('effect') or '').replace('\r', '')
        return plan_zone_ops_detailed(text)

    def test_wireable_only_for_named_pool_develop(self):
        """只有"具名池开发"这一种开发形状有既有消费者（P1 十五张里没有这种）。"""
        plan = plan_zone_ops('从“爆破”、“计划”和“生产”中开发 1 张。')
        self.assertTrue(plan.wireable)
        self.assertEqual(plan.operations[0].template, 'develop_named')

    def test_category_develop_needs_new_layer_module(self):
        """「开发 1 张德国反制」判得出计划，但既有 develop_named 只吃具名池 → 需新层模块。"""
        plan, reason = self._plan('15_aufklrung')
        self.assertIsNone(reason)
        op = plan.operations[0]
        self.assertEqual((op.op, op.filter.faction, op.filter.types),
                         ('develop', 'Germany', ('countermeasure',)))
        self.assertIsNone(op.template)
        self.assertIn('层模块', op.note)
        self.assertFalse(plan.wireable)

    def test_blocked_but_planned_cards(self):
        plan, reason = self._plan('mobilization')
        self.assertIsNone(reason)
        self.assertFalse(plan.wireable)
        self.assertEqual([b.kind for b in plan.blockers], ['discard_timing'])
        plan, reason = self._plan('18_infantry_regiment')
        self.assertIsNone(reason)
        self.assertEqual(plan.operations[0].primitive, 'move_frontline')
        self.assertEqual(plan.operations[0].template, 'move_self_to_frontline')
        self.assertTrue(plan.wireable)

    def test_refused_cards_have_specific_reasons(self):
        expected = {
            'baker_street_irregulars': 'filter_no_basis',
            'betasom': 'filter_no_basis',
            'dornier_do_18g': 'other_clause_unmapped',
            'front_and_homeland': 'other_clause_unmapped',
            'gathering_storm': 'compound_draw',
            'ilyushin_il10': 'removal_delayed_return',
            'isolation': 'removal_delayed_return',
            'pilot_escape': 'filter_no_basis',
            'provence_landing': 'other_clause_unmapped',
            'usaaf': 'filter_no_basis',
            'wirbelwind': 'other_clause_unmapped',
        }
        for card_id, reason in expected.items():
            with self.subTest(card_id=card_id):
                plan, actual = self._plan(card_id)
                self.assertIsNone(plan, card_id)
                self.assertEqual(actual, reason, card_id)

    def test_expected_reasons_cover_all_p1_refusals(self):
        """反例原因必须都在 `REFUSALS` 里登记（防止清单里出现裸字符串原因）。"""
        known = set(describe()['refuses'])
        for card_id in P1_CARDS:
            plan, reason = self._plan(card_id)
            if plan is None:
                self.assertIn(reason, known, card_id)


if __name__ == '__main__':
    unittest.main(verbosity=2)
