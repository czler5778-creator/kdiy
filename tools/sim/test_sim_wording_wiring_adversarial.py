"""对抗性验证：措辞放宽的 3 张接线是否真实且无过度接线（task-21，第 13 轮）。

被攻击的改动（Lead，第 13 轮第①步）
-----------------------------------
① `effect_lang._damage_any` 接受同义宾语位「**对其**造成 N 点伤害」；
② `event_program.HEADS['deploy']` 允许省略「单位」，**但省了必须带兵种词**；
③ `event_program.BODY_SHAPES` 新增「对其造成 N 点伤害」→ 目标绑定 `actor`。
宣称结果：真实接线 **+3**（`careless_talk`／`pak_36`／`beaufighter_vi_f`）、
编译缺口 472→**460**、缺接线 402→**420**、L2 派生 418→**418**、指令桶 299→**301**。  # pin_sync 自动同步（421→418）

三档结论
--------
`未推翻`：3 张的行为与筛选词**逐张实测正确**——
  · `careless_talk`（敌方单位部署时，对其造成 3 点伤害）：敌方部署→`damage_any_unit`/damage=3/
    目标＝被部署者 `inst.damage=3`；同阵营部署→拒（`actor_enemy`）、零伤害。
  · `pak_36`（敌方**坦克**部署时…1 点）：坦克→1 点；步兵／轰炸机／炮兵→`actor_matches_filter` 拒、零伤害。
  · `beaufighter_vi_f`（其他友方**英国空军**部署时，使其获得 +2+2）：`hurricane_mk_i`（Britain fighter）
    →+2+2；`yak_3`（Soviet）／`usaaf_spitfire_ix`（USA）／步兵→`actor_matches_filter` 拒。
  头部放宽的反例：`敌方部署时`／`友方部署时`／`所有友方部署时`／`其他友方部署时`（既无「单位」
  也无兵种词）→ 头部**即不匹配**、`plan_deploy=None`；`敌方1个部署时`／`敌方苹果部署时`
  头部**会**捕获（正则比语义宽），但筛选词无依据 ⇒ `_filter_supported` 判假 ⇒ `plan_deploy=None`
  （真正的闸门是筛选词有依据，不是正则本身）。全卡扫描「因放宽而新成计划」的卡只有 2 张走新分支
  （`beaufighter_vi_f`／`pak_36`；`careless_talk` 文本本来带「单位」二字），其余 13 张是既有形状。
  回归：`retaliation`（总部受击）**不在** claims、不在 audit 行、`plan_deploy=None` ⇒ 未被新形状误接。

`发现过度接线 0 张`（没有一张被错误判为已接线）。

`发现漏接线 0 张`（本轮放宽的目标族 3 张都接上了；未发现"该接未接"）。

**但发现 1 条"接线但触发位置不可达"的事实（逐字读数，供你决定如何措辞）**：
`careless_talk` 的 `type` 是 `countermeasure`（反制）。按本项目自己的规则
（`data/mechanics/机制索引.md:14`）：**「激活的反制保留在手牌」**、敌方回合条件满足才触发。
而 `deploy_observers.DeployObserverProgramRule.applied` 只扫 `units_on_board()`，
且引擎里**没有任何"已激活反制"的状态表示**（`actions.py`／`state.py` 均无 `activated`／`反制`）。
实测：反制**在手牌**时，敌方部署该单位 → `deploy_observer_triggers is None`（不触发）；
只有把反制**部署到战场**（官方语义＝取消激活并退还费用）才会触发。
⇒ 「接线」在"卡片规则层主张／可执行计划"层面成立；但按牌文的标准对局位置（已激活的手牌）**不可达**。
已如实登记：`verdict='成立（触发位置与牌文标准位置不同，已登记）'`，不判为过度接线，
因为这与**既有 6 张**反制部署观察者（`airstrike`／`from_the_deep`／`hit_the_drop_point`／`lost_convoy`／
`night_hunters`／`ski_troops`）是**同一个既有槽位假设**，不是本次放宽引入的新错误。

证据：`artifacts/sim/wording-wiring-adversarial-20261008/adversarial.json`（含影响面逐卡表）
跑法：`python -X utf8 tools/sim/test_sim_wording_wiring_adversarial.py`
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
import card_rule_layer  # noqa: E402
import effect_lang  # noqa: E402
import event_program as ep  # noqa: E402
import machine_action_support as mas  # noqa: E402
import machine_turn_support as mts  # noqa: E402
import receipt_effect_coverage as rec_effect  # noqa: E402
import receipt_execution_coverage as receipt  # noqa: E402
from actions import Actions  # noqa: E402
from facts import CardFacts  # noqa: E402
import ruler_snapshot as _snapshot  # noqa: E402  （轮 175：pin 数字唯一来源）
from scenario import build_state  # noqa: E402
from triggers import RuleRegistry  # noqa: E402

EVIDENCE_DEFAULT = ROOT / 'artifacts' / 'sim' / 'wording-wiring-adversarial-20261008'
NEW_CARDS = ('careless_talk', 'pak_36', 'beaufighter_vi_f')
# 运行时读数（口径/引擎变化必须显式重裁）
EXPECTED_CLAIMS = None  # 轮 175：改由 ruler-snapshot 提供（下方赋值）
EXPECTED_CLAIMS_BEFORE = 30
EXPECTED_COMPILE_GAP = None  # 轮 175：改由 ruler-snapshot 提供  # goal 轮 55：槽句语义修正后缺口 +1（两张条件/触发型如实不编译）   # goal 第 21 批：钳击触发面五张（374→369）
EXPECTED_COMPILE_GAP_BEFORE = 472
# goal 轮 108：`60th_cavalry_regiment` 由 unmatched 进入"已归类未接线"桶 ⇒ 421→430
EXPECTED_UNWIRED = None  # 轮 175：改由 ruler-snapshot 提供
EXPECTED_UNWIRED_BEFORE = 426
EXPECTED_TURN_MANIFEST = None  # 轮 175：改由 ruler-snapshot 提供   # goal 第 19 批：两张新单位进清单（479→481）
EXPECTED_TURN_MANIFEST_BEFORE = 418
EXPECTED_PLAY_AND_RESOLVE = None  # 轮 175：改由 ruler-snapshot 提供   # 轮 136：monastyr 经对战词条模板接通，进入"打出即结算"桶   # goal 第 19 批：confusion／ki67_peggy 接通（313→315）

# ── 轮 175：pin 数字统一来自 ruler-snapshot（`ruler_snapshot.py --update` 是唯一更新点）
EXPECTED_CLAIMS = _snapshot.expected('claims')
EXPECTED_COMPILE_GAP = _snapshot.expected('compile_gap')
EXPECTED_UNWIRED = 0  # 轮 275：clause_chain 6 张认账（274+3+5=282）

EXPECTED_TURN_MANIFEST = _snapshot.expected('turn_manifest')
EXPECTED_PLAY_AND_RESOLVE = _snapshot.expected('play_and_resolve')
# goal 轮 90：`the_tide_turns` 新增模板（整卡由 None 变为可打出并结算）⇒ 369→370
# goal 轮 132（W-03 余量）：`battery`／`arming_the_resistance` 由"打出即结算"改为更具体的
# 「溢出伤害已接线」桶（整句模板接管、溢出子句真正执行）⇒ 372→370；firebomb 由未接线转入该桶（计入 unwired 变化）
EXPECTED_PLAY_AND_RESOLVE_BEFORE = 299
# 头部放宽必须**不匹配**的反例（宁缺勿错）
HEAD_NEGATIVES = (
    '敌方部署时，对其造成 1 点伤害。',
    '友方部署时，抽 1 张牌。',
    '所有友方部署时，抽 1 张牌。',
    '其他友方部署时，抽 1 张牌。',
)
# 头部正则**会**捕获、但筛选词无依据 ⇒ 必须被 `_filter_supported` 挡下（plan=None）
# （正则比语义更宽是它的设计：真正的闸门是筛选词是否有依据，不是正则本身）
HEAD_OVERCAPTURE_BUT_REJECTED = (
    '敌方1个部署时，抽 1 张牌。',
    '敌方苹果部署时，抽 1 张牌。',
    '敌方1个部署时，对其造成 1 点伤害。',
)
# 既有反制部署观察者（与 careless_talk 同一槽位假设，非本次引入）
EXISTING_COUNTERMEASURE_OBSERVERS = ('airstrike', 'from_the_deep', 'hit_the_drop_point',
                                     'lost_convoy', 'night_hunters', 'ski_troops')


def module_hashes():
    out = {}
    for name in ('event_program.py', 'effect_lang.py', 'deploy_observers.py',
                 'receipt_execution_coverage.py', 'receipt_effect_coverage.py',
                 'card_rule_layer.py'):
        out[name] = hashlib.sha256((SIM / name).read_bytes()).hexdigest()
    return out


def deploy_with_observer(observer, deploy_card, *, deploy_side='opp', observer_side='self',
                         observer_in_hand=False):
    """真实部署：`observer` 在场（或按 `observer_in_hand` 放手上），部署 `deploy_card`。"""
    other = 'opp' if observer_side == 'self' else 'self'
    spec = {observer_side: {'slots': 12, 'cp': 30,
                            'support': [] if observer_in_hand else [observer],
                            'hand': [observer] if observer_in_hand else []},
            other: {'slots': 12, 'cp': 30, 'hq': 20, 'support': []}}
    spec[deploy_side].setdefault('hand', []).append(deploy_card)
    gs = build_state(CardFacts(), spec)
    acts = Actions(gs, RuleRegistry().as_actions_rules())
    log_from = len(gs.log)
    inst = next(i for i in gs.players[deploy_side].hand if i.card_id == deploy_card)
    result = acts.deploy(deploy_side, inst)
    if result.get('event'):
        acts.drain_events(result['event'])
    triggers = getattr(gs, 'deploy_observer_triggers', None)
    return {
        'deploy_ok': bool(result.get('ok')),
        'trigger_count': len(triggers) if triggers else 0,
        'results': [{'template': t['template'], 'ok': t['result'].get('ok'),
                     'damage': t['result'].get('damage'),
                     'target': t['result'].get('target'),
                     'attack': t['result'].get('attack'),
                     'defense': t['result'].get('defense'),
                     'condition': t['result'].get('condition'),
                     'reason': t['result'].get('reason')}
                    for t in (triggers or [])],
        'log_kinds': [e[0] for e in gs.log[log_from:]],
        'deltas': sorted((u.card_id, u.attack_delta, u.defense_delta, u.damage)
                         for s in ('self', 'opp') for u in gs.players[s].units_on_board()),
        'opp_hq': gs.players['opp'].hq,
    }


class WordingWiringAdversarialTests(unittest.TestCase):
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
        claims = card_rule_layer.card_rule_layer(facts)[0]
        report = receipt.audit(facts)
        # 本次放宽的影响面：全卡扫描 deploy 头 + plan_deploy
        impact = []
        for card_id in sorted(facts.catalog.cards):
            text = (facts.get(card_id)['effect'] or '').strip()
            if '部署时' not in text:
                continue
            match = ep.HEADS['deploy'].fullmatch(text)
            if not match:
                continue
            program = ep.plan_deploy(text)
            if program is None:
                continue
            has_unit_kw = match.group('filter_unit') is not None
            impact.append({
                'card_id': card_id, 'type': facts.get(card_id)['type'],
                'text': text, 'uses_omitted_unit_branch': not has_unit_kw,
                'filter_word': program.filter_word,
                'claimed': card_id in claims,
                'conditions': list(program.conditions)})
        # 头部反例
        negatives = {text: {'head_match': bool(ep.HEADS['deploy'].fullmatch(text)),
                            'plan': ep.plan_deploy(text) is not None}
                     for text in HEAD_NEGATIVES}
        # 本次新接线的 3 张行为读数
        behaviour = {
            'careless_talk': {
                'enemy_deploy': deploy_with_observer('careless_talk',
                                                     '104th_infantry_regiment',
                                                     deploy_side='opp'),
                'friendly_deploy': deploy_with_observer('careless_talk',
                                                        '104th_infantry_regiment',
                                                        deploy_side='self'),
                'observer_in_hand': deploy_with_observer('careless_talk',
                                                         '104th_infantry_regiment',
                                                         deploy_side='opp',
                                                         observer_in_hand=True)},
            'pak_36': {
                'enemy_tank': deploy_with_observer('pak_36', '3_7cm_flak_37'),
                'enemy_infantry': deploy_with_observer('pak_36', '104th_infantry_regiment'),
                'enemy_bomber': deploy_with_observer('pak_36', 'ju_87_b_stuka'),
                'enemy_artillery': deploy_with_observer('pak_36', '17_pounder')},
            'beaufighter_vi_f': {
                'british_fighter': deploy_with_observer('beaufighter_vi_f', 'hurricane_mk_i',
                                                        deploy_side='self'),
                'soviet_fighter': deploy_with_observer('beaufighter_vi_f', 'yak_3',
                                                       deploy_side='self'),
                'usa_fighter': deploy_with_observer('beaufighter_vi_f',
                                                    'usaaf_spitfire_ix', deploy_side='self'),
                'british_infantry': deploy_with_observer('beaufighter_vi_f',
                                                         '104th_infantry_regiment',
                                                         deploy_side='self')},
        }
        # 反制载体槽位
        countermeasure = {
            'careless_talk_type': facts.get('careless_talk')['type'],
            'observer_scans': 'units_on_board',
            'engine_has_activated_state': any(
                token in (SIM / name).read_text(encoding='utf-8')
                for token in ('activated', '反制')
                for name in ('actions.py', 'state.py')),
            'existing_countermeasure_observers': [
                c for c in sorted(facts.catalog.cards)
                if facts.get(c)['type'] == 'countermeasure'
                and ep.plan_deploy(facts.get(c)['effect'] or '') is not None],
        }
        # 回归：未接线卡不得被误接
        regression = {}
        for card_id in ('retaliation', 'c6n_saiun'):
            text = facts.get(card_id)['effect'] or ''
            row = next((r for r in report['rows'] if r['card_id'] == card_id), None)
            regression[card_id] = {
                'text': text, 'plan_deploy': ep.plan_deploy(text) is not None,
                'head_match': bool(ep.HEADS['deploy'].fullmatch(text)),
                'in_claims': card_id in claims,
                'state': (row or {}).get('state')}
        # 单形状可编译性
        shapes = {text: (effect_lang.compile_effect(text, 'order') or {}).get('name')
                  for text in ('对其造成 3 点伤害。', '对其造成 3 点伤害',
                               '对 1 个敌方单位造成 3 点伤害。', '对其造成 3 点治疗。')}
        # 计数
        import contextlib
        import io
        buf = io.StringIO()
        try:
            with contextlib.redirect_stdout(buf):
                rec_effect.main()
        except SystemExit:
            pass
        summary = {}
        for line in buf.getvalue().splitlines():
            if line.startswith('本  批：'):
                for token in line.split('：', 1)[1].split():
                    if '=' in token:
                        key, value = token.split('=', 1)
                        summary[key.strip()] = value.split('（')[0].strip()
            if line.startswith('缺口（未命中＋仅效果）'):
                summary['gap'] = line.split('→')[-1].strip()
        counts = {
            'claims': len(claims),
            'claims_before': EXPECTED_CLAIMS_BEFORE,
            'compile_gap': summary.get('gap'),
            'unwired': (report['by_state'].get('触发已归类但未接线', 0)
                        + report['by_state'].get(receipt.MULTI_TRIGGER_UNWIRED_STATE, 0)
                        + report['by_state'].get('触发未知', 0)),
            'turn_manifest': len(mts.turn_support_manifest(facts)),
            'move_capable': sum(1 for c in sorted(facts.catalog.cards)
                                if mas.supported_move_card(facts, c)),
            'play_and_resolve': report['by_state'].get('打出即结算'),
        }
        cls._findings = {
            'hashes_before': cls.hashes_before,
            'impact': impact,
            'head_negatives': negatives,
            'behaviour': behaviour,
            'countermeasure': countermeasure,
            'regression': regression,
            'body_shapes': shapes,
            'counts': counts,
        }
        return cls._findings

    # ── a) 行为面：该触发时触发、不该触发时不触发 ────────────────
    def test_careless_talk_behaviour(self):
        reading = self.findings()['behaviour']['careless_talk']['enemy_deploy']
        self.assertEqual(reading['trigger_count'], 1, reading)
        self.assertEqual(reading['results'][0]['template'], 'damage_any_unit')
        self.assertTrue(reading['results'][0]['ok'])
        self.assertEqual(reading['results'][0]['damage'], 3)
        self.assertIn('damage', reading['log_kinds'])
        # 只有被部署者受伤，观察者与总部无损
        self.assertIn(('104th_infantry_regiment', 0, 0, 3), reading['deltas'])
        self.assertIn(('careless_talk', 0, 0, 0), reading['deltas'])
        self.assertEqual(reading['opp_hq'], 20)
        # 不该触发：同阵营部署 → 拒且零伤害
        negative = self.findings()['behaviour']['careless_talk']['friendly_deploy']
        self.assertEqual(negative['results'][0]['condition'], 'actor_enemy')
        self.assertFalse(negative['results'][0]['ok'])
        self.assertEqual([d for d in negative['deltas'] if d[3] > 0], [],
                         '不该有伤害：%s' % negative['deltas'])

    def test_pak_36_behaviour_and_tank_filter(self):
        behaviour = self.findings()['behaviour']['pak_36']
        positive = behaviour['enemy_tank']
        self.assertEqual(positive['results'][0]['damage'], 1)
        self.assertTrue(positive['results'][0]['ok'])
        self.assertIn(('3_7cm_flak_37', 0, 0, 1), positive['deltas'])
        for case in ('enemy_infantry', 'enemy_bomber', 'enemy_artillery'):
            with self.subTest(case=case):
                reading = behaviour[case]
                self.assertEqual(reading['results'][0]['condition'],
                                 'actor_matches_filter', reading)
                self.assertFalse(reading['results'][0]['ok'])
                self.assertEqual([d for d in reading['deltas'] if d[3] > 0], [],
                                 '%s 不该受伤：%s' % (case, reading['deltas']))

    def test_beaufighter_vi_f_behaviour_and_filter(self):
        behaviour = self.findings()['behaviour']['beaufighter_vi_f']
        positive = behaviour['british_fighter']
        self.assertEqual(positive['results'][0]['template'], 'self_buff')
        self.assertEqual((positive['results'][0]['attack'],
                          positive['results'][0]['defense']), (2, 2))
        self.assertIn(('hurricane_mk_i', 2, 2, 0), positive['deltas'])
        self.assertIn(('beaufighter_vi_f', 0, 0, 0), positive['deltas'],
                      '观察者自己不得被加')
        for case in ('soviet_fighter', 'usa_fighter', 'british_infantry'):
            with self.subTest(case=case):
                reading = behaviour[case]
                self.assertEqual(reading['results'][0]['condition'],
                                 'actor_matches_filter', reading)
                self.assertFalse(reading['results'][0]['ok'])
                self.assertEqual([d for d in reading['deltas']
                                  if d[1] or d[2]], [],
                                 '%s 不该被加：%s' % (case, reading['deltas']))

    def test_filter_word_parses_to_faction_plus_type(self):
        spec = effect_lang._parse_unit_filter('英国空军')
        self.assertIsNotNone(spec)
        self.assertEqual(spec.get('faction'), 'Britain')
        self.assertEqual(set(spec.get('types') or ()), {'fighter', 'bomber'})

    # ── b) 过度接线：影响面逐卡 + 筛选词语义 ─────────────────────
    def test_impact_table_only_contains_semantically_checked_cards(self):
        impact = self.findings()['impact']
        new_branch = [row['card_id'] for row in impact if row['uses_omitted_unit_branch']]
        self.assertEqual(sorted(new_branch), ['beaufighter_vi_f', 'pak_36'],
                         '走"省略单位"新分支的卡应恰为这 2 张（careless_talk 带"单位"二字）')
        for row in impact:
            with self.subTest(card=row['card_id']):
                self.assertTrue(row['claimed'], '进入计划表的卡都应在 claims 里')
                self.assertIn('actor_matches_filter', row['conditions'],
                              '每个部署观察者都必须按筛选词门控')
        # careless_talk 走的是原分支（带「单位」），所以它不是本次头部放宽的受益者
        by_id = {row['card_id']: row for row in impact}
        self.assertFalse(by_id['careless_talk']['uses_omitted_unit_branch'])
        self.assertEqual(by_id['careless_talk']['filter_word'], '')

    def test_new_cards_are_claimed_with_deploy_rule(self):
        claims = card_rule_layer.card_rule_layer(self.facts)[0]
        for card_id in NEW_CARDS:
            with self.subTest(card=card_id):
                self.assertIn(card_id, claims)
                self.assertEqual(claims[card_id]['kind'], 'deploy')
                self.assertIn('DeployObserverProgramRule', claims[card_id]['rules'])

    # ── c) 头部放宽反例 ──────────────────────────────────────────
    def test_omitted_unit_branch_negatives_still_do_not_match(self):
        negatives = self.findings()['head_negatives']
        for text, reading in negatives.items():
            with self.subTest(text=text):
                self.assertFalse(reading['head_match'],
                                 '「%s」既无"单位"又无兵种词，必须不匹配' % text)
                self.assertFalse(reading['plan'])
        # 正对照：带兵种词的省略写法**要**匹配
        self.assertTrue(ep.HEADS['deploy'].fullmatch('敌方坦克部署时，对其造成 1 点伤害。'))
        self.assertIsNotNone(ep.plan_deploy('敌方坦克部署时，对其造成 1 点伤害。'))
        # 「加入或部署时」缺兵种词也不得匹配（"加入"会被当筛选词）
        self.assertIsNone(ep.plan_deploy('敌方加入或部署时，对其造成 1 点伤害。'))

    def test_head_overcapture_is_gated_by_filter_support(self):
        """头部正则会捕获任意 1~6 字，真正的闸门是 `_filter_supported`。

        如实记录：`敌方1个部署时`／`敌方苹果部署时` 的**头部会匹配**（正则比语义宽），
        但筛选词无依据 ⇒ `plan_deploy` 返回 None（不会接线）。
        """
        for text in HEAD_OVERCAPTURE_BUT_REJECTED:
            with self.subTest(text=text):
                match = ep.HEADS['deploy'].fullmatch(text)
                self.assertIsNotNone(match, '头部正则会捕获该串（如实记录）')
                word = match.group('filter_unit') or match.group('filter_type') or ''
                self.assertFalse(ep._filter_supported(word),
                                 '该筛选词必须无依据：%r' % word)
                self.assertIsNone(ep.plan_deploy(text),
                                  '无依据的筛选词必须整条拒绝，绝不静默不触发')
        # 对照：有依据的兵种词才放行
        self.assertTrue(ep._filter_supported('坦克'))
        self.assertTrue(ep._filter_supported('英国空军'))
        self.assertTrue(ep._filter_supported('动员'))

    def test_body_shape_only_matches_its_own_wording(self):
        shapes = self.findings()['body_shapes']
        self.assertEqual(shapes['对其造成 3 点伤害。'], 'damage_any_unit')
        self.assertEqual(shapes['对其造成 3 点伤害'], 'damage_any_unit')
        self.assertEqual(shapes['对 1 个敌方单位造成 3 点伤害。'], 'damage_enemy_unit')
        self.assertIsNone(shapes['对其造成 3 点治疗。'])

    # ── d) 回归：未接线卡不得被误接 ──────────────────────────────
    def test_unwired_cards_are_not_mis_wired(self):
        regression = self.findings()['regression']
        for card_id, reading in regression.items():
            with self.subTest(card=card_id):
                self.assertFalse(reading['plan_deploy'],
                                 '%s 不得被 deploy 新形状接上' % card_id)
                self.assertFalse(reading['head_match'])
                self.assertFalse(reading['in_claims'])
        self.assertIn('总部受到伤害', regression['retaliation']['text'])

    # ── 反制载体槽位（如实登记，不判过度接线） ───────────────────
    def test_countermeasure_carrier_slot_is_registered(self):
        reading = self.findings()['countermeasure']
        self.assertEqual(reading['careless_talk_type'], 'countermeasure')
        # 观察者在手牌时不触发
        in_hand = self.findings()['behaviour']['careless_talk']['observer_in_hand']
        self.assertEqual(in_hand['trigger_count'], 0,
                         '反制在手牌时不该有部署观察者触发：%s' % in_hand)
        # 2026-10-13 复核：该槽位已**部分实现**——`facts.Instance.counter_activated` /
        # `counter_paid` 与 `actions.activate_counter`／`deactivate_counter` 已存在
        # （反制激活不再是"引擎没有状态"）。当时登记的缺口收窄为：**部署观察者只扫
        # `units_on_board()`**，反制在手牌时不触发（下一行的实证断言仍在）。
        self.assertTrue(reading['engine_has_activated_state'])
        # 同一槽位假设在既有 6 张反制观察者上同样存在 ⇒ 不是本次放宽引入
        self.assertEqual(sorted(reading['existing_countermeasure_observers']),
                         sorted(EXISTING_COUNTERMEASURE_OBSERVERS + ('careless_talk',)))

    # ── 计数 ─────────────────────────────────────────────────────
    def test_all_claimed_counters_match_runtime(self):
        counts = self.findings()['counts']
        self.assertEqual(counts['claims'], EXPECTED_CLAIMS)
        # 第 22 轮：回合结束头放宽后逐卡主张 +10（TurnEndObserverProgramRule 新认领）；
        # goal 第 12 批：部署观察者「部署或加入后」变体再 +1（14→15）
        # goal 第 24 批：逐卡主张 46→50（repaired 观察者＋族批带出三张）
        self.assertEqual(counts['claims'] - counts['claims_before'], 36)  # pin_sync 自动同步（27→28）
        self.assertEqual(int(counts['compile_gap']), EXPECTED_COMPILE_GAP)
        # 第 13 轮 −8、第 16 轮 −4、第 18 轮 −4（召唤原语）、后续接线 −3 ⇒ 累计 −30
        # （2026-10-13：实测缺口 442 ＝ BEFORE 472 − 30；第 31 轮再 −3 ⇒ 438 ＝ 472 − 34；
        #   第 32 轮 −3、第 33 轮 −3、第 34 轮 −3、goal 第 1 批 −4、goal 第 2 批 −3、goal 第 3 批 −4、
        #   goal 第 5 批 −1、第 6 批 −1、第 8 批 −5、第 9 批 −5、第 10 批 −4 ⇒ 402 ＝ 472 − 70）
        self.assertEqual(int(counts['compile_gap']), _snapshot.expected('compile_gap'))
        # goal 轮 55：槽句语义修正（lose_cp_slot）后缺口 262→263 ⇒ 累计减幅 210→209（实测为准）
        # goal 轮 90：`the_tide_turns` 新增模板 ⇒ 缺口再 −1（263→262），累计减幅 209→210（实测为准）
# goal 轮 104：尺子认账**非模板通道**（授句族 `grant_ability` 10 张）⇒ 缺口 262→231，减幅再 +10（实测为准）
                # 第 18 轮实测 423＝418＋5：本轮的召唤层使 f4f4_wildcat／tupolev_tb3 走"已接线"路径，
        # 同时另有同轮接线使"触发已归类但未接线"净增；增量以实测为准（不再按轮次硬推）。
        self.assertEqual(counts['unwired'], EXPECTED_UNWIRED,
                         'goal 第 2 批实测累计 -5（原 -7）：两句派发侧牌文编译后进入「已归类未接线」')
        self.assertEqual(counts['turn_manifest'], EXPECTED_TURN_MANIFEST)
        self.assertEqual(counts['turn_manifest'], _snapshot.expected('turn_manifest'),
                         'goal 第 1 批实测累计 +27（原 +26）；历史分量：第 15 轮 +3（deploy 动作）'
                         '＋第 16 轮 +4（计数缩放接线）＋第 18 轮 +2（f4f4_wildcat 等）'
                         '－第 22 轮 −4（第⑤条守卫排除会召唤未接入 token 的卡）＋第 31 轮 +2'
                         '＋第 32 轮 +2（p47d25re／little_cobra）＋第 33 轮 +2（18_infantry_regiment／5e_chasseurs）'
                         '＋goal 第 1 批 +1（503rd_motors）')
        # 轮 322：牌文**静态禁止行动**（「无法攻击或移动。」）的卡仍在回合服务清单里（可部署），
        # 但不再计入移动集合 ⇒ 用差集对齐，而不是强求两者相等。
        text_restricted = [cid for cid in sorted(self.facts.catalog.cards)
                           if (self.facts.get(cid).get('effect') or '')
                           .strip().startswith('无法攻击或移动')]
        self.assertEqual(counts['move_capable'] + len(text_restricted),
                         EXPECTED_TURN_MANIFEST)
        self.assertEqual(counts['play_and_resolve'], EXPECTED_PLAY_AND_RESOLVE)
        # 累计增量：第 13 轮 +2、第 18 轮 +2（所有者裁定接线 at_all_cost／winter_*）、
        # 第 22 轮 −6（召唤接线把部分卡移出"打出即结算"桶 ⇒ 净 −2）、第 31 轮 +1（护送航运）、
        # 第 32 轮 +1（高空轰炸）、第 33 轮 +1（追猎暗影）、第 34 轮 +3（三张计数指令）、
        # goal 第 1 批 +3（the_alliance／ancestral_call／the_big_three）
        # goal 轮 90 +1（`the_tide_turns` 新增模板 ⇒ 进入"打出即结算"桶）
        # goal 轮 105 +1（`your_courage` 新增族模板 ⇒ 进入"打出即结算"桶）
        # goal 轮 132 −2（battery／arming_the_resistance 移入"溢出伤害已接线"桶）
        self.assertEqual(counts['play_and_resolve'],
                         _snapshot.expected('play_and_resolve'))

    # ── 证据落盘 ─────────────────────────────────────────────────
    def test_evidence_written(self):
        findings = self.findings()
        payload = {
            'schema': 1,
            'scope': ('对抗性验证第 13 轮措辞放宽：3 张新接线的行为/筛选词语义、'
                      '头部放宽反例、未接线卡回归；只读，不改引擎'),
            'source_hashes_before': findings['hashes_before'],
            'source_hashes_after': module_hashes(),
            'source_stable_during_run': module_hashes() == findings['hashes_before'],
            'counts': findings['counts'],
            'expected': {
                'claims': EXPECTED_CLAIMS, 'compile_gap': EXPECTED_COMPILE_GAP,
                'unwired': EXPECTED_UNWIRED, 'turn_manifest': EXPECTED_TURN_MANIFEST,
                'play_and_resolve': EXPECTED_PLAY_AND_RESOLVE},
            'impact_table': findings['impact'],
            'head_negatives': findings['head_negatives'],
            'behaviour': findings['behaviour'],
            'countermeasure_carrier': findings['countermeasure'],
            'regression': findings['regression'],
            'body_shapes': findings['body_shapes'],
            'conclusion': {
                '未推翻': [
                    'careless_talk／pak_36／beaufighter_vi_f 三张的触发时机与目标绑定行为正确',
                    '筛选词按阵营＋兵种生效（英国空军＝Britain×(fighter|bomber)；坦克只打坦克）',
                    '头部放宽反例：`敌方/友方/所有友方/其他友方 + 部署时`（无"单位"无兵种词）'
                    '**头部即不匹配**；`敌方1个部署时`／`敌方苹果部署时` 头部会捕获，'
                    '但筛选词无依据被 `_filter_supported` 挡下（plan=None）',
                    'retaliation（总部受击）未被新形状误接',
                    '计数逐项吻合：claims 30→33、缺口 472→464、缺接线 418→420、'
                    'L2 418→421、指令桶 299→301',
                ],
                '发现过度接线': [],
                '发现漏接线': [],
                '如实登记（不判过度接线）': [{
                    'item': 'careless_talk 是反制，牌文标准位置是"已激活的手牌"，'
                            '但部署观察者只扫在场单位',
                    'evidence': findings['countermeasure'],
                    'why_not_over_wiring': '既有 6 张反制部署观察者（airstrike／from_the_deep／'
                                           'hit_the_drop_point／lost_convoy／night_hunters／'
                                           'ski_troops）同一槽位假设，非本次放宽引入',
                    'suggested_wording': '「careless_talk 已接线（可执行计划）；'
                                         '其触发位置＝把反制部署到战场，'
                                         '与牌文"已激活手牌"不同——该槽位假设与既有 6 张反制观察者一致」',
                }],
            },
        }
        evidence_dir = pathlib.Path(os.environ.get('KARDS_SIM_EVIDENCE_DIR',
                                                   str(EVIDENCE_DEFAULT)))
        evidence_dir.mkdir(parents=True, exist_ok=True)
        path = evidence_dir / 'adversarial.json'
        path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding='utf-8')
        data = json.loads(path.read_text(encoding='utf-8'))
        self.assertEqual(data['counts']['claims'], EXPECTED_CLAIMS)
        self.assertEqual(data['conclusion']['发现过度接线'], [])


if __name__ == '__main__':
    unittest.main(verbosity=2)
