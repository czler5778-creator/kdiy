"""`effects_conditional_deploy_retreat`（goal 轮 120，W-01 选靶族）回归。

两张真实牌（牌文从卡池取，不手抄）：
  · `hummel`「部署：若有友方坦克，使 1 个敌方单位撤退。」
  · `list_regiment`「部署：若友方占领了前线，使 1 个敌方单位撤退。」

口径（与项目治理规则一致）：
  · 编译：模板名／`requires_target`＋`player_target`／`condition_modeled` 三处都要成立；
  · 运行时走**真实入口** `Actions.deploy(target=…)` + `drain_events`：
    条件真 ⇒ 敌方目标真的撤退（支援→手牌）、条件假 ⇒ **零状态改动**、不给目标 ⇒ 如实拒绝；
  · 目标必须是敌方场上单位（给友方 ⇒ 拒绝、零改动）；
  · 不得抢别的模板（`retreat_target_filtered` 等），不得用 Python 全局 random；
  · 两次同构运行结果一致（确定性）。
"""
import pathlib
import re
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import effect_lang  # noqa: E402
import effects_conditional_deploy_retreat as layer  # noqa: E402
from actions import Actions  # noqa: E402
from effect_registry import PATTERNS, combined_claimed, effect_order, state  # noqa: E402
from facts import CardFacts, SUPPORT  # noqa: E402
from scenario import build_state  # noqa: E402
from triggers import RuleRegistry  # noqa: E402

MINE = layer.TEMPLATES
TANK = '3_7cm_flak_37'          # 真实坦克（type == 'tank'）
INFANTRY = '102nd_rifles'       # 真实步兵（非坦克）


class RegistrationTests(unittest.TestCase):
    def test_layer_is_discovered(self):
        self.assertIn('effects_conditional_deploy_retreat', state()['discovered_modules'])

    def test_templates_registered_and_ordered(self):
        names = [name for name, _ in PATTERNS]
        for name in MINE:
            self.assertIn(name, names)
        order = list(effect_order())
        positions = [order.index(name) for name in MINE]
        self.assertEqual(positions, sorted(positions))
        self.assertTrue(set(MINE) <= set(state()['priority_extra']))
        self.assertTrue(set(MINE) <= set(combined_claimed()),
                        '整句模板必须声明 declare_combined')

    def test_no_global_randomness(self):
        source = pathlib.Path(layer.__file__).read_text(encoding='utf-8')
        self.assertIsNone(re.search(r'^\s*(?:import random|from random import)', source, re.M))
        self.assertNotIn('random.', source)


class CompileTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def compiled(self, card_id):
        card = self.facts.get(card_id)
        return effect_lang.compile_effect(card['effect'], card.get('type'))

    def test_hummel_compiles_to_conditioned_retreat(self):
        compiled = self.compiled('hummel')
        self.assertEqual(compiled['name'], 'if_friendly_tank_retreat_enemy')
        self.assertTrue(compiled['requires_target'])
        self.assertTrue(compiled['player_target'])
        self.assertTrue(compiled['condition_modeled'])
        self.assertFalse(compiled.get('partial'))

    def test_list_regiment_compiles_to_conditioned_retreat(self):
        compiled = self.compiled('list_regiment')
        self.assertEqual(compiled['name'], 'if_frontline_retreat_enemy')
        self.assertTrue(compiled['requires_target'])
        self.assertTrue(compiled['player_target'])
        self.assertTrue(compiled['condition_modeled'])

    def test_unconditional_retreat_still_belongs_to_existing_template(self):
        for card_id in ('raaf_lightning_f4', 'm16_halftrack'):
            with self.subTest(card=card_id):
                self.assertNotIn(self.compiled(card_id)['name'], MINE)

    def test_other_layer_templates_not_hijacked(self):
        for card_id in ('zamo_uprising', 'l640', 'spirit_of_rome'):
            with self.subTest(card=card_id):
                compiled = self.compiled(card_id)
                self.assertNotIn((compiled or {}).get('name'), MINE)

    def test_conditionless_synthetic_texts_refused(self):
        for text in ('部署：使 1 个敌方单位撤退。',
                     '部署：若有友方坦克，使 2 个敌方单位撤退。',
                     '部署：若有友方坦克和步兵，使 1 个敌方单位撤退。',
                     '使 1 个敌方单位撤退。'):
            with self.subTest(text=text):
                self.assertNotIn((effect_lang.compile_effect(text, 'infantry') or {}).get('name'),
                                 MINE)


def make_actions(self_board=(), self_frontline=(), opp_board=(), opp_frontline=(),
                 hand=('hummel',), cp=30):
    spec = {'self': {'slots': 12, 'cp': cp, 'support': list(self_board),
                     'frontline': list(self_frontline),
                     'hand': list(hand), 'deck': ['production_order'] * 8},
            'opp': {'slots': 12, 'cp': 30, 'hq': 20, 'support': list(opp_board),
                    'frontline': list(opp_frontline), 'deck': ['production_order'] * 8}}
    facts = CardFacts()
    gs = build_state(facts, spec)
    return gs, Actions(gs, RuleRegistry().as_actions_rules())


def deploy(gs, actions, card_id, target=None):
    inst = next(unit for unit in gs.players['self'].hand if unit.card_id == card_id)
    result = actions.deploy('self', inst, target=target)
    if result.get('ok'):
        actions.drain_events(result['event'])
    return inst, result


def last_deploy_record(gs, card_id):
    return [row for row in getattr(gs, 'deploy_triggers', [])
            if row.get('card_id') == card_id][-1]


class HummelRuntimeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def test_condition_true_retreats_enemy_support_unit(self):
        gs, actions = make_actions(self_board=[TANK], opp_board=[INFANTRY])
        target = gs.players['opp'].support[0]
        inst, result = deploy(gs, actions, 'hummel', target=target)
        self.assertTrue(result.get('ok'), result)
        record = last_deploy_record(gs, 'hummel')
        self.assertEqual(record['template'], 'if_friendly_tank_retreat_enemy')
        self.assertTrue(record['result']['ok'], record['result'])
        self.assertNotIn(target, gs.players['opp'].support, '敌方支援单位必须已撤退')
        self.assertIn(target, gs.players['opp'].hand, '支援阵线撤退＝回手牌')

    def test_condition_false_changes_nothing(self):
        gs, actions = make_actions(self_board=[INFANTRY], opp_board=[INFANTRY])
        target = gs.players['opp'].support[0]
        inst, result = deploy(gs, actions, 'hummel', target=target)
        self.assertTrue(result.get('ok'), result)
        record = last_deploy_record(gs, 'hummel')
        self.assertTrue(record['result']['ok'], record['result'])
        self.assertFalse(record['result']['condition'], record['result'])
        self.assertIn(target, gs.players['opp'].support, '条件为假不得动目标')
        self.assertEqual(len(gs.players['opp'].hand), 0)

    def test_missing_target_is_refused_without_state_change(self):
        gs, actions = make_actions(self_board=[TANK], opp_board=[INFANTRY])
        before = len(gs.players['opp'].support)
        inst, result = deploy(gs, actions, 'hummel', target=None)
        self.assertTrue(result.get('ok'), '部署本身应成功')
        record = last_deploy_record(gs, 'hummel')
        self.assertFalse(record['result']['ok'])
        self.assertIn('需要指定目标', record['result']['reason'])
        self.assertEqual(len(gs.players['opp'].support), before)

    def test_friendly_target_is_refused(self):
        gs, actions = make_actions(self_board=[TANK], opp_board=[INFANTRY])
        own = gs.players['self'].support[0]
        inst, result = deploy(gs, actions, 'hummel', target=own)
        self.assertTrue(result.get('ok'))
        record = last_deploy_record(gs, 'hummel')
        self.assertFalse(record['result']['ok'])
        self.assertIn('敌方', record['result']['reason'])
        self.assertIn(own, gs.players['self'].support, '友方目标不得被撤退')

    def test_enemy_frontline_unit_retreats_to_support(self):
        gs, actions = make_actions(self_board=[TANK], opp_frontline=[INFANTRY])
        target = gs.players['opp'].frontline[0]
        inst, result = deploy(gs, actions, 'hummel', target=target)
        self.assertTrue(result.get('ok'), result)
        self.assertNotIn(target, gs.players['opp'].frontline)
        self.assertIn(target, gs.players['opp'].support)

    def test_deterministic_two_runs(self):
        readings = []
        for _ in range(2):
            gs, actions = make_actions(self_board=[TANK], opp_board=[INFANTRY])
            target = gs.players['opp'].support[0]
            deploy(gs, actions, 'hummel', target=target)
            readings.append((len(gs.players['opp'].hand), len(gs.players['opp'].support),
                             tuple(unit.card_id for unit in gs.players['opp'].hand)))
        self.assertEqual(readings[0], readings[1])


class ListRegimentRuntimeTests(unittest.TestCase):
    def test_condition_true_when_friendly_holds_frontline(self):
        gs, actions = make_actions(self_frontline=[INFANTRY], opp_board=[INFANTRY],
                                   hand=('list_regiment',))
        target = gs.players['opp'].support[0]
        inst, result = deploy(gs, actions, 'list_regiment', target=target)
        self.assertTrue(result.get('ok'), result)
        record = last_deploy_record(gs, 'list_regiment')
        self.assertEqual(record['template'], 'if_frontline_retreat_enemy')
        self.assertTrue(record['result']['condition'], record['result'])
        self.assertIn(target, gs.players['opp'].hand, '敌方目标必须撤退回手牌')

    def test_condition_false_without_frontline(self):
        gs, actions = make_actions(self_board=[INFANTRY], opp_board=[INFANTRY],
                                   hand=('list_regiment',))
        target = gs.players['opp'].support[0]
        inst, result = deploy(gs, actions, 'list_regiment', target=target)
        record = last_deploy_record(gs, 'list_regiment')
        self.assertFalse(record['result']['condition'], record['result'])
        self.assertIn(target, gs.players['opp'].support)
        self.assertEqual(len(gs.players['opp'].hand), 0)


if __name__ == '__main__':
    unittest.main(verbosity=2)
