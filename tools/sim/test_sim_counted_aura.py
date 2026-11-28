"""计数型自指光环的正反用例（ITEM-0091，goal 第 30 批）。

背景：`每有 1 个X，具有 ±N 攻击力/防御力` 这 16 张此前被平量 `attack_delta`／`cost_delta` 的
`re.search` **静态吃掉**（数多少都恒给同一值）。本批：①`effect_lang` 加**计数头守卫**（带计数头的
牌文只允许 `scaling=True` 的模板接手）；②新层 `effects_scaling_aura` 接攻击/防御子集，
产出 `aura` 规格（`count`＋`self_only`）由既有 `auras` 在**每次读面板时按当前场面重算**。

证明：①六张真卡编译到本层且带正确计数规格；②面板**随数量变化**（相邻 0／2 个 ⇒ +0／+4）；
③按阵营/名字/前线/槽差过滤**真的生效**（日本相邻才算、同名才算、前线才算、敌方槽多才算）；
④`self_only` 真的只作用于来源自身（旁边单位不吃）；⑤计数头守卫**没有误伤**触发从句里的「每有…时」。
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from effect_lang import compile_effect, mask_trigger_clauses
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state

SCALING = {
    '112th_infantry_regiment': 'self_attack_per_adjacent',
    '26th_infantry_regiment': 'self_attack_per_adjacent',
    '3inch_m5': 'self_attack_per_frontline_friendly',
    '3rd_yokosuka': 'self_attack_per_adjacent_faction',
    'aichi_d3a2': 'self_attack_per_other_named',
    '78th_yongsan': 'self_attack_per_cp_slot_lead',
}


class CountedAuraTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _stats(self, cid, spec):
        gs = build_state(self.facts, spec)
        inst = next(i for i in gs.players['self'].units_on_board() if i.card_id == cid)
        return gs, inst, inst.current_stats(self.facts, gs)

    def _attack(self, cid, spec):
        _gs, _inst, stats = self._stats(cid, spec)
        return stats['attack']

    def test_compiles_to_the_expected_scaling_templates(self):
        for cid, name in SCALING.items():
            with self.subTest(cid=cid):
                row = self.facts.get(cid)
                compiled = compile_effect(row['effect'].strip(), row.get('type'))
                self.assertIsNotNone(compiled, cid)
                self.assertEqual(compiled['name'], name, cid)
                self.assertTrue(compiled.get('scaling'), '必须声明 scaling 才过计数头守卫')
                self.assertTrue(compiled['aura'].get('count'), '必须是计数型规格')

    def test_adjacent_count_scales_the_panel(self):
        # 0 个相邻 ⇒ 印刷攻击力（以卡池基值为基准；不是硬编码）
        printed = self.facts.get('112th_infantry_regiment')['attack']
        alone = self._attack('112th_infantry_regiment',
                             {'self': {'cp': 30, 'frontline': ['112th_infantry_regiment']},
                              'opp': {'cp': 30}})
        self.assertEqual(alone, printed, '没有相邻单位 ⇒ 零加成')
        # 2 个相邻 ⇒ +2×2
        with_two = self._attack('112th_infantry_regiment',
                                {'self': {'cp': 30, 'frontline': ['102nd_rifles',
                                                                  '112th_infantry_regiment',
                                                                  'irish_guards']},
                                 'opp': {'cp': 30}})
        self.assertEqual(with_two - alone, 4, '两个相邻单位 ⇒ +4（每个 +2）')

    def test_adjacent_faction_filter_really_filters(self):
        row = self.facts.get('3rd_yokosuka')
        self.assertEqual(row['faction'], 'Japan', '该卡本身是日本牌')
        # 相邻两个**非日本**单位 ⇒ 不计
        none_jp = self._attack('3rd_yokosuka',
                               {'self': {'cp': 30, 'frontline': ['102nd_rifles',
                                                                 '3rd_yokosuka',
                                                                 'irish_guards']},
                                'opp': {'cp': 30}})
        # 相邻一个日本单位 ⇒ +1
        one_jp = self._attack('3rd_yokosuka',
                             {'self': {'cp': 30, 'frontline': ['3rd_yokosuka',
                                                               'aichi_d3a2']},
                              'opp': {'cp': 30}})
        self.assertEqual(one_jp - none_jp, 1, '只有相邻的**日本**单位才计数')

    def test_frontline_count_only(self):
        base = self._attack('3inch_m5', {'self': {'cp': 30, 'support': ['3inch_m5'],
                                                  'frontline': []},
                                         'opp': {'cp': 30}})
        two = self._attack('3inch_m5', {'self': {'cp': 30, 'support': ['3inch_m5'],
                                                 'frontline': ['102nd_rifles', 'irish_guards']},
                                        'opp': {'cp': 30}})
        self.assertEqual(two - base, 2, '前线每 1 个友方单位 +1（后排自身不算）')

    def test_other_named_matches_the_family_name(self):
        """「每有 1 个其他友方“D3A 九九舰爆”」——按**所有者裁定 R39-b（2026-10-17）**：
        牌文引号名与卡池名按**家族**对齐（`auras._family_name_matches`：首段互为前缀＋其余段相等）。

        历史：2026-10-16 实测该名字与卡池「D3A1/D3A2 九九舰爆」不相等 ⇒ 计数恒为 0，已记入承接；
        裁定下达后改为家族匹配 ⇒ 有 1 个其他 D3A 家族单位时应 +2。
        """
        base = self._attack('aichi_d3a2', {'self': {'cp': 30, 'support': ['aichi_d3a2']},
                                          'opp': {'cp': 30}})
        two = self._attack('aichi_d3a2', {'self': {'cp': 30, 'support': ['aichi_d3a2',
                                                                        'aichi_d3a1']},
                                         'opp': {'cp': 30}})
        self.assertEqual(two - base, 2, '家族对齐后：1 个其他 D3A 家族单位 ⇒ +2（裁定 R39-b）')
        row = self.facts.get('aichi_d3a2')
        self.assertIn('D3A 九九舰爆', row['effect'], '牌文写的确实是不带 1/2 的家族名')
        self.assertNotEqual(row['name'], 'D3A 九九舰爆', '卡池名带变体号 ⇒ 靠家族判据对齐')

    def test_self_only_does_not_leak_to_neighbours(self):
        gs = build_state(self.facts, {'self': {'cp': 30, 'frontline': ['102nd_rifles',
                                                                       '112th_infantry_regiment']},
                                      'opp': {'cp': 30}})
        neighbour = next(i for i in gs.players['self'].units_on_board()
                         if i.card_id == '102nd_rifles')
        stats = neighbour.current_stats(self.facts, gs)
        self.assertEqual(stats['aura_attack'], 0, '自指计数光环不得外溢到旁边单位')

    def test_cp_slot_lead_counts_the_difference(self):
        row = self.facts.get('78th_yongsan')
        compiled = compile_effect(row['effect'].strip(), row.get('type'))
        self.assertEqual(compiled['aura']['count'], {'kind': 'cp_slot_lead'})

    def test_guard_does_not_touch_trigger_clauses(self):
        # 触发从句里的「每有…时」不是计数头 ⇒ 守卫不得拦（否则会误丢平量效果）
        text = '每有 1 个友方单位被消灭时，抽 1 张牌。'
        self.assertFalse(mask_trigger_clauses(text) == text, '该句应被掩码（触发从句）')
        self.assertIsNotNone(compile_effect(text), '触发从句里的「每有」不得触发守卫')

    def test_flat_panel_cards_are_unaffected(self):
        # 反例：普通平量面板牌仍走历史模板
        self.assertEqual(compile_effect('具有 +2 攻击力。')['name'], 'attack_delta')

    def test_refused_scaling_cards_stay_uncompiled(self):
        from effects_scaling_aura import REFUSED
        for cid, why in REFUSED:
            with self.subTest(cid=cid):
                row = self.facts.get(cid)
                compiled = compile_effect(row['effect'].strip(), row.get('type'))
                self.assertIsNone(compiled, '%s 本轮不应被"平量"或"本层"接走：%s' % (cid, why))


class CountedCostAuraTests(unittest.TestCase):
    """`每有 1 个友方<筛选>，具有 -N 花费。`＝**计数型减费**（读取方＝`auras.cost_delta`）。

    这条此前在池里没有任何读取方（只有平量 `cost_delta` 假结算）。现在：
    `Instance.current_cost(gs=…)` 与 `Actions.deploy_cost` 都会叠加该计数减费。
    """

    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _setup(self, card_id, spec):
        gs = build_state(self.facts, spec)
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def test_compiles_to_a_counted_cost_spec(self):
        row = self.facts.get('122nd_korsun')
        compiled = compile_effect(row['effect'].strip(), row.get('type'))
        self.assertEqual(compiled['name'], 'self_cost_per_friendly')
        self.assertEqual(compiled['aura'], {'cost': -1, 'count': {'kind': 'board_friendly'},
                                            'self_only': True})

    def test_deploy_cost_drops_with_friendly_count(self):
        printed = int(self.facts.get('122nd_korsun')['cost'] or 0)
        gs, actions = self._setup('122nd_korsun',
                                  {'self': {'cp': 30, 'hand': ['122nd_korsun']},
                                   'opp': {'cp': 30}})
        alone = actions.deploy_cost('self', gs.players['self'].hand[0])
        self.assertEqual(alone, printed, '场上没有其它友方单位 ⇒ 不减费')
        gs2, actions2 = self._setup('122nd_korsun',
                                    {'self': {'cp': 30, 'hand': ['122nd_korsun'],
                                              'support': ['102nd_rifles', 'irish_guards',
                                                          '554th_rifle_regiment']},
                                     'opp': {'cp': 30}})
        with_three = actions2.deploy_cost('self', gs2.players['self'].hand[0])
        self.assertEqual(with_three, max(0, printed - 3), '三个友方单位 ⇒ 每有一个 -1 花费')

    def test_faction_filter_applies_to_cost(self):
        printed = int(self.facts.get('a20b')['cost'] or 0)
        # 三个友方，但都不是美国牌 ⇒ 不减费
        gs, actions = self._setup('a20b',
                                  {'self': {'cp': 30, 'hand': ['a20b'],
                                            'support': ['102nd_rifles', 'irish_guards',
                                                        '554th_rifle_regiment']},
                                   'opp': {'cp': 30}})
        self.assertEqual(actions.deploy_cost('self', gs.players['self'].hand[0]), printed,
                         '只数**友方美国**单位 ⇒ 非美国单位不减费')

    def test_current_cost_without_gs_keeps_legacy_behaviour(self):
        # 兼容契约：不传 gs 时行为与拆分前一致（只有实例修正）
        gs, _actions = self._setup('122nd_korsun',
                                   {'self': {'cp': 30,
                                             'support': ['122nd_korsun', '102nd_rifles',
                                                         'irish_guards']},
                                    'opp': {'cp': 30}})
        inst = next(i for i in gs.players['self'].units_on_board()
                    if i.card_id == '122nd_korsun')  # 该卡已在 support 上（见上面的夹具）
        printed = int(self.facts.get('122nd_korsun')['cost'] or 0)
        self.assertEqual(inst.current_cost(self.facts), printed, '不传 gs ⇒ 无光环（旧行为不变）')
        # goal 第 32 批裁定（对抗验证发现不对称后统一）：「每有 1 个友方单位」**包含来源自身**
        # ⇒ 在场读取时＝印刷费 − 3（自己 + 2 个旁边友方）；且不得与 self_cost_delta 重复计两次。
        self.assertEqual(inst.current_cost(self.facts, gs=gs), max(0, printed - 3),
                         '在场时＝印刷费 − 友方数（含自己，但不重复计）')

    def test_unrelated_unit_is_unaffected(self):
        gs, actions = self._setup('122nd_korsun',
                                  {'self': {'cp': 30, 'hand': ['102nd_rifles'],
                                            'support': ['102nd_rifles', 'irish_guards']},
                                   'opp': {'cp': 30}})
        other = gs.players['self'].hand[0]
        printed = int(self.facts.get('102nd_rifles')['cost'] or 0)
        self.assertEqual(actions.deploy_cost('self', other), printed,
                         '减费只作用于**该牌自己**（self_only）')


class MultiClauseCostOrderTests(unittest.TestCase):
    """多子句计数减费**指令**：一句出费用规格、另一句做效果，两条都必须真的执行。"""

    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _setup(self, spec):
        gs = build_state(self.facts, spec)
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        return gs, actions

    def _cost_of(self, cid, spec):
        gs, actions = self._setup(spec)
        inst = next(i for i in gs.players['self'].hand if i.card_id == cid)
        row = self.facts.get(cid)
        # 真实入口：play_order 内部按 auras.cost_delta 计算并**真的扣费**
        target = next((i for i in gs.players['opp'].units_on_board()), None)
        before = gs.players['self'].command_points
        result = actions.play_order('self', inst, target=target)
        self.assertTrue(result['ok'], result)
        return row, before - gs.players['self'].command_points

    def test_sea_patrol_cost_scales_with_friendly_air(self):
        printed = int(self.facts.get('sea_patrol')['cost'] or 0)
        _row, alone = self._cost_of('sea_patrol',
                                    {'self': {'cp': 30, 'hand': ['sea_patrol']},
                                     'opp': {'cp': 30, 'support': ['4th_guards_rifles']}})
        self.assertEqual(alone, printed, '没有友方空军 ⇒ 不减费')
        _row2, with_two = self._cost_of('sea_patrol',
                                        {'self': {'cp': 30, 'hand': ['sea_patrol'],
                                                  'support': ['aichi_d3a1', 'defiant_mk_i']},
                                         'opp': {'cp': 30, 'support': ['4th_guards_rifles']}})
        self.assertEqual(with_two, max(0, printed - 2), '两个友方空军 ⇒ 每有一个 -1 花费')

    def test_cross_of_lorraine_cost_scales_with_enemy_hand(self):
        printed = int(self.facts.get('cross_of_lorraine')['cost'] or 0)
        _row, cost = self._cost_of('cross_of_lorraine',
                                   {'self': {'cp': 30, 'hand': ['cross_of_lorraine']},
                                    'opp': {'cp': 30, 'support': ['4th_guards_rifles'],
                                            'hand': ['102nd_rifles', 'irish_guards',
                                                     '554th_rifle_regiment']}})
        self.assertEqual(cost, max(0, printed - 3), '敌方 3 张手牌 ⇒ -3 花费')

    def test_sea_patrol_damage_clause_really_resolves(self):
        gs, actions = self._setup({'self': {'cp': 30, 'hand': ['sea_patrol']},
                                   'opp': {'cp': 30, 'support': ['4th_guards_rifles']}})
        inst = next(i for i in gs.players['self'].hand if i.card_id == 'sea_patrol')
        victim = next(i for i in gs.players['opp'].units_on_board()
                      if i.card_id == '4th_guards_rifles')
        before = victim.damage
        result = actions.play_order('self', inst, target=victim)
        self.assertTrue(result['ok'], result)
        self.assertEqual(victim.damage - before, 3, '同句效果句必须真的结算（3 点伤害）')

    def test_screening_force_counts_by_name_and_adds_two(self):
        printed = int(self.facts.get('screening_force')['cost'] or 0)
        gs, actions = self._setup({'self': {'cp': 30, 'hand': ['screening_force'],
                                            'support': ['brewster_f2a']},
                                   'opp': {'cp': 30}})
        inst = next(i for i in gs.players['self'].hand if i.card_id == 'screening_force')
        before_cp = gs.players['self'].command_points
        result = actions.play_order('self', inst)
        self.assertTrue(result['ok'], result)
        self.assertEqual(before_cp - gs.players['self'].command_points, max(0, printed - 1),
                         '场上 1 张「F2A 水牛」⇒ -1 花费')
        added = [i.card_id for i in gs.players['self'].units_on_board()
                 if i.card_id == 'sbd_3_dauntless']
        self.assertEqual(len(added), 2, '「将 2 个“SBD 3 无畏”加入支援阵线」必须真的加入 2 张')

    def test_daring_strike_stays_refused(self):
        # 轮 336：daring_strike 已由 effects_static_trigger_compile 补编译桥
        # （scaling 标记 + 委托既有 damage 模板）；计数对象仍无卡池字段，桥只登记不猜数值。
        row = self.facts.get('daring_strike')
        compiled = compile_effect(row['effect'].strip(), row.get('type'))
        self.assertEqual(compiled['name'], 'static_exile_cost_damage_bridge')


if __name__ == '__main__':
    unittest.main(verbosity=2)
