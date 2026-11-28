"""`effects_scaling_batch2` 的正反用例（ITEM-0091，2026-10-16 族批 2：数值缩放/计数/区间 余量）。

证明：
  ① 6 张真实卡编译到本层 6 个模板（逐卡 pin）＋既有层的地盘一张不抢
     （`enemy_discard`／`aoe_damage_all`／`grant_cp_slot`／`enemy_hand_discard_by_cost`／
      `damage_distribute_random` 仍是它们自己命中）；
  ② 运行期**真的按盘面/账本变化**：账本里 2 个波兰单位 ⇒ 全体各 2 点伤害；
     前线 2 个单位 ⇒ +2 槽＋全体 +2 攻击；攻击力 3 ⇒ 分配总量 3；
     敌手 2 张轰炸机 ⇒ 弃掉的必是轰炸机；
  ③ 计数为 0／池为空 ⇒ 零改动；缺目标／阵营不符／未登记过滤词 ⇒ 拒绝（`None` 或 ok=False）；
  ④ 随机一律走引擎 RNG：**同种子两次重跑逐字相同**，且不同种子能给出不同读数（不是"假随机"）。
  零 skip。

跑：python -X utf8 tools/sim/test_sim_scaling_batch2.py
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
from damage import destroy_unit  # noqa: E402
from effect_lang import compile_all, compile_effect  # noqa: E402
from facts import CardFacts  # noqa: E402
from randomness import Rng  # noqa: E402
from scenario import build_state  # noqa: E402

MY_TEMPLATES = (
    'damage_random_range', 'aoe_damage_all_by_dead_count',
    'damage_distributed_by_target_attack', 'cp_slot_and_attack_by_frontline_count',
    'enemy_hand_discard_by_unit_filter', 'enemy_discard_after_enemy_order',
)

CARDS = {
    'convoy_attack': 'damage_random_range',
    'uprising': 'aoe_damage_all_by_dead_count',
    'retribution_c': 'damage_distributed_by_target_attack',
    '15th_engineers': 'cp_slot_and_attack_by_frontline_count',
    'ki44_tojo': 'enemy_hand_discard_by_unit_filter',
    '169_grenadiers': 'enemy_discard_after_enemy_order',
}

# 既有层的地盘：必须仍由既有模板命中（本层不许抢）
EXISTING_TURF = (
    ('敌方随机弃 1 张牌。', 'enemy_discard'),
    ('对所有单位造成 2 点伤害。', 'aoe_damage_all'),
    ('对所有敌方目标造成 2 点伤害。', 'aoe_damage_all'),
    ('额外获得 1 个指挥点槽。', 'grant_cp_slot'),
)

# 族余量里本层**明确不接**的卡（逐条原因见模块 docstring）；本层 6 个模板一个都不许命中
REFUSED_CARDS = (
    '110_panzergrenadier',     # 攻击方加成：消费点不在 passives 白名单
    '158th_bushmasters',       # repaired 事件不带"修复数值"
    '1st_florida',             # 亡计正文白名单不放行新模板
    '463rd_battalion',         # 攻击时观察者不把攻击者当 source 传入
    '57th_rifles',             # 部署观察者正文形状未建模
    '77th_guards',             # 随机对战词条集合未登记
    'cannone_da_47',           # 条件槽 v1 无"单位数比较"
    'friendly_fire',           # 攻击伤害转移落点口径未建模
    'halifax_b_mk_i',          # 部署观察者正文形状未建模
    'katyusha',                # 攻击时区间伤害：attack_program 正文表未建模
    'mass_deployment',         # 组合求和型随机生成
    'mountain_offensive',      # 组合挑选
    'radar_alert',             # "花费相近"无定义
    'red_bull',                # 回合开始自指正则不含"攻击力翻倍"
    'royal_scots',             # "始终是随机效果的目标"无口径
    'rush_production',         # 本回合限定部署观察者正文（±A±B）
    'sabae_regiment',          # 洗切观察者＋一回合一次
    'seaborne_invasion',       # 组合求和（攻击力之和为 6）
    'sustained_pressure',      # 回合内行动费累计量
    'panther_a_zimmerit',      # 行动次数账本（action_chain 另接）
    'the_tide_turns',          # 需"洗入的海军牌数"
    'tropical_storm',          # 双方主语＋等量抽牌（deck_top 层已拒绝）
    '132nd_omsk',              # 对战词条集合未登记
    'monastyr',                # 同上
    'act_on_the_intel',        # 敌方明牌数（隐藏信息）
    'infiltrate',              # 同上
    'bypass',                  # "1 个总部"无法作为目标传入
    'sdf',                     # 计数型光环需扩 auras 契约
    'u375',                    # 已由 enemy_hand_discard_by_cost 承接
    'synthetic_rubber',        # 被历史 defense_delta 吞掉第二子句（共享文件事项）
)

# 口径不清的**写法**（合成反例）：本层 6 个模板一个都不许命中
REFUSED_TEXTS = (
    '敌方随机弃掉 1 张明牌。',                                    # 未登记过滤词
    '敌方随机弃掉 1 张精英的手牌。',                                # 该层只认裸兵种/阵营词
    '对所有单位造成等同于本局对战此前被消灭的火星单位数的伤害。',          # 未登记阵营
    '对 1 个目标造成 2-1 点伤害。',                                 # 区间下界大于上界
    '对 1 个目标造成 0-2 点治疗。',                                 # 不是伤害
    '对 1 个目标造成 0-2 点伤害，抽 1 张牌。',                        # 多子句
    '友方单位部署时，其随机弃 1 张牌。',                             # 触发头不同（不许被本层吃）
    '敌方使用指令后，其随机弃 1 张牌，然后抽 1 张牌。',                 # 多子句
    '使 1 个敌方单位造成等同于其攻击力的伤害，随机分配至所有敌方目标。',      # 目标阵营不符（只接友方）
    '使 1 个友方单位造成等同于其攻击力的伤害。',                       # 缺"随机分配"子句
    '前线每有 1 个单位，获得 1 个指挥点槽。',                         # 缺"同等攻击力"子句
    '友方卡组每有 10 张牌，将 1 张“第 4 山地团”加入卡组。',             # 上一批的地盘
)

POLISH_DEAD = ('28th_infantry_regiment', 'tks')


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

    def test_existing_layers_keep_their_turf(self):
        for text, template in EXISTING_TURF:
            with self.subTest(text=text):
                compiled = compile_effect(text, 'order')
                self.assertIsNotNone(compiled, text)
                self.assertEqual(compiled['name'], template, text)
                for mine in MY_TEMPLATES:
                    self.assertNotIn(mine, [p['name'] for p in compile_all(text)], text)

    def test_filtered_cost_discard_keeps_its_card(self):
        entry = self.facts.get('u375')
        compiled = compile_effect(entry['effect'].strip(), entry['type'])
        self.assertIsNotNone(compiled)
        self.assertEqual(compiled['name'], 'enemy_hand_discard_by_cost')

    def test_random_distribute_keeps_ijn_shinano(self):
        entry = self.facts.get('ijn_shinano')
        compiled = compile_effect(entry['effect'].strip(), entry['type'])
        self.assertIsNotNone(compiled)
        self.assertEqual(compiled['name'], 'damage_distribute_random')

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


class RunTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _arena(self, spec, seed=None, hq_defense=20):
        gs = build_state(self.facts, spec, hq_defense=hq_defense)
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        if seed is not None:
            actions.rng = Rng(seed)
        return gs, actions

    def _compiled(self, card_id):
        entry = self.facts.get(card_id)
        compiled = compile_effect(entry['effect'].strip(), entry['type'])
        self.assertIsNotNone(compiled, entry['effect'])
        return compiled

    def _by_card(self, gs, side='self'):
        return {inst.card_id: inst for inst in gs.players[side].units_on_board()}

    # ── damage_random_range（convoy_attack）────────────────────────────────
    def test_random_range_rolls_inside_the_interval(self):
        plan = self._compiled('convoy_attack')
        for seed in (1, 2, 3, 7, 11):
            gs, actions = self._arena({'self': {'cp': 20},
                                       'opp': {'cp': 20, 'support': ['16th_tarnow_regiment']}},
                                      seed=seed)
            target = self._by_card(gs, 'opp')['16th_tarnow_regiment']
            target.defense_delta += 5
            result = plan['run'](actions, 'self', target=target)
            self.assertTrue(result['ok'], result)
            self.assertGreaterEqual(result['roll'], 0)
            self.assertLessEqual(result['roll'], 2)
            self.assertEqual(target.damage, result['roll'])

    def test_random_range_same_seed_replays_and_different_seed_differs(self):
        plan = self._compiled('convoy_attack')

        def rolls(seed, times=1):
            gs, actions = self._arena({'self': {'cp': 20},
                                       'opp': {'cp': 20, 'support': ['16th_tarnow_regiment']}},
                                      seed=seed)
            target = self._by_card(gs, 'opp')['16th_tarnow_regiment']
            target.defense_delta += 20
            out = []
            for _ in range(times):
                out.append(plan['run'](actions, 'self', target=target)['roll'])
            return out

        self.assertEqual(rolls(7, 4), rolls(7, 4), '同种子必须给出同一串掷值')
        seen = {tuple(rolls(seed)) for seed in range(12)}
        self.assertGreater(len(seen), 1, '不同种子应能给出不同掷值（否则不是随机）')

    def test_random_range_needs_a_target_and_a_matching_kind(self):
        plan = self._compiled('convoy_attack')
        gs, actions = self._arena({'self': {'cp': 20}, 'opp': {'cp': 20, 'support': ['pzl_p_11']}},
                                  seed=3)
        fighter = self._by_card(gs, 'opp')['pzl_p_11']
        result = plan['run'](actions, 'self')
        self.assertFalse(result['ok'], result)
        self.assertEqual(actions.mutations, [])
        self.assertEqual(fighter.damage, 0)
        # 合成一个带兵种限定的同形写法：战斗机不是"陆军" ⇒ 拒绝且零改动
        restricted = compile_effect('对 1 个陆军造成 0-1 点伤害。', 'order')
        self.assertIsNotNone(restricted)
        result = restricted['run'](actions, 'self', target=fighter)
        self.assertFalse(result['ok'], result)
        self.assertEqual(fighter.damage, 0)
        self.assertEqual(actions.mutations, [])

    # ── aoe_damage_all_by_dead_count（uprising）───────────────────────────
    def test_dead_ledger_count_damages_all_units(self):
        gs, actions = self._arena({'self': {'cp': 20, 'support': list(POLISH_DEAD)},
                                   'opp': {'cp': 20, 'support': ['tks']}})
        dead = list(gs.players['self'].units_on_board())
        self.assertEqual(len(dead), 2, '夹具：2 个波兰单位先被消灭')
        for inst in dead:
            destroy_unit(actions, inst, 'test_fixture', dispatch=False)
        gs.players['self'].place(gs.new_instance('12th_uan', 'self', 'support'), 'support', 0)
        survivor = self._by_card(gs, 'self')['12th_uan']
        survivor.defense_delta += 10
        enemy = self._by_card(gs, 'opp')['tks']
        enemy.defense_delta += 10
        plan = self._compiled('uprising')
        result = plan['run'](actions, 'self')
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['count'], 2, '账本里 2 个波兰单位被消灭')
        self.assertEqual(survivor.damage, 2)
        self.assertEqual(enemy.damage, 2)

    def test_dead_ledger_zero_is_a_no_op(self):
        gs, actions = self._arena({'self': {'cp': 20, 'support': ['tks']},
                                   'opp': {'cp': 20, 'support': ['tks']}})
        before = len(actions.mutations)
        plan = self._compiled('uprising')
        result = plan['run'](actions, 'self')
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['count'], 0)
        self.assertEqual(len(actions.mutations), before)
        for inst in gs.players['self'].units_on_board() + gs.players['opp'].units_on_board():
            self.assertEqual(inst.damage, 0)

    def test_dead_ledger_ignores_other_factions(self):
        gs, actions = self._arena({'self': {'cp': 20, 'support': ['light_infantry']},
                                   'opp': {'cp': 20, 'support': ['tks']}})
        dead = gs.players['self'].units_on_board()[0]
        destroy_unit(actions, dead, 'test_fixture', dispatch=False)
        plan = self._compiled('uprising')
        result = plan['run'](actions, 'self')
        self.assertEqual(result['count'], 0, '被消灭的是苏联单位，不计入波兰')
        self.assertEqual(self._by_card(gs, 'opp')['tks'].damage, 0)

    # ── damage_distributed_by_target_attack（retribution_c）───────────────
    def test_distribute_total_equals_target_attack(self):
        gs, actions = self._arena({'self': {'cp': 20, 'support': ['12th_uan']},
                                   'opp': {'cp': 20, 'support': ['16th_tarnow_regiment',
                                                                 '28th_infantry_regiment']}},
                                  seed=5)
        source = self._by_card(gs)['12th_uan']
        self.assertEqual(source.current_stats(self.facts, gs)['attack'], 3)
        for inst in gs.players['opp'].units_on_board():
            inst.defense_delta += 10
        plan = self._compiled('retribution_c')
        result = plan['run'](actions, 'self', target=source)
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['amount'], 3)
        self.assertEqual(result['assigned'], 3, '攻击力 3 ⇒ 分配总量 3')
        dealt = sum(inst.damage for inst in gs.players['opp'].units_on_board())
        self.assertEqual(dealt, 3)

    def test_distribute_same_seed_replays(self):
        plan = self._compiled('retribution_c')

        def landed(seed):
            gs, actions = self._arena({'self': {'cp': 20, 'support': ['12th_uan']},
                                       'opp': {'cp': 20, 'support': ['16th_tarnow_regiment',
                                                                     '28th_infantry_regiment',
                                                                     'tks']}},
                                      seed=seed)
            for inst in gs.players['opp'].units_on_board():
                inst.defense_delta += 20
            result = plan['run'](actions, 'self', target=self._by_card(gs)['12th_uan'])
            return result['sequence']

        self.assertEqual(landed(9), landed(9), '同种子必须给出同一落点序列')

    def test_distribute_zero_attack_is_a_no_op(self):
        gs, actions = self._arena({'self': {'cp': 20, 'support': ['16th_rifles']},
                                   'opp': {'cp': 20, 'support': ['tks']}})
        source = self._by_card(gs)['16th_rifles']       # 攻击力 0
        self.assertEqual(source.current_stats(self.facts, gs)['attack'], 0)
        before = len(actions.mutations)
        plan = self._compiled('retribution_c')
        result = plan['run'](actions, 'self', target=source)
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['assigned'], 0)
        self.assertEqual(len(actions.mutations), before)

    def test_distribute_refuses_enemy_or_missing_target(self):
        gs, actions = self._arena({'self': {'cp': 20, 'support': ['12th_uan']},
                                   'opp': {'cp': 20, 'support': ['tks']}})
        plan = self._compiled('retribution_c')
        result = plan['run'](actions, 'self')
        self.assertFalse(result['ok'], result)
        enemy = self._by_card(gs, 'opp')['tks']
        result = plan['run'](actions, 'self', target=enemy)
        self.assertFalse(result['ok'], result)
        self.assertEqual(enemy.damage, 0)
        self.assertEqual(actions.mutations, [])

    # ── cp_slot_and_attack_by_frontline_count（15th_engineers）───────────
    def test_frontline_two_units_grants_two_slots_and_two_attack(self):
        gs, actions = self._arena({'self': {'cp': 20, 'slots': 5,
                                            'support': ['12th_uan'],
                                            'frontline': ['tks', '28th_infantry_regiment']},
                                   'opp': {'cp': 20}})
        plan = self._compiled('15th_engineers')
        result = plan['run'](actions, 'self')
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['count'], 2)
        self.assertEqual(gs.players['self'].slots, 7, '前线 2 个单位 ⇒ +2 槽')
        self.assertEqual(result['slots_added'], 2)
        for inst in gs.players['self'].units_on_board():
            self.assertEqual(inst.attack_delta, 2, inst.card_id)

    def test_frontline_empty_is_a_no_op(self):
        gs, actions = self._arena({'self': {'cp': 20, 'slots': 5, 'support': ['12th_uan']},
                                   'opp': {'cp': 20}})
        plan = self._compiled('15th_engineers')
        result = plan['run'](actions, 'self')
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['count'], 0)
        self.assertEqual(gs.players['self'].slots, 5)
        self.assertEqual(self._by_card(gs)['12th_uan'].attack_delta, 0)
        self.assertEqual(actions.mutations, [])

    # ── enemy_hand_discard_by_unit_filter（ki44_tojo）────────────────────
    def test_filtered_discard_picks_a_bomber_only(self):
        gs, actions = self._arena({'self': {'cp': 20},
                                   'opp': {'cp': 20,
                                           'hand': ['battle_mk_i_pl', 'pzl_37_o',
                                                    'light_infantry']}},
                                  seed=4)
        plan = self._compiled('ki44_tojo')
        result = plan['run'](actions, 'self')
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['count'], 1)
        self.assertEqual(len(result['discarded']), 1)
        self.assertEqual(result['pool_size'], 2, '敌手 2 张轰炸机')
        discarded = [inst for inst in gs.players['opp'].discard
                     if inst.inst == result['discarded'][0]]
        self.assertEqual(len(discarded), 1)
        self.assertEqual(self.facts.get(discarded[0].card_id)['type'], 'bomber')
        self.assertEqual(discarded[0].zone, 'discard')
        self.assertEqual(len(gs.players['opp'].hand), 2)

    def test_filtered_discard_same_seed_replays(self):
        plan = self._compiled('ki44_tojo')

        def picked(seed):
            gs, actions = self._arena({'self': {'cp': 20},
                                       'opp': {'cp': 20,
                                               'hand': ['battle_mk_i_pl', 'pzl_37_o',
                                                        'pzl_23_karas']}},
                                      seed=seed)
            result = plan['run'](actions, 'self')
            return result['card_ids']

        self.assertEqual(picked(11), picked(11), '同种子必须弃同一张')
        seen = {tuple(picked(seed)) for seed in range(12)}
        self.assertGreater(len(seen), 1, '不同种子应能弃到不同的轰炸机')

    def test_filtered_discard_empty_pool_is_a_no_op(self):
        gs, actions = self._arena({'self': {'cp': 20},
                                   'opp': {'cp': 20, 'hand': ['light_infantry']}})
        before = len(actions.mutations)
        plan = self._compiled('ki44_tojo')
        result = plan['run'](actions, 'self')
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['discarded'], [])
        self.assertEqual(result['pool_size'], 0)
        self.assertEqual(len(gs.players['opp'].hand), 1)
        self.assertEqual(len(actions.mutations), before)

    # ── enemy_discard_after_enemy_order（169_grenadiers）─────────────────
    def test_enemy_order_observer_discards_from_caster_hand(self):
        gs, actions = self._arena({'self': {'cp': 20, 'support': ['169_grenadiers']},
                                   'opp': {'cp': 20,
                                           'hand': ['light_infantry', '16th_rifles',
                                                    'battle_mk_i_pl']}},
                                  seed=6)
        plan = self._compiled('169_grenadiers')
        result = plan['run'](actions, 'self')
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['caster'], 'opp')
        self.assertEqual(len(result['discarded']), 1)
        self.assertEqual(len(gs.players['opp'].hand), 2)
        self.assertEqual(len(gs.players['self'].hand), 0, '弃的不是观察者自己的手牌')

    def test_enemy_order_observer_empty_hand_is_a_no_op(self):
        gs, actions = self._arena({'self': {'cp': 20, 'support': ['169_grenadiers']},
                                   'opp': {'cp': 20}})
        before = len(actions.mutations)
        plan = self._compiled('169_grenadiers')
        result = plan['run'](actions, 'self')
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['discarded'], [])
        self.assertEqual(len(actions.mutations), before)

    def test_enemy_order_observer_same_seed_replays(self):
        plan = self._compiled('169_grenadiers')

        def picked(seed):
            gs, actions = self._arena({'self': {'cp': 20, 'support': ['169_grenadiers']},
                                       'opp': {'cp': 20,
                                               'hand': ['light_infantry', '16th_rifles',
                                                        'battle_mk_i_pl']}},
                                      seed=seed)
            result = plan['run'](actions, 'self')
            return result['card_ids']

        self.assertEqual(picked(8), picked(8), '同种子必须弃同一张')
        seen = {tuple(picked(seed)) for seed in range(12)}
        self.assertGreater(len(seen), 1, '不同种子应能弃到不同的牌')


class WiringTests(unittest.TestCase):
    """端到端接线：走**真实入口**（`Actions.play_order` / `Actions.deploy` ＋ drain），不只直接调 `run`。"""

    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _arena(self, spec, seed):
        gs = build_state(self.facts, spec, hq_defense=20)
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        actions.rng = Rng(seed)
        return gs, actions

    def _deploy(self, spec, seed):
        gs, actions = self._arena(spec, seed)
        unit = gs.players['self'].hand[0]
        out = actions.deploy('self', unit)
        self.assertTrue(out['ok'], out)
        actions.queue_event(out['event'])
        actions.drain_events()
        return gs, actions, unit

    def test_convoy_attack_plays_through_play_order(self):
        gs, actions = self._arena({'self': {'cp': 20, 'hand': ['convoy_attack']},
                                   'opp': {'cp': 20, 'support': ['16th_tarnow_regiment']}}, seed=7)
        order = gs.players['self'].hand[0]
        target = gs.players['opp'].units_on_board()[0]
        target.defense_delta += 10
        result = actions.play_order('self', order, target=target)
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['template'], 'damage_random_range')
        self.assertEqual(target.damage, result['damage'])
        self.assertIn(result['roll'], (0, 1, 2))
        self.assertEqual([i.card_id for i in gs.players['self'].discard], ['convoy_attack'])

    def test_convoy_attack_play_order_without_target_is_refused(self):
        gs, actions = self._arena({'self': {'cp': 20, 'hand': ['convoy_attack']},
                                   'opp': {'cp': 20, 'support': ['16th_tarnow_regiment']}}, seed=7)
        before = {i.inst: i.damage for i in gs.players['opp'].units_on_board()}
        result = actions.play_order('self', gs.players['self'].hand[0])
        self.assertFalse(result['ok'], result)
        self.assertEqual({i.inst: i.damage for i in gs.players['opp'].units_on_board()}, before)
        self.assertEqual(len(gs.players['self'].hand), 1, '结算失败不得弃牌')

    def test_ki44_tojo_discards_through_the_deploy_rule(self):
        gs, actions, unit = self._deploy({'self': {'cp': 20, 'hand': ['ki44_tojo']},
                                          'opp': {'cp': 20, 'hand': ['battle_mk_i_pl',
                                                                     'light_infantry']}}, seed=4)
        record = gs.deploy_triggers[-1]
        self.assertEqual(record['template'], 'enemy_hand_discard_by_unit_filter')
        self.assertTrue(record['result']['ok'], record['result'])
        self.assertEqual([i.card_id for i in gs.players['opp'].discard], ['battle_mk_i_pl'])
        self.assertEqual([i.card_id for i in gs.players['opp'].hand], ['light_infantry'])
        self.assertEqual(unit.zone, 'support')

    def test_15th_engineers_grants_through_the_deploy_rule(self):
        gs, actions, unit = self._deploy({'self': {'cp': 20, 'slots': 5,
                                                   'hand': ['15th_engineers'],
                                                   'frontline': ['tks',
                                                                 '28th_infantry_regiment']},
                                          'opp': {'cp': 20}}, seed=4)
        record = gs.deploy_triggers[-1]
        self.assertEqual(record['template'], 'cp_slot_and_attack_by_frontline_count')
        self.assertTrue(record['result']['ok'], record['result'])
        self.assertEqual(record['result']['count'], 2)
        self.assertEqual(gs.players['self'].slots, 7)
        for inst in gs.players['self'].units_on_board():
            self.assertEqual(inst.attack_delta, 2, inst.card_id)


if __name__ == '__main__':
    unittest.main(verbosity=2)
