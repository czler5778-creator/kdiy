# -*- coding: utf-8 -*-
"""静态子族批 2（task-11 / 轮 271 workerK）测试：三类子族的「解析／每帧求值／部署组合」正反例。

跑：python -X utf8 tools/sim/test_effects_static_batch2.py
（本测试同时把逐卡真实引擎读数写进 `scratch/r271-workerK.json`，作为任务证据。）
"""
import json
import pathlib
import sys
import unittest

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))

import effect_registry  # noqa: E402
import auras  # noqa: E402
from actions import Actions  # noqa: E402
from facts import CardFacts  # noqa: E402
from scenario import build_state  # noqa: E402
from triggers import RuleRegistry  # noqa: E402

import effects_static_batch2 as layer  # noqa: E402

FACTS = CardFacts()

# ── 本层覆盖的 10 张真实卡（3 类）──────────────────────────────────────
TARGETS = {
    # ① 揭示／隐蔽条件静态
    '394th_infantry_regiment': ('reveal_oneshot', '揭示+在前线条件 → +2+2'),
    'kawanishi_e7k': ('reveal_oneshot', '揭示+友方回合条件 → +2 攻击力'),
    '186th_recon_company': ('reveal_observer', '友方隐蔽单位被揭示 → 全体友方 +1+1'),
    # ② 计数型光环（每帧重算）
    'sdf': ('count_aura', '每有 1 个友方守护单位 → 其他友方 +1 攻击力'),
    'daring_strike': ('count_aura', '每有 1 个友方流亡单位 → 自身 -2 花费'),
    # ③ 部署组合（一次性原子执行分句）
    'barracuda': ('deploy_combo', '2 点伤害 ＋ 若为单位则压制'),
    'blackburn_skua_mk_ii': ('deploy_combo', '1 点伤害 ＋ 若为单位则压制'),
    '17_pounder': ('deploy_combo', '压制 ＋ 若是坦克则抽 1 张'),
    '40_panzergrenadier': ('deploy_combo', '返回手牌 ＋ 若是友方单位则抽 1 张'),
    'pak_40': ('deploy_combo', '消灭廉价敌方单位 ＋ 若是坦克则抽 1 张'),
}
# 近邻卡：第二句已由**既有** `order_extra_sentence` 通道执行（基线即两段生效）⇒ 本层不重复接
COVERED_BY_DEPLOY_EXTRA = {'332nd_engineer_regiment', '654th_rifles'}
NEIGHBORS_PARSED = {'74_panzergrenadier'}
# 近邻卡：形状相近但本层**不接**（parse 不命中），或命中但已由既有通道覆盖
NEIGHBORS_REFUSED = {
    '103rd_cavalry_recon': '「处于隐蔽的回合数」无账本',
    '38th_guard_rifles': '「处于隐蔽的回合数」无账本',
    '92nd_naval_brigade': '延迟到「下个友方回合开始」',
    'grumman_goose': '「敌方总部被攻击时」观察者未建模',
    '115th_separate_btn': '隐蔽回合计数',
    '133rd_ironman': '前线回合计数',
    '112th_infantry_regiment': '计数光环已由 auras 编译光环覆盖（parse 不命中：无「友方」字样）',
    '17th_infantry_brigade': '第二分句含「若从手中最左侧部署」（部署位次未建模）',
    'b6n_tenzan': '条件「若其已被压制」未建模',
    'bf_109e7_trop': '条件「若有友方坦克或步兵」未建模',
    'ace_of_spades': '第二分句是「友方回合开始时」（回合开始触发，不是部署分句）',
    '106th_infantry_regiment': '第二分句是亡计',
    'maus': '第二分句按「消灭数」计数',
    'jet_prototype': '第二分句按「移除牌」计数',
}
COVERED_BY_AURAS = {'122nd_korsun', 'a20b', 'screening_force', 'sea_patrol', 'the_deuce'}
EVIDENCE = {}


def _exile_card(gs):
    import card_word_filters
    for cid in FACTS.catalog.cards:
        inst = gs.new_instance(cid, 'self')
        if card_word_filters.matches_word(FACTS, inst, '流亡', context={'gs': gs}) is True:
            return cid
    return None


def _actions(spec):
    gs = build_state(FACTS, spec)
    return gs, Actions(gs, RuleRegistry().as_actions_rules())


def _deploy_no_default(actions, gs, side, card_id, target=None):
    """部署但**不排空** deploy 事件 ⇒ 只走本层 apply_deploy（等价于 Lead 合并后的"instead"路径）。"""
    inst = gs.players[side].hand[0]
    out = actions.deploy(side, inst, target=target)
    assert out.get('ok'), out
    return inst, out


class ParseTests(unittest.TestCase):
    def test_three_subfamilies_parse(self):
        for cid, (cls, _why) in TARGETS.items():
            with self.subTest(card_id=cid):
                spec = layer.parse(FACTS.get(cid)['effect'])
                self.assertIsNotNone(spec, cid)
                self.assertEqual(spec['class'], cls, cid)
                self.assertIn('assumption', spec)

    def test_no_template_registered(self):
        self.assertIn('effects_static_batch2',
                      effect_registry.state()['modules_without_templates'],
                      '本层不是模板层：不注册 @pattern，不改编译读数')

    def test_near_neighbors_not_parsed(self):
        for cid, why in NEIGHBORS_REFUSED.items():
            with self.subTest(card_id=cid, why=why):
                self.assertIsNone(layer.parse(FACTS.get(cid)['effect']), cid)

    def test_already_covered_count_aura_is_marked(self):
        spec = layer.parse(FACTS.get('a20b')['effect'])
        self.assertEqual(spec['class'], 'count_aura')
        self.assertEqual(spec.get('covered_by'), 'auras._compiled_auras')
        the_deuce = layer.parse(FACTS.get('the_deuce')['effect'])
        self.assertEqual(the_deuce.get('covered_by'), 'auras._compiled_auras')

    def test_pool_wide_hit_set_is_confined(self):
        hits = {}
        for cid, raw in FACTS.catalog.cards.items():
            spec = layer.parse(raw.get('effect') or '')
            if spec is not None:
                hits.setdefault(spec['class'], set()).add(cid)
        expected = {'reveal_oneshot': {'394th_infantry_regiment', 'kawanishi_e7k'},
                    'reveal_observer': {'186th_recon_company'},
                    'covert_static_cost': {'the_deuce'},
                    'count_aura': {'sdf', 'daring_strike', 'a20b',
                                   'screening_force', 'sea_patrol'},
                    'deploy_combo': ({'barracuda', 'blackburn_skua_mk_ii', '17_pounder',
                                      '40_panzergrenadier', 'pak_40'}
                                     | NEIGHBORS_PARSED | COVERED_BY_DEPLOY_EXTRA)}
        self.assertEqual(hits, expected, 'parse 命中集变化必须显式确认（近邻清单见证据 JSON）')


class CountAuraTests(unittest.TestCase):
    def test_sdf_counts_guards_per_frame_without_writing_fields(self):
        gs, _ = _actions({'self': {'cp': 20,
                                   'support': ['sdf', '101st_bezhitsa', '102nd_rifles']},
                          'opp': {'cp': 20}})
        source = gs.players['self'].support[0]
        target = gs.players['self'].support[2]
        before = (target.attack_delta, target.defense_delta)
        total, sources = layer.dynamic_total(gs, 'self', target)
        self.assertEqual(total['attack'], 1, sources)          # 1 个友方守护
        gs.players['self'].support[1] = None                   # 去掉守护单位
        total2, _ = layer.dynamic_total(gs, 'self', target)
        self.assertEqual(total2['attack'], 0, '每帧重算：守护单位离场后立刻归零')
        self.assertEqual((target.attack_delta, target.defense_delta), before,
                         'dynamic_total 是纯函数，不写实例字段')
        self.assertIsNotNone(source)

    def test_daring_strike_cost_scales_with_exile_count_per_frame(self):
        probe_gs, _ = _actions({'self': {'cp': 20}, 'opp': {'cp': 20}})
        exile = _exile_card(probe_gs)
        self.assertIsNotNone(exile, '卡池里应有流亡单位')
        gs, _ = _actions({'self': {'cp': 20, 'hand': ['daring_strike'],
                                   'support': [exile]},
                          'opp': {'cp': 20}})
        inst = gs.players['self'].hand[0]
        base = inst.current_cost(FACTS, gs=gs)
        total, sources = layer.dynamic_total(gs, 'self', inst)
        self.assertEqual(total['cost'], -2, sources)
        self.assertEqual(base + total['cost'], base - 2, '合并后读数＝既有费用＋本层每帧修正')
        self.assertEqual(inst.cost_delta, 0, '不写字段')
        gs.players['self'].support[0] = None
        total2, _ = layer.dynamic_total(gs, 'self', inst)
        self.assertEqual(total2['cost'], 0)


class RevealTests(unittest.TestCase):
    def test_394th_requires_frontline(self):
        gs, actions = _actions({'self': {'cp': 20, 'frontline': ['394th_infantry_regiment']},
                                'opp': {'cp': 20}})
        inst = gs.players['self'].units_on_board()[0]
        receipt = layer.apply_reveal(actions, 'self', inst)
        self.assertTrue(receipt['ok'], receipt)
        self.assertEqual((inst.attack_delta, inst.defense_delta), (2, 2))
        # 反例：不在前线 ⇒ 零改动
        gs2, actions2 = _actions({'self': {'cp': 20, 'support': ['394th_infantry_regiment']},
                                  'opp': {'cp': 20}})
        inst2 = gs2.players['self'].units_on_board()[0]
        receipt2 = layer.apply_reveal(actions2, 'self', inst2)
        self.assertFalse(receipt2['ok'], receipt2)
        self.assertEqual((inst2.attack_delta, inst2.defense_delta), (0, 0))
        self.assertEqual(actions2.mutations if hasattr(actions2, 'mutations') else [], [])

    def test_kawanishi_requires_friendly_turn(self):
        gs, actions = _actions({'self': {'cp': 20, 'support': ['kawanishi_e7k']},
                                'opp': {'cp': 20}})
        inst = gs.players['self'].units_on_board()[0]
        gs.active = 'opp'                                       # 敌方回合 ⇒ 条件假
        self.assertFalse(layer.apply_reveal(actions, 'self', inst)['ok'])
        self.assertEqual(inst.attack_delta, 0)
        gs.active = 'self'
        self.assertTrue(layer.apply_reveal(actions, 'self', inst)['ok'])
        self.assertEqual(inst.attack_delta, 2)

    def test_reveal_observer_buffs_only_on_friendly_covert_reveal(self):
        gs, actions = _actions({'self': {'cp': 20, 'support': ['186th_recon_company',
                                                               '102nd_rifles']},
                                'opp': {'cp': 20, 'support': ['103rd_cavalry_recon']}})
        ally = gs.players['self'].support[1]
        enemy = gs.players['opp'].support[0]
        self.assertFalse(layer.apply_reveal_observer(actions, 'self', enemy)['ok'],
                         '敌方单位被揭示 ⇒ 零改动')
        self.assertEqual(ally.attack_delta, 0)
        self.assertFalse(layer.apply_reveal_observer(actions, 'self', ally)['ok'],
                         '友方非隐蔽单位被揭示 ⇒ 零改动')
        covert_ally = gs.new_instance('103rd_cavalry_recon', 'self')
        gs.players['self'].place(ally, 'support', 1)
        gs.players['self'].support[2] = covert_ally
        receipt = layer.apply_reveal_observer(actions, 'self', covert_ally)
        self.assertTrue(receipt['ok'], receipt)
        self.assertEqual((ally.attack_delta, ally.defense_delta), (1, 1),
                         '所有友方单位 +1+1')


class DeployComboTests(unittest.TestCase):
    def _baseline(self, spec, target_side='opp'):
        gs, actions = _actions(spec)
        target = next(iter(gs.players[target_side].units_on_board()), None)
        out = actions.deploy('self', gs.players['self'].hand[0], target=target)
        actions.drain_events(out['event'])                     # 基线＝既有 deploy 路径
        return gs, actions, target

    def _with_layer(self, spec, target_side='opp'):
        gs, actions = _actions(spec)
        target = next(iter(gs.players[target_side].units_on_board()), None)
        inst, _out = _deploy_no_default(actions, gs, 'self', spec['self']['hand'][0],
                                        target=target)
        receipt = layer.apply_deploy(actions, 'self', inst, target=target)
        return gs, actions, target, receipt

    def test_40_panzergrenadier_bounces_then_conditional_draw(self):
        spec = {'self': {'cp': 20, 'hand': ['40_panzergrenadier']},
                'opp': {'cp': 20, 'support': ['102nd_rifles']}}
        base_gs, _a, base_target = self._baseline(spec)
        self.assertIn(base_target, base_gs.players['opp'].units_on_board(),
                      '基线：含「若」⇒ fail-closed 零执行')
        gs, actions, target, receipt = self._with_layer(spec)
        self.assertTrue(receipt['ok'], receipt)
        self.assertEqual([row['template'] for row in receipt['clauses']],
                         ['bounce_to_hand', 'draw'])
        self.assertEqual(len(gs.players['opp'].hand), 1, '本层：目标返回手牌')
        self.assertEqual(len(gs.players['self'].hand), 0,
                         '条件「若是友方单位」对敌方目标为假 ⇒ 不抽牌')
        EVIDENCE['40_panzergrenadier'] = {
            'class': 'deploy_combo',
            'baseline': {'target_on_board': True, 'target_hand': 0},
            'layer': {'target_on_board': False, 'target_hand': 1, 'self_draw': 0}}

    def test_pak_40_kills_cheap_enemy_then_conditional_draw(self):
        spec = {'self': {'cp': 20, 'hand': ['pak_40']},
                'opp': {'cp': 20, 'support': ['1_infantry_regiment']}}
        base_gs, _a, base_target = self._baseline(spec)
        self.assertIn(base_target, base_gs.players['opp'].units_on_board(),
                      '基线：含「若」⇒ fail-closed 零执行')
        gs, actions, target, receipt = self._with_layer(spec)
        self.assertTrue(receipt['ok'], receipt)
        self.assertNotIn(target, gs.players['opp'].units_on_board(),
                         '本层：花费不大于 2 的敌方单位被消灭')
        self.assertEqual(target.zone, 'discard')
        self.assertEqual(len(gs.players['self'].hand), 0,
                         '条件「若是坦克」对步兵为假 ⇒ 不抽牌')
        EVIDENCE['pak_40'] = {'class': 'deploy_combo',
                             'baseline': {'target_alive': True},
                             'layer': {'target_alive': False, 'self_draw': 0}}

    def test_barracuda_damages_then_suppresses(self):
        for card_id, damage in (('barracuda', 2), ('blackburn_skua_mk_ii', 1)):
            spec = {'self': {'cp': 20, 'hand': [card_id]},
                    'opp': {'cp': 20, 'support': ['104th_infantry_regiment']}}
            with self.subTest(card_id=card_id):
                base_gs, _a, base_target = self._baseline(spec)
                base_hp = base_target.damage
                gs, actions, target, receipt = self._with_layer(spec)
                self.assertTrue(receipt['ok'], receipt)
                hp = target.damage
                self.assertEqual(base_hp, 0, '基线：含「若」⇒ fail-closed 零执行')
                self.assertFalse(base_target.suppressed)
                self.assertEqual(hp, damage, '本层：伤害落地（damage 字段）')
                self.assertTrue(target.suppressed, '本层：条件「若是单位」成立 ⇒ 压制')
                EVIDENCE[card_id] = {'class': 'deploy_combo',
                                     'baseline': {'damage': 0, 'suppressed': False},
                                     'layer': {'damage': damage, 'suppressed': True}}

    def test_17_pounder_conditional_draw_skipped_for_non_tank(self):
        spec = {'self': {'cp': 20, 'hand': ['17_pounder']},
                'opp': {'cp': 20, 'support': ['102nd_rifles']}}
        gs, actions, target, receipt = self._with_layer(spec)
        self.assertTrue(receipt['ok'], receipt)
        self.assertTrue(target.suppressed)
        skipped = [row for row in receipt['clauses'] if row.get('skipped')]
        self.assertEqual(len(skipped), 1, receipt['clauses'])
        self.assertEqual(skipped[0]['condition'], '若是坦克')
        self.assertEqual(len(gs.players['self'].hand), 0, '条件假 ⇒ 不抽牌')
        EVIDENCE['17_pounder'] = {'class': 'deploy_combo',
                                  'layer': {'suppressed': True, 'draw': 0}}

    def test_deploy_combo_refuses_without_target(self):
        for card_id in ('barracuda', 'blackburn_skua_mk_ii', '17_pounder'):
            with self.subTest(card_id=card_id):
                gs, actions = _actions({'self': {'cp': 20, 'hand': [card_id]},
                                        'opp': {'cp': 20, 'support': ['102nd_rifles']}})
                enemy = gs.players['opp'].units_on_board()[0]
                inst, _out = _deploy_no_default(actions, gs, 'self', card_id)
                receipt = layer.apply_deploy(actions, 'self', inst)
                self.assertFalse(receipt['ok'], receipt)
                self.assertIn('需要目标', receipt['reason'])
                self.assertEqual(enemy.current_stats(FACTS, gs)['defense'], 1)
                self.assertFalse(enemy.suppressed)

    def test_apply_deploy_refuses_non_combo_card(self):
        gs, actions = _actions({'self': {'cp': 20, 'hand': ['106th_infantry_regiment']},
                                'opp': {'cp': 20}})
        inst, _out = _deploy_no_default(actions, gs, 'self', '106th_infantry_regiment')
        receipt = layer.apply_deploy(actions, 'self', inst)
        self.assertFalse(receipt['ok'])
        self.assertEqual(gs.players['opp'].hq, 20)


class EvidenceTests(unittest.TestCase):
    def test_00_write_evidence_json(self):
        """把本层覆盖的 10 张卡 + 近邻清单写进 `scratch/r271-workerK.json`（任务证据）。"""
        payload = {'worker': 'workerK', 'task': 'task-11', 'round': 271,
                   'layer': 'tools/sim/effects_static_batch2.py',
                   'templates_registered': [],
                   'classes': {'reveal_covert': 3, 'count_aura': 2, 'deploy_combo': 5},
                   'cards': {}, 'neighbors_refused': NEIGHBORS_REFUSED,
                   'neighbors_parsed_not_covered': sorted(NEIGHBORS_PARSED),
                   'covered_by_existing_channels': sorted(COVERED_BY_AURAS),
                   'method': ('真实引擎读数：基线＝既有 deploy 路径（drain deploy 事件）/'
                              '既有面板读数；本层＝apply_deploy（不排空 deploy 事件）或 '
                              'dynamic_total 每帧求值；反例＝条件不成立/无目标时零改动'),
                   'readings_from_test_run': EVIDENCE}
        for cid, (cls, why) in TARGETS.items():
            spec = layer.parse(FACTS.get(cid)['effect'])
            payload['cards'][cid] = {'class': cls, 'why': why,
                                     'sentence': spec.get('sentence'),
                                     'unhandled_sentences': spec.get('unhandled_sentences')}
        target = ROOT / 'scratch' / 'r271-workerK.json'
        target.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + '\n',
                          encoding='utf-8')
        self.assertTrue(target.exists())


if __name__ == '__main__':
    unittest.main(verbosity=2)
