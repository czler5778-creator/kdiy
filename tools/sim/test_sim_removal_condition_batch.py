"""`effects_removal_condition_batch` 的正反用例（ITEM-0091 族批：带条件的消灭/移除）。

证明：
  ① 四张真实牌编译到本层模板，且**掩码形态**（`mask_trigger_clauses`）仍命中；
  ② **端到端**（真实 `deploy`＋`drain_events`／`play_order`／`Combat.attack`）后目标真的离场、
     条件不成立时**零改动**、无依据的筛选词/数量仍 `None`；
  ③ 随机（`upgrade`）走引擎种子源：同种子两次独立运行取同一张、逐字段一致；
  ④ 本层**不重复实现**既有族批已覆盖的 7 张，也不吃 `REFUSED` 里 10 张
     （`volunteer_corps` 已由 Lead 接通，见 `test_volunteer_corps_is_wired_by_another_layer`）；
  ⑤ 结构不变式：命中集合冻结、多子句模板声明 `declare_combined`、逻辑里无卡号/无 Python `random`。
"""
import ast
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import effect_lang
import effect_registry
from actions import Actions
from combat import Combat
from facts import CardFacts
from match_session import SimulationSession
from randomness import Rng
from scenario import build_state
from triggers import RuleRegistry

MODULE_PATH = pathlib.Path(__file__).resolve().parent / 'effects_removal_condition_batch.py'

MINE = ('destroy_all_other_damaged', 'destroy_attack_max_and_same_name',
        'destroy_attacked_this_turn', 'destroy_friendly_tank_then_spawn_higher_cost')

# 逐模板命中集合＝冻结值（全池扫描）
PINNED_HITS = {
    'destroy_all_other_damaged': {'isu152'},
    'destroy_attack_max_and_same_name': {'overpower'},
    'destroy_attacked_this_turn': {'target_acquired'},
    'destroy_friendly_tank_then_spawn_higher_cost': {'upgrade'},
}

# 既有族批已覆盖（本层不得重复实现）
COVERED_BY_OTHER_LAYERS = ('2nd_para_c', 'no_1_commando', 'sissi', 'white_guard',
                           'spearhead', 'high_altitude_bombing', 'forward_base')

# 本层如实拒绝（与模块 docstring / `REFUSED` 同源；此处钉住「现状＝不可编译」）。
# 注：`volunteer_corps` **已由 Lead 在 goal 第 37 批接通**（新增层
# `effects_remove_until_turn_end.py`／模板 `remove_target_until_turn_end`，共享文件 `turn_flow.end`
# 补上 `removal_rules.on_turn_end` 生产者）⇒ 已从本清单移出，改由
# `test_volunteer_corps_is_wired_by_another_layer` 钉住「本层没吃它」。
# 轮 336：second_front／flight_to_oblivion 已由 effects_death_grant_compile／
# effects_develop_deck_compile 补编译层 ⇒ 从本层拒绝清单移出。
REFUSED_CARDS = ( 
                 '1st_grenadier_regiment',  # 轮 262：`on_the_ascent` 已由 effects_templates_compile_batch 编译，移出「保持未编译」清单
                 # 轮 176：depths_of_winter 已由 effects_batch_176 接通（destroy_all_then_add_same_lane）
                 )

# 合成反例：筛选词/数量/阵营说不清的写法，本层一律不吃
UNKNOWN_SHAPES = (
    '消灭 1 个攻击力不小于 3 的单位和其他同名单位。',      # 方向相反的限定词
    '消灭所有受伤的单位。',                                # 缺「其他」
    '消灭 2 个攻击力不大于 2 的单位和其他同名单位。',       # 多目标未建模
    '消灭 1 个本回合被攻击的敌方单位。',                    # 多写阵营词（本层只吃原句）
    '移除 1 个单位，直到下个友方回合开始。',                # 时机不同（另有模板族）
    '消灭 1 个友方坦克。',                                 # 缺「加入」半句 ⇒ 不整句解释
    '消灭 1 个敌方坦克，随机将 1 个花费高 3 点的相同国家坦克加入同一阵线。',
    '消灭 1 个友方坦克，随机将 2 个花费高 3 点的相同国家坦克加入同一阵线。',
)


def _names(text):
    return [item['name'] for item in effect_lang.compile_all(text)]


class CompileTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.texts = {cid: (cls.facts.get(cid)['effect'] or '')
                     for cid in cls.facts.catalog.cards}

    def _chosen(self, card_id):
        entry = self.facts.get(card_id)
        return effect_lang.compile_effect(entry['effect'].strip(), entry['type'])

    # ── ① 真实牌正例 ──────────────────────────────────────────
    def test_four_real_cards_land_on_this_batch(self):
        for template, card_ids in PINNED_HITS.items():
            for card_id in card_ids:
                with self.subTest(template=template, card_id=card_id):
                    compiled = self._chosen(card_id)
                    self.assertIsNotNone(compiled, self.texts[card_id])
                    self.assertEqual(compiled['name'], template, self.texts[card_id])

    def test_masked_forms_still_match(self):
        for card_ids in PINNED_HITS.values():
            for card_id in card_ids:
                with self.subTest(card_id=card_id):
                    text = self.texts[card_id]
                    masked = effect_lang.mask_trigger_clauses(text)
                    self.assertEqual(effect_lang.compile_effect(masked)['name'],
                                     self._chosen(card_id)['name'], masked)

    def test_hit_sets_are_pinned(self):
        for template, card_ids in PINNED_HITS.items():
            with self.subTest(template=template):
                hits = {cid for cid, text in self.texts.items()
                        if text.strip() and template in _names(text)}
                self.assertEqual(hits, set(card_ids))

    def test_multi_clause_templates_declare_combined(self):
        claimed = effect_registry.combined_claimed()
        for name in ('destroy_attack_max_and_same_name',
                     'destroy_friendly_tank_then_spawn_higher_cost'):
            self.assertIn(name, claimed, '同句两段必须整句锚定（declare_combined）')

    def test_priority_declared_after_every_historical_template(self):
        order = list(effect_registry.effect_order())
        historical = list(effect_lang.PRIORITY)
        self.assertEqual(order[:len(historical)], historical)
        last = len(historical) - 1
        for name in MINE:
            self.assertIn(name, order)
            self.assertGreater(order.index(name), last, name)

    # ── ④ 不重复实现 / 不吃拒绝项 ──────────────────────────────
    def test_already_covered_cards_are_not_stolen(self):
        for card_id in COVERED_BY_OTHER_LAYERS:
            with self.subTest(card_id=card_id):
                self.assertFalse(set(_names(self.texts[card_id])) & set(MINE), card_id)
                self.assertIsNotNone(self._chosen(card_id), '应仍由既有族批覆盖')

    def test_refused_cards_stay_uncompiled(self):
        for card_id in REFUSED_CARDS:
            with self.subTest(card_id=card_id):
                self.assertFalse(set(_names(self.texts[card_id])) & set(MINE), card_id)
                self.assertIsNone(self._chosen(card_id),
                                  '%s 仍应不可编译（缺口交 Lead）：%s' % (card_id,
                                                                  self.texts[card_id]))

    def test_volunteer_corps_is_wired_by_another_layer(self):
        """`volunteer_corps` 已由 Lead 接通（不在本层 `REFUSED` 里，也不由本层实现）。

        具体接线＝Lead 新增层 `effects_remove_until_turn_end.py` 的
        `remove_target_until_turn_end` ＋ 共享文件补上 `removal_rules.on_turn_end` 生产者；
        这里只钉两件事：**本层没吃它**、它**确实已可编译**（谁接的不在本层断言，避免绑死别人的模板名）。
        """
        text = self.texts['volunteer_corps']
        self.assertFalse(set(_names(text)) & set(MINE), text)
        self.assertIsNotNone(self._chosen('volunteer_corps'), text)

    def test_unknown_filters_are_left_as_none(self):
        for text in UNKNOWN_SHAPES:
            with self.subTest(text=text):
                self.assertFalse(set(_names(text)) & set(MINE), text)

    # ── ⑤ 结构不变式 ─────────────────────────────────────────
    def test_logic_has_no_card_ids_and_no_python_random(self):
        source = MODULE_PATH.read_text(encoding='utf-8')
        tree = ast.parse(source)
        lines = source.splitlines()
        head = tree.body[0] if tree.body else None
        if (isinstance(head, ast.Expr) and isinstance(head.value, ast.Constant)
                and isinstance(head.value.value, str)):
            del lines[head.lineno - 1:head.end_lineno]
        logic = '\n'.join(line for line in lines if not line.lstrip().startswith('#'))
        for card_ids in PINNED_HITS.values():
            for card_id in card_ids:
                self.assertNotIn(card_id, logic, '不得硬编码卡号：%s' % card_id)
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                self.assertNotIn('random', [alias.name for alias in node.names])
            if isinstance(node, ast.ImportFrom):
                self.assertNotEqual(node.module, 'random')

    def test_assumption_is_reported_by_every_template(self):
        for card_ids in PINNED_HITS.values():
            for card_id in card_ids:
                for item in effect_lang.compile_all(self.texts[card_id]):
                    if item['name'] in MINE:
                        with self.subTest(card_id=card_id, template=item['name']):
                            self.assertTrue(item.get('assumption'))


class ExecutionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _setup(self, spec):
        gs = build_state(self.facts, spec)
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def _deploy(self, gs, actions, card_id):
        card = next(i for i in gs.players['self'].hand if i.card_id == card_id)
        result = actions.deploy('self', card, 'support')
        self.assertTrue(result.get('ok'), result)
        actions.drain_events(result['event'])
        return card, result

    # ── ②-1 isu152：部署＝消灭所有**其他受伤**单位（双方）────────────────
    def test_isuzu_deploy_destroys_damaged_units_on_both_sides(self):
        gs, actions = self._setup({
            'self': {'cp': 30, 'hand': ['isu152'], 'support': ['1_infantry_regiment']},
            'opp': {'cp': 30, 'support': ['102nd_rifles', '16th_rifles']}})
        ours = gs.players['self'].lane('support')[0]
        ours.damage = 2
        opp_lane = gs.players['opp'].lane('support')
        opp_lane[0].damage = 1
        self._deploy(gs, actions, 'isu152')
        self.assertNotIn(ours, gs.players['self'].units_on_board(), '受伤的友方单位也要消灭（R3）')
        self.assertNotIn(opp_lane[0], gs.players['opp'].units_on_board())
        self.assertIn(opp_lane[1], gs.players['opp'].units_on_board(), '未受伤者不动')
        board = [u.card_id for u in gs.players['self'].units_on_board()]
        self.assertIn('isu152', board, '「其他」不含本单位自己')
        records = [r for r in getattr(gs, 'deploy_triggers', []) if r['template']]
        self.assertEqual(records[0]['result']['count'], 2, records)

    def test_isuzu_deploy_without_damaged_units_changes_nothing(self):
        gs, actions = self._setup({
            'self': {'cp': 30, 'hand': ['isu152']},
            'opp': {'cp': 30, 'support': ['102nd_rifles', '16th_rifles']}})
        before = sorted(u.inst for u in gs.players['opp'].units_on_board())
        self._deploy(gs, actions, 'isu152')
        after = sorted(u.inst for u in gs.players['opp'].units_on_board())
        self.assertEqual(before, after, '没有受伤单位 ⇒ 零改动')
        self.assertTrue(gs.players['opp'].discard == [] or
                        all(i.card_id not in ('102nd_rifles', '16th_rifles')
                            for i in gs.players['opp'].discard))

    # ── ②-2 overpower：打出＝消灭 <=2 攻击目标 + 其他同名 ────────────────
    def test_overpower_destroys_target_and_same_name(self):
        gs, actions = self._setup({
            'self': {'cp': 30, 'hand': ['overpower']},
            'opp': {'cp': 30, 'support': ['1_infantry_regiment', '1_infantry_regiment',
                                          '2nd_infantry_regiment']}})
        card = gs.players['self'].hand[0]
        lane = gs.players['opp'].lane('support')
        result = actions.play_order('self', card, target=lane[0])
        self.assertTrue(result.get('ok'), result)
        self.assertNotIn(lane[0], gs.players['opp'].units_on_board())
        self.assertNotIn(lane[1], gs.players['opp'].units_on_board(), '其他同名单位一并消灭')
        self.assertIn(lane[2], gs.players['opp'].units_on_board(), '不同名/攻击力更高的不动')
        self.assertIn(card, gs.players['self'].discard, '打出后进弃牌区')

    def test_overpower_refuses_target_above_the_limit(self):
        gs, actions = self._setup({
            'self': {'cp': 30, 'hand': ['overpower']},
            'opp': {'cp': 30, 'support': ['2nd_infantry_regiment']}})
        card = gs.players['self'].hand[0]
        target = gs.players['opp'].lane('support')[0]
        result = actions.play_order('self', card, target=target)
        self.assertFalse(result.get('ok'), result)
        self.assertIn(target, gs.players['opp'].units_on_board(), '条件不成立 ⇒ 目标仍在场')
        self.assertIn(card, gs.players['self'].hand, '未结算不得弃牌')

    def test_overpower_reads_current_attack_not_base(self):
        """攻击力取 `current_stats`（含实例修正）——基础 1 ＋ 修正 2 = 3 > 2 ⇒ 拒绝。"""
        gs, actions = self._setup({
            'self': {'cp': 30, 'hand': ['overpower']},
            'opp': {'cp': 30, 'support': ['1_infantry_regiment']}})
        card = gs.players['self'].hand[0]
        target = gs.players['opp'].lane('support')[0]
        target.attack_delta = 2
        result = actions.play_order('self', card, target=target)
        self.assertFalse(result.get('ok'), result)
        self.assertIn(target, gs.players['opp'].units_on_board())

    # ── ②-3 target_acquired：先真打一次，再打出 ─────────────────────────
    def test_target_acquired_after_a_real_attack(self):
        gs, actions = self._setup({
            'self': {'cp': 30, 'hand': ['target_acquired'],
                     'frontline': ['1_infantry_regiment']},
            'opp': {'cp': 30, 'support': ['2nd_infantry_regiment',
                                          '2nd_infantry_regiment']}})
        attacker = gs.players['self'].units_on_board()[0]
        lane = gs.players['opp'].lane('support')
        attacked = lane[0]
        Combat(actions).attack('self', attacker, target=attacked)
        self.assertIn(attacked.inst,
                      (getattr(gs, 'attacked_by_turn', {}) or {}).get(gs.turn, {})
                      [attacker.inst][0]['victim'], '夹具前提：账本已记录本次攻击')
        card = gs.players['self'].hand[0]
        result = actions.play_order('self', card, target=attacked)
        self.assertTrue(result.get('ok'), result)
        self.assertNotIn(attacked, gs.players['opp'].units_on_board(), '本回合被攻击的单位离场')
        self.assertIn(lane[1], gs.players['opp'].units_on_board())

    def test_target_acquired_refuses_a_unit_that_was_not_attacked(self):
        gs, actions = self._setup({
            'self': {'cp': 30, 'hand': ['target_acquired'],
                     'frontline': ['1_infantry_regiment']},
            'opp': {'cp': 30, 'support': ['2nd_infantry_regiment',
                                          '2nd_infantry_regiment']}})
        attacker = gs.players['self'].units_on_board()[0]
        lane = gs.players['opp'].lane('support')
        Combat(actions).attack('self', attacker, target=lane[0])
        card = gs.players['self'].hand[0]
        result = actions.play_order('self', card, target=lane[1])
        self.assertFalse(result.get('ok'), result)
        self.assertIn('没有被攻击', result.get('reason', ''), result)
        self.assertIn(lane[1], gs.players['opp'].units_on_board(), '拒绝时零改动')

    # ── ②-4 upgrade：消灭友方坦克 → 随机加入花费 +3 的同国坦克 ────────────
    def test_upgrade_replaces_the_tank_in_the_same_slot(self):
        gs, actions = self._setup({
            'self': {'cp': 30, 'hand': ['upgrade'],
                     'support': ['1_infantry_regiment', 'panzer_ib']},
            'opp': {'cp': 30}})
        card = gs.players['self'].hand[0]
        lane = gs.players['self'].lane('support')
        target = lane[1]
        result = actions.play_order('self', card, target=target)
        self.assertTrue(result.get('ok'), result)
        self.assertNotIn(target, gs.players['self'].units_on_board(), '被消灭')
        self.assertIn(result['picked'], result['candidates'])
        row = self.facts.get(result['picked'])
        self.assertEqual(row['type'], 'tank')
        self.assertEqual(row['faction'], self.facts.get('panzer_ib')['faction'])
        self.assertEqual(row['cost'], self.facts.get('panzer_ib')['cost'] + 3)
        self.assertEqual(lane[1].card_id, result['picked'], '加入同一阵线的同一格位')
        self.assertEqual(lane[0].card_id, '1_infantry_regiment', '旁的格子不动')

    def test_upgrade_refuses_when_no_candidate_exists(self):
        gs, actions = self._setup({
            'self': {'cp': 30, 'hand': ['upgrade'], 'support': ['t26_fi']},
            'opp': {'cp': 30}})
        card = gs.players['self'].hand[0]
        target = gs.players['self'].lane('support')[0]
        result = actions.play_order('self', card, target=target)
        self.assertFalse(result.get('ok'), result)
        self.assertIn(target, gs.players['self'].units_on_board(), '零改动（不先消灭再发现无候选）')
        self.assertIn(card, gs.players['self'].hand)

    def test_upgrade_refuses_an_enemy_tank(self):
        gs, actions = self._setup({
            'self': {'cp': 30, 'hand': ['upgrade'], 'support': ['1_infantry_regiment']},
            'opp': {'cp': 30, 'support': ['panzer_ib']}})
        card = gs.players['self'].hand[0]
        target = gs.players['opp'].lane('support')[0]
        result = actions.play_order('self', card, target=target)
        self.assertFalse(result.get('ok'), result)
        self.assertIn('阵营不符', result.get('reason', ''), result)
        self.assertIn(target, gs.players['opp'].units_on_board(), '零改动')

    def test_upgrade_refuses_a_non_tank_friendly_target(self):
        gs, actions = self._setup({
            'self': {'cp': 30, 'hand': ['upgrade'],
                     'support': ['1_infantry_regiment', 'panzer_ib']},
            'opp': {'cp': 30}})
        card = gs.players['self'].hand[0]
        target = gs.players['self'].lane('support')[0]
        result = actions.play_order('self', card, target=target)
        self.assertFalse(result.get('ok'), result)
        self.assertIn('不是坦克', result.get('reason', ''), result)
        self.assertIn(target, gs.players['self'].units_on_board(), '零改动')
        self.assertIn(card, gs.players['self'].hand)

    def test_upgrade_uses_the_engine_seeded_rng(self):
        """同种子两次独立运行取同一张；不同种子仍在候选集内（随机源＝注入的 `actions.rng`）。"""
        picks = []
        for _ in range(2):
            gs, actions = self._setup({
                'self': {'cp': 30, 'hand': ['upgrade'], 'support': ['panzer_ib']},
                'opp': {'cp': 30}})
            actions.rng = Rng(11)
            card = gs.players['self'].hand[0]
            target = gs.players['self'].lane('support')[0]
            result = actions.play_order('self', card, target=target)
            self.assertTrue(result.get('ok'), result)
            self.assertEqual(result['rng'], 'actions.rng')
            picks.append(result['picked'])
        self.assertEqual(picks[0], picks[1], '同种子必须同结果')
        gs, actions = self._setup({
            'self': {'cp': 30, 'hand': ['upgrade'], 'support': ['panzer_ib']},
            'opp': {'cp': 30}})
        actions.rng = Rng(99)
        card = gs.players['self'].hand[0]
        target = gs.players['self'].lane('support')[0]
        result = actions.play_order('self', card, target=target)
        self.assertIn(result['picked'], result['candidates'])

    # ── ③ 同种子回放一致 ─────────────────────────────────────
    def test_same_seed_replay_is_consistent(self):
        """同种子 + 同一动作序列 ⇒ 逐字段一致（独立两局重放同一份动作）。

        这是「回放一致」的**可直接验证形式**：两局各自从同一份 spec 建盘、注入同一颗种子、
        走同一个动作，然后比较召唤结果、盘面与日志。随机源＝`actions.rng`（注入的引擎种子源）。
        """
        snapshots = []
        for _ in range(2):
            gs, actions = self._setup({
                'self': {'cp': 30, 'hand': ['upgrade'], 'support': ['panzer_ib']},
                'opp': {'cp': 30, 'support': ['2nd_infantry_regiment']}})
            actions.rng = Rng(23)
            card = gs.players['self'].hand[0]
            target = gs.players['self'].lane('support')[0]
            result = actions.play_order('self', card, target=target)
            self.assertTrue(result.get('ok'), result)
            snapshots.append((result['picked'],
                              [(u.card_id, u.inst) for u in gs.players['self'].units_on_board()],
                              [row for row in gs.log if row[0].startswith('destroy')]))
        self.assertEqual(snapshots[0], snapshots[1], '同种子两次独立运行必须逐字段一致')

    def test_session_gates_are_reported_not_bypassed(self):
        """会话（`SimulationSession`）的两道**共享白名单**还没收录本层卡片，如实记录：

          · 需要目标的指令不在 `match_session.SESSION_DIRECT_ORDER_TEXT` ⇒ 拒绝执行；
          · 单位部署后 `machine_turn_support.unsupported_board` 认为「完整回合触发未接入」 ⇒ 拒绝部署。

        两条都不影响 `Actions.play_order`／`Actions.deploy`（本文件其余用例已端到端证明）。
        Lead 一旦补上白名单/支持表，本测试会**变红**——那是提示同步更新这里的现状钉。
        """
        sim = SimulationSession({'active': 'self',
            'self': {'cp': 30, 'slots': 10, 'hand': ['target_acquired'],
                     'frontline': ['1_infantry_regiment'], 'deck': ['production_order']},
            'opp': {'cp': 30, 'slots': 10, 'support': ['2nd_infantry_regiment'],
                    'deck': ['production_order']}},
            facts=self.facts, seed=5)
        order = sim.gs.players['self'].hand[0]
        victim = sim.gs.players['opp'].lane('support')[0]
        refused = sim.execute('self', {'kind': 'play_order', 'inst': order.inst,
                                       'target': victim.inst})
        self.assertFalse(refused.get('ok'), refused)
        self.assertIn('直接执行清单', refused.get('reason', ''), refused)

        sim2 = SimulationSession({'active': 'self',
            'self': {'cp': 30, 'slots': 10, 'hand': ['114th_infantry_regiment'], 'deck': ['production_order']},
            'opp': {'cp': 30, 'slots': 10, 'deck': ['production_order']}},
            facts=self.facts, seed=5)
        unit = sim2.gs.players['self'].hand[0]
        ok2 = sim2.execute('self', {'kind': 'deploy', 'inst': unit.inst,
                                    'zone': 'support'})
        # 轮 350（W-01）：亡计 17 张接入后无未支持单位 ⇒ 该门禁空转，部署正常允许。
        self.assertTrue(ok2.get('ok'), ok2)


if __name__ == '__main__':
    unittest.main(verbosity=2)
