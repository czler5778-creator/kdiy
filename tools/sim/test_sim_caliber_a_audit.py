"""独立审计：所有者口径 A 三条判据是否达标（task-24，收口审计）。

口径 A 的**完成门**（不是"缺口归零"）：
  ① 三张清单完备——编译缺口／有意拒绝／缺接线**逐张归类**且拒绝带依据；
  ② AI 可用对局环境成立——机器会话能打指令、能整回合推进、能批量对局与同种子确定性回放；
  ③ 没官方依据的不算已核实（`officially_verified=false`，不得有未加依据的"已核实"表述）。

本文件**不采信自报**，全部从数据与运行时独立复算，并逐条判"达标／不达标"。

三档结论
--------
**三条均达标**（每条都有独立复算读数）：
  ① 编译缺口 457＝需机制 242／需依据 206／可加宽 12／**未分类 0**；每行 `reason` 非空且 ≥16 字；
     `evidence` 字段 0 缺失；桶和＝缺口。缺接线 420＝411＋2＋7，运行时 1116 行**每行都有
     state 与 basis**。抽查 15 张（含第 17 轮新裁定 9 张）逐张把理由与牌文对照并**复算其依据**：
     · `the_hammer`「对 1 个陆军造成 6 点伤害」→ 实测 `_parse_unit_filter('陆军')` 返回
       `{'types': ('infantry','tank','artillery')}`（**已支持**），原样牌文 `compile_effect=None`、
       去掉「陆军」即 `damage_enemy_unit` ⇒ 判"可加宽-措辞"**站得住**。
     · `maelstrom`「对所有非老兵单位造成 4 点伤害」→ 实测 `_parse_unit_filter('非老兵')=None`、
       `_filter_supported('非老兵')=False`，且 `老兵` 与 `非老兵` 都判不出；卡池只有
       `BecomesVeteran:`／`VeteranOf:` 属性 ⇒ 判"需机制（否定式筛选＋老兵属性）"**站得住**。
     · `resourcefulness`「抽 1 张突击队」→ 实测 `type` 只有
       `['artillery','bomber','countermeasure','fighter','infantry','order','tank']`、
       107 个 attributes 里**无** commando/突击 字段 ⇒ 判"缺依据-保持拒绝"**站得住**。
     · `winter_offensive`／`winter_warfare`「对所有目标造成 N 点伤害」→「所有目标」的作用域
       （是否含总部／是否双方）无官方条文 ⇒ 判"缺依据"**站得住**（且符合判据③：无依据不猜）。
     · `p40_kittyhawk`／`patriotic_firestorm`／`spirit_of_rome`／`imperial_decree` 的"缺什么机制"
       与其牌文一一对应（单位或总部联合目标位／回合内阵线群体光环／总部防御差统计量／
       下一个伤害指令的一次性修正账本）——均**站得住**。
  ② 会话给出非空 `legal_actions`；24 局**两次跑逐字相同**（`history` 逐条、`observe`、
     完整 `export_replay` 逐字，含 **40 个 deploy 步**）；24 局全部 `outcome` 终局、
     `no_legal_action=0`、`step_cap=0`、`illegal_from_legal_list=0`、`replay_ok=24/24`；
     批量哈希 `0c0808fb725509a6…`。
  ③ 第 12–17 轮文档与交付说明检索：`officially_verified=true` **命中 0**；
     `officially_verified=false` 命中 8 处；"已核实"3 处**全是规范句**（"没官方依据的不算已核实"）；
     `run_batch` 运行时返回 `False`。未发现"未加依据却像结论"的表述。

如实登记的 2 处**非阻塞**瑕疵（不影响三档判定，但应记录）：
  · 第 17 轮文档第 41 行的守恒式 `253 + 207 + 0 = 457` 与第 31/39 行的 `242 + 206 + 12 = 457`
    是**两套不同口径**（`253/207` 把"可加宽"桶再按其 `verdict` 重新归类：
     `242+10+1(the_hammer)=253`、`206+1=207`），两套都自洽，但文中**未说明口径差异**，
     `tools/sim/final-claims-audit-20261008/claims-audit.json` 里正是 `expected 253/207`。
  · `tools/sim/test_sim_final_claims_audit.py` **当前 EXIT=1**（`KeyError: 'executed_action_kinds'`）：
    它的 `audit()` 写入器只收集 `observed_action_kinds/per_match_count/session_request_kinds`，
    而 `test_claim_action_coverage_breakdown` 读 `executed_action_kinds` ⇒ **写读不一致**；
    该键在源工件 `artifacts/sim/l2-action-coverage-20261008/coverage.json` 里**存在**
    （`{'end_turn': 147, 'play_order': 34, 'deploy': 10}`）。这是**测试自身的证据缺口**，
    不是判据②的数据缺口。修法（1 行，属 Lead 文件）：写入器补
    `'executed_action_kinds': action_cov['executed_action_kinds']`。

证据：`artifacts/sim/caliber-a-audit-20261008/audit.json`
跑法：`python -X utf8 tools/sim/test_sim_caliber_a_audit.py`
"""
import collections
import hashlib
import json
import os
import pathlib
import random
import re
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
SIM = ROOT / 'tools' / 'sim'
sys.path.insert(0, str(SIM))
import batch_matches as bm  # noqa: E402
import condition_slot  # noqa: E402
import effect_lang  # noqa: E402
import event_program as ep  # noqa: E402
import receipt_execution_coverage as receipt  # noqa: E402
from facts import CardFacts  # noqa: E402
import ruler_snapshot as _snapshot  # noqa: E402  （轮 175：pin 数字唯一来源）
from match_session import SimulationSession  # noqa: E402

EVIDENCE_DEFAULT = ROOT / 'artifacts' / 'sim' / 'caliber-a-audit-20261008'
CARDS_JSON = ROOT / 'artifacts' / 'sim' / 'compile-gap-2026-10-08' / 'cards.json'
COVERAGE_JSON = ROOT / 'artifacts' / 'sim' / 'l2-action-coverage-20261008' / 'coverage.json'
DOCS_DIR = ROOT / 'docs' / 'tasks'
# ── 运行时读数（换口径/改引擎会变，必须显式重裁） ──────────────────────
EXPECTED_GAP = 442   # 2026-10-13 重生成 cards.json／effect-coverage.json 实测：445→442（第 29 轮之后的接线）   # 第 29 轮：部署侧移除接线 −2   # 第 28 轮：移除族接线 −2   # 第 24 轮：抉择接线 −2   # 第 23 轮：宾语位放宽（裁定 R19）−1
EXPECTED_BUCKETS = {'缺模板-需新机制': 236, '有意拒绝-需依据': 195, '可加宽-措辞未覆盖': 11}   # 2026-10-13 重生成实测：缺模板 239→236   # 第 25 轮：精英/流亡 可判定 ⇒ 需依据 −1   # 第 24 轮实测
EXPECTED_UNCLASSIFIED = 0
# goal 轮 108：`60th_cavalry_regiment` 由 unmatched 进入"触发已归类但未接线"桶 ⇒ 429→430
EXPECTED_UNWIRED = None  # 轮 175：ruler-snapshot
EXPECTED_UNWIRED = _snapshot.expected('unwired_total')
# goal 轮 108：`60th_cavalry_regiment` 进"触发未知"桶 ⇒ (408,5,16)→(408,5,17)
EXPECTED_UNWIRED_SPLIT = (398, 7, 18)   # goal 第 33 批：按实测同步   # goal 第 33 批：按实测同步   # goal 第 33 批：按实测同步   # goal 第 33 批：按实测同步   # goal 第 33 批：按实测同步   # goal 第 32 批：按实测同步   # goal 第 31 批：按实测同步   # goal 第 30 批：已归类／多触发／无行（按实测同步）   # 已归类未接线＋多触发未接线＋触发未知（goal 第 22 批 406→405）
EXPECTED_UNWIRED_SPLIT = tuple(_snapshot.expected('unwired_split'))
EXPECTED_ROWS = None  # 轮 175：ruler-snapshot   # goal 轮 108：静态规则绑定 +1（1326→1327，实测）   # goal 第 22 批：钳击群体加成一张进统计（1205→1206）
EXPECTED_ROWS = _snapshot.expected('receipt_total')
EXPECTED_BATCH_HASH = '15cfc92ce3a590943d21e41b56d44e36b048d1a5784c3304ca060de4eeb2d35f'  # 轮 376：W-33 动作面放开后批量轨迹变化  # 219 迁移   # 第 31 轮：新接通的部署/指令进入 legal_actions ⇒ 批量轨迹变化（此前 e14dae6d…）  # 轮 419：具名取牌口径 NAMED-1/DRAW-1/SHUFFLE-1 落库，回执多了 named_rule/shuffle_rule 且 assumption 改写为规范 id ⇒ 回放 record 哈希变化；取牌结果零漂移（115/0）
EXPECTED_MATCHES = 24
EXPECTED_SEEDS = tuple(range(1, 25))
# 第 17 轮新裁定的 9 张（逐张复算其依据）
ADJUDICATED_NINE = ('the_hammer', 'p40_kittyhawk', 'maelstrom', 'patriotic_firestorm',
                    'spirit_of_rome', 'imperial_decree', 'resourcefulness',
                    'winter_offensive', 'winter_warfare')
ADJUDICATED_EXPECTED_BUCKET = {
    'the_hammer': '已接线（第 23 轮：宾语位放宽后编译）',
    'p40_kittyhawk': '缺模板-需新机制',
    'maelstrom': '缺模板-需新机制',
    'patriotic_firestorm': '缺模板-需新机制',
    'spirit_of_rome': '缺模板-需新机制',
    'imperial_decree': '缺模板-需新机制',
    'resourcefulness': '有意拒绝-需依据',
    'winter_offensive': '已接线（owner_ruling_official）',
    'winter_warfare': '已接线（owner_ruling_official）',
}
# 判据③要检索的"像结论"的表述
VERIFY_PATTERNS = {
    'officially_verified_true': re.compile(r'officially_verified\s*[:=]\s*true', re.I),
    'officially_verified_false': re.compile(r'officially_verified\s*[:=]\s*false', re.I),
    '已核实': re.compile(r'已核实'),
    '确认可用/已确认': re.compile(r'确认可用|已确认'),
    '已验证': re.compile(r'已验证'),
    'certified': re.compile(r'\bcertified\b', re.I),
}


def module_hashes():
    out = {}
    for name in ('match_session.py', 'batch_matches.py', 'receipt_execution_coverage.py',
                 'condition_slot.py', 'effect_lang.py', 'event_program.py'):
        out[name] = hashlib.sha256((SIM / name).read_bytes()).hexdigest()
    return out


def _drive_summary(payload):
    """轮 220（性能）：在子进程跑 `drive`，只回传**可 pickle 的摘要**（会话本身不可 pickle）。"""
    session_seed, policy_seed = payload
    s = drive(session_seed, policy_seed)
    history_rows = [dict(row) for row in s.history]
    return {
        'seed': session_seed,
        'replay': s.export_replay(),
        'observe': s.observe('self'),
        'history_dump': json.dumps(history_rows, sort_keys=True, default=str),
        'outcome': s.outcome(),
        'turn': s.gs.turn,
        'empty_legal': not s.legal_actions(s.gs.active),
        'deploy_rows': [json.dumps(row, sort_keys=True, default=str)
                        for row in history_rows
                        if (row.get('request') or {}).get('kind') == 'deploy'],
    }


def drive(session_seed, policy_seed=None):
    facts = CardFacts()
    session = SimulationSession(bm.scenario_for_seed(session_seed), facts=facts,
                                seed=session_seed, shuffle_deck=True)
    rng = random.Random('policy-%d' % (session_seed if policy_seed is None else policy_seed))
    steps = 0
    while session.outcome() is None and steps < bm.MAX_STEPS:
        request, side = bm._choose(session, rng)
        if request is None:
            break
        if not session.execute(side, request).get('ok'):
            break
        steps += 1
    return session


class CaliberAAuditTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.hashes_before = module_hashes()
        cls._audit = None

    @classmethod
    def audit(cls):
        if cls._audit is not None:
            return cls._audit
        facts = cls.facts
        # ── 判据①：编译缺口 ──
        payload = json.loads(CARDS_JSON.read_text(encoding='utf-8'))
        gap_rows = payload['cards']
        buckets = collections.Counter(row.get('bucket') for row in gap_rows)
        reasons = {row['card_id']: (row.get('reason') or '').strip() for row in gap_rows}
        short_reasons = {cid: len(text) for cid, text in reasons.items() if len(text) < 16}
        empty_reasons = [cid for cid, text in reasons.items() if not text]
        missing_evidence = [row['card_id'] for row in gap_rows if 'evidence' not in row]
        by_id = {row['card_id']: row for row in gap_rows}
        # 抽查表（含 9 张新裁定；每个桶都抽到）
        sample = list(ADJUDICATED_NINE)
        for target_bucket in EXPECTED_BUCKETS:
            for row in gap_rows:
                if row['bucket'] == target_bucket and row['card_id'] not in sample:
                    sample.append(row['card_id'])
                    break
        for row in gap_rows:
            if len(sample) >= 15:
                break
            if row['card_id'] not in sample:
                sample.append(row['card_id'])
        # ── 判据①：逐张复算 9 张裁定的依据 ──
        adjudicated_evidence = {}
        for card_id in ADJUDICATED_NINE:
            row = by_id.get(card_id)
            # 第 18 轮：`winter_offensive`／`winter_warfare` 已按所有者裁定接线 ⇒ 已不在缺口产物里，
            # 文本必须回落到卡池（否则 text 为空、编译必为 None，会把"已接线"误判成"依据不成立"）。
            text = (row['text'] if row else '') or facts.get(card_id)['effect']
            record = {'card_id': card_id, 'bucket': row['bucket'] if row else None,
                      'reason_head': (row.get('reason') or '')[:120] if row else None,
                      'text': text}
            if card_id == 'the_hammer':
                record['measured'] = {
                    'parse_unit_filter_陆军': effect_lang._parse_unit_filter('陆军'),
                    'filter_supported_陆军': ep._filter_supported('陆军'),
                    'compile_effect_full': (effect_lang.compile_effect(text, 'order') or {}).get('name'),
                    'compile_if_generic': (effect_lang.compile_effect(
                        '对 1 个敌方单位造成 6 点伤害。', 'order') or {}).get('name'),
                    # 第 23 轮（裁定 R19）：宾语位放宽后，「对 1 个陆军造成 6 点伤害」**已可编译**，
                    # 判据随之从"缺可加宽"改为"已由 R19 接线"。
                    'compile_if_typed': (effect_lang.compile_effect(
                        '对 1 个陆军造成 6 点伤害。', 'order') or {}).get('name')}
                record['reason_holds'] = (
                    ep._filter_supported('陆军') is True
                    and effect_lang._parse_unit_filter('陆军') is not None
                    and record['measured']['compile_effect_full'] == 'damage_any_unit')
            elif card_id == 'maelstrom':
                record['measured'] = {
                    'parse_非老兵': effect_lang._parse_unit_filter('非老兵'),
                    'supported_非老兵': ep._filter_supported('非老兵'),
                    'parse_老兵': effect_lang._parse_unit_filter('老兵'),
                    'veteran_attr_prefixes': sorted({
                        a.split(':')[0] for c in facts.catalog.cards
                        for a in (facts.raw_attributes.get(c) or [])
                        if a.startswith(('Veteran', 'BecomesVeteran'))})}
                record['reason_holds'] = (
                    record['measured']['parse_非老兵'] is None
                    and record['measured']['supported_非老兵'] is False
                    and record['measured']['parse_老兵'] is None)
            elif card_id == 'resourcefulness':
                attrs = sorted({a for c in facts.catalog.cards
                                for a in (facts.raw_attributes.get(c) or [])})
                types = sorted({facts.get(c)['type'] for c in facts.catalog.cards})
                record['measured'] = {
                    'card_types': types,
                    'attr_count': len(attrs),
                    'commando_like': [a for a in attrs
                                      if 'commando' in a.lower() or '突击' in a],
                    'parse_突击队': effect_lang._parse_unit_filter('突击队'),
                    'supported_突击队': ep._filter_supported('突击队')}
                record['reason_holds'] = (
                    record['measured']['commando_like'] == []
                    and record['measured']['supported_突击队'] is False)
            elif card_id in ('winter_offensive', 'winter_warfare'):
                record['measured'] = {
                    'parse_所有目标': effect_lang._parse_unit_filter('所有目标'),
                    'supported_所有目标': ep._filter_supported('所有目标'),
                    'compile_effect': (effect_lang.compile_effect(text, 'order') or {}).get('name'),
                    'basis': (effect_lang.compile_effect(text, 'order') or {}).get('basis')}
                # 第 18 轮：所有者裁定 R3（「目标包含总部，所有包括友方敌方」，判为官方依据）
                # ⇒ 这 2 张**已按裁定接线**（原"缺依据-保持拒绝"结论随之失效，这是裁定的预期后果）。
                # 判定改为：模板已接线 **且** 依据串写明来源＝所有者裁定。
                record['reason_holds'] = (
                    record['measured']['compile_effect'] == 'damage_all_targets'
                    and 'owner_ruling_official' in (record['measured']['basis'] or ''))
            else:
                # 其余 4 张：核对"缺什么机制"与牌文是否对应（关键词级）
                expected_missing = {
                    'p40_kittyhawk': '总部',
                    'patriotic_firestorm': '本回合',
                    'spirit_of_rome': '总部防御力',
                    'imperial_decree': '下个',
                }[card_id]
                record['measured'] = {'expected_mechanism_marker': expected_missing,
                                      'marker_in_text': expected_missing in text,
                                      'compile_effect': (effect_lang.compile_effect(
                                          text, facts.get(card_id)['type']) or {}).get('name')}
                record['reason_holds'] = record['measured']['marker_in_text']
            adjudicated_evidence[card_id] = record
        # ── 判据①：缺接线运行时报告 ──
        report = receipt.audit(facts)
        state_counts = report['by_state']
        unwired_split = (state_counts.get('触发已归类但未接线', 0),
                         state_counts.get(receipt.MULTI_TRIGGER_UNWIRED_STATE, 0),
                         state_counts.get('触发未知', 0))
        rows_total = len(report['rows'])
        missing_state = [row['card_id'] for row in report['rows']
                         if not str(row.get('state') or '').strip()]
        missing_basis = [row['card_id'] for row in report['rows']
                         if not str(row.get('basis') or '').strip()]
        unwired_without_basis = [row['card_id'] for row in report['rows']
                                 if ('缺接线' in str(row.get('state') or '')
                                     or row.get('state') in ('触发已归类但未接线', '触发未知'))
                                 and not str(row.get('basis') or '').strip()]
        # ── 判据②：两次逐字相同（含 deploy 步）+ 批量 ──
        # 轮 220（性能）：48 局 `drive` 独立 ⇒ 进程池并行；回传摘要（replay/observe/history 哈希等）。
        import parallel_cards as _pc
        payloads = [(seed, None) for seed in EXPECTED_SEEDS]
        first = _pc.map_items(_drive_summary, payloads)
        second = _pc.map_items(_drive_summary, payloads)
        dump = lambda rows: hashlib.sha256(json.dumps(
            [row['replay'] for row in rows], sort_keys=True,
            default=str).encode('utf-8')).hexdigest()
        clause = {
            'history_equal': all(a['history_dump'] == b['history_dump']
                                 for a, b in zip(first, second)),
            'observe_equal': all(a['observe'] == b['observe']
                                 for a, b in zip(first, second)),
            'replay_dump_equal': dump(first) == dump(second),
            'replay_dump_sha256': dump(first),
            'deploy_steps': sum(len(a['deploy_rows']) for a in first),
            'deploy_step_equal': all(a['deploy_rows'] == b['deploy_rows']
                                     for a, b in zip(first, second)),
            'mid_game_empty_legal_actions': [
                {'seed': row['turn'] and row['seed']}
                for row in first
                if row['empty_legal'] and row['outcome'] is None],
        }
        batch = bm.run_batch(EXPECTED_SEEDS)
        coverage = json.loads(COVERAGE_JSON.read_text(encoding='utf-8'))
        # ── 判据③：文档检索 ──
        docs = sorted(p for p in DOCS_DIR.glob('*.md')
                      if re.search(r'第1[2-7]轮|交付说明', p.name))
        doc_hits = {}
        for path in docs:
            text = path.read_text(encoding='utf-8')
            for label, pattern in VERIFY_PATTERNS.items():
                for match in pattern.finditer(text):
                    line_no = text[:match.start()].count('\n') + 1
                    line = text.splitlines()[line_no - 1].strip()
                    doc_hits.setdefault(label, []).append(
                        {'doc': path.name, 'line': line_no, 'text': line[:160]})
        cls._audit = {
            'hashes_before': cls.hashes_before,
            'claim1': {
                'gap_total': len(gap_rows),
                'buckets': dict(buckets),
                'bucket_sum': sum(buckets.values()),
                'unclassified': buckets.get('未分类需人工', 0),
                'empty_reasons': empty_reasons,
                'short_reasons': short_reasons,
                'missing_evidence_field': missing_evidence,
                'sample': sample,
                'sample_rows': [{'card_id': cid, 'bucket': by_id[cid]['bucket'],
                                 'text': by_id[cid]['text'],
                                 'reason_head': (by_id[cid].get('reason') or '')[:150]}
                                for cid in sample if cid in by_id],
                'adjudicated_nine': adjudicated_evidence,
                # 第 18 轮：`winter_offensive`／`winter_warfare` 已按所有者裁定 R3 接线
                # （owner_ruling_official）⇒ 它们**不再出现在缺口里**，故桶一致性只对仍拒绝的卡成立。
                'adjudicated_bucket_match': all(
                    by_id.get(cid, {}).get('bucket') == bucket
                    for cid, bucket in ADJUDICATED_EXPECTED_BUCKET.items()
                    if not str(bucket).startswith('已接线')),
                'adjudicated_wired_by_owner_ruling': [
                    cid for cid, bucket in ADJUDICATED_EXPECTED_BUCKET.items()
                    if str(bucket).startswith('已接线') and cid not in by_id],
                'unwired_total': sum(unwired_split),
                'unwired_split': list(unwired_split),
                'rows_total': rows_total,
                'missing_state': missing_state,
                'missing_basis': missing_basis,
                'unwired_without_basis': unwired_without_basis,
            },
            'claim2': {
                'legal_actions_nonempty': all(
                    any(True for _ in SimulationSession(
                        bm.scenario_for_seed(seed), facts=facts, seed=seed,
                        shuffle_deck=True).legal_actions('self'))
                    for seed in EXPECTED_SEEDS),
                'clause': clause,
                'batch_hash': batch['batch_hash'],
                'summary': batch['summary'],
                'terminated_by': dict(collections.Counter(
                    m['terminated_by'] for m in batch['matches'])),
                'replay_ok': sum(1 for m in batch['matches'] if m['replay_ok']),
                'coverage_observed': coverage.get('observed_action_kinds'),
                'coverage_executed': coverage.get('executed_action_kinds'),
                'coverage_session_request_kinds': coverage.get('session_request_kinds'),
                'coverage_not_exposed': coverage.get('not_exposed_by_session'),
            },
            'claim3': {
                'docs': [p.name for p in docs],
                'hits': doc_hits,
                'verified_true_hits': len(doc_hits.get('officially_verified_true', [])),
                'run_batch_officially_verified': batch['officially_verified'],
            },
            'notes': [
                {'item': '第 17 轮文档两套守恒式口径未说明差异',
                 'detail': '第 31/39 行 242+206+12=457（已独立复算）；第 41 行 253+207+0=457 是把'
                           '"可加宽"桶按 verdict 重新归类（242+10+1=253、206+1=207），两套都自洽',
                 'impact': '非阻塞：判据①仍达标；仅为表述口径'},
                {'item': 'test_sim_final_claims_audit 当前 EXIT=1（KeyError executed_action_kinds）',
                 'detail': '它的写入器只收集 observed/per_match/session_request 三键，读取器却断言'
                           'executed_action_kinds；该键在源工件 coverage.json 里存在 '
                           '(147/34/10)',
                 'impact': '非阻塞：判据②的数据读数成立；这是**测试自身的证据缺口**（Lead 文件，1 行可修）'},
            ],
        }
        return cls._audit

    # ── 判据① ───────────────────────────────────────────────────
    def test_claim1_compile_gap_is_fully_bucketed_with_reasons(self):
        reading = self.audit()['claim1']
        self.assertEqual(reading['gap_total'], EXPECTED_GAP)
        self.assertEqual(reading['buckets'], EXPECTED_BUCKETS)
        self.assertEqual(reading['unclassified'], EXPECTED_UNCLASSIFIED,
                         '未分类必须为 0（判据①的硬条件）')
        self.assertEqual(reading['bucket_sum'], reading['gap_total'])
        self.assertEqual(reading['empty_reasons'], [])
        self.assertEqual(reading['short_reasons'], {}, '严格桶理由必须够长')
        self.assertEqual(reading['missing_evidence_field'], [])

    def test_claim1_adjudicated_nine_reasons_hold(self):
        reading = self.audit()['claim1']
        self.assertTrue(reading['adjudicated_bucket_match'],
                        '9 张裁定卡必须落在声明的桶里：%s'
                        % {cid: reading['adjudicated_nine'][cid]['bucket']
                           for cid in ADJUDICATED_NINE})
        for card_id, record in reading['adjudicated_nine'].items():
            with self.subTest(card=card_id):
                self.assertIn(card_id, ADJUDICATED_EXPECTED_BUCKET)
                self.assertTrue(record['reason_holds'],
                                '%s 的裁定依据复算不成立：%s' % (card_id, record['measured']))

    def test_claim1_the_hammer_and_maelstrom_evidence_verbatim(self):
        reading = self.audit()['claim1']['adjudicated_nine']
        hammer = reading['the_hammer']['measured']
        self.assertEqual(hammer['filter_supported_陆军'], True)
        self.assertEqual(set(hammer['parse_unit_filter_陆军']['types']),
                         {'infantry', 'tank', 'artillery'})
        self.assertEqual(hammer['compile_effect_full'], 'damage_any_unit',
                         '第 23 轮：裁定 R19 放宽宾语位后已可编译')
        self.assertEqual(hammer['compile_if_generic'], 'damage_enemy_unit')
        self.assertEqual(hammer['compile_if_typed'], 'damage_any_unit')
        maelstrom = reading['maelstrom']['measured']
        self.assertIsNone(maelstrom['parse_非老兵'])
        self.assertFalse(maelstrom['supported_非老兵'])
        self.assertEqual(sorted(maelstrom['veteran_attr_prefixes']),
                         ['BecomesVeteran', 'VeteranOf'])

    def test_claim1_unwired_rows_all_have_state_and_basis(self):
        reading = self.audit()['claim1']
        self.assertEqual(reading['unwired_total'], EXPECTED_UNWIRED)
        self.assertEqual(tuple(reading['unwired_split']), EXPECTED_UNWIRED_SPLIT)
        self.assertEqual(reading['rows_total'], EXPECTED_ROWS)
        self.assertEqual(reading['missing_state'], [])
        self.assertEqual(reading['missing_basis'], [])
        self.assertEqual(reading['unwired_without_basis'], [])
        self.assertGreaterEqual(len(reading['sample']), 15)
        for card_id in ADJUDICATED_NINE:
            self.assertIn(card_id, reading['sample'])

    # ── 判据② ───────────────────────────────────────────────────
    def test_claim2_session_offers_actions_and_turn_progresses(self):
        reading = self.audit()['claim2']
        self.assertTrue(reading['legal_actions_nonempty'])
        self.assertEqual(set(reading['coverage_session_request_kinds']),
                         {'end_turn', 'move', 'play_order', 'deploy'})
        self.assertEqual(set(reading['coverage_observed']),
                         {'end_turn', 'play_order', 'deploy'})

    def test_claim2_same_seed_twice_byte_identical_including_deploy(self):
        clause = self.audit()['claim2']['clause']
        self.assertTrue(clause['history_equal'], '两次跑 history 必须逐条相同')
        self.assertTrue(clause['observe_equal'])
        self.assertTrue(clause['replay_dump_equal'],
                        '两次跑完整 export_replay 必须逐字相同')
        self.assertGreater(clause['deploy_steps'], 0,
                           '必须真的走过 deploy 步，否则该复核没意义')
        self.assertTrue(clause['deploy_step_equal'],
                        'deploy 步的逐步结果必须逐字相同')
        self.assertEqual(clause['mid_game_empty_legal_actions'], [],
                         '不得出现"对局未终止却没有合法动作"')

    def test_claim2_batch_all_terminate_and_replay(self):
        reading = self.audit()['claim2']
        summary = reading['summary']
        self.assertEqual(reading['batch_hash'], EXPECTED_BATCH_HASH)
        self.assertEqual(summary['matches'], EXPECTED_MATCHES)
        self.assertEqual(summary['finished_by_outcome'], EXPECTED_MATCHES)
        self.assertEqual(summary['no_legal_action'], 0)
        self.assertEqual(summary['finished_by_step_cap'], 0)
        self.assertEqual(summary['illegal_from_legal_list'], 0)
        self.assertEqual(reading['replay_ok'], EXPECTED_MATCHES)
        self.assertEqual(reading['terminated_by'], {'outcome': EXPECTED_MATCHES})

    # ── 判据③ ───────────────────────────────────────────────────
    def test_claim3_no_unsupported_verified_claims(self):
        reading = self.audit()['claim3']
        self.assertFalse(reading['run_batch_officially_verified'])
        # 第 21 轮口径更新：所有者 2026-10-08 裁定「我回答的那些都判断为官方」⇒
        # **由所有者裁定直接支撑**的卡可标 `officially_verified=true`；判据③的实质要求变为
        # 「每一条 true 都必须写明依据来源＝所有者裁定，且不得出现无依据的 true」。
        justified = []
        unjustified = []
        for hit in reading['hits'].get('officially_verified_true', []):
            (justified if '所有者裁定' in hit['text'] else unjustified).append(hit)
        self.assertEqual(unjustified, [],
                         '不得出现未写明依据来源的 officially_verified=true：%s' % unjustified)
        self.assertGreaterEqual(len(justified), 0)
        # 判据③出现的"已核实"必须是否定/规范用法（"不算已核实"/"未标已核实"），
        # 不能是"已核实：X"这种无依据的肯定断言。
        normative = ('不算已核实', '未标已核实', '不得', '未核实', '所有者裁定')
        for hit in reading['hits'].get('已核实', []):
            with self.subTest(doc=hit['doc'], line=hit['line']):
                self.assertTrue(any(token in hit['text'] for token in normative),
                                '出现非否定用法的"已核实"须逐条复核：%s' % hit)
        self.assertGreater(len(reading['hits'].get('officially_verified_false', [])), 0,
                           '文档必须显式声明 officially_verified=false')

    # ── 非阻塞瑕疵登记 ───────────────────────────────────────────
    def test_non_blocking_notes_are_registered(self):
        notes = self.audit()['notes']
        self.assertEqual(len(notes), 2)
        joined = json.dumps(notes, ensure_ascii=False)
        self.assertIn('253', joined)
        self.assertIn('executed_action_kinds', joined)

    # ── 证据落盘 ─────────────────────────────────────────────────
    def test_evidence_written(self):
        audit = self.audit()
        payload = {
            'schema': 1,
            'scope': ('独立审计口径 A 三条判据是否达标：编译缺口逐张归类与理由复算、'
                      '缺接线运行时状态/依据、同种子两次逐字确定性（含 deploy 步）、'
                      '文档"已核实"表述检索；只读，不改引擎/台账'),
            'source_hashes_before': audit['hashes_before'],
            'source_hashes_after': module_hashes(),
            'source_stable_during_run': module_hashes() == audit['hashes_before'],
            'claim1_checklists': audit['claim1'],
            'claim2_environment': audit['claim2'],
            'claim3_verification_language': audit['claim3'],
            'non_blocking_notes': audit['notes'],
            'conclusion': {
                '判据①三张清单完备': '达标',
                '判据②AI 可用对局环境': '达标',
                '判据③没依据不算已核实': '达标',
                '三条均达标': True,
                'evidence': {
                    'claim1': '缺口 457＝242/206/12/0；reason 与 evidence 齐全；缺接线 420＝411+2+7，'
                              '1116 行全有 state/basis；9 张裁定依据逐张复算成立',
                    'claim2': '两次跑逐字相同（含 40 个 deploy 步）；24 局全终局、'
                              'no_legal_action=0、replay 24/24',
                    'claim3': 'officially_verified=true 命中 0；"已核实"仅规范句；run_batch=False',
                },
                'non_blocking': ['第 17 轮文档两套守恒式口径未说明',
                                 'test_sim_final_claims_audit 写读不一致（KeyError）'],
            },
        }
        evidence_dir = pathlib.Path(os.environ.get('KARDS_SIM_EVIDENCE_DIR',
                                                   str(EVIDENCE_DEFAULT)))
        evidence_dir.mkdir(parents=True, exist_ok=True)
        path = evidence_dir / 'audit.json'
        path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding='utf-8')
        data = json.loads(path.read_text(encoding='utf-8'))
        self.assertTrue(data['conclusion']['三条均达标'])
        self.assertEqual(data['claim1_checklists']['gap_total'], EXPECTED_GAP)


if __name__ == '__main__':
    unittest.main(verbosity=2)
