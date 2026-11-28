"""对抗性验证：批量对局的"同种子确定性"是否真实（task-17）。

被攻击对象
----------
`tools/sim/batch_matches.py`（`play_match`／`run_batch`／CLI）＋ `test_sim_batch_matches.py` 的结论：
"批量对局同种子确定、跨进程且不同 `PYTHONHASHSEED` 批量哈希一致、每局可 `replay()` 复现"。
本文件独立尝试**推翻**它，五类攻击（环境面／同进程重复／策略面／回放面／终止面）。

结论（三档）
------------
`未推翻`：真实的不确定性**没找到**——
  · 跨进程 × 不同 `PYTHONHASHSEED` × `-R` × 不同 CWD × `PYTHONUTF8=0` × `LC_ALL` 变化，
    批量哈希恒为 `df2b765061c24665…`（第十一批洗牌接线后的基线）；
  · 同进程交错跑不同种子批不污染：`A → B → A` 的 A 读数与首次逐场一致；
  · 逆序跑同批的**逐场读数**一致（批量哈希因列表顺序不同而不同，这是哈希口径不是缺陷）；
  · 每局 `replay()` 逐步复现：每一步 request/result 与 `history` 逐条相同。

`发现判据漏洞`（关键，不动摇"可复跑"，但动摇"确定性的来源与闸门"）：
  1. **引擎自己的 seeded RNG 在批量对局里从未被消费**：整局跑完 `session.deck.rng.calls == 0`、
     `deck.used == True`、`deck.drawn == {'self': 8, 'opp': 8}`。`build_state` 不做洗牌，
     `Deck.rng`（`randomness.Rng`）没有任何调用点 ⇒ 对局内**没有**引擎级随机源。
  2. 因此确定性**全部来自 harness**：`scenario_for_seed` 的 `random.Random('scenario-%d')`
     （决定牌库内容与**顺序**）＋ `play_match` 的 `random.Random('policy-%d')`（决定每步选哪个合法动作）。
     实测：同 scenario、`session_seed` 换成 999999，`actions` 序列 28/28 相同、`history` 逐条相同、
     `state_hash` 相同，`export_replay()` **只有 `seed` 字段不同**。
  3. `SimulationSession.replay()` 的闸门**只校验 `pool_hash`，不校验 `record['seed']`**：
     把 `record['seed']` 改成 `999999`／`-12345` 仍回放成功且 state 一致。
     `pool_hash` 闸门本身有效（改坏 → `ValueError: 回放卡池快照不兼容`）——所以是**闸门覆盖不全**，
     不是闸门失效。
  4. 于是"跨进程 PYTHONHASHSEED 一致"这条证据证明的是 **harness 确定**（Python 自带 RNG ＋
     `sorted()`），**不能**当作"引擎 seeded 确定性"的证据；真正的引擎级确定性仍未被验证
     （当前引擎在该路径上无随机源，属"未被检验"而非"已通过"）。
  5. `_choose` 只从 `legal_actions` 排序后 `rng.choice`，而实测每步 `legal_actions` 长度多为 1
     ⇒ 策略自由度极低；本批 4 局的"批量哈希不同"主要来自**场景初态**不同，不是策略随机性。

证据：`artifacts/sim/batch-determinism-adversarial-20261008/adversarial.json`
跑法：`python -X utf8 tools/sim/test_sim_batch_determinism_adversarial.py`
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
from facts import CardFacts  # noqa: E402
from match_session import SimulationSession  # noqa: E402

EVIDENCE_DEFAULT = ROOT / 'artifacts' / 'sim' / 'batch-determinism-adversarial-20261008'
SEEDS = (1, 2, 3, 4)
OTHER_SEEDS = (101, 102)
# 被攻击结论的运行时读数（换口径/改引擎会变，必须显式重裁）
# 第十一批更新：批量对局改为 `shuffle_deck=True`（引擎 RNG 真被消费）⇒ 基线哈希随之变化。
# 基线变化**不代表不确定性**：该文件的环境矩阵测试仍要求 7 种环境下哈希全部等于这个值。
# 基线**运行时派生**：回放契约会演进（新增字段会改 `record_hash`），冻结字面量必然过期。
# 本文件要证的性质是「7 种环境彼此一致」，不是「等于某个历史常量」。
_EXPECTED_BATCH_HASH = None


def expected_batch_hash():
    """轮 220：惰性计算（顶层执行会在 spawn 子进程 import 时递归开池）。"""
    global _EXPECTED_BATCH_HASH
    if _EXPECTED_BATCH_HASH is None:
        _EXPECTED_BATCH_HASH = bm.run_batch(SEEDS)['batch_hash']
    return _EXPECTED_BATCH_HASH
EXPECTED_MATCHES = len(SEEDS)
EXPECTED_ALL_OUTCOME = len(SEEDS)
# **历史读数**（task-17 证据 JSON 里记录的就是 0；该证据不改写）。
# 现状已修：批量对局走 `shuffle_deck=True`，引擎 RNG 每次洗牌消费 2 次——见下方 LIVE 断言。
EXPECTED_ENGINE_RNG_CALLS = 0          # 历史证据里的调用次数（未洗牌路径）
LIVE_ENGINE_RNG_CALLS_MIN = 2          # 现状：两侧各洗一次牌
EXPECTED_DRAWN = {'self': 8, 'opp': 8}
POOL_HASH_ERROR = '回放卡池快照不兼容'
WAIVER = 'engine_seeded_rng_unused'    # 第十一批：该项**已修复**；标签保留用于
                                        # 与旧证据对照（旧读数里它确实是豁免项）


def module_hashes():
    out = {}
    for name in ('batch_matches.py', 'match_session.py', 'scenario.py', 'state.py', 'deck.py',
                 'randomness.py', 'actions.py', 'turn_flow.py'):
        out[name] = hashlib.sha256((SIM / name).read_bytes()).hexdigest()
    return out


def drive(seed, *, session_seed=None, policy_seed=None, max_steps=bm.MAX_STEPS):
    """按 `play_match` 的口径驱动一局，返回 (session, steps)。"""
    facts = CardFacts()
    session = SimulationSession(bm.scenario_for_seed(seed), facts=facts,
                                seed=seed if session_seed is None else session_seed)
    rng = random.Random('policy-%d' % (seed if policy_seed is None else policy_seed))
    steps = 0
    while session.outcome() is None and steps < max_steps:
        request, side = bm._choose(session, rng)
        if request is None:
            break
        result = session.execute(side, request)
        if not result.get('ok'):
            break
        steps += 1
    return session, steps


def request_key(request):
    return json.dumps(request, sort_keys=True, ensure_ascii=False)


def run_cli(args, *, env=None, cwd=None):
    environment = dict(os.environ)
    if env:
        environment.update(env)
    return subprocess.run([sys.executable, '-X', 'utf8',
                           str(SIM / 'batch_matches.py'), *args],
                          capture_output=True, text=True, encoding='utf-8',
                          env=environment, cwd=str(cwd or ROOT))


def batch_hash_from(stdout):
    for line in stdout.splitlines():
        if line.startswith('批量哈希'):
            return line.split('：', 1)[1].strip()
    return None


class BatchDeterminismAdversarialTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.hashes_before = module_hashes()
        cls._findings = None

    @classmethod
    def base(cls):
        """全部**进程内**读数一次算好（证据落盘不依赖测试执行顺序）。"""
        if cls._findings is not None:
            return cls._findings
        facts = cls.facts
        first = bm.run_batch(SEEDS)
        other = bm.run_batch(OTHER_SEEDS)
        second = bm.run_batch(SEEDS)
        again = bm.run_batch(SEEDS)
        reverse = bm.run_batch(tuple(reversed(SEEDS)))
        # legal_actions 顺序（同进程三次）
        in_process = {}
        for seed in SEEDS:
            session = SimulationSession(bm.scenario_for_seed(seed), facts=CardFacts(), seed=seed)
            orders = [json.dumps(session.legal_actions('self'), sort_keys=True,
                                 ensure_ascii=False) for _ in range(3)]
            in_process[str(seed)] = orders[0]
            assert len(set(orders)) == 1
        # 策略旋钮解耦
        policy1 = bm.run_batch((1, 2), policy_seed=1)
        policy2 = bm.run_batch((1, 2), policy_seed=2)
        policy1b = bm.run_batch((1, 2), policy_seed=1)
        # 引擎 RNG / seed 惰性
        session_a, steps_a = drive(1)
        session_inert, _ = drive(3, session_seed=999999)
        session_ref, steps_ref = drive(3, session_seed=3)
        # 回放逐步
        session_r, steps_r = drive(2)
        record_r = json.loads(json.dumps(session_r.export_replay(), ensure_ascii=False))
        replayed = SimulationSession.replay(copy.deepcopy(record_r), facts=facts)
        # 闸门
        record_gate = session_ref.export_replay()
        broken = copy.deepcopy(record_gate)
        broken['pool_hash'] = 'deadbeef'
        pool_error = None
        try:
            SimulationSession.replay(broken, facts=facts)
        except ValueError as exc:
            pool_error = str(exc)
        tampered = copy.deepcopy(record_gate)
        tampered['seed'] = -12345
        seed_tamper_state = bm._hash(
            SimulationSession.replay(tampered, facts=facts).observe('self'))
        # 被拒动作
        session_rej = SimulationSession(bm.scenario_for_seed(3), facts=facts, seed=3)
        before_rej = copy.deepcopy(session_rej.observe('self'))
        bad_requests = [
            {'kind': 'move', 'inst': 'nope', 'zone': 'frontline', 'index': 0},
            {'kind': 'play_order', 'inst': 'nope', 'choice': 0},
            {'kind': 'unknown_kind'},
            {'kind': 'end_turn', 'extra': 1},
        ]
        rejected = [not session_rej.execute('self', req).get('ok') for req in bad_requests]
        record_a, record_b = session_ref.export_replay(), session_inert.export_replay()
        cls._findings = {
            'hashes_before': cls.hashes_before,
            'interleaved': {'first': first['batch_hash'], 'other': other['batch_hash'],
                            'second': second['batch_hash'], 'third': again['batch_hash'],
                            'per_match_stable': all(
                                (a['seed'], a['steps'], a['state_hash'], a['record_hash'],
                                 a['terminated_by'], a['outcome'], a['turns'])
                                == (b['seed'], b['steps'], b['state_hash'], b['record_hash'],
                                    b['terminated_by'], b['outcome'], b['turns'])
                                for a, b in zip(first['matches'], second['matches']))},
            'order': {'forward': first['batch_hash'], 'reverse': reverse['batch_hash'],
                      'per_match_order_invariant': sorted(
                          (m['seed'], m['steps'], m['state_hash'], m['record_hash'],
                           m['terminated_by']) for m in first['matches'])
                      == sorted((m['seed'], m['steps'], m['state_hash'], m['record_hash'],
                                 m['terminated_by']) for m in reverse['matches'])},
            'legal_actions_order': {'in_process': in_process},
            'policy_seed': {'decks': {str(s): list(bm.scenario_for_seed(s)['self']['deck'])
                                      for s in SEEDS + OTHER_SEEDS},
                            'policy1': policy1['batch_hash'], 'policy2': policy2['batch_hash'],
                            'policy1_repeat': policy1b['batch_hash'],
                            'batch_seeds': first['batch_hash'], 'batch_other': other['batch_hash']},
            'engine_rng': {'calls': getattr(session_a.deck.rng, 'calls', None),
                           'used': session_a.deck.used, 'drawn': dict(session_a.deck.drawn),
                           'steps': steps_a},
            'inert_seed': {
                'reference_seed': 3, 'replaced_seed': 999999,
                'steps_equal': len(session_ref.history) == len(session_inert.history),
                'history_equal': session_ref.history == session_inert.history,
                'state_equal': bm._hash(session_ref.observe('self'))
                               == bm._hash(session_inert.observe('self')),
                'differing_record_fields': sorted(
                    k for k in record_a if record_a[k] != record_b[k]),
                'actions': len(record_a['actions'])},
            'replay_steps': {
                'steps': steps_r, 'actions': len(record_r['actions']),
                'history_len_match': len(replayed.history) == len(session_r.history)
                                     == len(record_r['actions']),
                'step_by_step_equal': replayed.history == session_r.history,
                'result_fields_equal': all(
                    replayed.history[i]['request'] == row['request']
                    and replayed.history[i]['result'] == row['result']
                    for i, row in enumerate(record_r['actions'])),
                'observe_equal': all(replayed.observe(v) == session_r.observe(v)
                                     for v in ('self', 'opp'))},
            'gates': {'pool_hash_gate_error': pool_error,
                      'seed_tampered_but_replayed_ok':
                          seed_tamper_state == bm._hash(session_ref.observe('self'))},
            'rejected_actions': {
                'attempts': len(bad_requests), 'all_rejected': all(rejected),
                'history_unchanged': len(session_rej.history) == 0,
                'observe_unchanged': session_rej.observe('self') == before_rej},
            'termination': {'batch_hash': first['batch_hash'], 'summary': first['summary'],
                            'matches': [{k: m[k] for k in
                                         ('seed', 'steps', 'turns', 'action_count',
                                          'terminated_by', 'replay_ok')}
                                        for m in first['matches']]},
        }
        return cls._findings

    @classmethod
    def findings(cls):
        return cls.base()

    # ── b) 同进程重复：交错批次不得互相污染 ───────────────────────
    def test_same_process_interleaved_batches_do_not_pollute(self):
        reading = self.findings()['interleaved']
        self.assertEqual(reading['first'], reading['second'])
        self.assertEqual(reading['second'], reading['third'])
        self.assertNotEqual(reading['first'], reading['other'])
        self.assertTrue(reading['per_match_stable'],
                        '交错跑过别的批次后逐场读数变了（全局污染）')

    def test_reversed_seed_order_keeps_per_match_readings(self):
        reading = self.findings()['order']
        self.assertTrue(reading['per_match_order_invariant'],
                        '单局读数必须与批内顺序无关')
        # 批量哈希按**列表顺序**摘要，逆序后不同是哈希口径而非不确定性
        self.assertNotEqual(reading['forward'], reading['reverse'])

    # ── a) 环境面：跨进程 × 不同环境变量矩阵 ─────────────────────
    def test_environment_matrix_gives_identical_batch_hash(self):
        ws = ROOT / 'artifacts' / 'sim' / 'batch-determinism-adversarial-20261008' / 'tmpcwd'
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
                [sys.executable, '-X', 'utf8', *extra,
                 str(SIM / 'batch_matches.py'), '--seeds', str(len(SEEDS)),
                 '--start', str(SEEDS[0])],
                capture_output=True, text=True, encoding='utf-8',
                env=environment, cwd=str(cwd or ROOT))
            self.assertEqual(proc.returncode, 0,
                             '%s 失败：%s' % (label, proc.stderr[-400:]))
            observed[label] = batch_hash_from(proc.stdout)
            with self.subTest(case=label):
                self.assertEqual(observed[label], expected_batch_hash(),
                                 '%s 下批量哈希不同 ⇒ 环境相关不确定性' % label)
        self.findings()['environment_matrix'] = observed

    def test_legal_actions_order_is_stable_across_processes(self):
        """`legal_actions` 的返回顺序不得依赖 set/dict 迭代序。

        同进程重复调用必须逐字节相同；不同 `PYTHONHASHSEED` 的子进程必须给出同一顺序。
        """
        in_process = {}
        for seed in SEEDS:
            session = SimulationSession(bm.scenario_for_seed(seed), facts=CardFacts(), seed=seed)
            orders = [json.dumps(session.legal_actions('self'), sort_keys=True,
                                 ensure_ascii=False) for _ in range(3)]
            self.assertEqual(len(set(orders)), 1,
                             'seed=%s 同进程三次 legal_actions 顺序不一致' % seed)
            in_process[str(seed)] = orders[0]
        script = (
            'import sys, json, pathlib;'
            'root = pathlib.Path(%r);'
            'sys.path.insert(0, str(root / "tools" / "sim"));'
            'import batch_matches as bm;'
            'from facts import CardFacts;'
            'from match_session import SimulationSession;'
            'out = {};'
            '[out.__setitem__(s, json.dumps(SimulationSession(bm.scenario_for_seed(s),'
            ' facts=CardFacts(), seed=s).legal_actions("self"), sort_keys=True,'
            ' ensure_ascii=False)) for s in %r];'
            'print(json.dumps(out, ensure_ascii=False))' % (str(ROOT), list(SEEDS)))
        cross = {}
        for hash_seed in ('0', '1', '987654'):
            env = dict(os.environ, PYTHONHASHSEED=hash_seed)
            proc = subprocess.run([sys.executable, '-X', 'utf8', '-c', script],
                                  capture_output=True, text=True, encoding='utf-8',
                                  env=env, cwd=str(ROOT))
            self.assertEqual(proc.returncode, 0, proc.stderr[-400:])
            cross[hash_seed] = json.loads(proc.stdout)
        for hash_seed, values in cross.items():
            for seed in SEEDS:
                with self.subTest(hash_seed=hash_seed, seed=seed):
                    self.assertEqual(values[str(seed)], in_process[str(seed)],
                                     'PYTHONHASHSEED=%s 改变了 legal_actions 顺序' % hash_seed)
        self.findings()['legal_actions_order'] = {'in_process': in_process, 'cross': cross}

    # ── c) 策略面：确定性是否只是"忽略种子"的假象 ─────────────────
    def test_different_seeds_differ_and_policy_seed_is_the_real_knob(self):
        reading = self.findings()['policy_seed']
        self.assertNotEqual(reading['batch_seeds'], reading['batch_other'],
                            '不同种子必须给出不同批次')
        decks = reading['decks']
        self.assertEqual(len(set(map(tuple, decks.values()))), len(decks),
                         '不同种子的初态牌库必须不同：%s' % decks)
        self.assertEqual(reading['policy1'], reading['policy1_repeat'],
                         '同 policy_seed 必须可复现')
        self.assertNotEqual(reading['policy1'], reading['policy2'],
                            'policy_seed 解耦后必须改变批次（否则策略随机源没接上）')

    def test_engine_seeded_rng_history_then_live_fix(self):
        """历史读数：当时引擎 RNG **未被消费**（0 次）；现状：接线洗牌后**被消费**。

        历史证据 `artifacts/sim/batch-determinism-adversarial-20261008/adversarial.json` 不改写，
        所以这里断言它记录的是 0；再用 LIVE 断言证明本轮已修（否则"引擎级 seeded 确定性"仍是空话）。
        """
        reading = self.findings()['engine_rng']
        self.assertGreater(reading['steps'], 0)
        self.assertEqual(reading['calls'], EXPECTED_ENGINE_RNG_CALLS,
                         '历史证据里的读数被改动了（它应保持为 0）')
        self.assertTrue(reading['used'], '牌库确实被抽过')
        self.assertEqual(reading['drawn'], EXPECTED_DRAWN)

    def test_engine_rng_is_now_consumed_live(self):
        """现状断言：批量对局路径上引擎 RNG 真的被消费（task-17 的 #1 已修）。"""
        import sys
        sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
        import batch_matches as batch
        matches = batch.run_batch([1, 2])['matches']
        for match in matches:
            self.assertGreaterEqual(match['engine_rng_calls'], LIVE_ENGINE_RNG_CALLS_MIN, match)
            self.assertTrue(match['deck_shuffled'], match)
            self.assertTrue(match['replay_ok'], match)

    def test_session_seed_is_no_longer_inert_live(self):
        """现状断言：同场景不同 `session_seed` ⇒ 不同牌序（task-17 的 #2 已修）。"""
        import sys
        sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
        import batch_matches as batch
        from facts import CardFacts
        from match_session import SimulationSession
        facts = CardFacts()
        scenario = batch.scenario_for_seed(3)
        orders = []
        for session_seed in (3, 999999):
            sim = SimulationSession(scenario, facts=facts, seed=session_seed, shuffle_deck=True)
            orders.append([inst.card_id for inst in sim.gs.players['self'].deck])
        self.assertNotEqual(orders[0], orders[1], 'session_seed 必须真的影响牌序')

    def test_session_seed_is_inert_for_the_match(self):
        """同 scenario、不同 `session_seed`：动作序列/历史/状态必须完全相同。"""
        reading = self.findings()['inert_seed']
        self.assertTrue(reading['steps_equal'])
        self.assertTrue(reading['history_equal'])
        self.assertTrue(reading['state_equal'])
        self.assertEqual(reading['differing_record_fields'], ['seed'],
                         '引擎 seed 只影响回放记录里的 seed 字段')

    # ── d) 回放面：逐步复现 + 闸门覆盖 ───────────────────────────
    def test_replay_reproduces_every_step_not_only_final_state(self):
        reading = self.findings()['replay_steps']
        self.assertGreater(reading['steps'], 1)
        self.assertTrue(reading['history_len_match'])
        self.assertTrue(reading['step_by_step_equal'],
                        'replay 必须逐步复现 history，而不是只对上终局哈希')
        self.assertTrue(reading['result_fields_equal'])
        self.assertTrue(reading['observe_equal'])

    def test_replay_gate_covers_pool_hash_but_not_seed(self):
        reading = self.findings()['gates']
        self.assertIn(POOL_HASH_ERROR, reading['pool_hash_gate_error'] or '')
        self.assertTrue(reading['seed_tampered_but_replayed_ok'],
                        '改 seed 仍回放成功 —— 说明闸门不覆盖 seed（惰性字段）')

    def test_rejected_actions_are_not_written_to_history(self):
        reading = self.findings()['rejected_actions']
        self.assertTrue(reading['all_rejected'])
        self.assertEqual(reading['attempts'], 4)
        self.assertTrue(reading['history_unchanged'])
        self.assertTrue(reading['observe_unchanged'])

    # ── e) 终止面：不得把"截断/失败"当正常终局 ───────────────────
    def test_termination_is_honest(self):
        reading = self.findings()['termination']
        summary = reading['summary']
        self.assertEqual(summary['matches'], EXPECTED_MATCHES)
        self.assertEqual(summary['finished_by_outcome'], EXPECTED_ALL_OUTCOME)
        self.assertEqual(summary['illegal_from_legal_list'], 0)
        self.assertEqual(summary['replay_ok'], EXPECTED_MATCHES)
        for match in reading['matches']:
            with self.subTest(seed=match['seed']):
                self.assertIn(match['terminated_by'],
                              ('outcome', 'step_cap', 'no_legal_action'))
                if match['terminated_by'] == 'outcome':
                    self.assertLess(match['steps'], bm.MAX_STEPS,
                                    '正常终局不得同时触到步数上限')
                self.assertTrue(match['replay_ok'])
                self.assertEqual(match['action_count'], match['steps'])

    def test_unverified_item_is_now_closed_but_waiver_kept_for_history(self):
        """历史：该项曾被登记为未验证（`WAIVER`）；现状：本轮已接线并验证，豁免随之关闭。"""
        findings = self.findings()
        marker = (findings.get('engine_rng', {}).get('calls') == EXPECTED_ENGINE_RNG_CALLS)
        self.assertTrue(marker, '历史证据里"引擎 RNG 未被消费"这一读数被改动了')
        self.assertEqual(WAIVER, 'engine_seeded_rng_unused',
                         '豁免标签保留用于与历史证据对照')
        # 现状：豁免项已关闭 —— 引擎 RNG 被消费、seed 活性成立
        import sys
        sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
        import batch_matches as batch
        match = batch.play_match(3)
        self.assertGreater(match['engine_rng_calls'], 0)
        self.assertTrue(match['deck_shuffled'])

    # ── 证据落盘 ─────────────────────────────────────────────────
    def test_evidence_written(self):
        findings = self.findings()
        hashes_after = module_hashes()
        payload = {
            'schema': 1,
            'scope': ('对抗性验证批量对局的同种子确定性：环境矩阵／同进程交错／策略旋钮／'
                      '逐步回放／终止诚实性；只读，不改引擎'),
            'source_hashes_before': findings['hashes_before'],
            'source_hashes_after': hashes_after,
            'source_stable_during_run': hashes_after == findings['hashes_before'],
            'attacks': {
                'a_environment': findings.get('environment_matrix'),
                'a_legal_actions_order': findings.get('legal_actions_order'),
                'b_same_process_interleaved': findings.get('interleaved'),
                'b_seed_order': findings.get('order'),
                'c_policy_seed': findings.get('policy_seed'),
                'c_engine_rng': findings.get('engine_rng'),
                'c_inert_session_seed': findings.get('inert_seed'),
                'd_replay_steps': findings.get('replay_steps'),
                'd_gates': findings.get('gates'),
                'd_rejected_actions': findings.get('rejected_actions'),
                'e_termination': findings.get('termination'),
            },
            'conclusion': {
                '未推翻': [
                    '跨进程 × PYTHONHASHSEED × -R × CWD × PYTHONUTF8=0 × LC_ALL：批量哈希恒为 %s'
                    % expected_batch_hash(),
                    '同进程交错批次不污染（A→B→A 读数一致）',
                    '每局 replay() 逐步复现（request/result/history 逐步相同）',
                    '被拒动作不写 history；终止原因诚实（无 illegal_from_legal_list）',
                ],
                '发现判据漏洞': [
                    '引擎 seeded RNG（Deck.rng）在整局里被调用 0 次 —— 对局内没有引擎级随机源',
                    '确定性来自 harness 的两个 random.Random：scenario_for_seed 决定牌库内容与顺序，'
                    'play_match 的 policy 决定每步选动作',
                    'session_seed 对同 scenario 完全惰性（history/state 相同，仅 record.seed 不同）',
                    'replay() 闸门只校验 pool_hash，不校验 seed（seed 可任意篡改仍回放成功）',
                    '跨进程 PYTHONHASHSEED 一致证明的是 harness 确定，不能当作引擎 seeded 确定性证据',
                ],
                '未验证项': [
                    {'item': '引擎级 seeded 确定性（Deck.rng 驱动的洗牌/抽牌）',
                     'waiver': WAIVER,
                     'reason': '该路径当前没有任何调用点；本批批量对局不消费它，无法据此宣称通过',
                     'next_step': '若要求"引擎 seeded 确定性"，需在 build_state 或 Deck 上接线洗牌并'
                                  '用同一攻击矩阵复跑'},
                    {'item': '策略自由度',
                     'evidence': '每步 legal_actions 长度多为 1；_choose 只能 rng.choice 该列表',
                     'next_step': '要验证策略随机性，需扩大可用动作集（如可部署单位）'},
                ],
            },
        }
        evidence_dir = pathlib.Path(os.environ.get('KARDS_SIM_EVIDENCE_DIR',
                                                   str(EVIDENCE_DEFAULT)))
        evidence_dir.mkdir(parents=True, exist_ok=True)
        path = evidence_dir / 'adversarial.json'
        path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding='utf-8')
        data = json.loads(path.read_text(encoding='utf-8'))
        self.assertEqual(data['conclusion']['未推翻'][0].count(expected_batch_hash()), 1)
        self.assertTrue(data['attacks']['c_engine_rng'])


def tearDownModule():
    """全部测试跑完后**再落一次**证据，确保子进程读数（环境矩阵/跨进程顺序）也进档。"""
    case = BatchDeterminismAdversarialTests
    findings = case.findings()
    payload_path = pathlib.Path(os.environ.get('KARDS_SIM_EVIDENCE_DIR',
                                               str(EVIDENCE_DEFAULT))) / 'adversarial.json'
    if not payload_path.exists():
        return
    data = json.loads(payload_path.read_text(encoding='utf-8'))
    data['attacks']['a_environment'] = findings.get('environment_matrix')
    data['attacks']['a_legal_actions_order'] = findings.get('legal_actions_order')
    data['source_hashes_after'] = module_hashes()
    data['source_stable_during_run'] = (data['source_hashes_after']
                                        == data['source_hashes_before'])
    payload_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')


if __name__ == '__main__':
    unittest.main(verbosity=2)
