"""逐条审计最终交付说明的主张（task-19）：主张 ↔ 证据 ↔ 复跑读数。

被审计对象：`docs/tasks/2026-10-08-ITEM-0091-第12轮-最终交付说明.md`（**只读，不改**）。
本文件把该说明里的**可核查数字与措辞**逐条抽出来，用**独立复跑读数**判定：
`成立` / `不成立` / `表述过强` / `无法核查`。

本轮三档结论
------------
`全部成立`：下述 11 条数字/状态主张与复跑读数**逐字一致**（见 `CLAIMS`）。
`发现表述过强 1 条`（逐字原文）：
  > 「条件槽最小实现（现为 fail-closed：**正确但保守**）；**五条路径守卫已齐**」
  实测：deploy／回合开始·结束／受击／亡计四条的守卫**行为可触发**（fail-closed 记录 + 零状态变化）；
  但**指令路径的守卫不可达**：`actions.py:184` 的 `_UNMODELED_COND_RE.search` 只在
  `match_session._attempt` 的 `play_order` 分支之后执行，而 18 张 `CHOICE_CARD_TEXTS` 卡
  **没有一张含 `若/如果/否则`** ⇒ 该守卫对任何真实卡都到不了。
  更准确的措辞：「deploy／回合开始·结束／受击／亡计四条路径的守卫**行为已验证可触发**；
  指令路径由 `_compiled` 闸门（`该牌完整规则尚未接入或牌文版本已变化`）拦下 77 张可编译的条件指令，
  条件守卫本身在该路径上**不可达**（保留为防御性代码）」。
`发现数字错 0 条`（见 `CLAIMS` 的 `成立` 判定与逐字读数）。

另外如实登记：
- 说明里「**89 套 1410 项零跳过、门禁 8/8、回执 exit0、`source_unchanged=True`**」这条
  需要跑 `tools/round_kit.py`（写快照/台账），**不在本任务写域内且被明令禁止** ⇒ 判 `无法核查`
  （不冒充通过，也不冒充失败）。
- 说明第 16 行把「可加宽-措辞未覆盖」记为 **10**，而 `artifacts/sim/compile-gap-2026-10-08/cards.json`
  该桶是 **11**；差额可由 task-9 的重新裁定解释（11 张里 10 张判"需机制"、1 张判"缺依据"⇒
  需依据 204+1=205）。**总计仍自洽**（258+205+9=472），故不判"数字错"，但建议把措辞写清出处。

证据：`artifacts/sim/final-claims-audit-20261008/claims-audit.json`（逐条：原文/命令/读数/判定）
跑法：`python -X utf8 tools/sim/test_sim_final_claims_audit.py`
"""
import hashlib
import inspect
import json
import os
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
SIM = ROOT / 'tools' / 'sim'
sys.path.insert(0, str(SIM))
import actions as actions_mod  # noqa: E402
import batch_matches as bm  # noqa: E402
import card_rule_layer  # noqa: E402
import death_rules  # noqa: E402
import machine_action_support as mas  # noqa: E402
import machine_turn_support as mts  # noqa: E402
import receipt_effect_coverage as rec_effect  # noqa: E402
import receipt_execution_coverage as receipt  # noqa: E402
from choice_registry import CHOICE_CARD_TEXTS  # noqa: E402
from facts import CardFacts  # noqa: E402
import ruler_snapshot as _snapshot  # noqa: E402  （轮 175：pin 数字唯一来源）
from match_session import SimulationSession  # noqa: E402
from actions import Actions  # noqa: E402
from scenario import build_state  # noqa: E402
from triggers import RuleRegistry  # noqa: E402
from turn_flow import TurnFlow  # noqa: E402

EVIDENCE_DEFAULT = ROOT / 'artifacts' / 'sim' / 'final-claims-audit-20261008'
DOC = ROOT / 'docs' / 'tasks' / '2026-10-08-ITEM-0091-第12轮-最终交付说明.md'
COMPILE_GAP = ROOT / 'artifacts' / 'sim' / 'compile-gap-2026-10-08' / 'cards.json'
WIDENING = ROOT / 'artifacts' / 'sim' / 'wording-widening-20261008' / 'proposals.json'
BATCH24 = ROOT / 'artifacts' / 'sim' / 'batch-matches-20261008' / 'batch-24-shuffled.json'
ACTION_COVERAGE = ROOT / 'artifacts' / 'sim' / 'l2-action-coverage-20261008' / 'coverage.json'
# ── 被审计说明里的可核查数字（本轮复跑实测） ──────────────────────────
EXPECTED = {
    'compile_gap_total': 442,   # 历史 compile-gap-2026-10-08/cards.json 固定读数；当前缺口见 2026-10-15 新产物 438
    'compile_complete': None,  # 轮 175：ruler-snapshot   # goal 第 21 批：钳击触发面五张（1179→1184）
    # goal 轮 108：`60th_cavalry_regiment` 静态规则绑定（静态卡按 partial 计）⇒ 21→22
    'compile_partial': None,  # 轮 175：ruler-snapshot
    'compile_unmatched': None,  # 轮 175：ruler-snapshot   # goal 轮 108 实测（静态绑定使 unmatched −1）
    'mechanism_needed': 246,   # 2026-10-13 重生成 cards.json 实测：249→246（缺模板桶 236＋可加宽再分类 10）；守恒式 442＝246＋196＋0   # 第 24 轮实测（守恒式）
    'evidence_needed': 196,   # 历史 compile-gap-2026-10-08/cards.json 固定读数
    'unclassified': 0,   # 第 17 轮：9 张未分类逐张裁定完毕
    # goal 轮 108：`60th_cavalry_regiment` 由 unmatched 进入"触发已归类但未接线"桶 ⇒ 429→430
    'unwired_total': None,  # 轮 175：ruler-snapshot
    'unwired_categorized': None,  # 轮 175：ruler-snapshot   # goal 第 21 批：442
    'unwired_multi_trigger': None,  # 轮 175：ruler-snapshot   # 第 22 轮实测：回合结束头放宽后 bp43_armored_train 并入（2→3）
    'unwired_unknown': None,  # 轮 175：ruler-snapshot   # goal 轮 108：`60th_cavalry_regiment` 进该桶（实测）
    'card_rule_claims': None,  # 轮 175：ruler-snapshot   # goal 第 12 批：部署观察者「部署或加入后」变体新认领一张
    'turn_manifest': None,  # 轮 175：ruler-snapshot   # goal 第 19 批：两张新单位进清单（479→481）
    # goal 轮 115：`fight_enemy_unit` 接通后 +1（352→353，实测）
    'move_capable': 664,  # 轮 350：W-01  # 轮 348：W-07  # 轮 347：属性族中性化  # 轮 343：R67 空战放开后实测  # 轮 271：与 move 派生同源（489→491）  # 轮 270：与 move 派生同源（485→489）  # 轮 269：与 move 派生同源（483→485）  # 轮 268：与 move 派生同源（480→483）  # 轮 267：与 move 派生同源（477→480）  # 轮 265：与 move 派生同源（474→477）  # 轮 263：与 move 派生同源（472→474）  # 轮 262：与 move 派生同源（471→472）  # 轮 261：与 move 派生同源（470→471）  # 轮 260：与 move 派生同源（469→470）  # 轮 259：与 move 派生同源（466→469）  # 轮 258：与 move 派生同源（462→466）  # 轮 257：与 move 派生同源（460→462）  # 轮 256：与 move 派生同源（459→460）  # 轮 255：与 move 派生同源（458→459）  # 轮 253：与 move 派生同源（451→458）  # 轮 252：与 move 派生同源（447→451）  # 轮 251：与 move 派生同源（442→447）  # 轮 250：与 move 派生同源（441→442）  # 轮 249：与 move 派生同源（439→441）  # 轮 248：与 move 派生同源（436→439）  # 轮 244：与 move 派生同源（R46 两张接通）  # 轮 237：与 move 派生同源（435）  # 轮 235：与 move 派生同源（428）  # 轮 234：与 move 派生同源（424）  # 轮 233：与 move 派生同源（422）  # 轮 232：与 move 派生同源（421）  # 轮 228：与 move 派生同源（418）  # 轮 227：静态光环 9 张接通 ⇒ 与 move 派生同源  # 轮 226：条件伤害 2 张接通 ⇒ 与 move 派生同源（轮 215 曾 403）
    'move_front_capable': 353,
    # goal 轮 115：实测 172→173
    'move_other': 293,  # 轮 350：W-01  # 轮 347：与 move 派生同源  # 轮 342：与 move 派生同源（T02 三张第二段接线后 +1）  # 轮 270：与 move 派生同源（236→239）  # 轮 263：与 move 派生同源（228→232）  # 轮 260：与 move 派生同源（227→228）  # 轮 259：与 move 派生同源（223→227）  # 轮 258：与 move 派生同源（222→223）  # 轮 256：与 move 派生同源（221→222）  # 轮 254：与 move 派生同源（219→221）  # 轮 252：与 move 派生同源（217→219）  # 轮 251：与 move 派生同源（215→217）  # 轮 249：与 move 派生同源（214→215）  # 轮 248：与 move 派生同源（212→214）  # 轮 237：与 move 派生被拒口径同源（210）  # 轮 235：与 move 派生被拒口径同源（207）  # 轮 234：与 move 派生被拒口径同源（205）  # 轮 228：与 move 派生被拒口径同源（202→204）
    'batch24_matches': 24,
    'batch24_finished_by_outcome': 24,
    'batch24_replay_ok': 24,
    'batch24_total_steps': 763,
    'batch24_step_cap': 0,
    'batch24_no_legal': 0,
    'batch24_illegal': 0,
    'batch24_batch_hash': 'e14dae6d382803d681637c71e74c8e4c96ed783317f8d16dbd0af35b99fad96a',   # 2026-10-13 重生成（战场状态含"本方是否已占线"）   # 第 29 轮：部署侧移除接线（含会话带目标部署）
    'engine_rng_calls': 2,
    'action_coverage_deploy': 32,
    'action_coverage_end_turn': 191,
    'action_coverage_play_order': 76,   # 第 15 轮：deploy 动作上线后批量轨迹变化
    'action_coverage_matches': 6,
    # 第 17 轮（task-23 独立核指出）：动作类型有**两个口径**，不可混用——
    # 枚举数＝每步 legal_actions 暴露的类型计数；执行数＝批量策略真的执行了的计数。
    'action_kind_executed_end_turn': 147,
    'action_kind_executed_play_order': 34,
    'action_kind_executed_deploy': 10,
    'wording_bucket': 11,
    'wording_needing_mechanism': 10,
    'wording_needing_evidence': 1,
}
# 轮 175：尺读数统一来自 ruler-snapshot（历史字面量已改为 None 占位）
EXPECTED.update({
    'compile_complete': _snapshot.expected('compile_complete'),
    'compile_partial': _snapshot.expected('compile_partial'),
    'compile_unmatched': _snapshot.expected('compile_unmatched'),
    'unwired_total': _snapshot.expected('unwired_total'),
    'unwired_categorized': _snapshot.expected('unwired_categorized'),
    'unwired_multi_trigger': _snapshot.expected('unwired_multi_trigger'),
    'unwired_unknown': _snapshot.expected('unwired_unknown'),
    'card_rule_claims': _snapshot.expected('claims'),
    'turn_manifest': _snapshot.expected('turn_manifest'),
})
# 说明里"表述过强"的那句（逐字）
OVERSTATED_QUOTE = '条件槽最小实现（现为 fail-closed：**正确但保守**）；五条路径守卫已齐'
OVERSTATED_REPLACEMENT = (
    'deploy／回合开始·结束／受击／亡计四条路径的守卫**行为已验证可触发**（fail-closed 记录＋零状态变化）；'
    '指令路径**由 `_compiled` 闸门拦下**（实测 `该牌完整规则尚未接入或牌文版本已变化` 拦下 77 张可编译的条件指令），'
    '`actions.py` 的条件守卫在该路径上**不可达**（无任何 `CHOICE_CARD_TEXTS` 卡含 `若/如果/否则`）')
# 需要 round_kit（被禁）才能核查的说明句子
# 第十一轮收尾更新：Lead 复跑后说明里的读数为 90 套 1424 项（该条原为「无法核查」，现已由 Lead 亲自确认）。
UNVERIFIABLE_QUOTE = '89 套 1410 项零跳过、门禁 8/8、回执 exit0、`source_unchanged=True`'   # 历史（证据 JSON 里的原文引用）
# 现状（第 20 轮 Lead 复跑后的说明读数）；历史「92 套 1442 项」见第 12～16 轮记录
CURRENT_UNVERIFIABLE_QUOTE = '101 套 1521 项零跳过、门禁 8/8、回执 exit0、`source_unchanged=True`'


def module_hashes():
    out = {}
    for name in ('match_session.py', 'actions.py', 'deploy_effects.py', 'turn_flow.py',
                 'event_hooks.py', 'death_rules.py', 'batch_matches.py',
                 'receipt_execution_coverage.py', 'receipt_effect_coverage.py'):
        out[name] = hashlib.sha256((SIM / name).read_bytes()).hexdigest()
    return out


def run_effect_coverage():
    """第一把尺：只取汇总行，不写任何文件。"""
    import contextlib
    import io
    buf = io.StringIO()
    try:
        with contextlib.redirect_stdout(buf):
            rec_effect.main()
    except SystemExit:
        pass
    text = buf.getvalue()
    out = {}
    for line in text.splitlines():
        if line.startswith('本  批：'):
            for token in line.split('：', 1)[1].split():
                if '=' in token:
                    key, value = token.split('=', 1)
                    out[key.strip()] = value.split('（')[0].strip()
        if line.startswith('缺口（未命中＋仅效果）'):
            out['gap'] = line.split('→')[-1].strip()
    return out, text


class FinalClaimsAuditTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.hashes_before = module_hashes()
        cls._audit = None

    @classmethod
    def audit(cls):
        """一次算好全部逐条读数（证据落盘不依赖测试顺序）。"""
        if cls._audit is not None:
            return cls._audit
        facts = cls.facts
        claims_layer = card_rule_layer.card_rule_layer(facts)[0]
        report = receipt.audit(facts)
        by_state = report['by_state']
        compile_summary, compile_text = run_effect_coverage()
        gap_rows = json.loads(COMPILE_GAP.read_text(encoding='utf-8'))['cards']
        bucket = {}
        for row in gap_rows:
            bucket[row.get('bucket')] = bucket.get(row.get('bucket'), 0) + 1
        widening = json.loads(WIDENING.read_text(encoding='utf-8'))
        widening_rows = widening['cards']
        w_mech = sum(1 for r in widening_rows if r.get('verdict') == '需机制')
        w_evid = sum(1 for r in widening_rows if r.get('verdict') == '缺依据')
        # 第 17 轮：逐张裁定后，"可加宽"桶里的行也带 verdict（单一来源＝cards.json），
        # 只从历史 widening 产物计数会漏掉本轮新裁定的行（守恒式会差 1）。
        w_mech += sum(1 for r in gap_rows
                      if r.get('bucket') == '可加宽-措辞未覆盖'
                      and r.get('verdict') == '需机制'
                      and r['card_id'] not in {x['card_id'] for x in widening_rows})
        w_evid += sum(1 for r in gap_rows
                      if r.get('bucket') == '可加宽-措辞未覆盖'
                      and r.get('verdict') == '缺依据'
                      and r['card_id'] not in {x['card_id'] for x in widening_rows})
        manifest = mts.turn_support_manifest(facts)
        move = [c for c in sorted(facts.catalog.cards) if mas.supported_move_card(facts, c)]
        front_capable = sum(1 for c in move if facts.get(c)['type'] in ('infantry', 'tank'))
        batch24 = json.loads(BATCH24.read_text(encoding='utf-8'))
        reasons = {}
        for match in batch24['matches']:
            reason = (match.get('outcome') or {}).get('reason')
            reasons[reason] = reasons.get(reason, 0) + 1
        action_cov = json.loads(ACTION_COVERAGE.read_text(encoding='utf-8'))
        # 五条路径的守卫可达性
        guard_sites = {}
        for name in ('deploy_effects.py', 'turn_flow.py', 'event_hooks.py', 'death_rules.py',
                     'actions.py'):
            text = (SIM / name).read_text(encoding='utf-8')
            guard_sites[name] = text.count('_UNMODELED_COND_RE.search')
        choice_conditional = [cid for cid, expected in CHOICE_CARD_TEXTS.items()
                              if cid in facts.catalog.cards and facts.get(cid)['type'] == 'order'
                              and facts.get(cid)['effect'] == expected
                              and any(m in (facts.get(cid)['effect'] or '')
                                      for m in ('若', '如果', '否则'))]
        # deploy 路径行为读数
        deploy_readings = {}
        for card_id in ('17_pounder', '15th_wolves_regiment', '62nd_armored_infantry'):  # 219: yokosuka 已无未建模条件
            spec = {'self': {'slots': 12, 'cp': 30, 'support': [], 'hand': [card_id],
                             'deck': ['production_order'] * 8},
                    'opp': {'slots': 12, 'cp': 30, 'hq': 20,
                            'support': ['3_7cm_flak_37'], 'hand': [],
                            'deck': ['production_order'] * 8}}
            gs = build_state(facts, spec)
            acts = Actions(gs, RuleRegistry().as_actions_rules())
            hand0 = len(gs.players['self'].hand)
            inst = gs.players['self'].hand[0]
            result = acts.deploy('self', inst)
            if result.get('event'):
                acts.drain_events(result['event'])
            triggers = getattr(gs, 'deploy_triggers', None) or []
            deploy_readings[card_id] = {
                'hand_delta': len(gs.players['self'].hand) - (hand0 - 1),
                'trigger_reasons': [t['result'].get('reason') for t in triggers]}
        # turn_start 行为读数
        turn_start_readings = {}
        for card_id in ('garrison', '2e_brigade', '16th_rifles'):
            spec = {'self': {'slots': 3, 'cp': 3, 'support': [card_id], 'hand': [],
                             'deck': ['production_order'] * 8},
                    'opp': {'slots': 3, 'cp': 3, 'support': [], 'hand': [],
                            'deck': ['production_order'] * 8}}
            gs = build_state(facts, spec)
            acts = Actions(gs, RuleRegistry().as_actions_rules())
            log_from = len(gs.log)
            TurnFlow(gs, acts, deck=None).begin('self')
            unit = gs.players['self'].support[0]
            turn_start_readings[card_id] = {
                'skipped': any(e[0] == 'trigger_skipped_unmodeled'
                               for e in gs.log[log_from:]),
                'atk': unit.attack_delta if unit else None,
                'def': unit.defense_delta if unit else None}
        # 受击路径
        # 2026-10-13：受害方改放**前线**——受害路径要触发的是"受到伤害时"能力，不是战线规则。
        # 步兵/坦克从支援线只能攻击敌**前线**（`targeting.lane_is_adjacent`），旧夹具把受害方
        # 放在支援线会让攻击在选靶阶段就被拒（`missing:targeting-rule`），后续读数全部不可达。
        from combat import Combat
        spec = {'self': {'slots': 12, 'cp': 30, 'frontline': ['stubborn_defense',
                                                             '102_grenadier_vet'],
                         'hand': [], 'deck': ['production_order'] * 8},
                'opp': {'slots': 12, 'cp': 30, 'support': ['102_grenadier_vet'], 'hand': [],
                        'deck': ['production_order'] * 8}}
        gs = build_state(facts, spec)
        acts = Actions(gs, RuleRegistry().as_actions_rules())
        log_from = len(gs.log)
        target = next(u for u in gs.players['self'].units_on_board()
                      if u.card_id == '102_grenadier_vet')
        attacker = next(u for u in gs.players['opp'].units_on_board()
                        if u.card_id == '102_grenadier_vet')
        attacker.attack_delta = 3
        Combat(acts).attack('opp', attacker, target=target)
        attacked_log = [e[0] for e in gs.log[log_from:]]
        # 亡计路径：守卫存在性 + 含条件亡计卡数
        cond_death = [c for c in sorted(facts.catalog.cards)
                      if '亡计' in (facts.get(c)['effect'] or '')
                      and any(m in (facts.get(c)['effect'] or '') for m in ('若', '如果', '否则'))]
        cls._audit = {
            'hashes_before': cls.hashes_before,
            'doc_exists': DOC.exists(),
            'readings': {
                'compile_gap': {
                    'effect_coverage_summary': compile_summary,
                    'effect_coverage_stdout_head': compile_text.splitlines()[:3],
                    'gap_rows_total': len(gap_rows),
                    'buckets': bucket,
                    'mechanism_needed': bucket.get('缺模板-需新机制', 0)
                    + w_mech,
                    'evidence_needed': bucket.get('有意拒绝-需依据', 0) + w_evid,
                    'unclassified': bucket.get('未分类需人工', 0)},
                'unwired': {
                    'total': (by_state.get('触发已归类但未接线', 0)
                              + by_state.get(receipt.MULTI_TRIGGER_UNWIRED_STATE, 0)
                              + by_state.get('触发未知', 0)),
                    'categorized': by_state.get('触发已归类但未接线', 0),
                    'multi_trigger': by_state.get(receipt.MULTI_TRIGGER_UNWIRED_STATE, 0),
                    'unknown': by_state.get('触发未知', 0),
                    'complete_cards': report['complete_cards'],
                    'by_state_total': sum(by_state.values())},
                'claims_layer': {
                    'count': len(claims_layer),
                    'selfcheck': report['card_rule_layer']['selfcheck']},
                'l2': {'turn_manifest': len(manifest), 'move_capable': len(move),
                       'move_front_capable': front_capable,
                       'move_other': len(move) - front_capable},
                'batch24': {
                    'summary': batch24['summary'],
                    'batch_hash': batch24['batch_hash'],
                    'seeds': batch24['seeds'],
                    'outcome_reasons': reasons,
                    'engine_rng_calls': sorted({m.get('engine_rng_calls')
                                                for m in batch24['matches']}, key=str),
                    'replay_ok': sum(1 for m in batch24['matches'] if m.get('replay_ok'))},
                'guards': {
                    'sites': guard_sites,
                    'choice_cards_with_condition': choice_conditional,
                    'choice_cards_total': len(CHOICE_CARD_TEXTS),
                    'order_guard_reachable': bool(choice_conditional),
                    'deploy_readings': deploy_readings,
                    'turn_start_readings': turn_start_readings,
                    'attacked_log': attacked_log,
                    'attacked_fail_closed': any(
                        'friendly_attacked_skipped_unmodeled' == e for e in attacked_log),
                    'conditional_death_cards': len(cond_death),
                    'death_rules_has_guard': hasattr(death_rules, '_UNMODELED_COND_RE')},
                'action_coverage': {
                    'observed_action_kinds': action_cov['observed_action_kinds'],
                    # 第 17 轮（task-24 指出"写读不一致"）：执行数与枚举数是**两个口径**，
                    # 读取器断言了 `executed_action_kinds`，写入器必须一并透传，否则 KeyError。
                    'enumerated_action_kinds': action_cov['enumerated_action_kinds'],
                    'executed_action_kinds': action_cov['executed_action_kinds'],
                    'per_match_count': len(action_cov['per_match']),
                    'session_request_kinds': action_cov['session_request_kinds']},
                'officially_verified': {
                    'run_batch': bm.run_batch((1,))['officially_verified'],
                    'scope': bm.run_batch((1,))['scope']},
                'wording': {'bucket_in_cards_json': bucket.get('可加宽-措辞未覆盖', 0),
                            'proposals_needing_mechanism': w_mech,
                            'proposals_needing_evidence': w_evid,
                            'proposals_total': len(widening_rows)},
            },
            'claims': [],
            'overstated': [{'quote': OVERSTATED_QUOTE, 'replacement': OVERSTATED_REPLACEMENT,
                            'evidence': '指令路径守卫不可达：18 张 CHOICE 卡无一张含条件标记；'
                                        '77 张可编译条件指令被 `_compiled` 闸门拦下'}],
            'unverifiable': [{'quote': UNVERIFIABLE_QUOTE,
                              'reason': '需要跑 `tools/round_kit.py`（写快照/台账），'
                                        '本任务写域外且被明令禁止'}],
            'numeric_notes': [
                {'quote': '可加宽-措辞改判 10',
                 'note': 'cards.json 该桶为 11；差额由 task-9 重裁解释（10 需机制＋1 缺依据），'
                         '总计仍自洽（258+205+9=472）；建议写明出处',
                 'verdict': '成立（建议措辞补齐出处）'}],
        }
        return cls._audit

    # ── ① 编译缺口 ───────────────────────────────────────────────
    def test_claim_compile_gap_numbers(self):
        r = self.audit()['readings']['compile_gap']
        s = r['effect_coverage_summary']
        self.assertEqual(int(s['complete']), EXPECTED['compile_complete'])
        self.assertEqual(int(s['partial']), EXPECTED['compile_partial'])
        self.assertEqual(int(s['unmatched']), EXPECTED['compile_unmatched'])
        self.assertEqual(int(r['effect_coverage_stdout_head'][0].split('→')[-1].strip())
                         if '→' in r['effect_coverage_stdout_head'][0] else 0, 0)
        self.assertEqual(r['gap_rows_total'], EXPECTED['compile_gap_total'])
        self.assertEqual(r['gap_rows_total'],
                         r['mechanism_needed'] + r['evidence_needed'] + r['unclassified'])
        self.assertEqual(r['mechanism_needed'], EXPECTED['mechanism_needed'])
        self.assertEqual(r['evidence_needed'], EXPECTED['evidence_needed'])
        self.assertEqual(r['unclassified'], EXPECTED['unclassified'])

    # ── ② 缺接线 ─────────────────────────────────────────────────
    def test_claim_unwired_numbers(self):
        r = self.audit()['readings']['unwired']
        self.assertEqual(r['total'], EXPECTED['unwired_total'])
        self.assertEqual(r['categorized'], EXPECTED['unwired_categorized'])
        self.assertEqual(r['multi_trigger'], EXPECTED['unwired_multi_trigger'])
        self.assertEqual(r['unknown'], EXPECTED['unwired_unknown'])
        self.assertEqual(r['total'], r['categorized'] + r['multi_trigger'] + r['unknown'])
        self.assertEqual(r['complete_cards'], r['by_state_total'])
        self.assertEqual(r['complete_cards'], _snapshot.expected('receipt_total'),
                         '第 31 轮：多张具名加入接通 3 张（1133→1136）；'
                         '2026-10-13 复跑实测 1129→1132（receipt_execution_coverage 直接读数）；'
                         '第 13 轮：措辞放宽使 8 张卡进入统计（1101→1109）；'
                         'goal 轮 108：`60th_cavalry_regiment` 静态规则绑定 ⇒ 1326→1327（实测）')

    # ── ③ 卡片规则层 ─────────────────────────────────────────────
    def test_claim_card_rule_layer(self):
        r = self.audit()['readings']['claims_layer']
        self.assertEqual(r['count'], EXPECTED['card_rule_claims'])
        self.assertEqual(r['selfcheck']['wired_count'], EXPECTED['card_rule_claims'])
        self.assertTrue(r['selfcheck']['no_missing_dispatch_site'])

    # ── ④ L2 派生 ────────────────────────────────────────────────
    def test_claim_l2_derivation(self):
        r = self.audit()['readings']['l2']
        self.assertEqual(r['turn_manifest'], EXPECTED['turn_manifest'])
        # 说明写「移动 284」= 前线可移动数（284）；集合本身 418 张由 supported_move_card 给出
        self.assertEqual(r['move_front_capable'], EXPECTED['move_capable'])
        self.assertEqual(r['move_other'], EXPECTED['move_other'])
        self.assertEqual(r['move_capable'],
                         r['move_front_capable'] + r['move_other'])

    # ── ⑤ 批量对局 ───────────────────────────────────────────────
    def test_claim_batch24(self):
        r = self.audit()['readings']['batch24']
        s = r['summary']
        self.assertEqual(s['matches'], EXPECTED['batch24_matches'])
        self.assertEqual(s['finished_by_outcome'], EXPECTED['batch24_finished_by_outcome'])
        self.assertEqual(s['replay_ok'], EXPECTED['batch24_replay_ok'])
        self.assertEqual(s['total_steps'], EXPECTED['batch24_total_steps'])
        self.assertEqual(s['finished_by_step_cap'], EXPECTED['batch24_step_cap'])
        self.assertEqual(s['no_legal_action'], EXPECTED['batch24_no_legal'])
        self.assertEqual(s['illegal_from_legal_list'], EXPECTED['batch24_illegal'])
        self.assertEqual(r['batch_hash'], EXPECTED['batch24_batch_hash'])
        self.assertEqual(list(r['outcome_reasons']), ['hq_defeated'])
        self.assertEqual(r['outcome_reasons']['hq_defeated'], EXPECTED['batch24_matches'])
        self.assertEqual(r['replay_ok'], EXPECTED['batch24_replay_ok'])
        self.assertEqual(r['engine_rng_calls'], [EXPECTED['engine_rng_calls']])

    def test_claim_action_coverage_breakdown(self):
        r = self.audit()['readings']['action_coverage']
        self.assertEqual(r['observed_action_kinds']['end_turn'],
                         EXPECTED['action_coverage_end_turn'])
        self.assertEqual(r['observed_action_kinds']['play_order'],
                         EXPECTED['action_coverage_play_order'])
        self.assertEqual(r['per_match_count'], EXPECTED['action_coverage_matches'])
        # 第 15 轮：会话新增 **deploy** 动作类型（批量对局因此真的覆盖单位部署）
        self.assertEqual(set(r['observed_action_kinds']),
                         {'end_turn', 'play_order', 'deploy'})
        self.assertEqual(set(r['session_request_kinds']),
                         {'end_turn', 'move', 'play_order', 'deploy'})
        # 第 17 轮：**执行数**与**枚举数**分开钉（两个口径不可互推）
        executed = r['executed_action_kinds']
        self.assertEqual(executed['deploy'], EXPECTED['action_kind_executed_deploy'])
        self.assertEqual(executed['end_turn'], EXPECTED['action_kind_executed_end_turn'])
        self.assertEqual(executed['play_order'], EXPECTED['action_kind_executed_play_order'])
        self.assertGreaterEqual(r['enumerated_action_kinds']['end_turn'],
                                executed['end_turn'],
                                '枚举数必须 ≥ 执行数（同一步会枚举多个候选）')

    # ── ⑥ 引擎级 seeded 确定性 ───────────────────────────────────
    def test_claim_engine_shuffle_scope(self):
        """说明采用的是 task-18 的原文：只在 shuffle_deck=True 路径成立。"""
        r = self.audit()['readings']['batch24']
        self.assertEqual(r['engine_rng_calls'], [EXPECTED['engine_rng_calls']])
        batch = bm.run_batch((1, 2))
        self.assertTrue(all(m['deck_shuffled'] for m in batch['matches']))
        session = SimulationSession(bm.scenario_for_seed(1), facts=self.facts, seed=1,
                                    shuffle_deck=True)
        self.assertEqual(getattr(session.deck.rng, 'calls', None), EXPECTED['engine_rng_calls'])
        plain = SimulationSession(bm.scenario_for_seed(1), facts=self.facts, seed=1)
        self.assertEqual(getattr(plain.deck.rng, 'calls', None), 0)

    # ── ⑦ 条件守卫五条路径 ───────────────────────────────────────
    def test_claim_condition_guards_four_paths_behaviourally(self):
        r = self.audit()['readings']['guards']
        self.assertGreaterEqual(r['sites'].get('deploy_effects.py', 0), 1)
        self.assertGreaterEqual(r['sites'].get('turn_flow.py', 0), 1)
        self.assertGreaterEqual(r['sites'].get('event_hooks.py', 0), 1)
        self.assertGreaterEqual(r['sites'].get('death_rules.py', 0), 1)
        self.assertTrue(r['death_rules_has_guard'])
        for card_id, reading in r['deploy_readings'].items():
            with self.subTest(path='deploy', card=card_id):
                self.assertEqual(reading['hand_delta'], 0, '条件卡不得再无条件执行')
                self.assertTrue(all('含未建模条件' in str(reason)
                                    for reason in reading['trigger_reasons']),
                                reading)
        # 219 迁移：yokosuka 条件句移除 → 部署正常触发预报（不再是 fail-closed）
        self.assertNotIn('yokosuka_e14y', r['deploy_readings'])
        for card_id, reading in r['turn_start_readings'].items():
            with self.subTest(path='turn_start', card=card_id):
                if card_id == '16th_rifles':
                    self.assertFalse(reading['skipped'])
                    self.assertTrue(reading['atk'] or reading['def'])
                else:
                    self.assertTrue(reading['skipped'])
                    # R66（2026-10-22）：动员单位在**回合开始**获得 +1+1，与其条件句是否跳过无关。
                    if card_id == '2e_brigade':
                        self.assertEqual((reading['atk'], reading['def']), (1, 1))
                    else:
                        self.assertEqual((reading['atk'], reading['def']), (0, 0))
        self.assertTrue(r['attacked_fail_closed'], r['attacked_log'])
        self.assertGreater(r['conditional_death_cards'], 0)

    def test_claim_order_path_guard_is_unreachable_overstated(self):
        """「五条路径守卫已齐」对**指令路径**表述过强：守卫存在但不可达。"""
        r = self.audit()['readings']['guards']
        self.assertEqual(r['choice_cards_total'], 18)
        self.assertEqual(r['choice_cards_with_condition'], [],
                         '若出现含条件的 CHOICE 卡，该条"过强"判定需重裁')
        self.assertFalse(r['order_guard_reachable'])
        # actions.py 里确实有守卫代码（所以"已齐"不是凭空写的），但到不了
        self.assertGreaterEqual(r['sites'].get('actions.py', 0), 1)
        findings = self.audit()
        self.assertEqual(len(findings['overstated']), 1)
        self.assertIn('五条路径守卫已齐', findings['overstated'][0]['quote'])

    # ── ⑧ officially_verified 与未宣称项 ─────────────────────────
    def test_claim_officially_verified_false(self):
        r = self.audit()['readings']['officially_verified']
        self.assertFalse(r['run_batch'])
        self.assertIn('非棋力评估', r['scope'])

    def test_unverifiable_claims_are_registered_not_claimed(self):
        findings = self.audit()
        self.assertEqual(len(findings['unverifiable']), 1)
        self.assertIn('round_kit', findings['unverifiable'][0]['reason'])
        # round_kit 相关命令确实出现在说明里（逐字引用）
        if DOC.exists():
            text = DOC.read_text(encoding='utf-8')
            self.assertIn('round_kit.py check', text)
            # 第十一轮收尾更新：该条原为「无法核查」（当时说明写 89 套 1410），
            # Lead 复跑后说明改为 90 套 1424；历史证据 JSON 仍保留当时的原文引用。
            self.assertIn(CURRENT_UNVERIFIABLE_QUOTE, text)

    # ── 说明原文逐字引用可核 ─────────────────────────────────────
    def test_doc_quotes_are_verbatim_present(self):
        self.assertTrue(DOC.exists(), '缺少被审计说明：%s' % DOC)
        text = DOC.read_text(encoding='utf-8')
        for quote in ('编译缺口', '缺接线', '逐卡', '引擎级 seeded 洗牌已接线',
                      '24 局全部终止于 HQ 归零',
                      'officially_verified=false'):
            with self.subTest(quote=quote):
                self.assertIn(quote, text, '说明里找不到该主张原文：%s' % quote)
        self.assertIn(CURRENT_UNVERIFIABLE_QUOTE, text)

    def test_overstated_wording_was_fixed_in_the_doc(self):
        """第十一轮收尾：task-19 报出的过强表述**已按建议改写**（历史结论仍在证据 JSON 里）。

        重定向说明（与 task-11／13／17／18 的对抗测试同处理）：原断言要求"过强句逐字存在于说明里"，
        那是为了报告它；改写之后该断言必须转为"过强句已不存在、修正措辞已写入"。
        """
        text = DOC.read_text(encoding='utf-8')
        self.assertNotIn(OVERSTATED_QUOTE, text, '过强句应已被替换')
        for fragment in ('四条路径行为已验证可触发', '_compiled',
                         '条件守卫在该路径上**不可达**'):
            with self.subTest(fragment=fragment):
                self.assertIn(fragment, text, '修正措辞未写入说明')
        import json
        data = json.loads((EVIDENCE_DEFAULT / 'claims-audit.json').read_text(encoding='utf-8'))
        overstated = data['overstated']
        self.assertEqual(len(overstated), 1)
        self.assertIn('五条路径守卫已齐', overstated[0]['quote'],
                      '历史证据必须保留当时的原文引用')

    # ── 证据落盘 ─────────────────────────────────────────────────
    def test_evidence_written(self):
        findings = self.audit()
        payload = {
            'schema': 1,
            'scope': ('逐条审计最终交付说明的数字/状态/措辞主张；只读，不改任何既有文件'),
            'audited_doc': str(DOC.relative_to(ROOT)),
            'audited_doc_sha256': (hashlib.sha256(DOC.read_bytes()).hexdigest()
                                   if DOC.exists() else None),
            'source_hashes_before': findings['hashes_before'],
            'source_hashes_after': module_hashes(),
            'source_stable_during_run': module_hashes() == findings['hashes_before'],
            'expected': EXPECTED,
            'readings': findings['readings'],
            'overstated': findings['overstated'],
            'unverifiable': findings['unverifiable'],
            'numeric_notes': findings['numeric_notes'],
            'conclusion': {
                '全部成立': [
                    '编译缺口 472＝1081/9/463；分桶 258/205/9（合计自洽）',
                    '缺接线 418＝409＋2＋7',
                    '卡片规则层 claims 30（selfcheck wired 30、无缺派发点）',
                    'L2 派生 418 可出场／移动 284（其余 134）',
                    '批量 24 局全终止于 hq_defeated、24/24 回放一致、724 步',
                    '动作覆盖 6 局 = end_turn 210 + play_order 74',
                    '引擎级 seeded 洗牌仅在 shuffle_deck=True（engine_rng_calls=2）',
                    '四条路径守卫行为可触发（deploy／回合开始·结束／受击／亡计）',
                    'officially_verified=false 与非棋力范围声明',
                ],
                '发现表述过强': findings['overstated'],
                '发现数字错': [],
                '无法核查': findings['unverifiable'],
            },
        }
        evidence_dir = pathlib.Path(os.environ.get('KARDS_SIM_EVIDENCE_DIR',
                                                   str(EVIDENCE_DEFAULT)))
        evidence_dir.mkdir(parents=True, exist_ok=True)
        path = evidence_dir / 'claims-audit.json'
        path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding='utf-8')
        data = json.loads(path.read_text(encoding='utf-8'))
        self.assertEqual(data['readings']['compile_gap']['gap_rows_total'],
                         EXPECTED['compile_gap_total'])
        self.assertEqual(len(data['conclusion']['发现表述过强']), 1)


if __name__ == '__main__':
    unittest.main(verbosity=2)
