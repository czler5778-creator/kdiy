"""召唤原语测试：按卡名造单位入场（task-25 第 18 轮）。

生产物
------
  · `tools/sim/spawn_ops.py` —— 召唤原语（按卡名造实例并落位）。
  · `tools/sim/effects_spawn.py` —— 两条形状模板（`spawn_same_lane`／`spawn_adjacent`）。

本测试逐项钉住（全部为**只读**验证，不改任何既有文件）：

  1. **接线 5 张**（真实牌文取自卡池，不手抄）：
     · `25th_infantry_regiment`／`bp43_armored_train`／`uusimaa_regiment` → `spawn_same_lane`
       （「将 1 个“X”加入同一阵线。」＝来源单位**所在阵线**的空格）
     · `tupolev_tb3`／`f4f4_wildcat` → `spawn_adjacent`
       （「将 N 个“X”加入（本单位）相邻处。」＝来源单位的**紧邻空格**）
  2. **占地正确**：逐卡核对"新实例落在哪一格"，相邻口径与 `position_rules`（R11）一致。
  3. **反例**：卡名不存在／不是单位／格位被占／越界 → `ok=False` 且**零状态改动**。
  4. **满员如实**：`spawn_adjacent` 放不下 → 整条拒绝（`refuse`，零改动）；
     `spawn_same_lane` 满员 → `stop` 并如实回报 `shortfall`。
  5. **影响面**：两条正则在全库**只命中这 5 张**，且这 5 张此前编译为 `None`
     （不抢任何既有模板）。
  6. **不消费随机**：召唤前后牌库 RNG 计数不变。

## 本轮**不改既有文件**，因此有一处"接线了但端到端还跑不到"（如实登记，不掩饰）

  · `25th_infantry_regiment`：牌文头「友方回合结束时，」能被 `event_program.HEADS['turn_end']`
    匹配（`match=True`），但 `plan_body('将 1 个“轻步兵”加入同一阵线。')` 返回 **None**
    ⇒ 回合结束派发点在**正文规划层**就放弃了，模板永远收不到调用。
  · `bp43_armored_train`／`uusimaa_regiment`：牌文在多句之后（「无法攻击。友方回合结束时，…」／
    「友方“游击队员”…+4。友方回合结束时，…」），`HEADS['turn_end']` 用 `fullmatch` 锚定整段
    ⇒ `match=False`，连头都匹配不到。

  上述三张的**模板与落点行为**在本测试里用直接调用逐张验证为正确；端到端要生效需要**既有文件**
  的最小改动（由 Lead 决定，见交付回报）：
    1. `tools/sim/event_program.py` 的正文形状表里加一条
       「将 N 个“X”加入同一阵线。」→ 调 `effect_registry.build('spawn_same_lane', …)`；
    2. 头匹配从 `fullmatch` 放宽为"允许句首声明子句在前"（或对多句牌文逐句尝试头匹配）。
  `f4f4_wildcat`／`tupolev_tb3` **不需要**既有文件改动：前者由既有的
  `event_hooks.on_unit_moved`（移至前线派发点）调用，后者由 `deploy_effects.DeployEffectRule`
  调用（两者都已按 `compile_effect` 结果派发）。

证据：`artifacts/sim/spawn-mechanism-20261008/spawn.json`
跑法：`python -X utf8 tools/sim/test_sim_spawn.py`
"""
import hashlib
import json
import os
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
SIM = ROOT / 'tools' / 'sim'
sys.path.insert(0, str(SIM))
import effect_lang  # noqa: E402
import effect_registry  # noqa: E402
import effects_spawn  # noqa: E402
import event_program  # noqa: E402
import position_rules  # noqa: E402
import spawn_ops  # noqa: E402
from actions import Actions  # noqa: E402
from facts import FRONTLINE, SUPPORT, CardFacts  # noqa: E402
from scenario import build_state  # noqa: E402
from triggers import RuleRegistry  # noqa: E402

EVIDENCE_DEFAULT = ROOT / 'artifacts' / 'sim' / 'spawn-mechanism-20261008'
# ── 运行时读数（卡池/口径变化必须显式重裁） ──────────────────────────
SAME_LANE_CARDS = ('25th_infantry_regiment', 'bp43_armored_train', 'uusimaa_regiment')
ADJACENT_CARDS = ('f4f4_wildcat', 'tupolev_tb3')
WIRED_CARDS = SAME_LANE_CARDS + ADJACENT_CARDS
EXPECTED_SAME_LANE_HITS = 3
EXPECTED_ADJACENT_HITS = 2
# 卡名 → 被召唤出的卡号（由卡池按名解析，测试里复核）
EXPECTED_SPAWNED = {
    '25th_infantry_regiment': 'light_infantry',
    'bp43_armored_train': 'light_infantry',
    'uusimaa_regiment': 'sissi',
    'f4f4_wildcat': 'brewster_f2a',
    'tupolev_tb3': 'i16_ishak',
}
# 明确拒绝（列名 + 理由）
REFUSED = {
    'frozen_assets': '第二个子句「使其具有闪击和收缴」没做（当前被 grant_keyword 半编译命中）',
    'decisive_defense': '落点是“总部相邻处”且要改攻击目标绑定',
    'depths_of_winter': '数量是“等量”，需与上一句结果绑定（结果账本）',
    'airdrop': '含条件从句「若前线没有单位」且落点是前线',
}


def module_hashes():
    out = {}
    for name in ('spawn_ops.py', 'effects_spawn.py'):
        out[name] = hashlib.sha256((SIM / name).read_bytes()).hexdigest()
    return out


def make_gs(card, *, board=(), hand_extra=()):
    spec = {'self': {'slots': 12, 'cp': 30, 'support': list(board),
                     'hand': [card] + list(hand_extra), 'deck': ['production_order'] * 8},
            'opp': {'slots': 12, 'cp': 30, 'hq': 20, 'hand': [],
                    'deck': ['production_order'] * 8}}
    return build_state(CardFacts(), spec)


def spawn_via_template(card, *, source_index, board=()):
    """把 `card` 放到 support[source_index]，再直接跑它的模板（target=source）。

    `board` 用于预置其它单位（例如占住相邻格）。
    直接调用是**故意**的：这 3 张"回合结束"卡的端到端派发点在既有文件里（见模块 docstring
    的登记），本轮不改既有文件，所以只能在模板层逐张验证"确实入场、占地正确"。
    """
    facts = CardFacts()
    gs = make_gs(card, board=board)
    actions = Actions(gs, RuleRegistry().as_actions_rules())
    compiled = effect_lang.compile_effect(facts.get(card)['effect'], facts.get(card)['type'])
    inst = next(i for i in gs.players['self'].hand if i.card_id == card)
    gs.players['self'].place(inst, SUPPORT, source_index)
    gs.players['self'].hand.remove(inst)
    log_from = len(gs.log)
    result = compiled['run'](actions, 'self', target=inst)
    deck = getattr(gs, '_draw_deck', None)
    return {
        'template': compiled['name'],
        'result': result,
        'source_index': source_index,
        'lane': [(i.inst, i.card_id) if i else None for i in gs.players['self'].support],
        'frontline': [(i.inst, i.card_id) if i else None
                      for i in gs.players['self'].frontline],
        'log_kinds': [e[0] for e in gs.log[log_from:]],
        'rng_calls': getattr(getattr(deck, 'rng', None), 'calls', None),
    }


def _run_placed(card, *, source_index, board=()):
    """`spawn_via_template` 的薄封装：只保留"结果 + 阵线"两组读数（供满员场景用）。"""
    reading = spawn_via_template(card, source_index=source_index, board=board)
    return {'result': reading['result'], 'lane': reading['lane']}


class SpawnMechanismTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.hashes_before = module_hashes()
        cls._findings = None

    @classmethod
    def findings(cls):
        if cls._findings is not None:
            return cls._findings
        facts = cls.facts
        # ① 注册与命中
        registry = effect_registry.state()
        wiring = {}
        for card_id in WIRED_CARDS:
            text = facts.get(card_id)['effect']
            compiled = effect_lang.compile_effect(text, facts.get(card_id)['type'])
            wiring[card_id] = {'text': text, 'template': (compiled or {}).get('name')}
        same_lane_hits = [cid for cid in sorted(facts.catalog.cards)
                          if effects_spawn._SAME_LANE_RE.search(
                              facts.get(cid)['effect'] or '')]
        adjacent_hits = [cid for cid in sorted(facts.catalog.cards)
                         if effects_spawn._ADJACENT_RE.search(
                             facts.get(cid)['effect'] or '')]
        # ③ 正例逐卡占地
        positives = {}
        for card_id in SAME_LANE_CARDS:
            positives[card_id] = spawn_via_template(card_id, source_index=0)
        # tupolev 要 2 个紧邻空格：source 放中间格 [1] → 落 [0] 与 [2]
        positives['tupolev_tb3'] = spawn_via_template('tupolev_tb3', source_index=1)
        positives['f4f4_wildcat'] = spawn_via_template('f4f4_wildcat', source_index=1)
        # ④ 满员/不足
        lane_full = _run_placed('25th_infantry_regiment', source_index=0,
                                board=[None, '104th_infantry_regiment',
                                       '104th_infantry_regiment',
                                       '104th_infantry_regiment'])
        adjacent_blocked = _run_placed('tupolev_tb3', source_index=1,
                                       board=['104th_infantry_regiment', None,
                                              '104th_infantry_regiment'])
        # ⑤ 负例：零状态改动
        negatives = {}
        for card_id in WIRED_CARDS:
            gs = make_gs(card_id)
            actions = Actions(gs, RuleRegistry().as_actions_rules())
            before = [(i.inst, i.card_id) if i else None
                      for i in gs.players['self'].support]
            compiled = effect_lang.compile_effect(facts.get(card_id)['effect'],
                                                  facts.get(card_id)['type'])
            result = compiled['run'](actions, 'self', target=None)
            negatives[card_id] = {
                'ok': result.get('ok'), 'reason': result.get('reason'),
                'lane_unchanged': before == [(i.inst, i.card_id) if i else None
                                             for i in gs.players['self'].support],
                'log_unchanged': gs.log == []}
        # spawn_ops 直调负例
        gs = make_gs('104th_infantry_regiment')
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        occupied = gs.new_instance('104th_infantry_regiment', 'self', SUPPORT)
        gs.players['self'].place(occupied, SUPPORT, 0)
        direct = {
            'unknown_card_id': spawn_ops.spawn_unit(actions, 'self', 'no_such_card'),
            'order_card': spawn_ops.spawn_unit(actions, 'self', 'area_bombardment'),
            'occupied_slot': spawn_ops.spawn_unit(actions, 'self', '104th_infantry_regiment',
                                                  SUPPORT, 0),
            'out_of_range': spawn_ops.spawn_unit(actions, 'self', '104th_infantry_regiment',
                                                 SUPPORT, 9),
            'bad_zone': spawn_ops.spawn_unit(actions, 'self', '104th_infantry_regiment',
                                             'hand'),
            'resolve_missing': spawn_ops.resolve_named_unit(facts, '不存在的单位').__dict__,
            'resolve_order': spawn_ops.resolve_named_unit(
                facts, facts.get('area_bombardment')['name']).__dict__,
        }
        lane_after = [(i.inst, i.card_id) if i else None
                      for i in gs.players['self'].support]
        # ⑥ 端到端可达性（如实登记）
        reachability = {}
        for card_id in WIRED_CARDS:
            text = (facts.get(card_id)['effect'] or '').strip()
            head = event_program.HEADS['turn_end'].fullmatch(text)
            reachability[card_id] = {
                'turn_end_head_match': bool(head),
                'plan_turn_end': (event_program.plan_turn_end(text) is not None),
                'plan_body_of_body': (event_program.plan_body(head.group('body'))
                                      is not None) if head else None}
        cls._findings = {
            'hashes_before': cls.hashes_before,
            'registry': {'discovered': 'effects_spawn' in registry['discovered_modules'],
                         'has_spawn_same_lane': 'spawn_same_lane' in registry['names'],
                         'has_spawn_adjacent': 'spawn_adjacent' in registry['names']},
            'wiring': wiring,
            'same_lane_hits': same_lane_hits,
            'adjacent_hits': adjacent_hits,
            'positives': positives,
            'lane_full': lane_full,
            'adjacent_blocked': adjacent_blocked,
            'negatives': negatives,
            'direct': direct,
            'lane_after_negatives': lane_after,
            'reachability': reachability,
            'refused': REFUSED,
            'instance_id_convention': spawn_ops.INSTANCE_ID_CONVENTION,
        }
        return cls._findings

    # ── ① 接线 ───────────────────────────────────────────────────
    def test_templates_registered_and_discovered(self):
        reading = self.findings()['registry']
        self.assertTrue(reading['discovered'], 'effect_registry 必须发现 effects_spawn')
        self.assertTrue(reading['has_spawn_same_lane'])
        self.assertTrue(reading['has_spawn_adjacent'])

    def test_exactly_five_cards_wired(self):
        findings = self.findings()
        wiring = findings['wiring']
        self.assertEqual(tuple(sorted(findings['same_lane_hits'])),
                         tuple(sorted(SAME_LANE_CARDS)))
        self.assertEqual(tuple(sorted(findings['adjacent_hits'])),
                         tuple(sorted(ADJACENT_CARDS)))
        for card_id in SAME_LANE_CARDS:
            with self.subTest(card=card_id):
                self.assertEqual(wiring[card_id]['template'], 'spawn_same_lane')
        for card_id in ADJACENT_CARDS:
            with self.subTest(card=card_id):
                self.assertEqual(wiring[card_id]['template'], 'spawn_adjacent')

    def test_regexes_do_not_over_match(self):
        findings = self.findings()
        self.assertEqual(len(findings['same_lane_hits']), EXPECTED_SAME_LANE_HITS)
        self.assertEqual(len(findings['adjacent_hits']), EXPECTED_ADJACENT_HITS)
        # 明确拒绝的卡不得被这两条正则命中
        for card_id in REFUSED:
            with self.subTest(card=card_id):
                text = self.facts.get(card_id)['effect'] or ''
                self.assertFalse(effects_spawn._SAME_LANE_RE.search(text),
                                 '%s 不该被 spawn_same_lane 命中' % card_id)
                self.assertFalse(effects_spawn._ADJACENT_RE.search(text),
                                 '%s 不该被 spawn_adjacent 命中' % card_id)

    # ── ② 正例：确实入场、占地正确 ───────────────────────────────
    def test_same_lane_cards_place_into_source_lane(self):
        positives = self.findings()['positives']
        for card_id in SAME_LANE_CARDS:
            with self.subTest(card=card_id):
                reading = positives[card_id]
                result = reading['result']
                self.assertTrue(result.get('ok'), result)
                self.assertEqual(result.get('card_id'), EXPECTED_SPAWNED[card_id])
                self.assertEqual(result.get('shortfall'), 0)
                self.assertEqual(len(result.get('placed') or []), 1)
                # 来源在 [0] ⇒ 召唤物应落 [1]，且同一阵线
                self.assertEqual(reading['lane'][0][1], card_id)
                self.assertEqual(reading['lane'][1][1], EXPECTED_SPAWNED[card_id])
                self.assertEqual(reading['log_kinds'].count('spawn_unit'), 1)
                # 不占前线
                self.assertEqual([c for c in reading['frontline'] if c], [])

    def test_adjacent_cards_land_on_immediate_neighbours(self):
        positives = self.findings()['positives']
        # tupolev_tb3：source 在 [1]，count=2 ⇒ 应落 [0] 与 [2]（两个紧邻格）
        tupolev = positives['tupolev_tb3']
        result = tupolev['result']
        self.assertTrue(result.get('ok'), result)
        self.assertEqual(result.get('card_id'), 'i16_ishak')
        self.assertEqual(result.get('shortfall'), 0)
        self.assertEqual(len(result.get('placed') or []), 2)
        self.assertEqual(tupolev['lane'][1][1], 'tupolev_tb3')
        self.assertEqual(tupolev['lane'][0][1], 'i16_ishak')
        self.assertEqual(tupolev['lane'][2][1], 'i16_ishak')
        # f4f4_wildcat：count=1，source 在 [1] ⇒ 落第一个可用紧邻格 [0]
        wildcat = positives['f4f4_wildcat']
        self.assertTrue(wildcat['result'].get('ok'), wildcat['result'])
        self.assertEqual(wildcat['result'].get('card_id'), 'brewster_f2a')
        self.assertEqual(wildcat['lane'][1][1], 'f4f4_wildcat')
        self.assertEqual(wildcat['lane'][0][1], 'brewster_f2a')

    def test_adjacency_uses_position_rules(self):
        """相邻口径必须与 `position_rules`（R11：紧邻格、不跨空位）一致。"""
        gs = make_gs('104th_infantry_regiment',
                     board=['104th_infantry_regiment', None, None])
        source = gs.players['self'].support[0]
        # 空位在 [1]：紧邻 ⇒ 相邻可用格是 [1]；[2] 不是紧邻（跨了空位）
        self.assertEqual(spawn_ops.adjacent_free_index(gs, source), 1)
        self.assertEqual(position_rules.neighbor_instances(gs, source), [])
        # 在 [1] 放一个后，[0] 的紧邻就变成 [1]（有单位）
        other = gs.new_instance('104th_infantry_regiment', 'self', SUPPORT)
        gs.players['self'].place(other, SUPPORT, 1)
        self.assertEqual([i.inst for i in position_rules.neighbor_instances(gs, source)],
                         [other.inst])
        self.assertEqual(spawn_ops.adjacent_free_index(gs, source), None,
                         '两侧紧邻格都不可用时应为 None')

    def test_same_lane_helper_is_lowest_index(self):
        gs = make_gs('104th_infantry_regiment',
                     board=[None, '104th_infantry_regiment', None, None])
        source = gs.players['self'].support[1]
        self.assertEqual(spawn_ops.same_lane_free_index(gs, source), 0)

    # ── ③ 反例：零状态改动 ───────────────────────────────────────
    def test_missing_source_is_refused_with_no_change(self):
        for card_id, reading in self.findings()['negatives'].items():
            with self.subTest(card=card_id):
                self.assertFalse(reading['ok'], '没有来源单位时必须拒绝')
                self.assertTrue(reading['lane_unchanged'])
                self.assertTrue(reading['log_unchanged'])

    def test_spawn_ops_refusals_are_zero_change(self):
        direct = self.findings()['direct']
        for key in ('unknown_card_id', 'order_card', 'occupied_slot', 'out_of_range',
                    'bad_zone'):
            with self.subTest(case=key):
                self.assertFalse(direct[key].get('ok'), '%s 必须拒绝' % key)
        self.assertIn('卡池里没有', direct['unknown_card_id']['reason'])
        self.assertIn('不是单位', direct['order_card']['reason'])
        self.assertIn('不可用', direct['occupied_slot']['reason'])
        self.assertIn('不可用', direct['out_of_range']['reason'])
        self.assertFalse(direct['resolve_missing']['ok'])
        self.assertFalse(direct['resolve_order']['ok'])
        self.assertEqual(direct['resolve_order']['candidate_ids'],
                         ('area_bombardment',))
        # 直调全部失败后，盘面只有那一个既有单位（实例号随场景计数器变化，故只断言卡号与数量）
        survivors = [c for c in self.findings()['lane_after_negatives'] if c]
        self.assertEqual(len(survivors), 1)
        self.assertEqual(survivors[0][1], '104th_infantry_regiment')
        self.assertRegex(survivors[0][0], r'^104th_infantry_regiment#\d+$')

    # ── ④ 满员如实 ───────────────────────────────────────────────
    def test_lane_full_is_reported_honestly(self):
        reading = self.findings()['lane_full']
        result = reading['result']
        self.assertFalse(result.get('ok'), '阵线满时不得凭空生成')
        self.assertEqual(result.get('shortfall'), 1)
        self.assertEqual(result.get('placed'), [])
        self.assertEqual(len([c for c in reading['lane'] if c]), 4)

    def test_adjacent_insufficient_space_refuses_whole_effect(self):
        reading = self.findings()['adjacent_blocked']
        result = reading['result']
        self.assertFalse(result.get('ok'))
        self.assertEqual(result.get('shortfall'), 2)
        self.assertEqual(result.get('placed'), [],
                         'refuse 语义：一张都不放（零状态改动）')
        self.assertIn('紧邻格', result.get('reason'))

    # ── ⑤ 不消费随机 ─────────────────────────────────────────────
    def test_spawn_does_not_consume_rng(self):
        for card_id, reading in self.findings()['positives'].items():
            with self.subTest(card=card_id):
                # 召唤前后牌库 RNG 计数一致（None 表示该场景没有牌库 RNG 对象）
                self.assertIn(reading['rng_calls'], (None, 0))

    # ── ⑥ 端到端可达性如实登记 ───────────────────────────────────
    def test_end_to_end_reachability_registered(self):
        reading = self.findings()['reachability']
        # 这三张"回合结束"卡在本轮**改不了既有文件**的前提下端到端跑不到
        # 第 22 轮：Lead 已按 task-25 的建议放宽 `event_program`
        # （正文形状表加 spawn_same_lane ＋ turn_end 头允许一个前置声明句）⇒ 现在**已可派发**，
        # 本断言按其"若已可派发，请更新本断言与回报"的要求翻转为 True。
        self.assertTrue(reading['25th_infantry_regiment']['plan_turn_end'],
                         '若已可派发，请更新本断言与回报')
        self.assertTrue(reading['25th_infantry_regiment']['turn_end_head_match'])
        # 第 22 轮：正文形状表已加 `spawn_same_lane` ⇒ `plan_body` 现在**能**规划出该步
        self.assertTrue(reading['25th_infantry_regiment']['plan_body_of_body'],
                        '第 22 轮后正文形状表已覆盖「将 N 个“X”加入同一阵线。」')
        for card_id in ('bp43_armored_train', 'uusimaa_regiment'):
            with self.subTest(card=card_id):
                # 第 22 轮：头放宽后这两张**也能匹配**了（它们此前因 `fullmatch` 锚定整段而落空）。
                self.assertTrue(reading[card_id]['turn_end_head_match'],
                                '多句牌文的头已在第 22 轮放宽后可匹配')
        # adjacent 两张的派发点在既有执行器里，编译已具备 ⇒ 可达
        for card_id in ADJACENT_CARDS:
            c = effect_lang.compile_effect(self.facts.get(card_id)['effect'],
                                           self.facts.get(card_id)['type'])
            self.assertIsNotNone(c)

    # ── 证据落盘 ─────────────────────────────────────────────────
    def test_evidence_written(self):
        findings = self.findings()
        payload = {
            'schema': 1,
            'scope': ('召唤原语：按卡名造单位入场（spawn_ops.py ＋ effects_spawn.py）；'
                      '只新增文件，不改既有文件'),
            'source_hashes_before': findings['hashes_before'],
            'source_hashes_after': module_hashes(),
            'source_stable_during_run': module_hashes() == findings['hashes_before'],
            'instance_id_convention': findings['instance_id_convention'],
            'wiring_table': findings['wiring'],
            'wiring_count': len(findings['wiring']),
            'regex_hits': {'spawn_same_lane': findings['same_lane_hits'],
                           'spawn_adjacent': findings['adjacent_hits']},
            'positive_cases': findings['positives'],
            'lane_full_case': findings['lane_full'],
            'adjacent_blocked_case': findings['adjacent_blocked'],
            'negative_cases': findings['negatives'],
            'spawn_ops_direct_refusals': findings['direct'],
            'refused_table': findings['refused'],
            'end_to_end_reachability': findings['reachability'],
            'conclusion': {
                '接线张数': len(findings['wiring']),
                '接线卡号': sorted(findings['wiring']),
                'primitive_verified': [
                    '卡名→卡号解析：缺失卡名/非单位 → 拒绝且零改动',
                    '落位：same_lane 取来源所在阵线最小空格；adjacent 取紧邻格（position_rules R11）',
                    '实例 id 走 gs.new_instance（<卡号>#<计数>），与既有路径同源',
                    '满员：adjacent 整条拒绝；same_lane stop 并如实回报 shortfall',
                    '不消费随机',
                ],
                'needs_existing_file_change': [{
                    'file': 'tools/sim/event_program.py',
                    'why': '25th_infantry_regiment 的回合结束头能匹配，但 plan_body 不认识'
                           '「将 N 个“X”加入同一阵线。」⇒ 派发点在正文规划层放弃',
                    'minimal_change': '给正文形状表加一条「将 N 个“X”加入同一阵线。」→ 调用 '
                                      "effect_registry.build('spawn_same_lane', …)",
                }, {
                    'file': 'tools/sim/event_program.py',
                    'why': 'bp43_armored_train／uusimaa_regiment 的回合结束头在多句之后，'
                           "HEADS['turn_end'] 用 fullmatch 锚定整段 ⇒ 头都匹配不到",
                    'minimal_change': '头匹配放宽为允许句首声明子句在前，或对多句牌文逐句尝试头匹配',
                }],
            },
        }
        evidence_dir = pathlib.Path(os.environ.get('KARDS_SIM_EVIDENCE_DIR',
                                                   str(EVIDENCE_DEFAULT)))
        evidence_dir.mkdir(parents=True, exist_ok=True)
        path = evidence_dir / 'spawn.json'
        path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding='utf-8')
        data = json.loads(path.read_text(encoding='utf-8'))
        self.assertEqual(data['wiring_count'], len(WIRED_CARDS))
        self.assertEqual(sorted(data['wiring_table']), sorted(WIRED_CARDS))


if __name__ == '__main__':
    unittest.main(verbosity=2)
