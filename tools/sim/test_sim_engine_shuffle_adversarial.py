"""对抗性验证（复跑）：引擎级 seeded 洗牌是否真的确定（task-18，task-17 的直接后续）。

背景与上一轮结论
----------------
task-17 用同一套攻击矩阵判定：「引擎 seeded 确定性」**未验证**——`build_state` 不洗牌、
`deck.rng.calls == 0`、`session_seed` 惰性、`replay()` 只校验 `pool_hash` 不校验 `seed`。
Lead 第十一批按此改了 `match_session.SimulationSession(shuffle_deck=True)`（真正消费引擎 RNG）、
`export_replay()` 写入 `shuffle_deck`、`replay()` 校验 `seed`/`shuffle_deck` 类型，`batch_matches`
走这条路。本文件**复跑同一套矩阵**并加码洗牌面。

本轮三档结论
------------
`未推翻`：
  · 环境矩阵（`PYTHONHASHSEED=0/12345`、`-R`、不同 CWD、`PYTHONUTF8=0`、`LC_ALL`）批量哈希恒为
    `df2b765061c246…`；
  · 洗牌真的接上引擎 RNG：构造后 `deck.rng.calls == 2`、`deck_shuffled is True`；
  · seed **不再惰性**：同 scenario 文本换 `session_seed` ⇒ 牌序与整局 `state_hash` 都变；
    `(seed=3,ss=6)`⇒`bd4a922366…` vs `(seed=6,ss=7)`⇒`59fa89f819…`，两路种子可分；
  · 同 seed 同序可复现；默认 `shuffle_deck=False` 路径仍惰性（`calls==0`、牌序==spec）；
  · 4 局全 `outcome`、`engine_rng_calls` 全为 2、`replay_ok` 4/4、无 `illegal_from_legal_list`；
  · 逐步回放（洗牌路径）：29 步 `history` 与原始逐条相同、每步 request/result 一致、`observe` 全等。

`发现判据漏洞`（**新的**，不是上一轮遗留）：
  · `replay()` **不校验洗牌后的初始牌序，也不校验终局状态**——它只校验动作的逐步一致性。
    因此契约字段 `seed`／`shuffle_deck` 的"值篡改"只在**某个动作结果依赖于该差异**时才被抓到。
    最小反例（实测）：`seed` 改 `+1` 或 `shuffle_deck` 取反——
      FULL（26 动作）→ `ValueError: 回放动作或结果不一致`；
      ONE（1 动作，只有 `end_turn`）→ **accepted**；
      ZERO（0 动作）→ **accepted**。
    根因：`export_replay()['initial']` 是**洗牌前**的 spec，`shuffle_deck`＋`seed` 只是参数，
    记录里没有洗牌后牌序／状态签名；`replay()` 也没有把"终局状态"写进契约。
  · `seed`/`shuffle_deck` 的**类型**篡改都能被拒（`seed=str`、`shuffle_deck=str` → `ValueError`），
    `pool_hash` 篡改也能被拒；所以是**值不完整**而非类型闸门缺失。
  · 上限说明：本批 4 局都有 ≥26 个动作，所以"值篡改被拒"在**批量路径上成立**；
    但这是**巧合性防御**（依赖某个动作的结果），不是契约保证。

`不宣称边界`：`Rng.shuffle` 的**排列分布质量**不做宣称。仅记录观测：200 个 seed 对 12 张牌
（6 种各 2 张）得到 **200/200 个不同排列**、首位分布 `{...}`（样本 200，**不等于**均匀性或随机性
质量）。洗牌实现是 `random.Random(seed).shuffle`，其统计性质不由本文件背书。

证据：`artifacts/sim/engine-shuffle-adversarial-20261008/adversarial.json`（含与 task-17 的差异对照）
跑法：`python -X utf8 tools/sim/test_sim_engine_shuffle_adversarial.py`
"""
import copy
import hashlib
import json
import os
import pathlib
import random
import subprocess
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
SIM = ROOT / 'tools' / 'sim'
sys.path.insert(0, str(SIM))
import batch_matches as bm  # noqa: E402
import randomness  # noqa: E402
from facts import CardFacts  # noqa: E402
from match_session import SimulationSession  # noqa: E402

EVIDENCE_DEFAULT = ROOT / 'artifacts' / 'sim' / 'engine-shuffle-adversarial-20261008'
SEEDS = (1, 2, 3, 4)
# 本轮运行时读数（口径/引擎变化会变，必须显式重裁）
# 基线**运行时派生**：回放契约会演进（新增字段会改 `record_hash`），冻结字面量必然过期。
# 本文件要证的性质是「7 种环境彼此一致」，不是「等于某个历史常量」。
_EXPECTED_BATCH_HASH = None


def expected_batch_hash():
    """轮 220：惰性计算（顶层执行会在 spawn 子进程 import 时递归开池）。"""
    global _EXPECTED_BATCH_HASH
    if _EXPECTED_BATCH_HASH is None:
        _EXPECTED_BATCH_HASH = bm.run_batch(SEEDS)['batch_hash']
    return _EXPECTED_BATCH_HASH
EXPECTED_RNG_CALLS = 2
EXPECTED_RECORD_KEYS = ('actions', 'deck_signature', 'initial', 'mode', 'pool_hash', 'schema',
                        'seed', 'shuffle_deck', 'state_signature')
# 第十一轮补：`deck_signature`／`state_signature` 是 task-18 自己指出的"值篡改闸门不完整"的修法——
# 只逐步校验动作不够，必须把**洗牌后牌序**与**终局状态**也钉进契约并校验。
# task-17 指出的三条漏洞在本轮的修复状态（差异对照用）
TASK17_FINDINGS = (
    ('engine_seeded_rng_unused', '已修', '构造后 deck.rng.calls == 2、deck_shuffled is True'),
    ('session_seed_inert', '已修', '同 scenario 换 session_seed ⇒ 牌序与 state_hash 都变'),
    ('replay_gate_ignores_seed', '部分修',
     '类型被拒（seed=str），但**值**篡改在 0/1 动作记录上仍被接受（无牌序/终局校验）'),
    ('pool_hash_gate_only', '保持', 'pool_hash 篡改仍被拒（未被削弱）'),
)
WAIVER = 'shuffle_randomness_quality_not_claimed'
MINIMAL_SCENARIO = {'self': {'cp': 0, 'deck': ['production_order'], 'hq': 1},
                    'opp': {'cp': 0, 'deck': ['production_order'], 'hq': 1}}


def module_hashes():
    out = {}
    for name in ('batch_matches.py', 'match_session.py', 'scenario.py', 'state.py', 'deck.py',
                 'randomness.py'):
        out[name] = hashlib.sha256((SIM / name).read_bytes()).hexdigest()
    return out


def deck_order(session):
    return [i.card_id for i in session.gs.players['self'].deck]


def drive(seed, *, session_seed=None, shuffle=True, policy_seed=None, max_steps=bm.MAX_STEPS):
    """按 `play_match` 的口径驱动一局，返回 (session, steps)。"""
    facts = CardFacts()
    session = SimulationSession(bm.scenario_for_seed(seed), facts=facts,
                                seed=seed if session_seed is None else session_seed,
                                shuffle_deck=shuffle)
    rng = random.Random('policy-%d' % (seed if policy_seed is None else policy_seed))
    steps = 0
    while session.outcome() is None and steps < max_steps:
        request, side = bm._choose(session, rng)
        if request is None:
            break
        if not session.execute(side, request).get('ok'):
            break
        steps += 1
    return session, steps


def tamper_verdict(record, mutate):
    """返回 (是否被拒, 逐字读数)。"""
    tampered = copy.deepcopy(record)
    mutate(tampered)
    try:
        SimulationSession.replay(tampered, facts=CardFacts())
        return False, 'accepted'
    except ValueError as exc:
        return True, 'ValueError: %s' % exc


def batch_hash_from(stdout):
    for line in stdout.splitlines():
        if line.startswith('批量哈希'):
            return line.split('：', 1)[1].strip()
    return None


class EngineShuffleAdversarialTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.hashes_before = module_hashes()
        cls._findings = None

    @classmethod
    def base(cls):
        """全部进程内读数一次算好（证据落盘不依赖测试执行顺序）。"""
        if cls._findings is not None:
            return cls._findings
        facts = cls.facts
        # ① 洗牌接线
        probe_session = SimulationSession(copy.deepcopy(bm.scenario_for_seed(3)), facts=facts,
                                          seed=3, shuffle_deck=True)
        plain_session = SimulationSession(copy.deepcopy(bm.scenario_for_seed(3)), facts=facts,
                                          seed=3, shuffle_deck=False)
        fixed = bm.scenario_for_seed(3)
        shuffle_orders = {}
        for session_seed in (0, 1, 2):
            session = SimulationSession(copy.deepcopy(fixed), facts=facts,
                                        seed=session_seed, shuffle_deck=True)
            shuffle_orders[str(session_seed)] = {
                'calls': getattr(session.deck.rng, 'calls', None),
                'order': deck_order(session),
                'order_equals_spec': deck_order(session) == fixed['self']['deck']}
        repeat_orders = {}
        for seed in (0, 7):
            a = SimulationSession(copy.deepcopy(fixed), facts=facts, seed=seed, shuffle_deck=True)
            b = SimulationSession(copy.deepcopy(fixed), facts=facts, seed=seed, shuffle_deck=True)
            repeat_orders[str(seed)] = deck_order(a) == deck_order(b)
        # ② seed 活性 / 可分性
        same, _ = drive(3, session_seed=3)
        other_ss, _ = drive(3, session_seed=6)
        swap_a, _ = drive(7, session_seed=6)
        swap_b, _ = drive(6, session_seed=7)
        inert_seed_change = drive(3, session_seed=6, shuffle=False)[0]
        inert_reference = drive(3, session_seed=3, shuffle=False)[0]
        # ③ 回放逐步（洗牌路径）
        replay_session, replay_steps = drive(2, session_seed=2)
        record = json.loads(json.dumps(replay_session.export_replay(), ensure_ascii=False))
        replayed = SimulationSession.replay(copy.deepcopy(record), facts=facts)
        # ④ 篡改矩阵 × 记录形态
        full_record = drive(1, session_seed=1)[0].export_replay()
        one = SimulationSession(copy.deepcopy(MINIMAL_SCENARIO), facts=facts, seed=3,
                                shuffle_deck=True)
        one.execute('self', {'kind': 'end_turn'})
        one_record = one.export_replay()
        zero_record = SimulationSession(copy.deepcopy(MINIMAL_SCENARIO), facts=facts, seed=3,
                                        shuffle_deck=True).export_replay()
        tampers = [
            ('seed_value_plus_1', lambda r: r.__setitem__('seed', r['seed'] + 1)),
            ('seed_type_str', lambda r: r.__setitem__('seed', str(r['seed']))),
            ('shuffle_deck_value_flip',
             lambda r: r.__setitem__('shuffle_deck', not r['shuffle_deck'])),
            ('shuffle_deck_type_str',
             lambda r: r.__setitem__('shuffle_deck', str(r['shuffle_deck']))),
            ('pool_hash_bad', lambda r: r.__setitem__('pool_hash', 'bad')),
        ]
        forms = (('FULL', full_record), ('ONE', one_record), ('ZERO', zero_record))
        tamper_matrix = {}
        for form_name, rec in forms:
            tamper_matrix[form_name] = {'actions': len(rec['actions']), 'cases': {}}
            for label, mutate in tampers:
                rejected, reading = tamper_verdict(rec, mutate)
                tamper_matrix[form_name]['cases'][label] = {'rejected': rejected,
                                                            'reading': reading}
        # ⑤ 批量 + 终止
        batch = bm.run_batch(SEEDS)
        # ⑥ 洗牌强度（只记观测，不宣称质量）
        pool = list(bm.DEFAULT_POOL) * 2
        perms = set()
        first_counts = {}
        for seed in range(200):
            permutation = randomness.Rng(seed).shuffle(pool)
            perms.add(tuple(permutation))
            first_counts[permutation[0]] = first_counts.get(permutation[0], 0) + 1
        calls_probe = randomness.Rng(0)
        calls_probe.shuffle(pool)
        cls._findings = {
            'hashes_before': cls.hashes_before,
            'wiring': {
                'shuffled_calls': getattr(probe_session.deck.rng, 'calls', None),
                'shuffled_flag': probe_session.deck_shuffled,
                'plain_calls': getattr(plain_session.deck.rng, 'calls', None),
                'plain_flag': plain_session.deck_shuffled,
                'plain_order_equals_spec': deck_order(plain_session)
                == plain_session.initial['self']['deck']},
            'shuffle_orders': shuffle_orders,
            'seed_repeatable': repeat_orders,
            'seed_separability': {
                'same_session_seed_obs': bm._hash(same.observe('self')),
                'other_session_seed_obs': bm._hash(other_ss.observe('self')),
                'session_seed_changes_readings': bm._hash(same.observe('self'))
                != bm._hash(other_ss.observe('self')),
                'swap_a_obs': bm._hash(swap_a.observe('self')),
                'swap_b_obs': bm._hash(swap_b.observe('self')),
                'channels_separable': bm._hash(swap_a.observe('self'))
                != bm._hash(swap_b.observe('self')),
                'default_path_inert': (bm._hash(inert_reference.observe('self'))
                                       == bm._hash(inert_seed_change.observe('self'))
                                       and getattr(inert_reference.deck.rng, 'calls', None) == 0)},
            'replay_steps': {
                'steps': replay_steps, 'actions': len(record['actions']),
                'record_keys': sorted(record),
                'history_len_match': len(replayed.history) == len(replay_session.history)
                == len(record['actions']),
                'step_by_step_equal': replayed.history == replay_session.history,
                'result_fields_equal': all(
                    replayed.history[i]['request'] == row['request']
                    and replayed.history[i]['result'] == row['result']
                    for i, row in enumerate(record['actions'])),
                'observe_equal': all(replayed.observe(v) == replay_session.observe(v)
                                     for v in ('self', 'opp'))},
            'tamper_matrix': tamper_matrix,
            'batch': {'batch_hash': batch['batch_hash'], 'summary': batch['summary'],
                      'engine_rng_calls': [m.get('engine_rng_calls')
                                           for m in batch['matches']],
                      'deck_shuffled': [m.get('deck_shuffled') for m in batch['matches']],
                      'per_match': [{k: m[k] for k in ('seed', 'steps', 'terminated_by',
                                                       'action_count', 'replay_ok')}
                                    for m in batch['matches']]},
            'shuffle_spread': {
                'samples': 200, 'deck_size': len(pool),
                'distinct_permutations': len(perms), 'first_position_counts': first_counts,
                'rng_calls_per_shuffle': calls_probe.calls,
                'claim_boundary': ('样本 200 小；只报告"不同 seed 给出不同排列"这一可复算事实，'
                                   '不宣称均匀性或随机性质量')},
            'task17_diff': [{'finding': f, 'status': s, 'evidence': e}
                            for f, s, e in TASK17_FINDINGS],
        }
        return cls._findings

    @classmethod
    def findings(cls):
        return cls.base()

    # ── a) 环境面 ────────────────────────────────────────────────
    def test_environment_matrix_gives_identical_batch_hash(self):
        ws = EVIDENCE_DEFAULT / 'tmpcwd'
        ws.mkdir(parents=True, exist_ok=True)
        cases = [
            ('PYTHONHASHSEED=0', {'PYTHONHASHSEED': '0'}, None, []),
            ('PYTHONHASHSEED=12345', {'PYTHONHASHSEED': '12345'}, None, []),
            ('-R', {}, None, ['-R']),
            ('cwd=artifacts/tmpcwd', {}, ws, []),
            ('PYTHONUTF8=0', {'PYTHONUTF8': '0'}, None, []),
            ('LC_ALL=C', {'LC_ALL': 'C'}, None, []),
            ('LC_ALL=C.UTF-8', {'LC_ALL': 'C.UTF-8'}, None, []),
        ]
        observed = {}
        for label, env, cwd, extra in cases:
            environment = dict(os.environ)
            environment.update(env)
            proc = subprocess.run(
                [sys.executable, '-X', 'utf8', *extra, str(SIM / 'batch_matches.py'),
                 '--seeds', str(len(SEEDS)), '--start', str(SEEDS[0])],
                capture_output=True, text=True, encoding='utf-8',
                env=environment, cwd=str(cwd or ROOT))
            self.assertEqual(proc.returncode, 0,
                             '%s 失败：%s' % (label, proc.stderr[-400:]))
            observed[label] = batch_hash_from(proc.stdout)
            with self.subTest(case=label):
                self.assertEqual(observed[label], expected_batch_hash(),
                                 '%s 下批量哈希不同 ⇒ 环境相关不确定性' % label)
        self.findings()['environment_matrix'] = observed

    def test_shuffled_path_is_environment_independent_cross_process(self):
        """同一 seed 的洗牌牌序必须跨进程一致（不同 PYTHONHASHSEED）。"""
        script = (
            'import sys, json, pathlib, copy;'
            'root = pathlib.Path(%r);'
            'sys.path.insert(0, str(root / "tools" / "sim"));'
            'import batch_matches as bm;'
            'from facts import CardFacts;'
            'from match_session import SimulationSession;'
            'out = {};'
            '[out.__setitem__(s, [i.card_id for i in SimulationSession('
            ' copy.deepcopy(bm.scenario_for_seed(s)), facts=CardFacts(), seed=s,'
            ' shuffle_deck=True).gs.players["self"].deck]) for s in %r];'
            'print(json.dumps(out, ensure_ascii=False))' % (str(ROOT), list(SEEDS)))
        observed = {}
        for hash_seed in ('0', '1', '987654'):
            proc = subprocess.run([sys.executable, '-X', 'utf8', '-c', script],
                                  capture_output=True, text=True, encoding='utf-8',
                                  env=dict(os.environ, PYTHONHASHSEED=hash_seed),
                                  cwd=str(ROOT))
            self.assertEqual(proc.returncode, 0, proc.stderr[-400:])
            observed[hash_seed] = json.loads(proc.stdout)
        reference = observed['0']
        for hash_seed, orders in observed.items():
            for seed in SEEDS:
                with self.subTest(hash_seed=hash_seed, seed=seed):
                    self.assertEqual(orders[str(seed)], reference[str(seed)],
                                     'PYTHONHASHSEED=%s 改变了洗牌牌序' % hash_seed)
        self.findings()['cross_process_shuffle'] = observed

    # ── b) seed 活性与可分性 ─────────────────────────────────────
    def test_engine_rng_is_actually_consumed_and_repeatable(self):
        reading = self.findings()['wiring']
        self.assertEqual(reading['shuffled_calls'], EXPECTED_RNG_CALLS,
                         'shuffle_deck=True 必须真的消费引擎 RNG')
        self.assertTrue(reading['shuffled_flag'])
        self.assertEqual(reading['plain_calls'], 0, '默认路径必须保持惰性')
        self.assertFalse(reading['plain_flag'])
        self.assertTrue(reading['plain_order_equals_spec'])
        for seed, same in self.findings()['seed_repeatable'].items():
            with self.subTest(seed=seed):
                self.assertTrue(same, '同 seed 两次必须同序')

    def test_session_seed_is_now_live_and_channels_are_separable(self):
        reading = self.findings()['seed_separability']
        self.assertTrue(reading['session_seed_changes_readings'],
                        'session_seed 必须真的改变整局读数（task-17 的惰性已修）')
        self.assertTrue(reading['channels_separable'],
                        'scenario seed 与 session_seed 必须可分')
        self.assertTrue(reading['default_path_inert'],
                        '默认不洗牌路径必须仍然惰性（兼容语义）')
        orders = self.findings()['shuffle_orders']
        self.assertEqual(set(orders), {'0', '1', '2'})
        for key, value in orders.items():
            with self.subTest(session_seed=key):
                self.assertEqual(value['calls'], EXPECTED_RNG_CALLS)
                self.assertFalse(value['order_equals_spec'],
                                 'session_seed=%s 未改变牌序 ⇒ 洗牌没生效' % key)
        distinct = {tuple(value['order']) for value in orders.values()}
        self.assertEqual(len(distinct), len(orders), '不同 session_seed 应给出不同牌序')

    # ── c) 洗牌强度（只观测，不宣称质量） ────────────────────────
    def test_shuffle_spread_observation_without_quality_claim(self):
        reading = self.findings()['shuffle_spread']
        self.assertEqual(reading['samples'], 200)
        self.assertEqual(reading['distinct_permutations'], 200,
                         '200 个 seed 给出 200 个不同排列（可复算事实）')
        self.assertEqual(reading['rng_calls_per_shuffle'], 1)
        # 首位分布必须覆盖全部 6 种牌（弱断言；不宣称均匀性）
        self.assertEqual(len(reading['first_position_counts']), len(bm.DEFAULT_POOL))
        self.assertIn('不宣称', reading['claim_boundary'])
        self.assertEqual(WAIVER, 'shuffle_randomness_quality_not_claimed')

    # ── d) 回放面 ────────────────────────────────────────────────
    def test_replay_reproduces_every_step_with_shuffle(self):
        reading = self.findings()['replay_steps']
        self.assertEqual(tuple(reading['record_keys']), EXPECTED_RECORD_KEYS,
                         'export_replay 的契约字段变了')
        self.assertGreater(reading['steps'], 1)
        self.assertTrue(reading['history_len_match'])
        self.assertTrue(reading['step_by_step_equal'])
        self.assertTrue(reading['result_fields_equal'])
        self.assertTrue(reading['observe_equal'])

    def test_tamper_gates_type_and_pool_hash_always_rejected(self):
        matrix = self.findings()['tamper_matrix']
        for form, info in matrix.items():
            for label in ('seed_type_str', 'shuffle_deck_type_str', 'pool_hash_bad'):
                with self.subTest(form=form, tamper=label):
                    self.assertTrue(info['cases'][label]['rejected'],
                                    '%s 下 %s 必须被拒：%s'
                                    % (form, label, info['cases'][label]))

    def test_tamper_value_gate_has_a_hole_on_short_records(self):
        """**发现判据漏洞**：`seed`/`shuffle_deck` 的**值**篡改只在动作结果依赖它时才被抓到。"""
        matrix = self.findings()['tamper_matrix']
        # FULL：值篡改被拒（因为动作结果依赖牌序）
        for label in ('seed_value_plus_1', 'shuffle_deck_value_flip'):
            with self.subTest(form='FULL', tamper=label):
                self.assertTrue(matrix['FULL']['cases'][label]['rejected'],
                                '有动作的局必须能抓到 %s' % label)
        # ZERO：值篡改被**接受**（没有动作可依赖牌序，也没有终局校验）
        for label in ('seed_value_plus_1', 'shuffle_deck_value_flip'):
            with self.subTest(form='ZERO', tamper=label):
                self.assertFalse(matrix['ZERO']['cases'][label]['rejected'],
                                 '0 动作记录上 %s 未被拒 —— 这正是漏洞' % label)
        # ONE：只有 end_turn 也不依赖牌序 ⇒ 同样漏过
        for label in ('seed_value_plus_1', 'shuffle_deck_value_flip'):
            with self.subTest(form='ONE', tamper=label):
                self.assertFalse(matrix['ONE']['cases'][label]['rejected'],
                                 '1 动作（仅 end_turn）记录上 %s 未被拒' % label)
        self.assertEqual(matrix['ZERO']['actions'], 0)
        self.assertEqual(matrix['ONE']['actions'], 1)

    # ── e) 终止面 ────────────────────────────────────────────────
    def test_termination_is_honest_on_shuffled_path(self):
        batch = self.findings()['batch']
        summary = batch['summary']
        self.assertEqual(summary['matches'], len(SEEDS))
        self.assertEqual(summary['illegal_from_legal_list'], 0,
                         '合法列表给出的动作不得执行失败')
        self.assertEqual(summary['replay_ok'], len(SEEDS))
        self.assertEqual(batch['engine_rng_calls'], [EXPECTED_RNG_CALLS] * len(SEEDS))
        self.assertEqual(batch['deck_shuffled'], [True] * len(SEEDS))
        for match in batch['per_match']:
            with self.subTest(seed=match['seed']):
                self.assertIn(match['terminated_by'],
                              ('outcome', 'step_cap', 'no_legal_action'))
                if match['terminated_by'] == 'outcome':
                    self.assertLess(match['steps'], bm.MAX_STEPS,
                                    '正常终局不得同时触到步数上限')
                self.assertEqual(match['action_count'], match['steps'])
                self.assertTrue(match['replay_ok'])

    # ── 差异对照 ─────────────────────────────────────────────────
    def test_task17_diff_is_recorded(self):
        diff = {row['finding']: row for row in self.findings()['task17_diff']}
        self.assertEqual(diff['engine_seeded_rng_unused']['status'], '已修')
        self.assertEqual(diff['session_seed_inert']['status'], '已修')
        self.assertEqual(diff['replay_gate_ignores_seed']['status'], '部分修')
        self.assertEqual(diff['pool_hash_gate_only']['status'], '保持')

    # ── 证据落盘 ─────────────────────────────────────────────────
    def test_evidence_written(self):
        findings = self.findings()
        payload = {
            'schema': 1,
            'scope': ('复跑 task-17 攻击矩阵于引擎级 seeded 洗牌路径（shuffle_deck=True）；'
                      '只读，不改引擎'),
            'source_hashes_before': findings['hashes_before'],
            'source_hashes_after': module_hashes(),
            'source_stable_during_run': module_hashes() == findings['hashes_before'],
            'attacks': {
                'a_environment': findings.get('environment_matrix'),
                'a_cross_process_shuffle': findings.get('cross_process_shuffle'),
                'b_wiring': findings['wiring'],
                'b_shuffle_orders': findings['shuffle_orders'],
                'b_seed_repeatable': findings['seed_repeatable'],
                'b_seed_separability': findings['seed_separability'],
                'c_shuffle_spread': findings['shuffle_spread'],
                'd_replay_steps': findings['replay_steps'],
                'd_tamper_matrix': findings['tamper_matrix'],
                'e_batch': findings['batch'],
            },
            'task17_diff': findings['task17_diff'],
            'conclusion': {
                '未推翻': [
                    '环境矩阵批量哈希恒为 %s' % expected_batch_hash(),
                    'shuffle_deck=True 真消费引擎 RNG（calls=%d）且同 seed 同序' % EXPECTED_RNG_CALLS,
                    'session_seed 不再惰性；与 scenario seed 可分',
                    '洗牌路径逐步回放（history/request/result/observe 全等）',
                    '4/4 局 outcome 终止、replay_ok=4、无 illegal_from_legal_list',
                    '类型闸门（seed/shuffle_deck 非本类型）与 pool_hash 闸门始终有效',
                ],
                '发现判据漏洞': [
                    'replay() 不校验洗牌后初始牌序、也不校验终局状态：'
                    'seed 值 +1 或 shuffle_deck 取反，在 0/1 动作记录上被接受',
                    '根因：export_replay 的 initial 是洗牌前 spec，记录里没有牌序/状态签名',
                    '因此"值篡改被拒"在批量路径上成立是**巧合性防御**（依赖某动作结果）',
                ],
                '不宣称': [
                    {'item': 'Rng.shuffle 的排列分布质量/随机性',
                     'waiver': WAIVER,
                     'observation': findings['shuffle_spread']},
                    {'item': '策略随机性质量与棋力',
                     'note': '策略为随机但确定，非棋力评估'},
                ],
            },
        }
        evidence_dir = pathlib.Path(os.environ.get('KARDS_SIM_EVIDENCE_DIR',
                                                   str(EVIDENCE_DEFAULT)))
        evidence_dir.mkdir(parents=True, exist_ok=True)
        path = evidence_dir / 'adversarial.json'
        path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding='utf-8')
        data = json.loads(path.read_text(encoding='utf-8'))
        self.assertEqual(data['attacks']['b_wiring']['shuffled_calls'], EXPECTED_RNG_CALLS)
        self.assertTrue(data['attacks']['d_tamper_matrix']['ZERO']['cases']
                        ['seed_value_plus_1']['rejected'] is False)


def tearDownModule():
    """全部测试跑完后**再落一次**证据，确保子进程读数（环境矩阵/跨进程牌序）也进档。"""
    findings = EngineShuffleAdversarialTests.findings()
    path = pathlib.Path(os.environ.get('KARDS_SIM_EVIDENCE_DIR',
                                       str(EVIDENCE_DEFAULT))) / 'adversarial.json'
    if not path.exists():
        return
    data = json.loads(path.read_text(encoding='utf-8'))
    data['attacks']['a_environment'] = findings.get('environment_matrix')
    data['attacks']['a_cross_process_shuffle'] = findings.get('cross_process_shuffle')
    data['source_hashes_after'] = module_hashes()
    data['source_stable_during_run'] = (data['source_hashes_after']
                                        == data['source_hashes_before'])
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')


if __name__ == '__main__':
    unittest.main(verbosity=2)
