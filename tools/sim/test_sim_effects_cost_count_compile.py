"""`effects_cost_count_compile` 的编译／掩码／近邻／执行回归（task-44，批次 6）。

四把尺：
  ① **逐卡编译**：7 张接入卡的整卡文本 `compile_all` 非空、`semantics_complete` 为 True、
    且 `compile_effect` 选中的是**本层模板**；
  ② **放弃名单**：4 张 `semantics_complete == False` 的卡（infantry_regiment_2／t19_howitzer／
     c6n_saiun／carrier_cover）本层**不得**命中（接上会把 unmatched 推成 partial，方向相反）；
  ③ **掩码**：`effect_lang.mask_trigger_clauses` 的 `〇+` 形态下同一构造器仍须命中
     （`_matches` 的"原文 ∧ 掩码"不变式）；授予族匹配的是 `strip_granted_abilities` 之后的**残留句**；
  ④ **近邻不吞**：全池扫描，本层 7 个模板只允许命中这 7 张卡。

执行侧：直接调模板 `run` 断言状态变化；`out_with_the_old` 另走真实 `Actions.play_order`；
`spirit_of_rome`／`the_great_expanse`／`supply_shortage`／`corps_command` 另断言
**实战仍由 `order_target_dispatch` 先派发**（本层只补编译尺、不改运行路径）。

跑：python -X utf8 tools/sim/test_sim_effects_cost_count_compile.py
"""
import pathlib
import sys
import unittest

_HERE = pathlib.Path(__file__).resolve().parent
_TOOLS_SIM = _HERE if (_HERE / 'effect_lang.py').exists() else _HERE.parent / 'tools' / 'sim'
sys.path.insert(0, str(_TOOLS_SIM))

import effect_lang as el  # noqa: E402
import effect_registry as er  # noqa: E402
from actions import Actions  # noqa: E402
from triggers import RuleRegistry  # noqa: E402
from facts import CardFacts  # noqa: E402
from scenario import build_state  # noqa: E402

FACTS = CardFacts()
er.discover()

# 本层 7 个模板 → 期望卡号
CARDS = {
    'panther_a_zimmerit': 'zimmerit_action_count_growth',
    'spirit_of_rome': 'rome_hq_defense_count_buff',
    'the_great_expanse': 'great_expanse_slot_equalize_buff',
    'halifax_b_mk_i': 'halifax_bomber_deploy_scaled_damage',
    'supply_shortage': 'supply_shortage_grant_turn_damage',
    'corps_command': 'corps_command_edge_hand_grant',
    'out_with_the_old': 'out_with_old_deathrattle_then_convert',
}
MY_TEMPLATES = tuple(CARDS.values())

# 放弃名单：semantics_complete == False（接上会把 unmatched 推成 partial）
# 轮 338：`carrier_cover` 已由 `effects_choice` 的正式分支表接走（不再是本层的拒绝样本）。
REFUSED = ('infantry_regiment_2', 't19_howitzer', 'c6n_saiun')

# 形状近邻（不得被本层吞掉）
NEIGHBOR_CARDS = (
    '112th_infantry_regiment',    # 每有 1 个相邻单位，具有 +2 攻击力
    '3inch_m5',                   # 前线每有 1 个友方单位…
    '78th_yongsan',               # 敌方每比友方多 1 个指挥点槽…
    '220th_rifles',               # 每有 1 个受伤单位…
    '122nd_korsun',               # 每有 1 个友方单位，具有 -1 花费
    'stuka_87g',                  # 德国轰炸机
    'ilyushin_il2',               # 部署：选择手中的 1 张…将其加入战场
    'rout',                       # 将 1 个花费不大于 2 的单位转换为“溃军”
    '3rd_carpathian',             # 转换为具名单位的另一张
    'ijn_yamato',                 # 授予族（亡计）另一张
    'victory_garden',             # 授予族另一张
    'way_of_subjects',            # 授予族另一张
    'daring_strike',              # 每有 1 个友方流亡单位，具有 -2 花费…
)
NEIGHBOR_TEXTS = (
    '使所有友方单位获得：',                    # 残留句但不是"所有敌方单位"
    '使最左侧手牌获得：',                       # 残留句但不是"最左侧和最右侧"
    '本单位行动后，获得 +1 攻击力。',            # 行动后但不是行动次数
    '友方总部防御力每大于敌方总部 1 点，使所有友方步兵获得一次 +1+1。',  # 群体不是单体
    '使友方指挥点槽数与敌方相等。',              # 缺第二子句
    '指向 1 个受伤的苏联空军。将其转换为“雅克-9”。',                 # 缺"触发其亡计"
)


class _Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = FACTS

    def arena(self, spec):
        gs = build_state(self.facts, spec, hq_defense=20)
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def compiled(self, card_id):
        row = self.facts.get(card_id)
        plan = el.compile_effect((row['effect'] or '').strip(), row['type'])
        self.assertIsNotNone(plan, row['effect'])
        return plan

    def hand_inst(self, gs, card_id, side='self'):
        for inst in gs.players[side].hand:
            if inst.card_id == card_id:
                return inst
        raise AssertionError('手牌里没有 %s' % card_id)

    def board_inst(self, gs, card_id, side='self'):
        for inst in gs.players[side].units_on_board():
            if inst.card_id == card_id:
                return inst
        raise AssertionError('场上没有 %s' % card_id)


class CompileTests(_Base):
    def test_each_card_compiles_to_this_layer(self):
        for card_id, template in CARDS.items():
            with self.subTest(card_id=card_id):
                row = self.facts.get(card_id)
                text = (row['effect'] or '').strip()
                names = [item['name'] for item in el.compile_all(text)]
                self.assertIn(template, names, text)
                self.assertTrue(el.semantics_complete(text, row['type']),
                                '语义必须完整（否则是 partial 方向）')
                selected = el.compile_effect(text, row['type'])
                self.assertIsNotNone(selected, text)
                self.assertEqual(selected['name'], template, text)

    def test_refused_cards_stay_unclaimed(self):
        for card_id in REFUSED:
            with self.subTest(card_id=card_id):
                row = self.facts.get(card_id)
                text = (row['effect'] or '').strip()
                self.assertFalse(el.semantics_complete(text, row['type']),
                                 '%s 的 semantics_complete 必须仍为 False' % card_id)
                names = [item['name'] for item in el.compile_all(text)]
                self.assertEqual(sorted(set(names) & set(MY_TEMPLATES)), [], card_id)

    def test_whole_pool_has_no_unintended_claims(self):
        claimed = set()
        for card_id in self.facts.catalog.cards:
            for item in el.compile_all(self.facts.get(card_id)['effect'] or ''):
                if item['name'] in MY_TEMPLATES:
                    claimed.add(card_id)
        self.assertEqual(claimed, set(CARDS), '本层只允许命中这 7 张：多余=%s'
                         % sorted(claimed - set(CARDS)))

    def test_template_names_are_unique_and_not_choice_prefixed(self):
        for name in MY_TEMPLATES:
            self.assertIn(name, er.BY_NAME)
            self.assertFalse(name.startswith('choice_'), name)
        self.assertEqual(len(set(MY_TEMPLATES)), len(MY_TEMPLATES))

    def test_grant_residues_are_unique_in_the_pool(self):
        for card_id in ('supply_shortage', 'corps_command'):
            with self.subTest(card_id=card_id):
                residue = el.strip_granted_abilities(
                    self.facts.get(card_id)['effect'] or '').strip()
                same = [cid for cid in self.facts.catalog.cards
                        if el.strip_granted_abilities(
                            self.facts.get(cid)['effect'] or '').strip() == residue]
                self.assertEqual(same, [card_id], '残留句在全池必须唯一')


class MaskTests(_Base):
    def test_masked_forms_still_match(self):
        for card_id, template in CARDS.items():
            with self.subTest(card_id=card_id):
                text = (self.facts.get(card_id)['effect'] or '').strip()
                # 引擎真正喂给模板的形态：先 strip_granted_abilities（授予族的引号能力已被剥走）
                probe = el.strip_granted_abilities(text).strip()
                masked = el.mask_trigger_clauses(probe)
                self.assertIsNotNone(er.build(template, None, None, probe, None), probe)
                self.assertIsNotNone(er.build(template, None, None, masked, None), masked)
                self.assertIn(template, [item['name'] for item in el._matches(probe)], probe)
                self.assertIn(template, [item['name'] for item in el._matches(masked)], masked)

    def test_grant_residue_templates_match_only_the_stripped_form(self):
        """授予族模板匹配的是 `strip_granted_abilities` 之后的**残留句**（与 compile_all 同一入口）。"""
        for card_id, template in (('supply_shortage', 'supply_shortage_grant_turn_damage'),
                                  ('corps_command', 'corps_command_edge_hand_grant')):
            with self.subTest(card_id=card_id):
                raw = (self.facts.get(card_id)['effect'] or '').strip()
                residue = el.strip_granted_abilities(raw).strip()
                self.assertNotEqual(raw, residue, '这两张的引号能力必须被剥离')
                self.assertIsNone(er.build(template, None, None, raw, None),
                                  '不得按原文匹配（引擎只喂残留句）')
                self.assertIsNotNone(er.build(template, None, None, residue, None))
                self.assertIn(template, [item['name'] for item in el._matches(residue)])

    def test_clause_cards_really_go_through_the_mask_path(self):
        for card_id in ('panther_a_zimmerit', 'halifax_b_mk_i'):
            with self.subTest(card_id=card_id):
                text = (self.facts.get(card_id)['effect'] or '').strip()
                masked = el.mask_trigger_clauses(text)
                self.assertNotEqual(masked, text, '这两张必须真的带 〇 掩码')
                self.assertIn('〇', masked)

    def test_grant_cards_need_no_mask(self):
        for card_id in ('spirit_of_rome', 'the_great_expanse', 'out_with_the_old'):
            with self.subTest(card_id=card_id):
                text = (self.facts.get(card_id)['effect'] or '').strip()
                self.assertEqual(el.mask_trigger_clauses(text), text)


class NeighborTests(_Base):
    def test_neighbor_cards_are_not_swallowed(self):
        for card_id in NEIGHBOR_CARDS:
            with self.subTest(card_id=card_id):
                names = [item['name'] for item in
                         el.compile_all(self.facts.get(card_id)['effect'] or '')]
                self.assertEqual(sorted(set(names) & set(MY_TEMPLATES)), [], card_id)

    def test_neighbor_wording_is_refused(self):
        for text in NEIGHBOR_TEXTS:
            with self.subTest(text=text):
                names = [item['name'] for item in el.compile_all(text)]
                self.assertEqual(sorted(set(names) & set(MY_TEMPLATES)), [], text)


class RunTests(_Base):
    # ── panther_a_zimmerit ────────────────────────────────────────────────
    def test_zimmerit_grows_by_action_count(self):
        gs, actions = self.arena({'self': {'cp': 20, 'support': ['panther_a_zimmerit']},
                                  'opp': {'cp': 20}})
        unit = self.board_inst(gs, 'panther_a_zimmerit')
        printed = self.facts.get('panther_a_zimmerit')
        plan = self.compiled('panther_a_zimmerit')
        first = plan['run'](actions, 'self', target=unit)
        self.assertTrue(first['ok'], first)
        self.assertEqual(first['count'], 1)
        self.assertEqual(unit.attack_delta, 1)
        self.assertEqual(unit.defense_delta, 1)
        second = plan['run'](actions, 'self', target=unit)
        self.assertEqual(second['count'], 2)
        self.assertEqual(unit.attack_delta, 3, '累计 1+2')
        self.assertEqual(gs.action_counts[unit.inst], 2, '整局行动次数账本（唯一存储）')
        stats = unit.current_stats(self.facts, gs)
        self.assertEqual(stats['attack'], printed['attack'] + 3)
        # 反例：不在场 ⇒ 拒绝且零改动
        gs2, actions2 = self.arena({'self': {'cp': 20, 'hand': ['panther_a_zimmerit']},
                                    'opp': {'cp': 20}})
        hand = self.hand_inst(gs2, 'panther_a_zimmerit')
        out = plan['run'](actions2, 'self', target=hand)
        self.assertFalse(out['ok'], out)
        self.assertEqual(hand.attack_delta, 0)

    # ── spirit_of_rome ───────────────────────────────────────────────────
    def test_rome_buffs_by_hq_defense_difference(self):
        gs, actions = self.arena({'self': {'cp': 20, 'support': ['light_infantry']},
                                  'opp': {'cp': 20}})
        gs.players['self'].hq = 23                    # 差 3
        infantry = self.board_inst(gs, 'light_infantry')
        out = self.compiled('spirit_of_rome')['run'](actions, 'self', target=infantry)
        self.assertTrue(out['ok'], out)
        self.assertEqual(out['count'], 3)
        self.assertEqual((infantry.attack_delta, infantry.defense_delta), (3, 3))

    def test_rome_refuses_wrong_target_or_zero_difference(self):
        gs, actions = self.arena({'self': {'cp': 20, 'support': ['m10_wolverine']},
                                  'opp': {'cp': 20}})
        tank = self.board_inst(gs, 'm10_wolverine')
        plan = self.compiled('spirit_of_rome')
        out = plan['run'](actions, 'self', target=tank)
        self.assertFalse(out['ok'], '坦克不是步兵')
        self.assertEqual((tank.attack_delta, tank.defense_delta), (0, 0))
        gs2, actions2 = self.arena({'self': {'cp': 20, 'support': ['light_infantry']},
                                    'opp': {'cp': 20}})
        infantry = self.board_inst(gs2, 'light_infantry')
        out = plan['run'](actions2, 'self', target=infantry)
        self.assertTrue(out['ok'], out)
        self.assertEqual(out['count'], 0, '总部防御力相同 ⇒ 计数 0')
        self.assertEqual((infantry.attack_delta, infantry.defense_delta), (0, 0))

    # ── the_great_expanse ────────────────────────────────────────────────
    def test_expanse_equalizes_slots_then_buffs_all(self):
        gs, actions = self.arena({'self': {'cp': 20, 'slots': 4,
                                           'support': ['light_infantry', 'm10_wolverine']},
                                  'opp': {'cp': 20, 'slots': 7}})
        out = self.compiled('the_great_expanse')['run'](actions, 'self')
        self.assertTrue(out['ok'], out)
        self.assertEqual(out['slots_wanted'], 3)
        self.assertEqual(out['slots_added'], 3)
        self.assertEqual(gs.players['self'].slots, 7, '与敌方相等')
        for inst in gs.players['self'].units_on_board():
            self.assertEqual(inst.attack_delta, 3, inst.card_id)

    def test_expanse_no_gain_is_zero_change(self):
        gs, actions = self.arena({'self': {'cp': 20, 'slots': 8,
                                           'support': ['light_infantry']},
                                  'opp': {'cp': 20, 'slots': 7}})
        before = len(actions.mutations)
        out = self.compiled('the_great_expanse')['run'](actions, 'self')
        self.assertTrue(out['ok'], out)
        self.assertEqual(out['slots_added'], 0)
        self.assertEqual(gs.players['self'].slots, 8, '只补不削')
        self.assertEqual(self.board_inst(gs, 'light_infantry').attack_delta, 0)
        self.assertEqual(len(actions.mutations), before)

    # ── halifax_b_mk_i ───────────────────────────────────────────────────
    def test_halifax_damages_random_enemy_by_bomber_attack(self):
        gs, actions = self.arena({'self': {'cp': 20, 'support': ['halifax_b_mk_i']},
                                  'opp': {'cp': 20, 'support': ['m10_wolverine']}})
        bomber = self.board_inst(gs, 'halifax_b_mk_i')
        victim = self.board_inst(gs, 'm10_wolverine', 'opp')
        victim.defense_delta += 10
        out = self.compiled('halifax_b_mk_i')['run'](actions, 'self', source=bomber)
        self.assertTrue(out['ok'], out)
        self.assertEqual(out['amount'], 5, '轰炸机印刷攻击力 5')
        self.assertEqual(out['damage'], 5)
        self.assertEqual(victim.damage, 5)

    def test_halifax_refuses_non_bomber_or_empty_enemy_board(self):
        gs, actions = self.arena({'self': {'cp': 20, 'support': ['light_infantry']},
                                  'opp': {'cp': 20, 'support': ['m10_wolverine']}})
        plan = self.compiled('halifax_b_mk_i')
        out = plan['run'](actions, 'self', source=self.board_inst(gs, 'light_infantry'))
        self.assertFalse(out['ok'], '不是轰炸机')
        gs2, actions2 = self.arena({'self': {'cp': 20, 'support': ['halifax_b_mk_i']},
                                    'opp': {'cp': 20}})
        out = plan['run'](actions2, 'self', source=self.board_inst(gs2, 'halifax_b_mk_i'))
        self.assertTrue(out['ok'], out)
        self.assertEqual(out['damage'], 0, '敌方无单位 ⇒ 零改动')
        self.assertIsNone(out['target'])

    # ── supply_shortage ──────────────────────────────────────────────────
    def test_supply_shortage_marks_enemy_units_and_damages_on_their_turn(self):
        gs, actions = self.arena({'self': {'cp': 20},
                                  'opp': {'cp': 20, 'support': ['m10_wolverine',
                                                                'light_infantry']}})
        out = self.compiled('supply_shortage')['run'](actions, 'self')
        self.assertTrue(out['ok'], out)
        self.assertEqual(len(out['marked']), 2)
        import persistent_grants_and_surcharge as pgs
        for unit in gs.players['opp'].units_on_board():
            self.assertIn(pgs.SUPPLY_MARK, getattr(unit, 'granted_ability_text', []))
        damaged = pgs.on_turn_begin(actions, 'opp')      # 其所有者回合开始 ⇒ 各 1 点
        self.assertEqual(len(damaged or []), 2)
        for unit in gs.players['opp'].units_on_board():
            self.assertEqual(unit.damage, 1, unit.card_id)
        # 反例：本方单位不得被标记
        for unit in gs.players['self'].units_on_board():
            self.assertNotIn(pgs.SUPPLY_MARK, getattr(unit, 'granted_ability_text', []))

    # ── corps_command ────────────────────────────────────────────────────
    def test_corps_command_grants_edge_cards_excluding_itself(self):
        gs, actions = self.arena({'self': {'cp': 20,
                                           'hand': ['corps_command', 'light_infantry',
                                                    'm10_wolverine']},
                                  'opp': {'cp': 20}})
        out = self.compiled('corps_command')['run'](actions, 'self')
        self.assertTrue(out['ok'], out)
        import hand_and_topdeck_choice as htc
        granted = set(out['granted'])
        self.assertEqual(len(granted), 2)
        self.assertNotIn(self.hand_inst(gs, 'corps_command').inst, granted,
                         '打出中的本牌不得被授予')
        for inst in gs.players['self'].hand:
            if inst.inst in granted:
                self.assertIn(htc.USED_INNER, inst.granted_ability_text)

    def test_corps_command_without_other_hand_cards_is_refused(self):
        gs, actions = self.arena({'self': {'cp': 20, 'hand': ['corps_command']},
                                  'opp': {'cp': 20}})
        out = self.compiled('corps_command')['run'](actions, 'self')
        self.assertFalse(out['ok'], out)
        self.assertIn('没有其他手牌', str(out.get('reason')))

    # ── out_with_the_old ─────────────────────────────────────────────────
    def test_out_with_the_old_triggers_deathrattle_then_converts(self):
        gs, actions = self.arena({'self': {'cp': 30},
                                  'opp': {'cp': 20, 'support': ['i15_chaika',
                                                                'm10_wolverine']}})
        target = self.board_inst(gs, 'i15_chaika', 'opp')
        target.damage = 1
        out = self.compiled('out_with_the_old')['run'](actions, 'self', target=target)
        self.assertTrue(out['ok'], out)
        self.assertEqual(out['card_id'], 'yak_9')
        board = [inst.card_id for inst in gs.players['opp'].units_on_board()]
        self.assertIn('yak_9', board, '原地换成雅克-9')
        self.assertNotIn('i15_chaika', board)
        self.assertIn('i16_ishak', [inst.card_id for inst in gs.players['opp'].units_on_board()],
                      '亡计"加入支援阵线"必须真的结算')
        self.assertEqual(len(out['deathrattle_steps']), 1, out['deathrattle_steps'])

    def test_out_with_the_old_refuses_unqualified_or_unexecutable_targets(self):
        plan = self.compiled('out_with_the_old')
        # 未受伤
        gs, actions = self.arena({'self': {'cp': 30},
                                  'opp': {'cp': 20, 'support': ['i15_chaika']}})
        target = self.board_inst(gs, 'i15_chaika', 'opp')
        out = plan['run'](actions, 'self', target=target)
        self.assertFalse(out['ok'], '未受伤 ⇒ 拒绝')
        self.assertEqual([i.card_id for i in gs.players['opp'].units_on_board()], ['i15_chaika'])
        # 非苏联空军
        gs2, actions2 = self.arena({'self': {'cp': 30},
                                    'opp': {'cp': 20, 'support': ['m10_wolverine']}})
        tank = self.board_inst(gs2, 'm10_wolverine', 'opp')
        tank.damage = 1
        out = plan['run'](actions2, 'self', target=tank)
        self.assertFalse(out['ok'], '不是苏联空军 ⇒ 拒绝')
        # 亡计不可执行（a20b 无亡计）⇒ 整条拒绝、不做一半
        gs3, actions3 = self.arena({'self': {'cp': 30},
                                    'opp': {'cp': 20, 'support': ['a20b']}})
        bomber = self.board_inst(gs3, 'a20b', 'opp')
        bomber.damage = 1
        before = len(actions3.mutations)
        out = plan['run'](actions3, 'self', target=bomber)
        self.assertFalse(out['ok'], out)
        self.assertIn('亡计不可执行', str(out.get('reason')))
        self.assertEqual(len(actions3.mutations), before, '拒绝必须零改动')

    # ── 实战路径不变 + 不 play 牌 ─────────────────────────────────────────
    def test_play_order_still_routes_wired_orders_through_target_dispatch(self):
        cases = (
            ('supply_shortage', None),
            ('the_great_expanse', None),
            ('spirit_of_rome', 'light_infantry'),
        )
        for card_id, infantry in cases:
            with self.subTest(card_id=card_id):
                gs, actions = self.arena({'self': {'cp': 30, 'hand': [card_id],
                                                   'support': ['light_infantry']},
                                          'opp': {'cp': 20}})
                order = self.hand_inst(gs, card_id)
                target = self.board_inst(gs, infantry) if infantry else None
                out = actions.play_order('self', order, target=target)
                self.assertTrue(out['ok'], out)
                self.assertEqual(out['template'], 'target_dispatch',
                                 '已接线的指令必须仍由 order_target_dispatch 先派发')
        # corps_command（需要 3 张手牌）
        gs, actions = self.arena({'self': {'cp': 30,
                                           'hand': ['corps_command', 'light_infantry',
                                                    'm10_wolverine']},
                                  'opp': {'cp': 20}})
        out = actions.play_order('self', self.hand_inst(gs, 'corps_command'))
        self.assertTrue(out['ok'], out)
        self.assertEqual(out['template'], 'target_dispatch')

    def test_out_with_the_old_is_playable_through_play_order(self):
        gs, actions = self.arena({'self': {'cp': 30, 'hand': ['out_with_the_old']},
                                  'opp': {'cp': 20, 'support': ['i15_chaika']}})
        target = self.board_inst(gs, 'i15_chaika', 'opp')
        target.damage = 1
        out = actions.play_order('self', self.hand_inst(gs, 'out_with_the_old'),
                                 target=target)
        self.assertTrue(out['ok'], out)
        self.assertEqual(out['template'], 'out_with_old_deathrattle_then_convert')
        self.assertEqual([inst.card_id for inst in gs.players['opp'].units_on_board()
                          if inst.card_id == 'yak_9'], ['yak_9'])

    def test_hooks_never_play_cards(self):
        gs, actions = self.arena({'self': {'cp': 30,
                                           'support': ['panther_a_zimmerit',
                                                       'halifax_b_mk_i',
                                                       'light_infantry'],
                                           'hand': ['corps_command', 'out_with_the_old']},
                                  'opp': {'cp': 20, 'support': ['i15_chaika',
                                                                'm10_wolverine']}})
        gs.players['self'].hq = 22
        gs.players['self'].slots = 4
        gs.players['opp'].slots = 6
        hand_before = [inst.inst for inst in gs.players['self'].hand]
        self.compiled('panther_a_zimmerit')['run'](
            actions, 'self', target=self.board_inst(gs, 'panther_a_zimmerit'))
        self.compiled('halifax_b_mk_i')['run'](
            actions, 'self', source=self.board_inst(gs, 'halifax_b_mk_i'))
        self.compiled('spirit_of_rome')['run'](
            actions, 'self', target=self.board_inst(gs, 'light_infantry'))
        self.compiled('the_great_expanse')['run'](actions, 'self')
        self.compiled('supply_shortage')['run'](actions, 'self')
        self.compiled('corps_command')['run'](actions, 'self')
        kinds = [m.kind for m in actions.mutations]
        self.assertNotIn('play_order', kinds)
        self.assertNotIn('deploy', kinds)
        self.assertEqual([inst.inst for inst in gs.players['self'].hand], hand_before,
                         '模板 run 不得移动手牌')


if __name__ == '__main__':
    unittest.main(verbosity=2)
