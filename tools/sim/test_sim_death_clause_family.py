# -*- coding: utf-8 -*-
"""第十九批（task-1 亡计族）：新增白名单模板的**逐模板**正例／反例证据。

口径（与 `test_sim_death_clause.py` 同源，不另立第二套）：
  · 正例：真实卡在真实 fixture 里被消灭后，状态**确实按牌文变化**（不是只多了个日志）；
  · 反例：未实现／未入选的形状**仍然拒绝**，而且**零状态变化**（只允许被消灭的那张进弃牌），
    拒绝原因必须落到具体守卫名／原因字符串；
  · 守卫级对抗：新增的 5 个守门函数必须挡住语义翻转的句子（敌方主体、单体目标等）。

证据文件：artifacts/sim/death-family-2026-10-08/{inventory,summary}.json
（本文件是那两份 JSON 里"可执行面 31 → 37"的行为断言部分。）

跑：python -X utf8 tools/sim/test_sim_death_clause_family.py
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from actions import Actions
from death_clause import (DEATH_TEMPLATES, DEATH_TEMPLATE_GUARDS, compile_death_body,
                          death_plan, support_report)
from effect_lang import compile_effect
from facts import CardFacts, DISCARD, HAND
from randomness import Rng
from scenario import build_state

# 第十九批新增的模板 ↔ 真实卡（每张都在 FamilyExecutionTests 里有状态断言）
FAMILY_TEMPLATES = {
    'random_add_to_hand': ('13th_rifle_regiment', 'ki27_nate'),
    'draw_filtered': ('yak_9',),
    'enemy_discard': ('takasaki_regiment',),
    'destroy_all_filtered': ('ki49_storm_dragon',),
    'retreat_target': ('l640',),
}
FAMILY_CARDS = {cid for cards in FAMILY_TEMPLATES.values() for cid in cards}

# 仍然拒绝的卡：card_id → (原因字符串, 模板名或 None)。覆盖全部 5 个拒绝桶。
STILL_REFUSED = {
    # 轮 350（W-01）：18 张逐卡死亡计划接入后，仍拒绝 5 张。
    '106th_infantry_regiment': ('no_template', None),
    '36th_cavalry': ('no_template', None),
    '40_royal_marine': ('conditional_or_delayed_clause', None),
    '40th_cavalry_regiment': ('no_template', None),
    'm20_scout_car': ('external_antecedent', None),
}


def snapshot(gs):
    """双方全部可见量（与 test_sim_death_clause 同口径，能测出敌方弃牌／单位受伤这类泄漏）。"""
    out = {}
    for side, player in gs.players.items():
        out[side] = {
            'hq': player.hq, 'cp': player.command_points, 'slots': player.slots,
            'hand': sorted(c.card_id for c in player.hand),
            'deck': sorted(c.card_id for c in player.deck),
            'discard': sorted(c.card_id for c in player.discard),
            'support': [None if c is None else (c.card_id, c.damage) for c in player.support],
            'frontline': [None if c is None else (c.card_id, c.damage) for c in player.frontline],
            'flags': sorted(player.protect_flags),
        }
    out['turn'], out['active'] = gs.turn, gs.active
    return out


class FamilyWiringReportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.rows = {row['card_id']: row for row in support_report(cls.facts)}

    def test_family_templates_are_in_the_whitelist(self):
        for name in FAMILY_TEMPLATES:
            with self.subTest(template=name):
                self.assertIn(name, DEATH_TEMPLATE_GUARDS)
                self.assertIn(name, DEATH_TEMPLATES)

    def test_family_cards_are_supported_with_the_expected_template(self):
        for name, cards in FAMILY_TEMPLATES.items():
            for cid in cards:
                with self.subTest(card=cid):
                    row = self.rows[cid]
                    self.assertTrue(row['supported'], '%s 应已接线' % cid)
                    self.assertEqual([s['template'] for s in row['steps']], [name])

    def test_still_refused_cards_keep_a_guard_level_reason(self):
        for cid, (reason, template) in STILL_REFUSED.items():
            with self.subTest(card=cid):
                row = self.rows[cid]
                self.assertFalse(row['supported'])
                self.assertFalse(row['no_self_clause'])
                self.assertEqual(row['refusal']['reason'], reason)
                if template:
                    self.assertEqual(row['refusal']['template'], template)

    def test_totals_are_pinned(self):
        """ITEM-0004 新增一张自身亡计；goal 第 5 批再加两张（442nd／aichi_d3a1）：可执行 41／仍拒绝 26。"""
        supported = [r for r in self.rows.values() if r['supported']]
        refused = [r for r in self.rows.values()
                   if not r['supported'] and not r['no_self_clause']]
        self.assertEqual(len(self.rows), 85)
        # goal 第 28 批：`zone_modifier_batch` 进白名单 ⇒ +`175th_motorized`（41→42）
        # 轮 169：`7th_recon`（亡计条件「敌方手中有明牌」，R44 明牌账本）也可执行 ⇒ 44→47
        # 轮 217：`kurume_regiment`（亡计：结束回合）接通 ⇒ 47→49
        # 轮 350（W-01）：18 张逐卡死亡计划接入 ⇒ 可执行 49→67。
        self.assertEqual(len(supported), 63)  # 轮 350 实测（含 18 张逐卡计划）
        # 轮 169：`7th_recon` 由"拒绝"转为"可执行" ⇒ 拒绝 24→23
        self.assertEqual(len(refused), 5)  # 轮 350 实测：4 张多触发卡＋m20
        self.assertEqual(len(self.rows) - len(supported) - len(refused), 17)
        self.assertEqual(len(FAMILY_CARDS & {r['card_id'] for r in supported}),
                         len(FAMILY_CARDS))


class FamilyGuardTests(unittest.TestCase):
    """守卫级对抗：语义翻转 / 不完整形状必须被挡在亡计层之外。"""

    def test_random_add_to_hand_guard(self):
        guard = DEATH_TEMPLATE_GUARDS['random_add_to_hand']
        self.assertTrue(guard('随机将 1 张苏联步兵加入手牌。'))
        self.assertFalse(guard('随机将 1 张苏联步兵加入敌方手牌。'))
        self.assertFalse(guard('随机将 1 个本单位的复制加入手牌。'))

    def test_draw_filtered_guard(self):
        guard = DEATH_TEMPLATE_GUARDS['draw_filtered']
        self.assertTrue(guard('抽 1 张苏联牌。'))
        self.assertFalse(guard('敌方抽 1 张苏联牌。'))

    def test_enemy_discard_guard(self):
        guard = DEATH_TEMPLATE_GUARDS['enemy_discard']
        self.assertTrue(guard('敌方随机弃 1 张牌。'))
        self.assertFalse(guard('友方随机弃 1 张牌。'))

    def test_destroy_all_and_retreat_guards_stay_narrow(self):
        self.assertTrue(DEATH_TEMPLATE_GUARDS['destroy_all_filtered']('消灭所有单位。'))
        self.assertFalse(DEATH_TEMPLATE_GUARDS['destroy_all_filtered']('消灭所有敌方单位。'))
        self.assertTrue(DEATH_TEMPLATE_GUARDS['retreat_target']('使所有友方单位撤退。'))
        self.assertFalse(DEATH_TEMPLATE_GUARDS['retreat_target']('使其撤退。'))

    def test_flipped_shapes_never_compile_as_death_body(self):
        for body in ('随机将 1 张苏联步兵加入敌方手牌。', '敌方抽 1 张苏联牌。',
                     '友方随机弃 1 张牌。', '消灭所有敌方单位。', '使其撤退。'):
            with self.subTest(body=body):
                steps, why = compile_death_body(body)
                self.assertIsNone(steps, '%r 不该编译成亡计步骤' % body)
                self.assertTrue(why)


class FamilyExecutionTests(unittest.TestCase):
    """正例：真实卡被消灭后，状态**确实按牌文变化**。"""

    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def arena(self, support, side='self', hand=None, deck=None, extra=None, seed=11):
        scenario = {side: {'cp': 20, 'support': list(support),
                           'hand': hand or [], 'deck': deck or []}}
        for other, block in (extra or {}).items():
            scenario[other] = block
        gs = build_state(self.facts, scenario)
        actions = Actions(gs, {})
        actions.rng = Rng(seed)
        return gs, actions, gs.players[side].support[0]

    def kill(self, actions, inst, side='self'):
        return compile_effect('消灭 1 个单位')['run'](actions, side, inst)

    def death_effects(self, gs):
        return [row for row in gs.log if row[0] == 'death_effect']

    # ── random_add_to_hand ────────────────────────────────────────────────
    def test_13th_rifle_regiment_adds_a_soviet_infantry_to_hand(self):
        gs, actions, inst = self.arena(['13th_rifle_regiment'], hand=['mito_regiment'],
                                       deck=['mito_regiment'])
        before_hand = {c.inst for c in gs.players['self'].hand}
        self.kill(actions, inst)
        self.assertEqual(inst.zone, DISCARD)
        self.assertEqual(len(gs.players['self'].hand), 2)
        added = [c for c in gs.players['self'].hand if c.inst not in before_hand]
        self.assertEqual(len(added), 1, '恰好新加 1 张')
        card = self.facts.get(added[0].card_id)
        self.assertEqual((card['faction'], card['type']), ('Soviet', 'infantry'))
        # 新加的卡确实进了手牌（区也要变，不只是列表）
        self.assertEqual(added[0].zone, HAND)
        self.assertEqual([c.card_id for c in gs.players['self'].deck], ['mito_regiment'])
        self.assertEqual(gs.players['self'].hq, 20)
        self.assertEqual(gs.players['opp'].hq, 20)
        self.assertTrue(self.death_effects(gs)[0][4]['ok'])

    def test_ki27_nate_adds_a_cheap_japanese_unit_to_hand(self):
        gs, actions, inst = self.arena(['ki27_nate'], hand=['mito_regiment'],
                                       deck=['mito_regiment'])
        before_hand = {c.inst for c in gs.players['self'].hand}
        self.kill(actions, inst)
        self.assertEqual(len(gs.players['self'].hand), 2)
        added = [c for c in gs.players['self'].hand if c.inst not in before_hand]
        self.assertEqual(len(added), 1, '恰好新加 1 张')
        card = self.facts.get(added[0].card_id)
        self.assertEqual(card['faction'], 'Japan')
        self.assertIn(card['type'], ('infantry', 'tank', 'artillery', 'fighter', 'bomber'))
        self.assertLessEqual(card['cost'], 1)
        self.assertEqual(added[0].zone, HAND)
        self.assertEqual(gs.players['self'].hq, 20)

    # ── draw_filtered ─────────────────────────────────────────────────────
    def test_yak_9_draws_a_soviet_card_from_own_deck(self):
        gs, actions, inst = self.arena(['yak_9'], deck=['mito_regiment', 't80', 'kikka'])
        self.kill(actions, inst)
        moved = [c for c in gs.players['self'].hand]
        self.assertEqual([c.card_id for c in moved], ['t80'])
        self.assertEqual(moved[0].zone, HAND)
        self.assertEqual([c.card_id for c in gs.players['self'].deck],
                         ['mito_regiment', 'kikka'])
        self.assertEqual(self.death_effects(gs)[0][3], 'draw_filtered')
        self.assertTrue(self.death_effects(gs)[0][4]['ok'])

    def test_yak_9_without_a_matching_card_is_reported_not_invented(self):
        gs, actions, inst = self.arena(['yak_9'], deck=['mito_regiment'])
        self.kill(actions, inst)
        self.assertEqual(gs.players['self'].hand, [])
        self.assertEqual([c.card_id for c in gs.players['self'].deck], ['mito_regiment'])
        receipt = self.death_effects(gs)[0][4]
        self.assertFalse(receipt['ok'])
        self.assertIn('牌库里没有', receipt['reason'])

    # ── enemy_discard ─────────────────────────────────────────────────────
    def test_takasaki_regiment_makes_the_opponent_discard(self):
        gs, actions, inst = self.arena(['takasaki_regiment'],
                                       extra={'opp': {'hand': ['kikka', 'p51_b'],
                                                      'deck': ['t60']}})
        self.kill(actions, inst)
        self.assertEqual(len(gs.players['opp'].hand), 1)
        self.assertEqual(len(gs.players['opp'].discard), 1)
        # 牌确实从手牌进了弃牌列表（数量守恒）
        self.assertEqual(sorted(c.card_id for c in gs.players['opp'].hand
                                + gs.players['opp'].discard), ['kikka', 'p51_b'])
        # 弃的是**对手**的牌，本方手牌/弃牌不受影响
        self.assertEqual(gs.players['self'].hand, [])
        self.assertEqual([c.card_id for c in gs.players['self'].discard],
                         ['takasaki_regiment'])
        self.assertEqual(gs.players['self'].hq, 20)
        # 已知模板层缺陷（非本批引入，见 build_inventory.py 的 known_defects）：
        # effect_lang._enemy_discard 未调用 move_to(DISCARD)，被弃牌的 inst.zone 仍是 hand，
        # 故此处**不**断言 zone。该模板另有 11 张已接线卡在用，修复属 effect_lang.py 范围。

    def test_takasaki_regiment_on_empty_enemy_hand_changes_nothing_more(self):
        gs, actions, inst = self.arena(['takasaki_regiment'],
                                       extra={'opp': {'hand': [], 'deck': ['t60']}})
        self.kill(actions, inst)
        self.assertEqual(gs.players['opp'].hand, [])
        self.assertEqual(gs.players['opp'].discard, [])
        self.assertTrue(self.death_effects(gs)[0][4]['ok'])

    # ── destroy_all_filtered ──────────────────────────────────────────────
    def test_ki49_storm_dragon_destroys_units_on_both_sides(self):
        gs, actions, inst = self.arena(['ki49_storm_dragon', '104th_infantry_regiment'],
                                       extra={'opp': {'support': ['104th_infantry_regiment',
                                                                  '104th_infantry_regiment']}})
        self.kill(actions, inst)
        self.assertEqual(gs.players['self'].units_on_board(), [])
        self.assertEqual(gs.players['opp'].units_on_board(), [])
        self.assertEqual(sorted(c.card_id for c in gs.players['self'].discard),
                         ['104th_infantry_regiment', 'ki49_storm_dragon'])
        self.assertEqual(sorted(c.card_id for c in gs.players['opp'].discard),
                         ['104th_infantry_regiment', '104th_infantry_regiment'])
        # 被消灭的单位真的进了弃牌区（区也变了）
        for c in gs.players['opp'].discard:
            self.assertEqual(c.zone, DISCARD)
        self.assertEqual(self.death_effects(gs)[0][4]['count'], 3)
        self.assertEqual(gs.players['self'].hq, 20)
        self.assertEqual(gs.players['opp'].hq, 20)

    def test_ki49_storm_dragon_cascades_into_wired_deathrattles(self):
        """群体消灭后仍按死亡批次结算已接入的亡计（这是"安全执行"的关键一环）。"""
        gs, actions, inst = self.arena(['ki49_storm_dragon'],
                                       extra={'opp': {'support': ['mito_regiment', 't80']}})
        self.kill(actions, inst)
        self.assertEqual(gs.players['self'].hq, 18)   # mito_regiment 亡计：对敌方总部 2 点
        self.assertEqual(gs.players['opp'].hq, 19)    # t80 亡计：对友方总部 1 点
        rows = [row[0] for row in gs.log]
        self.assertIn('death_payoff', rows)

    # ── retreat_target ────────────────────────────────────────────────────
    def test_l640_retreats_all_friendly_units(self):
        gs, actions, inst = self.arena(['l640', '104th_infantry_regiment'],
                                       hand=['mito_regiment'])
        self.kill(actions, inst)
        self.assertEqual(inst.zone, DISCARD)
        self.assertEqual(gs.players['self'].units_on_board(), [])
        self.assertEqual(sorted(c.card_id for c in gs.players['self'].hand),
                         ['104th_infantry_regiment', 'mito_regiment'])
        retreated = [c for c in gs.players['self'].hand
                     if c.card_id == '104th_infantry_regiment']
        self.assertEqual(retreated[0].zone, HAND)
        self.assertTrue(self.death_effects(gs)[0][4]['ok'])
        self.assertEqual(gs.players['self'].hq, 20)
        self.assertEqual(gs.players['opp'].hq, 20)

    def test_l640_with_empty_friendly_board_is_a_no_op(self):
        gs, actions, inst = self.arena(['l640'], hand=['mito_regiment'])
        self.kill(actions, inst)
        self.assertEqual([c.card_id for c in gs.players['self'].hand], ['mito_regiment'])
        self.assertTrue(self.death_effects(gs)[0][4]['ok'])


class FamilyRefusalExecutionTests(unittest.TestCase):
    """反例：未实现形状仍拒绝，且**零状态变化**（只有被消灭的那张进弃牌）。"""

    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def arena(self, cid):
        scenario = {'self': {'cp': 20, 'support': [cid], 'hand': ['mito_regiment'],
                             'deck': ['mito_regiment', 't80']},
                    'opp': {'cp': 20, 'support': ['mito_regiment', 'kikka'],
                            'hand': ['t60'], 'deck': ['kikka']}}
        gs = build_state(self.facts, scenario)
        actions = Actions(gs, {})
        actions.rng = Rng(11)
        return gs, actions, gs.players['self'].support[0]

    def kill(self, actions, inst):
        return compile_effect('消灭 1 个单位')['run'](actions, 'self', inst)

    def test_every_still_refused_card_changes_nothing_and_logs_its_guard_reason(self):
        for cid, (reason, _template) in sorted(STILL_REFUSED.items()):
            with self.subTest(card=cid):
                gs, actions, inst = self.arena(cid)
                before = snapshot(gs)
                self.kill(actions, inst)
                after = snapshot(gs)
                self.assertEqual(before['opp'], after['opp'],
                                 '未接线的亡计不得改动对手任何状态')
                self.assertEqual(before['self']['hq'], after['self']['hq'])
                self.assertEqual(before['self']['cp'], after['self']['cp'])
                self.assertEqual(before['self']['slots'], after['self']['slots'])
                self.assertEqual(before['self']['hand'], after['self']['hand'])
                self.assertEqual(before['self']['deck'], after['self']['deck'])
                self.assertEqual(before['self']['frontline'], after['self']['frontline'])
                # 唯一允许的变化：被消灭的那张离开自己场上并进弃牌
                self.assertEqual(after['self']['support'], [None] * len(after['self']['support']))
                self.assertEqual(before['self']['discard'] + [inst.card_id],
                                 after['self']['discard'])
                logged = [row for row in gs.log if row[0] == 'unwired_death_ability']
                self.assertEqual(len(logged), 1, '未接线必须留日志，不能静默当无效果')
                self.assertEqual(logged[0][3], reason)
                self.assertFalse(any(row[0] == 'death_effect' for row in gs.log),
                                 '被拒绝的牌不得留下任何 death_effect')

    def test_scaled_damage_shapes_now_use_exact_death_plans(self):
        """轮 350（W-01）：144th／tsuruga 不再靠宽模板 damage_scaled，改用逐卡精确计划。"""
        for cid, template in (('144th_infantry_regiment', 'death_hq_damage_lost_slots'),
                              ('tsuruga_regiment', 'death_hq_damage_own_attack')):
            with self.subTest(card=cid):
                plan = death_plan(cid, self.facts.get(cid)['effect'])
                self.assertTrue(plan['supported'])
                self.assertIn(template, [row['template'] for row in plan['steps']])
                self.assertNotIn('damage_scaled', DEATH_TEMPLATE_GUARDS)

    def test_target_requiring_shapes_now_use_exact_death_plans(self):
        """轮 350（W-01）：三张不再被"需要目标的宽模板"误吸，改走逐卡计划。"""
        for cid, template in (('164th_infantry_regiment', 'death_random_friendly_buff'),
                              ('the_professionals', 'death_deck_units_buff_keyword'),
                              ('p38h_lightning', 'death_deck_top_buff_blitz')):
            with self.subTest(card=cid):
                plan = death_plan(cid, self.facts.get(cid)['effect'])
                self.assertTrue(plan['supported'])
                self.assertIn(template, [row['template'] for row in plan['steps']])


if __name__ == '__main__':
    unittest.main(verbosity=2)
