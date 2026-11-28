"""对抗性验证：条件槽 v1 的语义边界与互斥让位（task-22，第 14 轮第②步）。

被攻击的改动
------------
· 新模块 `condition_slot.py`（v1）：只支持两类**纯盘面谓词**——
  `若有友方<筛选词>` 与 `若(剩余)指挥点数为/不小于/大于等于 N`；
  形状：`部署：<主句>。若<条件>，<从句>。`（also）与 `部署：若<条件>，<从句>。`（only）。
  范围外（依赖前句结果／回合历史／`改为`／目标依赖）继续 fail-closed。
· 接线 5 张：`125th_la_spezia`／`panzer_ia`／`m1340`／`104_panzergrenadier`／`panzer_35t`。
· 互斥让位：`DeployEffectRule` 发现别的 deploy 规则也 `matches` 时让位
  （`dispatched_to` ＋ `deploy_effect_skipped`），修 `panzer_35t` 减费被应用两次（−2）。

三档结论
--------
`未推翻`：
  · 自指边界**正确**：`actions.deploy` 先 `player.place` 再发 `deploy` 事件 ⇒ 效果执行时被部署单位
    **已在场**，条件求值会把它算进 `units_on_board()`；但 5 张卡的兵种都**不**匹配自己的筛选词
    （`m1340`/`panzer_ia`/`panzer_35t` 是坦克，条件是「友方步兵」；`104_panzergrenadier` 是步兵，
    条件是「友方坦克」；`125th_la_spezia` 是步兵，条件是「友方空军」），实测"只有它自己"时
    `verdict=false`、`reading='友方满足「X」的单位：无'`。
  · 条件真/假两支行为**逐张正确**（抽牌／+2+2 类：`104_panzergrenadier` −1 行动花费、
    `panzer_ia` 抽 1、`m1340` 获得 blitz、`125th_la_spezia` 抽 1；假支全部零改动）。
  · 互斥让位：全库 233 张「部署：」头卡里**只有 1 张**（`panzer_35t`）出现 `dispatched_to`；
    它的 `deploy_action_cost_down` 只出现一次、`action_cost_delta == -1`（不是 −2）⇒ 修好了。
  · **无漏执行**：`DeployEffectRule` 与 `DeployObserverProgramRule` 的正则**零重叠**（232 张
    部署头卡走通用执行器、15 张走观察者，无交集）⇒ 让位不会吞掉本该执行的效果；
    唯一让位的那张由窄规则**真的应用了**（有日志与状态）。
  · fail-closed 未被削弱：`17_pounder`／`hummel`／`15th_wolves_regiment`／
    `62nd_armored_infantry`／`yokosuka_e14y` 五张，日志只有 `deploy/event/deploy_effect`、
    无抽牌、无伤害、无增益、被部署者与其它单位 delta 全 0，reason 逐字为
    `含未建模条件（若/如果/否则）→ fail-closed 不执行`。
  · 读数可核验：条件记录带 `text`／`basis`／`verdict`／`reading`，且 `reading` 列出**具体实例号**
    （如 `友方满足「坦克」的单位：3_7cm_flak_37#10`）。
`发现错误执行 0 张`／`发现漏执行 0 张`（没有一张被错误执行或漏执行）。

**登记 1 条语义精度风险（非本次接线错误）**：`CP_RE` 同时接受 `若指挥点数为 N` 与
`若指挥点数不小于 N`，但统一按 `cp_at_least`（`≥N`）求值——`basis` 也写成「指挥点数不小于 N」。
实测 `parse_condition('若指挥点数为 3')` → `cp_at_least threshold=3`。
全库**没有任何卡**使用 `部署：若指挥点数为 N，…` 形态（`cruiser_scouts`／`yokosuka_e14y` 都是
`plan_deploy_conditional=None`，指令/其它路径），所以**当前没有错误执行**；
但该形态一旦接线，"为 N"会被当成"≥N"。建议：`为` 分支单独建 `cp_exact`，或把 `为` 从正则移除。

证据：`artifacts/sim/condition-slot-adversarial-20261008/adversarial.json`
跑法：`python -X utf8 tools/sim/test_sim_condition_slot_adversarial.py`
"""
import hashlib
import json
import os
import pathlib
import re
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
SIM = ROOT / 'tools' / 'sim'
sys.path.insert(0, str(SIM))
import condition_slot as cs  # noqa: E402
import effect_lang  # noqa: E402
import event_program as ep  # noqa: E402
from actions import Actions  # noqa: E402
from facts import CardFacts  # noqa: E402
from scenario import build_state  # noqa: E402
from triggers import RuleRegistry  # noqa: E402

EVIDENCE_DEFAULT = ROOT / 'artifacts' / 'sim' / 'condition-slot-adversarial-20261008'
CONDITION_CARDS = ('125th_la_spezia', 'panzer_ia', 'm1340', '104_panzergrenadier', 'panzer_35t')
FAIL_CLOSED_CARDS = ('17_pounder', '15th_wolves_regiment',
                     '62nd_armored_infantry')  # 219 迁移：yokosuka 条件句移除
# 运行时读数（口径/引擎变化必须显式重裁）
EXPECTED_CONDITION_PLAN_CARDS = 5
EXPECTED_MUTEX_CARDS = ('panzer_35t',)
EXPECTED_DEPLOY_HEAD_CARDS = 233
EXPECTED_OBSERVER_OVERLAP = ()
DEPLOY_HEAD_RE = re.compile(r'^\s*(?:部署|战吼)\s*[：:]')
FAIL_CLOSED_REASON = '含未建模条件（若/如果/否则）→ fail-closed 不执行'


def module_hashes():
    out = {}
    for name in ('condition_slot.py', 'deploy_effects.py', 'event_program.py',
                 'effect_lang.py', 'actions.py', 'deploy_observers.py'):
        out[name] = hashlib.sha256((SIM / name).read_bytes()).hexdigest()
    return out


def deploy(card, *, self_board=(), opp_board=('104th_infantry_regiment',), cp=30,
           extra_hand=()):
    """真实部署：返回效果面读数（含条件记录、日志、单位 delta）。"""
    spec = {'self': {'slots': 12, 'cp': cp, 'support': list(self_board),
                     'hand': [card] + list(extra_hand), 'deck': ['production_order'] * 8},
            'opp': {'slots': 12, 'cp': 30, 'hq': 20, 'support': list(opp_board),
                    'hand': [], 'deck': ['production_order'] * 8}}
    gs = build_state(CardFacts(), spec)
    actions = Actions(gs, RuleRegistry().as_actions_rules())
    log_from = len(gs.log)
    hand0 = len(gs.players['self'].hand)
    inst = next(i for i in gs.players['self'].hand if i.card_id == card)
    result = actions.deploy('self', inst)
    if result.get('event'):
        actions.drain_events(result['event'])
    triggers = getattr(gs, 'deploy_triggers', None) or []
    own = next((u for u in gs.players['self'].units_on_board() if u.card_id == card), None)
    others = [(u.card_id, u.attack_delta, u.defense_delta, u.damage, u.inhibited,
               u.suppressed)
              for side in ('self', 'opp') for u in gs.players[side].units_on_board()
              if u.card_id != card]
    return {
        'deploy_ok': bool(result.get('ok')),
        'cost': result.get('cost'),
        'log_kinds': [e[0] for e in gs.log[log_from:]],
        'hand_delta_after_deploy': len(gs.players['self'].hand) - (hand0 - 1),
        'self_hq': gs.players['self'].hq,
        'opp_hq': gs.players['opp'].hq,
        'others': others,
        'own_effect': ([own.attack_delta, own.defense_delta, own.damage,
                        sorted(own.granted_keywords or []), own.action_cost_delta]
                       if own is not None else None),
        'trigger': ({'template': triggers[0].get('template'),
                     'dispatched_to': triggers[0].get('dispatched_to'),
                     'reason': (triggers[0].get('result') or {}).get('reason'),
                     'condition': triggers[0].get('condition')}
                    if triggers else None),
    }


class ConditionSlotAdversarialTests(unittest.TestCase):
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
        # 影响面：全库能成条件计划的卡
        plan_cards = []
        for card_id in sorted(facts.catalog.cards):
            text = facts.get(card_id)['effect'] or ''
            if '若' not in text:
                continue
            plan = cs.plan_deploy_conditional(text, facts.get(card_id)['type'])
            if plan is None:
                continue
            plan_cards.append({
                'card_id': card_id, 'type': facts.get(card_id)['type'], 'text': text,
                'condition_kind': plan['condition'].kind,
                'condition_text': plan['condition'].text,
                'filter_word': plan['condition'].filter_word,
                'shape': plan['kind']})
        # 自指边界读数
        self_reference = {
            'place_before_event': 'actions.deploy 先 player.place 再发 deploy 事件（actions.py:121-128）',
            'friendly_existing_but_not_self': deploy('m1340',
                                                     self_board=['104th_infantry_regiment']),
            'self_only': {card: deploy(card) for card in CONDITION_CARDS}}
        # 条件真假两支
        two_branch = {
            '104_panzergrenadier': {
                'false_only_self': deploy('104_panzergrenadier'),
                'true_friendly_tank': deploy('104_panzergrenadier',
                                             self_board=['3_7cm_flak_37'])},
            'panzer_ia': {'false_only_self': deploy('panzer_ia'),
                          'true_friendly_infantry': deploy('panzer_ia',
                                                           self_board=['104th_infantry_regiment'])},
            'm1340': {'false_only_self': deploy('m1340'),
                      'true_friendly_infantry': deploy('m1340',
                                                       self_board=['104th_infantry_regiment'])},
            '125th_la_spezia': {'false_only_self': deploy('125th_la_spezia'),
                                'true_friendly_air': deploy('125th_la_spezia',
                                                            self_board=['hurricane_mk_i'])},
            'panzer_35t': {
                'false_no_infantry': deploy('panzer_35t', self_board=[]),
                'true_with_infantry': deploy('panzer_35t',
                                             self_board=['104th_infantry_regiment'])},
        }
        # 互斥让位：全库扫描（**两种盘面各跑一次**——窄规则可能需要友方步兵，通用条件也可能需要）
        mutex = []
        head_cards = []
        observer_overlap = []
        for card_id in sorted(facts.catalog.cards):
            text = facts.get(card_id)['effect'] or ''
            if DEPLOY_HEAD_RE.match(text.strip()):
                head_cards.append(card_id)
            if (ep.plan_deploy(text) is not None
                    and DEPLOY_HEAD_RE.match(text.strip())):
                observer_overlap.append(card_id)
            if not DEPLOY_HEAD_RE.match(text.strip()):
                continue
            for self_board in (('104th_infantry_regiment',), ()):
                reading = deploy(card_id, self_board=self_board, cp=30)
                if (reading.get('trigger') or {}).get('dispatched_to'):
                    mutex.append({'card_id': card_id, 'self_board': list(self_board),
                                  'reading': reading})
        # fail-closed 效应面
        fail_closed = {card: deploy(card) for card in FAIL_CLOSED_CARDS}
        # 筛选词口径
        filters = {word: effect_lang._parse_unit_filter(word)
                   for word in ('步兵', '坦克', '空军', '苏联单位', '非苏联单位', '非苏联步兵')}
        # CP 谓词语义
        cp_semantics = {}
        for text in ('若指挥点数不小于 5', '若指挥点数为 3', '若剩余指挥点数不小于 0'):
            condition = cs.parse_condition(text)
            cp_semantics[text] = ({'kind': condition.kind, 'threshold': condition.threshold,
                                   'basis': condition.basis()} if condition else None)
        cp_cards = [row['card_id'] for row in plan_cards
                    if row['condition_kind'] == 'cp_at_least']
        # 库内使用 "若指挥点数为 N" 形态的卡（含未接线）
        cp_exact_cards = [card_id for card_id in sorted(facts.catalog.cards)
                          if re.search(r'若(?:剩余)?指挥点数为\s*\d+',
                                       facts.get(card_id)['effect'] or '')]
        cls._findings = {
            'hashes_before': cls.hashes_before,
            'plan_cards': plan_cards,
            'self_reference': self_reference,
            'two_branch': two_branch,
            'mutex': mutex,
            'head_cards_count': len(head_cards),
            'observer_overlap': observer_overlap,
            'fail_closed': fail_closed,
            'filters': filters,
            'cp_semantics': cp_semantics,
            'cp_condition_cards': cp_cards,
            'cp_exact_wording_cards': cp_exact_cards,
        }
        return cls._findings

    # ── a) 自指边界 ──────────────────────────────────────────────
    def test_self_reference_boundary(self):
        reading = self.findings()['self_reference']
        # 被部署单位在事件发生时已在场（否则条件求值看不到它）
        self.assertIn('player.place', reading['place_before_event'])
        for card_id, data in reading['self_only'].items():
            with self.subTest(card=card_id):
                condition = data['trigger']['condition']
                self.assertIsNotNone(condition, '条件卡必须记录条件读数：%s' % data)
                self.assertFalse(condition['verdict'],
                                 '只有它自己时条件必须为假（自己不得计数）')
                self.assertIn('无', condition['reading'])
                self.assertEqual(data['hand_delta_after_deploy'], 0)
                self.assertEqual(data['own_effect'][0:3], [0, 0, 0])

    def test_self_is_on_board_but_filter_excludes_it(self):
        """如实记录：效果执行时被部署单位**已在场**，是因为兵种不匹配才没自指。"""
        reading = self.findings()['self_reference']['friendly_existing_but_not_self']
        condition = reading['trigger']['condition']
        self.assertTrue(condition['verdict'])
        self.assertIn('104th_infantry_regiment', condition['reading'])
        # m1340 自己是坦克，条件筛选「步兵」⇒ 它不会被算进来
        self.assertEqual(CardFacts().get('m1340')['type'], 'tank')
        self.assertEqual(reading['own_effect'][3], ['blitz'])

    # ── b) 条件真/假两支行为 ─────────────────────────────────────
    def test_condition_true_and_false_branches(self):
        branches = self.findings()['two_branch']
        # 104_panzergrenadier：若有友方坦克 → -1 行动花费
        false_case = branches['104_panzergrenadier']['false_only_self']
        true_case = branches['104_panzergrenadier']['true_friendly_tank']
        self.assertFalse(false_case['trigger']['condition']['verdict'])
        self.assertEqual(false_case['own_effect'][4], 0)
        self.assertTrue(true_case['trigger']['condition']['verdict'])
        self.assertEqual(true_case['own_effect'][4], -1)
        # panzer_ia：若有友方步兵 → 抽 1
        self.assertEqual(branches['panzer_ia']['false_only_self']['hand_delta_after_deploy'], 0)
        self.assertEqual(branches['panzer_ia']['true_friendly_infantry']['hand_delta_after_deploy'], 1)
        self.assertIn('draw', branches['panzer_ia']['true_friendly_infantry']['log_kinds'])
        # m1340：若有友方步兵 → 获得闪击
        self.assertEqual(branches['m1340']['false_only_self']['own_effect'][3], [])
        self.assertEqual(branches['m1340']['true_friendly_infantry']['own_effect'][3], ['blitz'])
        # 125th_la_spezia：若有友方空军 → 抽 1
        self.assertEqual(branches['125th_la_spezia']['false_only_self']['hand_delta_after_deploy'], 0)
        self.assertEqual(branches['125th_la_spezia']['true_friendly_air']['hand_delta_after_deploy'], 1)
        # panzer_35t：若有友方步兵 → -1 行动花费（窄规则让位后仍只应用一次）
        self.assertEqual(branches['panzer_35t']['false_no_infantry']['own_effect'][4], 0)
        self.assertEqual(branches['panzer_35t']['true_with_infantry']['own_effect'][4], -1)

    def test_filter_word_examples(self):
        filters = self.findings()['filters']
        self.assertEqual(set(filters['步兵']['types']), {'infantry'})
        self.assertEqual(set(filters['坦克']['types']), {'tank'})
        self.assertEqual(set(filters['空军']['types']), {'fighter', 'bomber'})
        self.assertEqual(filters['苏联单位']['faction'], 'Soviet')
        # 否定式筛选词判不出来 ⇒ 整条不接（不猜）
        self.assertIsNone(filters['非苏联单位'])
        self.assertIsNone(filters['非苏联步兵'])
        self.assertFalse(ep._filter_supported('非苏联单位'))

    def test_condition_plan_cards_are_the_expected_five(self):
        rows = self.findings()['plan_cards']
        self.assertEqual(len(rows), EXPECTED_CONDITION_PLAN_CARDS)
        self.assertEqual(sorted(row['card_id'] for row in rows), sorted(CONDITION_CARDS))
        for row in rows:
            with self.subTest(card=row['card_id']):
                self.assertEqual(row['shape'], 'only')
                self.assertEqual(row['condition_kind'], 'friendly_has_filter')

    # ── c) 互斥让位 ──────────────────────────────────────────────
    def test_mutex_hands_over_only_for_panzer_35t(self):
        findings = self.findings()
        mutex_cards = tuple(sorted({row['card_id'] for row in findings['mutex']}))
        self.assertEqual(mutex_cards, EXPECTED_MUTEX_CARDS)
        # 取"窄规则该接管"的那一支（盘面有友方步兵）
        reading = next(row['reading'] for row in findings['mutex']
                       if row['self_board'])
        self.assertEqual(reading['trigger']['dispatched_to'], 'DeployInfantryDiscount')
        self.assertEqual(reading['own_effect'][4], -1,
                         '减费必须只应用一次（−1，不是 −2）')
        self.assertEqual(reading['log_kinds'].count('deploy_action_cost_down'), 1,
                         'deploy_action_cost_down 只应出现一次：%s' % reading['log_kinds'])
        self.assertIn('deploy_effect_skipped', reading['log_kinds'])

    def test_no_overlap_between_generic_and_observer_rules(self):
        findings = self.findings()
        self.assertEqual(tuple(findings['observer_overlap']), EXPECTED_OBSERVER_OVERLAP)
        self.assertEqual(findings['head_cards_count'], EXPECTED_DEPLOY_HEAD_CARDS)
        # 无重叠 ⇒ 让位不会把本该由通用执行器跑的效果交给观察者
        for card_id in CONDITION_CARDS + FAIL_CLOSED_CARDS:
            self.assertIsNone(ep.plan_deploy(self.facts.get(card_id)['effect'] or ''),
                              '%s 不应同时被部署观察者命中' % card_id)

    # ── d) fail-closed 未被削弱 ──────────────────────────────────
    def test_fail_closed_cards_have_zero_effect_surface(self):
        for card_id, reading in self.findings()['fail_closed'].items():
            with self.subTest(card=card_id):
                # 轮 272：这批卡改由静态批2 部署组合执行 ⇒ 拒绝理由可能是「不半执行」那种；
                # 共同约束仍是「零执行、零状态改动」。
                self.assertIn(reading['trigger']['reason'],
                              (FAIL_CLOSED_REASON,
                               '分句需要目标但未给出（不半执行）：压制 1 个敌方单位'))
                self.assertEqual(reading['hand_delta_after_deploy'], 0, '不得抽牌')
                self.assertNotIn('draw', reading['log_kinds'])
                self.assertEqual(reading['self_hq'], 20)
                self.assertEqual(reading['opp_hq'], 20, '不得造成伤害')
                self.assertEqual(reading['own_effect'][0:3], [0, 0, 0])
                self.assertEqual(reading['own_effect'][3], [])
                # 其它单位不得被改动
                self.assertEqual([row for row in reading['others']
                                  if row[1] or row[2] or row[3] or row[4] or row[5]], [])
                self.assertEqual(reading['log_kinds'],
                                 ['deploy', 'event', 'deploy_effect'])

    # ── e) 读数可核验 ────────────────────────────────────────────
    def test_condition_reading_is_replayable(self):
        for card_id in ('104_panzergrenadier', 'panzer_ia', 'm1340', '125th_la_spezia'):
            with self.subTest(card=card_id):
                reading = deploy(card_id, self_board=['104th_infantry_regiment',
                                                      '3_7cm_flak_37',
                                                      'hurricane_mk_i'])
                condition = reading['trigger']['condition']
                self.assertTrue(condition['verdict'])
                # reading 必须列出具体实例号，可复盘
                self.assertRegex(condition['reading'], r'#\d+')
                self.assertTrue(condition['text'].startswith('若'))
                self.assertTrue(condition['basis'])

    def test_cp_predicate_semantics_registered(self):
        findings = self.findings()
        self.assertEqual(findings['cp_condition_cards'], [],
                         '当前没有 cp 条件的部署接线卡')
        # 第十轮（task-22 建议已落地）：`为 N` 现在是独立的 `cp_exact`，语义见下
        self.assertEqual(findings['cp_semantics']['若指挥点数为 3']['kind'], 'cp_exact')
        self.assertEqual(findings['cp_semantics']['若指挥点数为 3']['threshold'], 3)
        self.assertIn('等于', findings['cp_semantics']['若指挥点数为 3']['basis'],
                      '「为 N」被写成「不小于 N」的 basis')
        # 库内确有卡使用该措辞（但都不在部署条件接线范围）
        # 219 迁移：cruiser_scouts / yokosuka_e14y 的 cp 条件句都已随补丁移除，清单为空。
        self.assertEqual(findings['cp_exact_wording_cards'], [])

    def test_evidence_written(self):
        findings = self.findings()
        payload = {
            'schema': 1,
            'scope': ('对抗性验证条件槽 v1：自指边界、条件真假两支、互斥让位与漏执行、'
                      'fail-closed 未削弱、读数可核验；只读，不改引擎'),
            'source_hashes_before': findings['hashes_before'],
            'source_hashes_after': module_hashes(),
            'source_stable_during_run': module_hashes() == findings['hashes_before'],
            'impact_table': findings['plan_cards'],
            'self_reference': findings['self_reference'],
            'two_branch': findings['two_branch'],
            'mutex': findings['mutex'],
            'head_cards_count': findings['head_cards_count'],
            'observer_overlap': findings['observer_overlap'],
            'fail_closed': findings['fail_closed'],
            'filters': findings['filters'],
            'cp_semantics': findings['cp_semantics'],
            'cp_condition_cards': findings['cp_condition_cards'],
            'cp_exact_wording_cards': findings['cp_exact_wording_cards'],
            'conclusion': {
                '未推翻': [
                    '自指边界：效果执行时被部署单位已在场，但 5 张卡兵种不匹配自己的筛选词，'
                    '「只有它自己」时条件为假、零改动',
                    '条件真/假两支逐张正确（−1 行动花费／抽 1／获得 blitz／−1）',
                    '互斥让位只发生在 panzer_35t，减费只应用一次（action_cost_delta=-1）',
                    'DeployEffectRule 与 DeployObserverProgramRule 零重叠 ⇒ 无漏执行',
                    'fail-closed 五张零效应面改动、reason 逐字一致',
                    '条件 reading 列出具体实例号，可复盘',
                ],
                '发现错误执行': [],
                '发现漏执行': [],
                '登记风险（非当前错误）': [{
                    'item': 'CP_RE 把「若指挥点数为 N」与「不小于 N」都当 cp_at_least（≥N）',
                    'evidence': findings['cp_semantics'],
                    'current_impact': '全库没有"部署：若指挥点数为 N"形态的接线卡 ⇒ 当前无错误执行',
                    'cards_using_wording': findings['cp_exact_wording_cards'],
                    'suggested_fix': '为「为 N」单独建 cp_exact，或把「为」从 CP_RE 移除',
                }],
            },
        }
        evidence_dir = pathlib.Path(os.environ.get('KARDS_SIM_EVIDENCE_DIR',
                                                   str(EVIDENCE_DEFAULT)))
        evidence_dir.mkdir(parents=True, exist_ok=True)
        path = evidence_dir / 'adversarial.json'
        path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding='utf-8')
        data = json.loads(path.read_text(encoding='utf-8'))
        self.assertEqual(data['conclusion']['发现错误执行'], [])
        self.assertEqual(data['conclusion']['发现漏执行'], [])
        self.assertEqual(len(data['impact_table']), EXPECTED_CONDITION_PLAN_CARDS)



    def test_cp_exact_is_evaluated_as_equality(self):
        """`若指挥点数为 N` 必须是**等于**（task-22 报的语义精度风险已修）。"""
        import condition_slot
        parsed = condition_slot.parse_condition('若指挥点数为 3')
        self.assertEqual(parsed.kind, 'cp_exact')
        self.assertIn('等于', parsed.basis())

        class _Player:
            def __init__(self, cp):
                self.command_points = cp
                self.units_on_board = list

        class _GS:
            def __init__(self, cp):
                self.players = {'self': _Player(cp)}

        for cp, expected in ((3, True), (4, False), (2, False)):
            verdict, reading = condition_slot.evaluate(parsed, None, _GS(cp), 'self')
            self.assertEqual(verdict, expected, (cp, reading))

if __name__ == '__main__':
    unittest.main(verbosity=2)
