# -*- coding: utf-8 -*-
"""`effects_restriction_batch`（权限／限制位族批）的正反用例（ITEM-0091，族批 sweep-restriction）。

证明四件事，每条都能逐卡核对：
  ① `new_doctrine` 编译到本层模板，且**掩码形态**同样命中（`effect_lang._matches` 的硬要求）；
  ② 反例：没有消费者的限制句（无法攻击／无法移动／无法被陆军攻击／无法被部署／无法被修复／
     无法被弃掉／无法获得防御力／至多 N 个单位…）**一律不命中**；同族的群体光环型「忽略」、
     引号授予型（`maginot_line`／`on_the_horizon`／`hel`）也不命中；
  ③ 真实运行：`firewall` 授予的限制被本层**真的移除**，且**已有消费者**（`combat.attack` 的 face
     分支）随之放行；目标自身牌文带限制时**拒绝执行、零改动**（fail-closed，不假装）；
  ④ 本层没有抢走任何既有牌的选中模板（既有常驻禁制／单句模板逐卡钉住）。

跑：python -X utf8 tools/sim/test_sim_restriction_batch.py
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import effect_registry  # noqa: E402
from actions import Actions  # noqa: E402
from combat import Combat  # noqa: E402
from effect_lang import compile_all, compile_effect, mask_trigger_clauses  # noqa: E402
from facts import CardFacts, SUPPORT  # noqa: E402
from scenario import build_state  # noqa: E402
from triggers import RuleRegistry  # noqa: E402

import effects_restriction_batch as layer  # noqa: E402

TEMPLATE = 'restriction_lift_cannot_attack_hq'
FLAG = layer.CANNOT_ATTACK_HQ
# 本层唯一的真实正例
CARD = 'new_doctrine'
# 同族真实牌文：本层**不得**命中（逐卡理由写清"缺哪个消费者"）
REFUSED = (
    ('nara_regiment', '群体光环型「忽略」：combat.attack 不读在场来源 ⇒ 需新消费点'),
    ('maginot_line', '限制在引号授予里（compile_effect 会 strip）⇒ 需改 grant_ability'),
    ('on_the_horizon', '同上（免疫 ＋ 引号授予）'),
    ('hel', '同上（+6 防御力 ＋ 引号授予）'),
    ('t3485_1945', '第二分句「失去冲击」没有消费者（不许半个分句执行）'),
    ('tottori_regiment', '「无法被修复」没有禁疗消费者'),
    ('finnish_boys', '「无法被弃掉」没有弃牌消费者'),
    ('kagoshima_regiment', '「总部无法获得防御力」没有禁令消费者'),
    ('m26_pershing', '「防御力无法降为 1 以下」没有下限消费者'),
    ('black_prince', '「前线至多有 2 个单位」没有动态容量消费者'),
    ('60th_cavalry_regiment', '「每回合至多 1 张指令」没有指令数消费者'),
    ('u48', '「无法部署单位」没有部署门消费者'),
    ('elusive_force', '「无法使用指令」没有指令门消费者'),
    ('panther_a', '「无法抽牌」没有抽牌门消费者'),
    ('mud', '「所有陆军无法攻击」没有攻击门消费者'),
    ('13e_dragons', '「无法被部署」没有部署门消费者'),
    ('152e_rgiment', '同上'),
    ('no_3_commando', '「无法攻击」没有攻击门消费者'),
    ('38th_independent', '「无法攻击或移动」没有消费者，且还有第二、三句'),
    ('c6n_saiun', '「无法被陆军攻击」「双方反制无法触发」都没有消费者'),
    ('f1m2_pete', '「无法被陆军攻击」没有消费者'),
    ('14_panzergrenadier_vet', '要改 movement.can_act 的压制门（共享）'),
    ('59_panzergrenadier', '「同一回合移动并攻击」没有行动额度消费者'),
    ('obice_da_7513', '同上'),
    ('stug_iiig', '「无视重甲」是伤害-重甲交互（另一族，未建模）'),
)
# 已由既有层承接连通的牌：选中模板必须原样不变（本层不重复实现）
EXISTING = {'10th_guards_regiment': 'restriction_conjunction',
            '252nd_rifles_vet': 'restriction_standing_marker',
            'tiger_ih': 'restriction_standing_marker',
            'panzer_iiig': 'pincer_ability_marker',
            '28cm_coastal_howitzer': 'cannot_attack_hq',
            '141_gebirgsjger': 'cannot_be_targeted_by_order'}
# 合成反例：形状相近但本层必须不命中
NEGATIVE_TEXTS = (
    ('使 2 个单位忽略“无法攻击敌方总部”。', '只接"1 个单位"'),
    ('使 1 个单位忽略“无法被抑制”。', '本层只接"无法攻击敌方总部"这一条有消费者的限制'),
    ('使 1 个单位忽略无法攻击敌方总部。', '牌文规范写法带引号；无引号说不清，不猜'),
    ('所有友方单位忽略“无法攻击敌方总部”。', '群体光环型：需要新消费点（nara_regiment 形状）'),
    ('使 1 个单位获得：“无法攻击敌方总部”。', '授予句归 grant_ability 的卡片规则通道'),
    ('使 1 个单位忽略“无法攻击敌方总部”。抽 1 张牌。', '命中片段之后还有子句（不做半编译）'),
)
ATTACKER = '102nd_rifles'          # 无「无法攻击敌方总部」牌文的普通单位（放在前线）
PRINTED_RESTRICTION = '28cm_coastal_howitzer'   # 自身牌文写着「无法攻击敌方总部。」


class CompileTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def text(self, card_id):
        text = self.facts.get(card_id)['effect'] or ''
        self.assertTrue(text.strip(), '%s 牌文为空（卡池版本变了？）' % card_id)
        return text

    def test_real_card_compiles_to_this_layer(self):
        entry = self.facts.get(CARD)
        compiled = compile_effect(self.text(CARD), entry['type'])
        self.assertIsNotNone(compiled, self.text(CARD))
        self.assertEqual(compiled['name'], TEMPLATE, self.text(CARD))
        self.assertTrue(compiled['requires_target'], '「使 1 个单位…」必须由玩家选靶')
        self.assertFalse(compiled.get('partial'), '指令的触发＝打出即结算，不该是 partial')
        self.assertEqual(compiled['flag'], FLAG)

    def test_masked_form_is_accepted(self):
        """掩码形态（句首从句被换成 `〇`）必须同样命中：本条牌文掩码前后一致。"""
        raw = self.text(CARD)
        masked = mask_trigger_clauses(raw)
        self.assertEqual(masked, raw, '该牌文没有句首触发从句，掩码应当是恒等')
        self.assertIsNotNone(layer._restriction_lift_cannot_attack_hq(None, None, masked, None))
        self.assertEqual(compile_effect(masked)['name'], TEMPLATE)

    def test_anchored_negatives_stay_unmatched(self):
        for text, why in NEGATIVE_TEXTS:
            with self.subTest(text=text, why=why):
                names = [item['name'] for item in compile_all(text)]
                self.assertNotIn(TEMPLATE, names, '%s：%s' % (why, text))

    def test_refused_real_cards_are_not_matched_by_this_layer(self):
        for card_id, why in REFUSED:
            with self.subTest(card_id=card_id, why=why):
                names = [item['name'] for item in compile_all(self.text(card_id))]
                self.assertNotIn(TEMPLATE, names, '%s：%s' % (card_id, why))

    def test_existing_consumer_backed_restrictions_keep_their_template(self):
        for card_id, template in EXISTING.items():
            with self.subTest(card_id=card_id):
                entry = self.facts.get(card_id)
                compiled = compile_effect(self.text(card_id), entry['type'])
                self.assertIsNotNone(compiled, card_id)
                self.assertEqual(compiled['name'], template, self.text(card_id))

    def test_grant_path_cards_are_left_to_grant_ability(self):
        """`firewall`／`no_retreat` 走 `grant_ability` 的卡片规则通道（不是本层）。"""
        for card_id in ('firewall', 'no_retreat'):
            with self.subTest(card_id=card_id):
                names = [item['name'] for item in compile_all(self.text(card_id))]
                self.assertNotIn(TEMPLATE, names, card_id)


class RegistrationTests(unittest.TestCase):
    def test_layer_module_is_discovered(self):
        state = effect_registry.state()
        self.assertIn('effects_restriction_batch', state['discovered_modules'])
        self.assertIn(TEMPLATE, state['names'])
        self.assertIn(TEMPLATE, state['priority_extra'])

    def test_layer_does_not_use_declare_priority_head(self):
        """本层只声明自己：头部声明会改动既有层的上位顺序（且被既有测试钉住）。"""
        self.assertEqual(set(effect_registry.state()['priority_head_declared']),
                         {'select_hand_into_play', 'select_hand_copy_into_support'})


class RunTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _actions(self, spec):
        gs = build_state(self.facts, spec)
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def _plan(self):
        entry = self.facts.get(CARD)
        return compile_effect(entry['effect'].strip(), entry['type'])

    def _flagged_fixture(self):
        """`firewall` 已把「无法攻击敌方总部」授予前线单位的状态。"""
        gs, actions = self._actions({'self': {'cp': 20, 'hand': ['firewall'],
                                              'frontline': [ATTACKER]},
                                     'opp': {'cp': 20}})
        target = next(u for u in gs.players['self'].frontline if u is not None)
        played = actions.play_order('self', gs.players['self'].hand[0], target=target)
        self.assertTrue(played.get('ok'), played)
        self.assertIn(FLAG, target.protect_flags)
        return gs, actions, target

    def test_lift_removes_the_flag_and_the_existing_consumer_honours_it(self):
        gs, actions, target = self._flagged_fixture()
        blocked = Combat(actions).attack('self', target, face=True)
        self.assertFalse(blocked['ok'], '被授予限制的单位此刻不能打总部')
        self.assertIn(FLAG, blocked['reason'])
        result = self._plan()['run'](actions, 'self', target=target)
        self.assertTrue(result['ok'], result)
        self.assertTrue(result['lifted'], result)
        self.assertNotIn(FLAG, target.protect_flags, '限制必须真的被移除')
        self.assertEqual([m.kind for m in actions.mutations],
                         ['play_order', 'restriction_lift_cannot_attack_hq'])
        allowed = Combat(actions).attack('self', target, face=True)
        self.assertTrue(allowed['ok'], '忽略限制后必须能打总部：%s' % allowed)

    def test_play_order_end_to_end_reports_this_template(self):
        gs, actions = self._actions({'self': {'cp': 20, 'hand': ['new_doctrine'],
                                              'frontline': [ATTACKER]},
                                     'opp': {'cp': 20}})
        target = next(u for u in gs.players['self'].frontline if u is not None)
        target.protect_flags.add(FLAG)          # 另一条来源已授予该限制
        played = actions.play_order('self', gs.players['self'].hand[0], target=target)
        self.assertTrue(played.get('ok'), played)
        self.assertEqual(played['template'], TEMPLATE)
        self.assertNotIn(FLAG, target.protect_flags)

    def test_lift_is_refused_when_the_target_prints_the_restriction(self):
        gs, actions = self._actions({'self': {'cp': 20, 'support': [PRINTED_RESTRICTION]},
                                     'opp': {'cp': 20}})
        unit = gs.players['self'].units_on_board()[0]
        before = set(unit.protect_flags)
        result = self._plan()['run'](actions, 'self', target=unit)
        self.assertFalse(result['ok'], result)
        self.assertIn('没有消费者', result['reason'])
        self.assertEqual(unit.protect_flags, before, '拒绝路径零改动')
        self.assertEqual(actions.mutations, [])

    def test_lift_without_the_flag_changes_nothing(self):
        gs, actions = self._actions({'self': {'cp': 20, 'support': [ATTACKER]},
                                     'opp': {'cp': 20}})
        unit = gs.players['self'].units_on_board()[0]
        result = self._plan()['run'](actions, 'self', target=unit)
        self.assertTrue(result['ok'], result)
        self.assertFalse(result['lifted'], result)
        self.assertEqual(unit.protect_flags, set())
        self.assertEqual(actions.mutations, [], '没有状态改动就不留写记录')

    def test_lift_requires_an_on_board_target(self):
        gs, actions = self._actions({'self': {'cp': 20, 'support': [ATTACKER]},
                                     'opp': {'cp': 20}})
        missing = self._plan()['run'](actions, 'self')
        self.assertFalse(missing['ok'], missing)
        self.assertIn('指定 1 个单位', missing['reason'])
        in_hand = gs.new_instance(ATTACKER, 'self')
        off_board = self._plan()['run'](actions, 'self', target=in_hand)
        self.assertFalse(off_board['ok'], off_board)
        self.assertIn('不在场上', off_board['reason'])
        self.assertEqual(actions.mutations, [])

    def test_lift_records_an_assumption_for_the_unwired_text_level_restriction(self):
        entry = self.facts.get(CARD)
        item = compile_effect(entry['effect'].strip(), entry['type'])
        for phrase in ('未核实', 'protect_flags', '牌文级限制'):
            self.assertIn(phrase, item['assumption'])


if __name__ == '__main__':
    unittest.main(verbosity=2)
