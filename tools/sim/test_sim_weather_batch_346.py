"""W-15 天气 27 张：编译覆盖 + 8 张新增模板的行为回归（轮 346）。"""
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "sim"))

import effect_lang  # noqa: E402
import weather_cards  # noqa: E402
import weather_effects  # noqa: E402
from actions import Actions  # noqa: E402
from facts import CardFacts  # noqa: E402
from scenario import build_state  # noqa: E402
from triggers import RuleRegistry  # noqa: E402

NEW_TEMPLATES = {
    'wx_blue_sky_2b': 'weather_friendly_stats_op_temp',
    'wx_blue_sky_2c': 'weather_deploy_random_damage',
    'wx_blue_sky_4a': 'weather_all_units_temp_pin_unattacked',
    'wx_blue_sky_6c': 'weather_air_free_hq_hit',
    'wx_gale_2b': 'weather_hand_cost_swap',
    'wx_gale_6b': 'weather_all_units_retreat',
    'wx_mist_2c': 'weather_enemy_attack_down',
    'wx_mist_6b': 'weather_all_units_stats_op_two',
}


class WeatherCompileTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.cards = {row['id']: row for row in weather_cards.all_weather_cards()}

    def test_all_27_variants_compile(self):
        unmatched = []
        for cid, row in self.cards.items():
            plan = effect_lang.compile_effect(row['effect'], 'order')
            if plan is None:
                unmatched.append(cid)
        self.assertEqual(unmatched, [], "27 张天气变体必须全部可编译")

    def test_new_eight_have_expected_templates(self):
        for cid, template in NEW_TEMPLATES.items():
            with self.subTest(card=cid):
                plan = effect_lang.compile_effect(self.cards[cid]['effect'], 'order')
                self.assertIsNotNone(plan, cid)
                self.assertEqual(plan['name'], template)

    def test_variant_mapping_covers_all_27(self):
        for cid, row in self.cards.items():
            spec = weather_effects.plan(cid)
            self.assertIsNotNone(spec, "执行层必须也有 %s" % cid)
            self.assertIn('kind', spec)

    def test_no_generic_target_misjudgment(self):
        """「使所有敌方单位获得 -1 攻击力」必须命中天气模板，不能被通用自增益模板截走。"""
        text = self.cards['wx_mist_2c']['effect']
        plan = effect_lang.compile_effect(text, 'order')
        self.assertEqual(plan['name'], 'weather_enemy_attack_down')


class WeatherBehaviorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _sim(self, wx_id, opp_units=('101_infantry_regiment',), own_units=('102nd_rifles',)):
        gs = build_state(self.facts, {
            'self': {'cp': 20, 'slots': 8, 'support': list(own_units),
                     'hand': ['102nd_rifles'], 'deck': ['102nd_rifles'] * 6},
            'opp': {'cp': 20, 'slots': 8, 'support': list(opp_units),
                    'hand': ['101_infantry_regiment'], 'deck': ['101_infantry_regiment'] * 6}})
        gs.active = 'self'
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        inst = gs.new_instance(wx_id, 'self', 'hand')
        gs.players['self'].hand.append(inst)
        return gs, actions, inst

    def _play(self, wx_id):
        gs, actions, inst = self._sim(wx_id)
        result = actions.play_order('self', inst)
        return gs, actions, result

    def test_blue_sky_2b_friendly_stats_and_op_cost(self):
        gs, actions, result = self._play('wx_blue_sky_2b')
        self.assertTrue(result.get('ok'), result)
        unit = gs.players['self'].units_on_board()[0]
        self.assertEqual(unit.attack_delta, 1)
        ledger = getattr(gs, 'temp_op_costs', []) or []
        self.assertTrue(any(row.get('inst') == unit.inst and row.get('value') == -1
                            for row in ledger), "应登记 -1 行动花费：%s" % ledger)

    def test_blue_sky_2c_registers_deploy_damage(self):
        gs, actions, result = self._play('wx_blue_sky_2c')
        self.assertTrue(result.get('ok'), result)
        rules = getattr(gs, 'turn_deploy_rules', None) or []
        self.assertTrue(rules, "应登记本回合部署伤害规则")
        self.assertIn('deploy_random_damage', str(rules))

    def test_mist_2c_enemy_attack_down(self):
        gs, actions, result = self._play('wx_mist_2c')
        self.assertTrue(result.get('ok'), result)
        self.assertEqual(gs.players['opp'].units_on_board()[0].attack_delta, -1)
        self.assertEqual(gs.players['self'].units_on_board()[0].attack_delta, 0,
                         "不得误伤友方")

    def test_gale_6b_retreats_all_units(self):
        gs, actions, result = self._play('wx_gale_6b')
        self.assertTrue(result.get('ok'), result)
        self.assertEqual(gs.players['self'].units_on_board(), [])
        self.assertEqual(gs.players['opp'].units_on_board(), [])

    def test_mist_6b_sets_stats_and_op_two(self):
        gs, actions, result = self._play('wx_mist_6b')
        self.assertTrue(result.get('ok'), result)
        for side in ('self', 'opp'):
            for unit in gs.players[side].units_on_board():
                stats = unit.current_stats(self.facts, gs)
                self.assertEqual(stats['attack'], 2)
                self.assertEqual(stats['defense'], 2)

    def test_gale_2b_hand_cost_swap(self):
        gs, actions, result = self._play('wx_gale_2b')
        self.assertTrue(result.get('ok'), result)
        enemy_deltas = [c.cost_delta for c in gs.players['opp'].hand]
        own_deltas = ([c.cost_delta for c in gs.players['self'].hand]
                      + [c.cost_delta for c in gs.players['self'].deck])
        self.assertIn(1, enemy_deltas, "敌方手牌 +1 花费")
        self.assertIn(-1, own_deltas, "友方手牌/牌库 -1 花费")

    def test_blue_sky_4a_and_6c_execute(self):
        gs, actions, result = self._play('wx_blue_sky_4a')
        self.assertTrue(result.get('ok'), result)
        for side in ('self', 'opp'):
            for unit in gs.players[side].units_on_board():
                self.assertEqual(unit.attack_delta, 3, "4a：所有单位 +3 攻击（双方）")
                self.assertIsNotNone(getattr(unit, "pin_expires_turn", None), "未攻击单位应被压制")
        gs, actions, result = self._play('wx_blue_sky_6c')
        self.assertTrue(result.get('ok'), result)
        self.assertTrue(getattr(gs, 'air_hq_hit_rules', None), "应登记本回合空军对总部规则")


if __name__ == "__main__":
    unittest.main(verbosity=2)
