"""轮 196 守卫：deploy_special_plan 通道覆盖四种专项计划器（3 张卡认账）。"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from facts import CardFacts
from effect_lang import compile_effect
import card_rule_channels
import effects_combat_keywords as eck


class DeploySpecialPlanChannelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.cards = ('132nd_omsk', '44th_silesia', '77th_guards', 'coastal_battalion_7')

    def test_known_planners_are_dispatched(self):
        planners = [getattr(eck, name) for name in
                    ('plan_deploy_buff_by_keyword_count_units',
                     'plan_deploy_draw_by_keyword_count_units',
                     'plan_deploy_random_keyword',
                     'plan_deploy_keyword_count_buff')]
        self.assertTrue(all(callable(fn) for fn in planners))

    def test_three_cards_credited_without_templates(self):
        for card_id in ('132nd_omsk', '77th_guards', 'coastal_battalion_7'):
            with self.subTest(card=card_id):
                row = self.facts.get(card_id)
                text = (row.get('effect') or '').strip()
                self.assertIsNone(compile_effect(text, row.get('type')),
                                  '%s 整句编译不出（专项计划派发）' % card_id)
                hit = card_rule_channels.recognized(text, row.get('type'))
                self.assertIsNotNone(hit, card_id)
                self.assertEqual(hit['channel'], 'deploy_special_plan')
                self.assertIn('effects_combat_keywords.plan_deploy_', hit['planner'])

    def test_dispatched_via_deploy_consumer(self):
        """通道声明必须写明真实派发点：计数 buff/draw 走 DeployEffectRule，观察者走 DeployObserverProgramRule。"""
        hit = card_rule_channels.recognized(
            (self.facts.get('132nd_omsk').get('effect') or '').strip(), 'infantry')
        self.assertIn('DeployEffectRule', hit['planner'])
        hit2 = card_rule_channels.recognized(
            (self.facts.get('77th_guards').get('effect') or '').strip(), 'infantry')
        self.assertIn('DeployObserverProgramRule', hit2['planner'])

    def test_unrelated_text_not_credited(self):
        self.assertIsNone(card_rule_channels.recognized('造成 3 点伤害。', 'order'))


if __name__ == '__main__':
    unittest.main(verbosity=2)
