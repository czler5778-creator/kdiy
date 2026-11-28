"""`effects_scaling_batch` 的正反用例（ITEM-0091，2026-10-16 族批：数值缩放/计数/区间）。

证明四件事：
  ① 14 张真实卡编译到本层 9 个模板（逐卡 pin，含模板名）；
  ② 整句锚定＋"不抢既有层地盘"：既有 damage_counted_value（mass_attack／brute_force）、
     set_attack_equal_defense（带"友方"的写法）、self_buff_scaled（自指形态）都仍是它们自己命中；
     未登记计数来源、口径不清的卡与本层 9 个模板全部不相交；
  ③ 运行期**真的按计数改状态**（2 个合格单位 ⇒ +2+2；3 种单位类型 ⇒ +3+3；牌库 23 张 ⇒ 加 2 张）；
  ④ 计数为 0 ⇒ 零改动；缺目标／阵营不符／来源缺失 ⇒ 拒绝且零改动。

跑：python -X utf8 tools/sim/test_sim_scaling_batch.py
"""
import pathlib
import sys
import unittest

_HERE = pathlib.Path(__file__).resolve().parent
if (_HERE / 'effect_lang.py').exists():
    _TOOLS_SIM = _HERE                      # 落盘后本文件在 tools/sim/
else:
    _TOOLS_SIM = _HERE.parent / 'tools' / 'sim'
sys.path.insert(0, str(_TOOLS_SIM))


from actions import Actions  # noqa: E402
from triggers import RuleRegistry  # noqa: E402
from effect_lang import compile_all, compile_effect  # noqa: E402
from facts import CardFacts  # noqa: E402
from scenario import build_state  # noqa: E402

# 本层 9 个模板（"不相交"的断言靠它）
MY_TEMPLATES = (
    'damage_by_counted_source', 'aoe_zone_damage_by_zone_count',
    'buff_chosen_by_per_count', 'aoe_buff_by_distinct_types',
    'buff_chosen_by_distinct_types', 'buff_target_by_lane_distinct_types',
    'attack_set_equal_defense_any', 'defense_then_attack_set_equal_defense',
    'add_named_to_deck_per_count',
)

# 本批承接的 14 张真实卡 → 模板名
CARDS = {
    'shark_mk_iii': 'damage_by_counted_source',
    'defend_in_depth': 'damage_by_counted_source',
    'joint_operation': 'damage_by_counted_source',
    'pound': 'damage_by_counted_source',
    'stars_stripes': 'aoe_zone_damage_by_zone_count',
    'unity_is_strength': 'buff_chosen_by_per_count',
    'counter_offensive': 'buff_chosen_by_per_count',
    'field_recon': 'buff_chosen_by_per_count',
    'focused_attack': 'aoe_buff_by_distinct_types',
    'combined_arms': 'buff_chosen_by_distinct_types',
    'henschel_hs_126': 'buff_target_by_lane_distinct_types',
    'naval_support': 'attack_set_equal_defense_any',
    'tiger_moth': 'defense_then_attack_set_equal_defense',
    '4th_alpini_regiment': 'add_named_to_deck_per_count',
}

# 明确拒绝：计数依据/落点说不清 ⇒ 本层 9 个模板一个都不许命中
REFUSED_CARDS = (
    '132nd_omsk',              # "对战词条数不小于 2"：词条集合与口径未登记
    'monastyr',                # 同上（对战词条数不大于 1）
    '7th_scottish_borderers',  # "每溢出 1 情报"：情报溢出量账本不存在
    '133rd_ironman',           # "此前每有一回合在前线"：逐回合位置账本不存在
    '48th_armored_infantry',   # "每有 1 个相邻单位"：位置计数＋被动减伤
    'm6',                      # 计数可判，但消费点是被动总部减伤（本层无写入口）
    'sdf',                     # 静态光环的"值＝计数"需扩 auras 契约
    'red_bull',                # 回合开始派发点未把该模板当自指事件接线
    'cannone_da_47',           # 两个计数的比较守卫未建模
    'katyusha',                # 0-1 随机区间：Rng 无区间 API
    'convoy_attack',           # 0-2 随机区间
    '158th_bushmasters',       # "修复数值"：事件量
    'sustained_pressure',      # "本回合单位行动花费"：回合累计量
    'uprising',                # "本局对战此前被消灭的波兰单位数"：历史账本
    'the_tide_turns',          # "洗入的海军牌数"：同句洗牌量
    'sabae_regiment',          # 触发是洗切事件且随机分配
    'flight_to_oblivion',      # 需要先移除卡组顶再读其攻击力
    'act_on_the_intel',        # "敌方明牌数"未建模
    'bypass',                  # "前线所有友方德国坦克花费之和"：花费=cost 还是 operation_cost 无据
    '15th_engineers',          # 两句子效果＋"同等攻击力"的先行词是本句计数量
    '1st_florida',             # 亡计＋随机目标＋"等同于本单位攻击力"
    'retribution_c',           # 随机分配落点未建模
    'spearhead',               # 相邻单位口径未建模
    'mass_deployment',         # "总花费等同于指挥点槽数"：组合求和
    'seaborne_invasion',       # "攻击力之和为 6"的组合挑选
    'overrun',                 # "本回合，陆军攻击时…"＝战斗层被动
    'panther_a_zimmerit',      # "本局对战本单位行动次数"：逐卡账本
    'mountain_offensive',      # 按花费 1/2/3 各挑 1 个：组合挑选
    'home_defense',            # 花费条件句＋具名加入
)

# 口径不清的**写法**（合成反例）：本层 9 个模板一个都不许命中
REFUSED_TEXTS = (
    '对 1 个敌方目标造成等同于敌方明牌数量的伤害。',        # 未登记计数来源
    '对 1 个单位造成等同于其花费的伤害。',                  # "其花费"没有先行词
    '对 1 个单位造成等同于友方单位类型数 ×2 的伤害。',        # 只允许 +N 修正，不认 ×
    '对 1 个单位造成等同于友方单位类型数的伤害，抽 1 张牌。',  # 多子句（整句锚定）
    '对敌方支援阵线所有单位造成 2 点伤害。',                # 固定数值（aoe_damage_zone 的地盘）
    '每有 1 个对战词条数不小于 2 的友方单位，获得一次 +1+1。',  # 计数词口径不清
    '每有 1 个受伤单位，使 1 个步兵或坦克获得一次 +2+1，然后抽 1 张牌。',
    '使 1 个单位的攻击力等同于其防御力，然后抽 1 张牌。',
    '使 1 个友方单位获得 +1 防御力，使其攻击力等同于其防御力，然后抽 1 张牌。',
    '每有 1 个友方步兵，使 1 个友方步兵具有 +1 攻击力。',     # 光环形态，不是"获得一次"
    '友方卡组每有 10 张牌，将 1 张“第 4 山地团”加入手牌。',    # 落点是手牌不是卡组
)

# 既有层的地盘：必须仍然由既有模板命中（本层不许抢）
EXISTING_TURF = (
    ('mass_attack', 'damage_counted_value'),
    ('brute_force', 'damage_counted_value'),
    ('macchi_c_200', 'self_buff_scaled'),
)


class CompileTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def test_real_cards_compile_to_this_layer(self):
        for card_id, template in CARDS.items():
            with self.subTest(card_id=card_id):
                entry = self.facts.get(card_id)
                compiled = compile_effect(entry['effect'].strip(), entry['type'])
                self.assertIsNotNone(compiled, entry['effect'])
                self.assertEqual(compiled['name'], template, entry['effect'])

    def test_existing_layers_keep_their_cards(self):
        for card_id, template in EXISTING_TURF:
            with self.subTest(card_id=card_id):
                entry = self.facts.get(card_id)
                compiled = compile_effect(entry['effect'].strip(), entry['type'])
                self.assertIsNotNone(compiled, entry['effect'])
                self.assertEqual(compiled['name'], template, entry['effect'])
                names = [item['name'] for item in compile_all(entry['effect'].strip())]
                for mine in MY_TEMPLATES:
                    self.assertNotIn(mine, names, '%s 被本层重复命中' % card_id)

    def test_friendly_wording_stays_with_historical_template(self):
        text = '使 1 个友方单位的攻击力等同于其防御力。'
        compiled = compile_effect(text, 'order')
        self.assertIsNotNone(compiled)
        self.assertEqual(compiled['name'], 'set_attack_equal_defense')

    def test_refused_cards_never_hit_this_layer(self):
        for card_id in REFUSED_CARDS:
            with self.subTest(card_id=card_id):
                entry = self.facts.get(card_id)
                names = [item['name'] for item in compile_all(entry['effect'])]
                overlap = sorted(set(names) & set(MY_TEMPLATES))
                self.assertEqual(overlap, [], '%s 不该命中本层：%s' % (card_id, entry['effect']))

    def test_unclear_wording_is_refused(self):
        for text in REFUSED_TEXTS:
            with self.subTest(text=text):
                names = [item['name'] for item in compile_all(text)]
                overlap = sorted(set(names) & set(MY_TEMPLATES))
                self.assertEqual(overlap, [], text)

    def test_priority_never_shadows_the_counted_value_layer(self):
        for card_id in ('mass_attack', 'brute_force'):
            entry = self.facts.get(card_id)
            names = [item['name'] for item in compile_all(entry['effect'].strip())]
            self.assertIn('damage_counted_value', names)
            self.assertNotIn('damage_by_counted_source', names, card_id)


class RunTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _arena(self, spec, hq_defense=20):
        gs = build_state(self.facts, spec, hq_defense=hq_defense)
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def _compiled(self, card_id):
        entry = self.facts.get(card_id)
        compiled = compile_effect(entry['effect'].strip(), entry['type'])
        self.assertIsNotNone(compiled, entry['effect'])
        return compiled

    def _by_card(self, gs, side='self'):
        return {inst.card_id: inst for inst in gs.players[side].units_on_board()}

    # ── damage_by_counted_source ───────────────────────────────────────────
    def test_shark_counts_other_friendly_air_and_excludes_itself(self):
        gs, actions = self._arena({'self': {'cp': 20, 'support': ['shark_mk_iii', 'f4f4_wildcat',
                                                                  'a6m221_zero']},
                                   'opp': {'cp': 20, 'support': ['17_pounder']}})
        plan = self._compiled('shark_mk_iii')
        source = self._by_card(gs)['shark_mk_iii']
        target = self._by_card(gs, 'opp')['17_pounder']
        target.defense_delta += 10
        result = plan['run'](actions, 'self', target=target, source=source)
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['count'], 2, '场上友方空军＝自己＋2 架 ⇒ 其他＝2')
        self.assertEqual(result['damage_requested'], 2)
        self.assertEqual(target.damage, 2)

    def test_shark_refuses_without_source_instance(self):
        gs, actions = self._arena({'self': {'cp': 20, 'support': ['shark_mk_iii', 'f4f4_wildcat']},
                                   'opp': {'cp': 20, 'support': ['17_pounder']}})
        plan = self._compiled('shark_mk_iii')
        target = self._by_card(gs, 'opp')['17_pounder']
        result = plan['run'](actions, 'self', target=target)      # 没传 source ⇒ "其他"无先行词
        self.assertFalse(result['ok'], result)
        self.assertEqual(target.damage, 0)
        self.assertEqual(actions.mutations, [])

    def test_shark_refuses_wrong_side_target(self):
        gs, actions = self._arena({'self': {'cp': 20, 'support': ['shark_mk_iii']},
                                   'opp': {'cp': 20, 'support': ['17_pounder']}})
        plan = self._compiled('shark_mk_iii')
        source = self._by_card(gs)['shark_mk_iii']
        result = plan['run'](actions, 'self', target=source, source=source)
        self.assertFalse(result['ok'], result)
        self.assertEqual(source.damage, 0)

    def test_defend_in_depth_counts_opponent_hand(self):
        gs, actions = self._arena({'self': {'cp': 20, 'support': ['18_infantry_regiment']},
                                   'opp': {'cp': 20, 'support': ['17_pounder'],
                                           'hand': ['light_infantry', '16th_rifles',
                                                    '102nd_rifles']}})
        plan = self._compiled('defend_in_depth')
        target = self._by_card(gs, 'opp')['17_pounder']
        target.defense_delta += 10
        result = plan['run'](actions, 'self', target=target)
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['count'], 3)
        self.assertEqual(target.damage, 3)

    def test_defend_in_depth_zero_hand_is_a_no_op(self):
        gs, actions = self._arena({'self': {'cp': 20, 'support': ['18_infantry_regiment']},
                                   'opp': {'cp': 20, 'support': ['17_pounder']}})
        plan = self._compiled('defend_in_depth')
        target = self._by_card(gs, 'opp')['17_pounder']
        result = plan['run'](actions, 'self', target=target)
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['count'], 0)
        self.assertEqual(target.damage, 0)
        self.assertEqual(actions.mutations, [])

    def test_joint_operation_counts_distinct_types_plus_one(self):
        gs, actions = self._arena({'self': {'cp': 20, 'support': ['18_infantry_regiment',
                                                                  'm10_wolverine', 'tiger_moth']},
                                   'opp': {'cp': 20, 'support': ['17_pounder']}})
        plan = self._compiled('joint_operation')
        target = self._by_card(gs, 'opp')['17_pounder']
        target.defense_delta += 10
        result = plan['run'](actions, 'self', target=target)
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['count'], 3)             # 步兵／坦克／轰炸机
        self.assertEqual(result['modifier'], 1)
        self.assertEqual(target.damage, 4)

    def test_type_count_matches_the_historical_damage_scaled_reading(self):
        """同一盘面下"友方单位类型数"与历史 damage_scaled 的读数必须相等（单一口径）。"""
        spec = {'self': {'cp': 20, 'support': ['18_infantry_regiment', 'm10_wolverine',
                                               'tiger_moth']},
                'opp': {'cp': 20}}
        gs, actions = self._arena(spec)
        historical = compile_effect('对敌方总部造成等同于友方单位类型数的伤害。', 'order')
        self.assertIsNotNone(historical)
        self.assertEqual(historical['name'], 'damage_scaled')
        before = gs.players['opp'].hq
        historical['run'](actions, 'self')
        dealt = before - gs.players['opp'].hq

        gs2, actions2 = self._arena({'self': spec['self'],
                                     'opp': {'cp': 20, 'support': ['17_pounder']}})
        plan = self._compiled('joint_operation')
        victim = self._by_card(gs2, 'opp')['17_pounder']
        victim.defense_delta += 10
        result = plan['run'](actions2, 'self', target=victim)
        self.assertTrue(result['ok'], result)
        self.assertEqual(dealt, result['count'],
                         '历史 damage_scaled 打出的总部伤害＝本层读到的类型去重数')
        self.assertEqual(dealt, 3)

    def test_pound_sums_friendly_air_attack(self):
        gs, actions = self._arena({'self': {'cp': 20, 'support': ['f4f4_wildcat', 'a6m221_zero',
                                                                  '18_infantry_regiment']},
                                   'opp': {'cp': 20, 'support': ['m10_wolverine']}})
        plan = self._compiled('pound')
        target = self._by_card(gs, 'opp')['m10_wolverine']
        target.defense_delta += 10
        result = plan['run'](actions, 'self', target=target)
        self.assertTrue(result['ok'], result)
        expected = sum(i.current_stats(self.facts, gs)['attack']
                       for i in gs.players['self'].units_on_board()
                       if self.facts.get(i.card_id)['type'] in ('fighter', 'bomber'))
        self.assertEqual(result['count'], expected)
        self.assertEqual(result['count'], 6)             # 2 + 4
        self.assertEqual(target.damage, 6)

    def test_pound_refuses_non_army_target(self):
        gs, actions = self._arena({'self': {'cp': 20, 'support': ['f4f4_wildcat']},
                                   'opp': {'cp': 20, 'support': ['a6m221_zero']}})
        plan = self._compiled('pound')
        target = self._by_card(gs, 'opp')['a6m221_zero']      # 战斗机不是"陆军"
        target.defense_delta += 10
        result = plan['run'](actions, 'self', target=target)
        self.assertFalse(result['ok'], result)
        self.assertEqual(target.damage, 0)

    # ── aoe_zone_damage_by_zone_count ──────────────────────────────────────
    def test_stars_stripes_damages_support_by_its_own_size(self):
        gs, actions = self._arena({'self': {'cp': 20},
                                   'opp': {'cp': 20, 'support': ['17_pounder', 'm10_wolverine'],
                                           'frontline': ['18_infantry_regiment']}})
        plan = self._compiled('stars_stripes')
        support = [inst for inst in gs.players['opp'].lane('support') if inst is not None]
        frontline = gs.players['opp'].lane('frontline')[0]
        for inst in support + [frontline]:
            inst.defense_delta += 10
        result = plan['run'](actions, 'self')
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['count'], 2)
        for inst in support:
            self.assertEqual(inst.damage, 2)
        self.assertEqual(frontline.damage, 0, '只打该阵线，不波及前线')

    def test_stars_stripes_empty_lane_is_a_no_op(self):
        gs, actions = self._arena({'self': {'cp': 20}, 'opp': {'cp': 20}})
        plan = self._compiled('stars_stripes')
        result = plan['run'](actions, 'self')
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['count'], 0)
        self.assertEqual(result['hits'], [])
        self.assertEqual(actions.mutations, [])

    # ── buff_chosen_by_per_count ───────────────────────────────────────────
    def test_unity_is_strength_two_infantry_means_plus_two_two(self):
        gs, actions = self._arena({'self': {'cp': 20, 'support': ['18_infantry_regiment',
                                                                  '109th_combat_engineers',
                                                                  'm10_wolverine']},
                                   'opp': {'cp': 20}})
        plan = self._compiled('unity_is_strength')
        target = self._by_card(gs)['18_infantry_regiment']
        result = plan['run'](actions, 'self', target=target)
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['times'], 2, '含目标自身（牌文无"其他"）')
        self.assertEqual((target.attack_delta, target.defense_delta), (2, 2))
        tank = self._by_card(gs)['m10_wolverine']
        self.assertEqual((tank.attack_delta, tank.defense_delta), (0, 0))

    def test_unity_is_strength_refuses_non_infantry_target(self):
        # 合法目标必是友方步兵 ⇒ 它自己一定被计入，"计数 0"对这张牌不可达；
        # 因此零改动的反例只能是"目标不满足过滤词"（拒绝优先）。
        gs, actions = self._arena({'self': {'cp': 20, 'support': ['m10_wolverine',
                                                                  '18_infantry_regiment']},
                                   'opp': {'cp': 20}})
        plan = self._compiled('unity_is_strength')
        tank = self._by_card(gs)['m10_wolverine']
        result = plan['run'](actions, 'self', target=tank)
        self.assertFalse(result['ok'], result)
        self.assertEqual((tank.attack_delta, tank.defense_delta), (0, 0))
        self.assertEqual(actions.mutations, [])
        # 换成合法目标（友方步兵）：计数 ≥ 1，且真的写回面板
        infantry = self._by_card(gs)['18_infantry_regiment']
        result = plan['run'](actions, 'self', target=infantry)
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['times'], 1)

    def test_unity_is_strength_refuses_wrong_side_target(self):
        gs, actions = self._arena({'self': {'cp': 20, 'support': ['18_infantry_regiment']},
                                   'opp': {'cp': 20, 'support': ['18_infantry_regiment']}})
        plan = self._compiled('unity_is_strength')
        enemy = self._by_card(gs, 'opp')['18_infantry_regiment']
        result = plan['run'](actions, 'self', target=enemy)
        self.assertFalse(result['ok'], result)
        self.assertEqual((enemy.attack_delta, enemy.defense_delta), (0, 0))

    def test_counter_offensive_counts_damaged_units_on_both_sides(self):
        gs, actions = self._arena({'self': {'cp': 20, 'support': ['m10_wolverine',
                                                                  '18_infantry_regiment']},
                                   'opp': {'cp': 20, 'support': ['17_pounder']}})
        self._by_card(gs)['18_infantry_regiment'].damage = 1
        self._by_card(gs, 'opp')['17_pounder'].damage = 1
        plan = self._compiled('counter_offensive')
        target = self._by_card(gs)['m10_wolverine']
        result = plan['run'](actions, 'self', target=target)
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['times'], 2, '无阵营词＝双方（沿用既有口径）')
        self.assertEqual((target.attack_delta, target.defense_delta), (4, 2))

    def test_counter_offensive_undamaged_board_is_a_no_op(self):
        gs, actions = self._arena({'self': {'cp': 20, 'support': ['m10_wolverine']},
                                   'opp': {'cp': 20, 'support': ['17_pounder']}})
        plan = self._compiled('counter_offensive')
        target = self._by_card(gs)['m10_wolverine']
        result = plan['run'](actions, 'self', target=target)
        self.assertEqual(result['times'], 0)
        self.assertEqual((target.attack_delta, target.defense_delta), (0, 0))

    def test_field_recon_counts_friendly_covert(self):
        gs, actions = self._arena({'self': {'cp': 20, 'support': ['kawanishi_e7k', 'grumman_goose',
                                                                  '18_infantry_regiment']},
                                   'opp': {'cp': 20}})
        plan = self._compiled('field_recon')
        target = self._by_card(gs)['18_infantry_regiment']
        result = plan['run'](actions, 'self', target=target)
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['times'], 2, '隐蔽（covert）＝2 个')
        self.assertEqual((target.attack_delta, target.defense_delta), (4, 4))

    def test_field_recon_zero_covert_is_a_no_op(self):
        gs, actions = self._arena({'self': {'cp': 20, 'support': ['18_infantry_regiment']},
                                   'opp': {'cp': 20}})
        plan = self._compiled('field_recon')
        target = self._by_card(gs)['18_infantry_regiment']
        result = plan['run'](actions, 'self', target=target)
        self.assertEqual(result['times'], 0)
        self.assertEqual((target.attack_delta, target.defense_delta), (0, 0))

    def test_targeted_templates_need_a_player_target(self):
        gs, actions = self._arena({'self': {'cp': 20, 'support': ['18_infantry_regiment']},
                                   'opp': {'cp': 20}})
        for card_id in ('unity_is_strength', 'counter_offensive', 'field_recon',
                        'combined_arms', 'henschel_hs_126', 'naval_support', 'tiger_moth'):
            with self.subTest(card_id=card_id):
                plan = self._compiled(card_id)
                result = plan['run'](actions, 'self')
                self.assertFalse(result['ok'], card_id)
                self.assertEqual(actions.mutations, [])

    # ── aoe_buff_by_distinct_types / buff_chosen_by_distinct_types ─────────
    def test_focused_attack_buffs_infantry_and_tank_by_distinct_types(self):
        gs, actions = self._arena({'self': {'cp': 20, 'support': ['18_infantry_regiment',
                                                                  'm10_wolverine', 'tiger_moth']},
                                   'opp': {'cp': 20}})
        plan = self._compiled('focused_attack')
        result = plan['run'](actions, 'self')
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['count'], 3)             # 步兵／坦克／轰炸机
        for card_id in ('18_infantry_regiment', 'm10_wolverine'):
            inst = self._by_card(gs)[card_id]
            self.assertEqual((inst.attack_delta, inst.defense_delta), (3, 3), card_id)
        bomber = self._by_card(gs)['tiger_moth']
        self.assertEqual((bomber.attack_delta, bomber.defense_delta), (0, 0), '轰炸机不在范围内')

    def test_combined_arms_buffs_chosen_tank_by_distinct_types(self):
        gs, actions = self._arena({'self': {'cp': 20, 'support': ['18_infantry_regiment',
                                                                  'm10_wolverine', 'tiger_moth']},
                                   'opp': {'cp': 20}})
        plan = self._compiled('combined_arms')
        target = self._by_card(gs)['m10_wolverine']
        result = plan['run'](actions, 'self', target=target)
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['count'], 3)
        self.assertEqual((target.attack_delta, target.defense_delta), (3, 3))

    def test_combined_arms_refuses_non_tank_target(self):
        gs, actions = self._arena({'self': {'cp': 20, 'support': ['18_infantry_regiment']},
                                   'opp': {'cp': 20}})
        plan = self._compiled('combined_arms')
        target = self._by_card(gs)['18_infantry_regiment']
        result = plan['run'](actions, 'self', target=target)
        self.assertFalse(result['ok'], result)
        self.assertEqual((target.attack_delta, target.defense_delta), (0, 0))

    # ── buff_target_by_lane_distinct_types ─────────────────────────────────
    def test_henschel_counts_non_tank_types_in_the_same_lane(self):
        gs, actions = self._arena({'self': {'cp': 20, 'support': ['m10_wolverine',
                                                                  '18_infantry_regiment'],
                                            'frontline': ['tiger_moth']},
                                   'opp': {'cp': 20}})
        plan = self._compiled('henschel_hs_126')
        target = self._by_card(gs)['m10_wolverine']
        result = plan['run'](actions, 'self', target=target)
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['count'], 1, '支援阵线里的非坦克类型只有步兵（前线的轰炸机不算）')
        self.assertEqual(result['types'], ['infantry'])
        self.assertEqual((target.attack_delta, target.defense_delta), (1, 1))

    def test_henschel_zero_non_tank_types_is_a_no_op(self):
        gs, actions = self._arena({'self': {'cp': 20, 'support': ['m10_wolverine']},
                                   'opp': {'cp': 20}})
        plan = self._compiled('henschel_hs_126')
        target = self._by_card(gs)['m10_wolverine']
        result = plan['run'](actions, 'self', target=target)
        self.assertEqual(result['count'], 0)
        self.assertEqual((target.attack_delta, target.defense_delta), (0, 0))

    # ── attack_set_equal_defense_any / defense_then_attack_set_equal_defense ─
    def test_naval_support_sets_attack_to_defense_for_any_unit(self):
        gs, actions = self._arena({'self': {'cp': 20, 'support': ['16th_rifles']}, 'opp': {'cp': 20}})
        plan = self._compiled('naval_support')
        target = self._by_card(gs)['16th_rifles']          # 0/1 ⇒ 攻击力变 1
        result = plan['run'](actions, 'self', target=target)
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['attack'], 1)
        self.assertEqual(target.current_stats(self.facts, gs)['attack'], 1)

    def test_tiger_moth_adds_defense_before_reading_it(self):
        gs, actions = self._arena({'self': {'cp': 20, 'support': ['16th_rifles']}, 'opp': {'cp': 20}})
        plan = self._compiled('tiger_moth')
        target = self._by_card(gs)['16th_rifles']          # 0/1 ⇒ +1 防御后攻击力＝2
        result = plan['run'](actions, 'self', target=target)
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['defense'], 1)
        self.assertEqual(result['attack'], 2, '读的是**加过 +1 之后**的当前防御力')
        stats = target.current_stats(self.facts, gs)
        self.assertEqual((stats['attack'], stats['defense']), (2, 2))

    def test_tiger_moth_refuses_enemy_target(self):
        gs, actions = self._arena({'self': {'cp': 20}, 'opp': {'cp': 20, 'support': ['16th_rifles']}})
        plan = self._compiled('tiger_moth')
        target = self._by_card(gs, 'opp')['16th_rifles']
        result = plan['run'](actions, 'self', target=target)
        self.assertFalse(result['ok'], result)
        self.assertEqual((target.attack_delta, target.defense_delta), (0, 0))

    # ── add_named_to_deck_per_count ────────────────────────────────────────
    def test_fourth_alpini_adds_one_copy_per_ten_deck_cards(self):
        gs, actions = self._arena({'self': {'cp': 20, 'deck': ['light_infantry'] * 23},
                                   'opp': {'cp': 20}})
        plan = self._compiled('4th_alpini_regiment')
        self.assertEqual(len(gs.players['self'].deck), 23)
        result = plan['run'](actions, 'self')
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['count'], 2, '23 // 10 = 2')
        self.assertEqual(len(gs.players['self'].deck), 25)
        for inst in gs.players['self'].deck[-2:]:
            self.assertEqual(inst.card_id, '4th_alpini_regiment')
            self.assertEqual(inst.zone, 'deck')

    def test_fourth_alpini_small_deck_is_a_no_op(self):
        gs, actions = self._arena({'self': {'cp': 20, 'deck': ['light_infantry'] * 9},
                                   'opp': {'cp': 20}})
        plan = self._compiled('4th_alpini_regiment')
        result = plan['run'](actions, 'self')
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['count'], 0)
        self.assertEqual(len(gs.players['self'].deck), 9)
        self.assertEqual(actions.mutations, [])


if __name__ == '__main__':
    unittest.main(verbosity=2)
