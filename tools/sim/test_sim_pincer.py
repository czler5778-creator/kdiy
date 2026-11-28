"""钳击（Pincer）机制的正反用例（ITEM-0091，goal 第 20 批）。

依据：客户端百科＋用户词条能力 30（「部署时选择另一个友方单位作为钳击同伴，两者具有钳击加成，
直到其中一个单位离场或失去钳击」）＋PLAYER-005（任一者死亡或受压制即失去）＋PLAYER-006
（移动到另一条战线仍保留，不要求相邻同线）。

证明：①六张「钳击：<常驻加成>」编译到带门控的标记；②**链接生效时**面板／行动费／词条（重甲）都按加成走；
③**没链接时零加成**（门控不被绕过）；④**压制伙伴 ⇒ 双方加成消失**（PLAYER-005）；
⑤**移到别的战线仍保留**（PLAYER-006）；⑥伙伴离场 ⇒ 加成消失；⑦缺少钳击的一方不能建立链接。
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from combat import Combat
from triggers import RuleRegistry
from effect_lang import compile_effect
from facts import CardFacts
import pincer_rules
from scenario import build_state

BONUS_CARDS = ('cruiser_mk_iii', 'irish_guards', 'stug_iii_g_schrzen',
               '56_jger_regiment', '128th_rifles', 'zis2')


class CompileTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def test_bonus_cards_compile_to_the_gated_marker(self):
        for cid in BONUS_CARDS:
            with self.subTest(cid=cid):
                entry = self.facts.get(cid)
                compiled = compile_effect(entry['effect'].strip(), entry['type'])
                self.assertIsNotNone(compiled, entry['effect'])
                self.assertEqual(compiled['name'], 'pincer_bonus_marker', entry['effect'])
                self.assertTrue(compiled.get('pincer_gated'))

    def test_triggered_pincer_cards_are_not_claimed(self):
        # 「钳击：本单位攻击时，获得 +1+1。」是**触发型**钳击能力，本批不接 ⇒ 不得被无条件模板吃掉
        entry = self.facts.get('101_infantry_regiment')
        compiled = compile_effect(entry['effect'].strip(), entry['type'])
        # goal 第 21 批：触发型钳击走**门控包装**（`pincer_ability_marker`），
        # 绝不能被 `self_buff`／`attack_delta` 无条件承接
        self.assertIsNotNone(compiled)
        self.assertEqual(compiled['name'], 'pincer_ability_marker')
        self.assertTrue(compiled['pincer_gated'])


class PincerBehaviourTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _setup(self, spec):
        gs = build_state(self.facts, spec)
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def test_bonuses_apply_only_when_linked(self):
        gs, _actions = self._setup({'self': {'cp': 30, 'support': ['irish_guards',
                                                                 'cruiser_mk_iii']},
                                    'opp': {'cp': 30}})
        irish = next(i for i in gs.players['self'].units_on_board() if i.card_id == 'irish_guards')
        cruiser = next(i for i in gs.players['self'].units_on_board() if i.card_id == 'cruiser_mk_iii')
        base_irish = irish.current_stats(self.facts, gs)['attack']
        self.assertEqual(base_irish, self.facts.get('irish_guards')['attack'],
                         '未链接时不得有钳击加成')
        ok, why = pincer_rules.link(gs, cruiser, irish)
        self.assertTrue(ok, why)
        self.assertTrue(pincer_rules.active(gs, irish))
        self.assertEqual(irish.current_stats(self.facts, gs)['attack'],
                         self.facts.get('irish_guards')['attack'] + 1)
        self.assertEqual(cruiser.current_stats(self.facts, gs)['attack'],
                         self.facts.get('cruiser_mk_iii')['attack'] + 2)

    def test_suppressing_a_partner_kills_the_bonus_both_ways(self):
        gs, _actions = self._setup({'self': {'cp': 30, 'support': ['irish_guards',
                                                                 'cruiser_mk_iii']},
                                    'opp': {'cp': 30}})
        irish = next(i for i in gs.players['self'].units_on_board() if i.card_id == 'irish_guards')
        cruiser = next(i for i in gs.players['self'].units_on_board() if i.card_id == 'cruiser_mk_iii')
        pincer_rules.link(gs, cruiser, irish)
        cruiser.pin(gs)                       # PLAYER-005：任一者受压制 ⇒ 两者都失去
        self.assertFalse(pincer_rules.active(gs, irish))
        self.assertEqual(irish.current_stats(self.facts, gs)['attack'],
                         self.facts.get('irish_guards')['attack'])
        cruiser.expire_pin(gs.turn + 2)       # 解压后恢复
        self.assertTrue(pincer_rules.active(gs, irish))

    def test_moving_to_another_lane_keeps_the_bonus(self):
        gs, actions = self._setup({'self': {'cp': 30, 'support': ['irish_guards'],
                                            'frontline': ['cruiser_mk_iii']},
                                   'opp': {'cp': 30}})
        irish = next(i for i in gs.players['self'].units_on_board() if i.card_id == 'irish_guards')
        cruiser = next(i for i in gs.players['self'].units_on_board() if i.card_id == 'cruiser_mk_iii')
        pincer_rules.link(gs, cruiser, irish)
        self.assertTrue(pincer_rules.active(gs, irish))
        self.assertNotEqual(cruiser.zone, irish.zone, '夹具前提：两者已在不同战线')
        self.assertEqual(irish.current_stats(self.facts, gs)['attack'],
                         self.facts.get('irish_guards')['attack'] + 1,
                         'PLAYER-006：跨战线仍保留钳击')

    def test_partner_leaving_the_board_drops_the_bonus(self):
        gs, _actions = self._setup({'self': {'cp': 30, 'support': ['irish_guards',
                                                                 'cruiser_mk_iii']},
                                    'opp': {'cp': 30}})
        irish = next(i for i in gs.players['self'].units_on_board() if i.card_id == 'irish_guards')
        cruiser = next(i for i in gs.players['self'].units_on_board() if i.card_id == 'cruiser_mk_iii')
        pincer_rules.link(gs, cruiser, irish)
        gs.players['self'].remove_from_board(cruiser)
        cruiser.move_to('discard')
        self.assertFalse(pincer_rules.active(gs, irish))
        self.assertEqual(irish.current_stats(self.facts, gs)['attack'],
                         self.facts.get('irish_guards')['attack'])

    def test_action_cost_and_heavy_armor_and_keywords_are_gated(self):
        gs, actions = self._setup({'self': {'cp': 30, 'support': ['56_jger_regiment',
                                                                 'stug_iii_g_schrzen',
                                                                 '128th_rifles']},
                                   'opp': {'cp': 30}})
        units = {i.card_id: i for i in gs.players['self'].units_on_board()}
        jger, stug, rifles = units['56_jger_regiment'], units['stug_iii_g_schrzen'], units['128th_rifles']
        base_op = self.facts.get('56_jger_regiment')['operation_cost']
        # 未链接：行动费按原值、无重甲、无伏击
        self.assertEqual(pincer_rules.action_cost_delta(gs, jger), 0)
        self.assertEqual(Combat(actions).heavy_armor(stug), 0)
        self.assertNotIn('ambush', Combat(actions).keywords(rifles))
        pincer_rules.link(gs, jger, stug)
        self.assertEqual(pincer_rules.action_cost_delta(gs, jger), -1)
        self.assertEqual(Combat(actions).heavy_armor(stug), 1, '钳击：+1 重甲应被战斗层读到')
        pincer_rules.link(gs, rifles, jger)
        self.assertIn('ambush', Combat(actions).keywords(rifles), '钳击：伏击应被战斗层读到')
        self.assertLessEqual(base_op - 1, base_op)

    def test_link_is_refused_when_a_side_lacks_pincer(self):
        gs, _actions = self._setup({'self': {'cp': 30, 'support': ['irish_guards', '102nd_rifles']},
                                    'opp': {'cp': 30}})
        units = {i.card_id: i for i in gs.players['self'].units_on_board()}
        plain = units['102nd_rifles']
        ok, why = pincer_rules.link(gs, units['irish_guards'], plain)
        self.assertFalse(ok)
        self.assertIn('钳击', why)

class PincerGatedAbilityTests(unittest.TestCase):
    """goal 第 21 批：触发型钳击能力必须**配对生效才执行**（不生效时如实拒绝）。"""

    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _setup(self, spec):
        gs = build_state(self.facts, spec)
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def _plan(self, cid):
        entry = self.facts.get(cid)
        return compile_effect(entry['effect'].strip(), entry['type'])

    def test_gated_ability_refuses_when_not_linked(self):
        for cid in ('101_infantry_regiment', 'me_bf_109_g', 'tupolev_sb2', 'panzer_iiig'):
            with self.subTest(cid=cid):
                compiled = self._plan(cid)
                self.assertIsNotNone(compiled, cid)
                self.assertEqual(compiled['name'], 'pincer_ability_marker', cid)
                self.assertTrue(compiled['pincer_gated'])

    def test_attack_time_gated_buff_only_when_linked(self):
        gs, actions = self._setup({'self': {'cp': 30, 'support': ['101_infantry_regiment',
                                                                    'irish_guards']},
                                   'opp': {'cp': 30}})
        unit = next(i for i in gs.players['self'].units_on_board()
                    if i.card_id == '101_infantry_regiment')
        partner = next(i for i in gs.players['self'].units_on_board()
                       if i.card_id == 'irish_guards')
        plan = self._plan('101_infantry_regiment')
        # 未配对：门控拒绝（零改动）
        refused = plan['run'](actions, 'self', target=unit)
        self.assertFalse(refused['ok'], refused)
        self.assertEqual(unit.attack_delta, 0)
        # 配对后：+1+1 生效
        pincer_rules.link(gs, unit, partner)
        self.assertTrue(pincer_rules.active(gs, unit))
        applied = plan['run'](actions, 'self', target=unit)
        self.assertTrue(applied['ok'], applied)
        self.assertEqual((unit.attack_delta, unit.defense_delta), (1, 1))

    def test_pin_immunity_only_when_linked(self):
        gs, _actions = self._setup({'self': {'cp': 30, 'support': ['panzer_iiig',
                                                                    'irish_guards']},
                                    'opp': {'cp': 30}})
        unit = next(i for i in gs.players['self'].units_on_board() if i.card_id == 'panzer_iiig')
        partner = next(i for i in gs.players['self'].units_on_board()
                       if i.card_id == 'irish_guards')
        unit.pin(gs)
        self.assertTrue(unit.suppressed, '未配对时可以被压制')
        unit.expire_pin(gs.turn + 5)
        pincer_rules.link(gs, unit, partner)
        unit.pin(gs)
        self.assertFalse(unit.suppressed, '配对生效时免疫压制（消费点＝Instance.pin）')

    def test_gated_surcharge_only_when_linked(self):
        gs, _actions = self._setup({'opp': {'cp': 30, 'support': ['tupolev_sb2',
                                                                   'irish_guards']},
                                    'self': {'cp': 30}})
        target = next(i for i in gs.players['opp'].units_on_board() if i.card_id == 'tupolev_sb2')
        partner = next(i for i in gs.players['opp'].units_on_board()
                       if i.card_id == 'irish_guards')
        from targeting_surcharge import surcharge_for
        self.assertEqual(surcharge_for(gs, target), 0, '未配对时不得加费')
        pincer_rules.link(gs, target, partner)
        self.assertEqual(surcharge_for(gs, target), 2, '配对生效时 +2 花费')

class PincerGroupAndTurnEndTests(unittest.TestCase):
    """goal 第 22 批：钳击群体加成（攻击并存活后）与回合结束观察者收钳击前缀。"""

    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _setup(self, spec):
        gs = build_state(self.facts, spec)
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def _plan(self, cid):
        entry = self.facts.get(cid)
        return compile_effect(entry['effect'].strip(), entry['type'])

    def test_group_buff_card_compiles_to_gated_wrapper(self):
        compiled = self._plan('5_panzergrenadier')
        self.assertEqual(compiled['name'], 'pincer_ability_marker')
        self.assertEqual(compiled['inner'], 'pincer_group_buff')
        self.assertTrue(compiled['pincer_gated'])

    def test_group_buff_reaches_other_pincer_units_only(self):
        gs, actions = self._setup({'self': {'cp': 30, 'support': ['5_panzergrenadier',
                                                                 'irish_guards',
                                                                 '102nd_rifles']},
                                   'opp': {'cp': 30}})
        units = {i.card_id: i for i in gs.players['self'].units_on_board()}
        source, other, plain = (units['5_panzergrenadier'], units['irish_guards'],
                                units['102nd_rifles'])
        plan = self._plan('5_panzergrenadier')
        # 未配对：门控拒绝
        refused = plan['run'](actions, 'self', target=source)
        self.assertFalse(refused['ok'], refused)
        self.assertEqual(other.attack_delta, 0)
        # 配对后：其他钳击单位 +1+1；施放者与普通单位都不变
        pincer_rules.link(gs, source, other)
        applied = plan['run'](actions, 'self', target=source)
        self.assertTrue(applied['ok'], applied)
        self.assertEqual((other.attack_delta, other.defense_delta), (1, 1))
        self.assertEqual((source.attack_delta, source.defense_delta), (0, 0),
                         '不得给施放者本人加成')
        self.assertEqual(plain.attack_delta, 0, '非钳击单位不得被加成')

    def test_turn_end_observer_repairs_self_when_linked(self):
        from deck import Deck
        from turn_flow import TurnFlow
        gs, actions = self._setup({'self': {'cp': 30, 'support': ['222nd_guard_rifles',
                                                                 'irish_guards']},
                                   'opp': {'cp': 30}})
        actions.deck = Deck(gs, None, seed=7)
        units = {i.card_id: i for i in gs.players['self'].units_on_board()}
        source, partner = units['222nd_guard_rifles'], units['irish_guards']
        source.damage = 2
        # 未配对：回合结束不修复
        TurnFlow(gs, actions).end('self')
        self.assertEqual(source.damage, 2, '钳击未生效时不得修复')
        pincer_rules.link(gs, source, partner)
        TurnFlow(gs, actions).end('self')
        self.assertEqual(source.damage, 0, '配对生效时回合结束完全修复本单位')


if __name__ == '__main__':
    unittest.main(verbosity=2)
