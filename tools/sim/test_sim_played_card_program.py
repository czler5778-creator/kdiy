# -*- coding: utf-8 -*-
"""`played_card_program.plan_played_card` 的形状正例／拒绝反例／整条拒绝纪律。

对齐 ITEM-0091 口径 A 第 4 轮：本层**只出规划**，接线由 Lead 在共享文件里做。
本文件的断言全部针对规划器返回值，不涉及任何结算；真实卡例取自 `facts.CardFacts()`。

必跑：python -X utf8 tools/sim/test_sim_played_card_program.py
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from facts import CardFacts                                        # noqa: E402
from event_program import plan_body                                # noqa: E402
from played_card_program import (PlayedCardProgram, describe,       # noqa: E402
                                 filter_supported, plan_played_card,
                                 plan_played_card_detailed)

# ── 形状正例（全部是卡池真实牌文，card_id 见注释）────────────────────
POSITIVE = (
    # (card_id, 牌文, 期望 who, 期望 filter, 期望 timing, 期望 steps, 期望 card_kind)
    ('1st_gurkha_rifles', '友方使用指令时，获得 +1 攻击力。',
     '友方', '', '时', ('attack_delta',), '指令'),
    ('no_43_commando', '友方使用指令后，随机对 1 个敌方目标造成 2 点伤害。',
     '友方', '', '后', None, '指令'),          # 随机目标 → 本表另一段单独判拒绝
    ('j2m_raiden', '敌方使用指令时，获得 +1+1 和 -1 行动花费。',
     '敌方', '', '时', None, '指令'),          # 多子句 → 拒绝
    ('crusader_mk_ii', '友方使用英国指令时，抽 1 张牌。',
     '友方', '英国', '时', ('draw',), '指令'),
    ('the_bleeders', '友方使用协力牌时，获得 +1+1。',
     '友方', '协力', '时', ('self_buff',), '牌'),
    ('the_biscuit_boys', '友方使用中立牌时，使友方总部获得 +1 防御力。',
     '友方', '中立', '时', ('hq_defense',), '牌'),
    ('london_irish_rifles', '友方使用协力牌时，对敌方总部造成 1 点伤害。',
     '友方', '协力', '时', ('damage_hq',), '牌'),
)

# ── 拒绝反例（原因必须具体）──────────────────────────────────────
NEGATIVE = (
    # card_id, 牌文, 期望原因
    ('16th_infantry_brigade', '友方使用降雨牌或风暴牌后，升为老兵。', 'unsupported_filter'),
    ('16th_infantry_brigade_vet', '友方使用降雨牌或风暴牌后，使所有友方单位获得 +2+2。',
     'unsupported_filter'),
    ('16th_tarnow_regiment', '友方使用情报牌时，将 1 个“军团”加入支援阵线，抽 1 张牌。',
     'unsupported_filter'),
    ('legions', '友方使用情报牌时，获得 +1+1。', 'unsupported_filter'),
    # 第 25 轮：裁定 R22「海军＝卡名前缀」后筛选词已受支持 ⇒ 阻塞点上浮到子句层
    ('22nd_marines', '使用海军牌时，升为老兵，抽 1 张牌。', 'unmapped_clause'),
    ('the_tigers', '友方使用构筑之外的牌时，获得 +1+1。', 'unsupported_filter'),
    ('lysander_pl', '敌方使用明牌时，对其总部造成 1 点伤害。', 'unsupported_filter'),
    ('169_grenadiers', '敌方使用指令后，其随机弃 1 张牌。', 'random_target'),
    ('no_10_commando', '友方使用英国指令后，随机对 1 个敌方目标造成 1 点伤害。', 'random_target'),
    ('1081st_smolensk', '友方使用“爆破”时，造成 2 点伤害，随机分配至所有敌方目标。',
     'random_target'),
    ('cameronians', '每回合，友方使用第二张指令时，抽 2 张牌。', 'condition_clause'),
    ('dowding_system', '敌方使用花费不小于 4 的指令时，将其反制。', 'condition_clause'),
    ('lure', '敌方使用本回合的第二张指令时，将其反制。', 'condition_clause'),
    ('the_silent_seventh', '一回合一次，友方使用最左侧手牌时，抽 1 张牌。第三次后，升为老兵。',
     'condition_clause'),
    ('jade_division', '友方使用 1 张日本牌时，获得 +1+1，若攻击力不小于 10，获得守护。',
     'condition_clause'),
    ('10th_para_battalion', '部署：本回合，若友方使用过指令，获得 +1+1 和闪击。',
     'not_this_family'),
    ('universal_carrier', '友方“计划”具有 -1 花费。友方使用“计划”时，将 1 张“爆破”加入手中。',
     'quoted_named_card'),
    ('wellington', '若在手牌中，友方使用指令时，获得 -2 花费。', 'not_this_family'),
    ('the_pompadours', '若在手中，每次友方使用协力牌，使友方总部获得 +1 防御力。',
     'not_this_family'),
    ('foiled_plans', '敌方指令使用时，对敌方总部造成等同于其花费的伤害。', 'condition_clause'),
    ('royal_fusiliers', '友方使用指令后，将本单位的攻击力和行动花费交换。', 'unmapped_clause'),
    ('shibata_regiment', '敌方使用指令时，对其总部造成 1 点伤害。', 'unmapped_clause'),
    ('the_holy_boys', '一回合一次，友方使用中立牌后，使所有友方单位获得 +1+1。',
     'unmapped_clause'),
    ('katzmann_regiment', '友方使用卡牌时，获得 +1 行动花费，直到回合结束。', 'unmapped_clause'),
)


class PlayedCardPositiveTests(unittest.TestCase):
    """形状正例：头（who／timing／filter／card_kind）＋步骤形状＋conditions 建议名。"""

    def test_instruction_head_on_play(self):
        program = plan_played_card('友方使用指令时，获得 +1 攻击力。')
        self.assertIsInstance(program, PlayedCardProgram)
        self.assertEqual((program.who, program.filter, program.timing, program.card_kind),
                         ('友方', '', '时', '指令'))
        self.assertEqual(program.default_who, False)
        self.assertEqual([s.template for s in program.steps], ['attack_delta'])
        self.assertIn('actor_owner_is_played_side', program.conditions)
        self.assertIn('timing_on_play', program.conditions)
        self.assertIn('actor_matches_played_filter', program.conditions)

    def test_instruction_head_after_play(self):
        program = plan_played_card('敌方使用指令后，其随机弃 1 张牌。')
        self.assertIsNone(program)     # 随机目标在下方反例表已单独断言

    def test_after_play_head_without_random(self):
        program = plan_played_card('敌方使用指令后，抽 1 张牌。')
        self.assertIsNotNone(program)
        self.assertEqual((program.who, program.timing), ('敌方', '后'))
        self.assertIn('actor_owner_is_opponent_of_played_side', program.conditions)
        self.assertIn('timing_after_play', program.conditions)
        self.assertEqual([s.template for s in program.steps], ['draw'])

    def test_default_who_when_missing(self):
        """真实牌「使用海军牌时…」没写谁；按本族既有约定记友方并标注 default_who。

        （该牌筛选词判不出来 → None；这里用可判筛选词的同形文本验证缺省语义。）
        """
        program = plan_played_card('使用英国指令时，抽 1 张牌。')
        self.assertIsNotNone(program)
        self.assertEqual(program.who, '友方')
        self.assertTrue(program.default_who)
        self.assertEqual(program.filter, '英国')

    def test_faction_filter(self):
        program = plan_played_card('友方使用英国指令时，抽 1 张牌。')
        self.assertEqual(program.filter, '英国')
        self.assertEqual([s.template for s in program.steps], ['draw'])
        self.assertEqual(program.card_kind, '指令')

    def test_keyword_filter(self):
        program = plan_played_card('友方使用协力牌时，获得 +1+1。')
        self.assertEqual(program.filter, '协力')
        self.assertEqual([(s.template, s.target) for s in program.steps], [('self_buff', 'source')])

    def test_empty_filter_any_card(self):
        program = plan_played_card('友方使用卡牌时，抽 1 张牌。')
        self.assertIsNotNone(program)
        self.assertEqual((program.filter, program.card_kind), ('', '卡牌'))
        self.assertTrue(filter_supported(''))

    def test_command_variant(self):
        """牌文里的同义牌种「命令」与「指令」同形处理。"""
        program = plan_played_card('敌方使用命令后，抽 1 张牌。')
        self.assertIsNotNone(program)
        self.assertEqual((program.who, program.filter, program.card_kind),
                         ('敌方', '', '命令'))

    def test_none_and_blank_input(self):
        self.assertIsNone(plan_played_card(None))
        self.assertIsNone(plan_played_card(''))
        self.assertEqual(plan_played_card_detailed(None)[1], 'empty_text')

    def test_perfective_marker_is_not_a_trigger(self):
        """「使用过指令」是体标记（曾经），不是本族触发头——不得幻影命中。"""
        self.assertIsNone(plan_played_card('本回合，若友方使用过指令，获得 +1+1 和闪击。'))
        self.assertEqual(plan_played_card_detailed(
            '部署：本回合，若友方使用过指令，获得 +1+1 和闪击。')[1], 'not_this_family')

    def test_frequency_prefix_is_kept_explicit(self):
        program = plan_played_card('一回合一次，友方使用英国指令时，抽 1 张牌。')
        self.assertIsNotNone(program)
        self.assertEqual(program.frequency, '一回合一次')
        self.assertIn('frequency_not_exhausted', program.conditions)
        self.assertEqual(program.filter, '英国')

    def test_steps_match_plan_body_shape(self):
        """steps 必须与 event_program.plan_body 同形（可直接喂 execute_program）。"""
        body = '将 1 个“军团”加入支援阵线，抽 1 张牌。'
        program = plan_played_card('友方使用英国指令时，' + body)
        self.assertIsNotNone(program)
        planned = plan_body(body)
        self.assertEqual([(s.template, s.body, s.target) for s in program.steps],
                         [(t, b, tgt) for t, b, tgt in planned])

    def test_both_sides_head(self):
        program = plan_played_card('双方使用指令时，获得 +1+1。')
        self.assertIsNotNone(program)
        self.assertEqual(program.who, '双方')
        self.assertIn('either_played_side_matches', program.conditions)


class PlayedCardNegativeTests(unittest.TestCase):
    """拒绝反例：条件句／随机目标／引号具名卡／未映射子句／判不出来的筛选词。"""

    def test_negative_table(self):
        for card_id, text, reason in NEGATIVE:
            with self.subTest(card_id=card_id):
                self.assertIsNone(plan_played_card(text), card_id)
                self.assertEqual(plan_played_card_detailed(text)[1], reason, card_id)

    def test_positive_table_rows_that_are_actually_rejected(self):
        """POSITIVE 表里标注为 None 的两条（随机目标／多子句）必须真被拒绝。"""
        self.assertIsNone(plan_played_card('友方使用指令后，随机对 1 个敌方目标造成 2 点伤害。'))
        self.assertIsNone(plan_played_card('敌方使用指令时，获得 +1+1 和 -1 行动花费。'))

    def test_filter_supported_matrix(self):
        # 第 25 轮：裁定 R22／R23 后「海军」「流亡」成为受支持筛选词
        for word in ('', '英国', '日本', '中立', '美国', '协力', '闪击', '海军', '流亡'):
            with self.subTest(word=word):
                self.assertTrue(filter_supported(word))
        for word in ('情报', '降雨', '风暴', '晴天', '明牌', '构筑之外',
                     '最左侧手牌', '花费不小于 4', '第二张', '“爆破”'):
            with self.subTest(word=word):
                self.assertFalse(filter_supported(word))

    def test_any_clause_unmapped_rejects_whole_program(self):
        """任一句不可映射 → 整条 None（不许半执行／只跑能认的前缀）。"""
        good = '友方使用英国指令时，抽 1 张牌。'
        self.assertIsNotNone(plan_played_card(good))
        for modifier in ('将本单位的攻击力和行动花费交换', '移除其压制', '完全修复所有友方步兵'):
            with self.subTest(modifier=modifier):
                self.assertIsNone(plan_played_card(good[:-1] + '，' + modifier + '。'))
                self.assertEqual(plan_played_card_detailed(
                    good[:-1] + '，' + modifier + '。')[1], 'unmapped_clause')

    def test_condition_body_rejected(self):
        self.assertIsNone(plan_played_card('友方使用英国指令时，若本回合使用过晴天牌，抽 1 张牌。'))
        self.assertEqual(plan_played_card_detailed(
            '友方使用英国指令时，若是本回合使用的第一张指令，抽 1 张牌。')[1], 'condition_clause')

    def test_empty_and_non_family(self):
        self.assertEqual(plan_played_card_detailed('')[1], 'empty_text')
        self.assertEqual(plan_played_card_detailed('部署：抽 1 张牌。')[1], 'not_this_family')


class PlayedCardRealPoolTests(unittest.TestCase):
    """真实卡池抽查：可服务卡确实可服务，拒绝卡确实带具体原因（防止计划漂移）。"""

    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _plan_card(self, card_id):
        text = (self.facts.get(card_id).get('effect') or '')
        return plan_played_card_detailed(text)

    def test_serviceable_real_cards(self):
        for card_id, expected_filter in (('crusader_mk_ii', '英国'),
                                         ('london_irish_rifles', '协力'),
                                         ('the_bleeders', '协力'),
                                         ('the_biscuit_boys', '中立'),
                                         ('1st_gurkha_rifles', '')):
            with self.subTest(card_id=card_id):
                program, reason = self._plan_card(card_id)
                self.assertIsNone(reason, card_id)
                self.assertEqual(program.filter, expected_filter, card_id)

    def test_rejected_real_cards_have_specific_reason(self):
        # 第 25 轮：`22nd_marines` 的筛选词已受支持 ⇒ 原因改为子句层
        for card_id, reason in (('22nd_marines', 'unmapped_clause'),
                                ('16th_infantry_brigade', 'unsupported_filter'),
                                ('no_10_commando', 'random_target'),
                                ('cameronians', 'condition_clause'),
                                ('katzmann_regiment', 'unmapped_clause'),
                                ('wellington', 'not_this_family')):
            with self.subTest(card_id=card_id):
                program, actual = self._plan_card(card_id)
                self.assertIsNone(program, card_id)
                self.assertEqual(actual, reason, card_id)

    def test_describe_lists_refusals(self):
        info = describe()
        self.assertEqual(info['module'], 'played_card_program')
        for key in ('quoted_named_card', 'condition_clause', 'random_target',
                    'unmapped_clause', 'unsupported_filter'):
            self.assertIn(key, info['refuses'])


if __name__ == '__main__':
    unittest.main(verbosity=2)
