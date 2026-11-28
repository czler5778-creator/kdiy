"""批量对局 ＋ 同种子确定性回放（ITEM-0091 口径 A ②）的回归。

钉住四件事：
  ①同种子同批**两次运行逐场一致**（终局哈希 + 批量哈希）；
  ②**跨进程**且 `PYTHONHASHSEED` 不同时仍一致——这是真正的确定性证据（能抓出依赖 set 迭代序/
    字典哈希的隐藏不确定性）；
  ③不同种子 ⇒ 批量哈希不同（否则"确定性"是因为忽略了种子）；
  ④每局都能被 `SimulationSession.replay()` 逐步复现，且不存在"合法动作列表给出却执行失败"的情形。

明确不宣称：策略是随机但确定的（非棋力评估）；初态是测试场景，不是官方 39 张卡组初始化；
`officially_verified=false`。
"""
import json
import os
import pathlib
import subprocess
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import batch_matches  # noqa: E402
from match_session import SimulationSession  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parents[2]
SEEDS = tuple(range(1, 5))


class BatchMatchDeterminismTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.first = batch_matches.run_batch(SEEDS)
        cls.second = batch_matches.run_batch(SEEDS)

    def test_same_seeds_give_identical_batch_hash_in_process(self):
        self.assertEqual(self.first['batch_hash'], self.second['batch_hash'])
        for a, b in zip(self.first['matches'], self.second['matches']):
            self.assertEqual((a['seed'], a['steps'], a['state_hash'], a['record_hash'],
                              a['terminated_by']),
                             (b['seed'], b['steps'], b['state_hash'], b['record_hash'],
                              b['terminated_by']),
                             'seed=%s 两次运行不一致' % a['seed'])

    def test_same_seeds_identical_across_processes_with_different_hash_seed(self):
        """跨进程 + 不同 PYTHONHASHSEED：批量哈希必须一致。"""
        hashes = []
        for hash_seed in ('0', '12345'):
            env = dict(os.environ, PYTHONHASHSEED=hash_seed)
            out = subprocess.run(
                [sys.executable, '-X', 'utf8', str(ROOT / 'tools' / 'sim' / 'batch_matches.py'),
                 '--seeds', str(len(SEEDS)), '--start', str(SEEDS[0])],
                capture_output=True, text=True, encoding='utf-8', env=env, cwd=str(ROOT))
            self.assertEqual(out.returncode, 0, out.stderr[-600:])
            line = [l for l in out.stdout.splitlines() if l.startswith('批量哈希')][0]
            hashes.append(line.split('：', 1)[1].strip())
        self.assertEqual(hashes[0], hashes[1],
                         'PYTHONHASHSEED 不同导致批量哈希不同 ⇒ 存在隐藏不确定性')
        self.assertEqual(hashes[0], self.first['batch_hash'],
                         '子进程与该进程内读数不一致')

    def test_different_seeds_give_a_different_batch(self):
        other = batch_matches.run_batch((101, 102, 103, 104))
        self.assertNotEqual(other['batch_hash'], self.first['batch_hash'],
                            '不同种子必须给出不同批次（否则"确定性"是靠忽略种子得来的）')

    def test_every_match_terminates_and_replays(self):
        summary = self.first['summary']
        self.assertEqual(summary['matches'], len(SEEDS))
        self.assertEqual(summary['illegal_from_legal_list'], 0,
                         '合法动作列表给出的动作不得执行失败')
        self.assertEqual(summary['replay_ok'], len(SEEDS), '每局都必须能被 replay() 复现')
        for match in self.first['matches']:
            self.assertTrue(match['replay_ok'], match)
            self.assertIn(match['terminated_by'], ('outcome', 'no_legal_action', 'step_cap'),
                          match['terminated_by'])
            self.assertGreater(match['steps'], 0, '对局必须真的推进过')
            self.assertGreater(match['action_count'], 0)
            if match['terminated_by'] == 'outcome':
                self.assertIn((match['outcome'] or {}).get('winner'), ('self', 'opp'), match)

    def test_at_least_one_match_ends_by_hq_or_fatigue(self):
        """批量对局要能跑到终局（不断言每局都终局，但必须有终局样例，否则环境推不动）。"""
        self.assertGreater(self.first['summary']['finished_by_outcome'], 0)

    def test_scope_and_verification_level_are_stated(self):
        self.assertFalse(self.first['officially_verified'])
        self.assertIn('非棋力评估', self.first['scope'])

    def test_engine_rng_is_consumed_and_reported(self):
        """第十一批：批量对局走 `shuffle_deck=True`，引擎级 seeded RNG **真的被消费**。

        task-17 曾指出该路径 `deck.rng.calls == 0`（`build_state` 按 spec 顺序造牌、不洗牌），
        于是 `seed` 是惰性字段、不能宣称引擎级确定性。接线后：`engine_rng_calls > 0` 且 `deck_shuffled is True`。
        """
        for match in self.first['matches']:
            self.assertIn('engine_rng_calls', match, match)
            self.assertGreater(match['engine_rng_calls'], 0,
                               '引擎 RNG 必须被消费，否则 seed 仍是惰性字段')
            self.assertTrue(match['deck_shuffled'], match)

    def test_session_seed_is_live_when_shuffled(self):
        """关键新证据：同场景、不同 `session_seed` ⇒ 不同牌序（seed 不再是惰性字段）。"""
        from facts import CardFacts
        from match_session import SimulationSession
        facts = CardFacts()
        scenario = batch_matches.scenario_for_seed(3)

        def deck_order(session_seed, shuffle=True):
            sim = SimulationSession(scenario, facts=facts, seed=session_seed,
                                    shuffle_deck=shuffle)
            return [inst.card_id for inst in sim.gs.players['self'].deck], sim.deck.rng.calls

        first, calls_first = deck_order(3)
        again, _ = deck_order(3)
        other, calls_other = deck_order(999999)
        self.assertEqual(first, again, '同一 session_seed 必须给出同一牌序')
        self.assertNotEqual(first, other, '不同 session_seed 必须给出不同牌序（否则 seed 惰性）')
        self.assertGreater(calls_first, 0)
        self.assertGreater(calls_other, 0)
        # 默认路径（不洗牌）仍是惰性的，这是**有意的兼容语义**，如实钉住
        plain_a, _ = deck_order(3, shuffle=False)
        plain_b, _ = deck_order(999999, shuffle=False)
        self.assertEqual(plain_a, plain_b, '默认不洗牌路径保持既有场景语义（seed 不参与）')

    def test_replay_rejects_tampered_seed(self):
        """task-17 结论 #3：`replay()` 原先只校验 `pool_hash`，篡改 `seed` 也能回放。"""
        import copy
        sim = SimulationSession(batch_matches.scenario_for_seed(3), seed=3)
        record = sim.export_replay()
        record['seed'] = 'not-an-int'
        with self.assertRaises(ValueError):
            SimulationSession.replay(copy.deepcopy(record))
        record['seed'] = 3
        SimulationSession.replay(copy.deepcopy(record))     # 未篡改仍可回放

    def test_scope_states_engine_level_shuffle_and_harness_policy(self):
        scope = self.first['scope']
        self.assertIn('引擎级 seeded 洗牌已接线', scope)
        self.assertIn('harness', scope)
        self.assertIn('非棋力评估', scope)

    def test_replay_contract_carries_shuffle_flag(self):
        """`shuffle_deck` 影响牌序 ⇒ 必须进回放契约；类型错误必须被拒。"""
        import copy
        sim = batch_matches.SimulationSession(batch_matches.scenario_for_seed(3),
                                              seed=3, shuffle_deck=True)
        record = sim.export_replay()
        self.assertTrue(record['shuffle_deck'])
        record['shuffle_deck'] = 'yes'
        with self.assertRaises(ValueError):
            batch_matches.SimulationSession.replay(copy.deepcopy(record))
        record['shuffle_deck'] = True
        batch_matches.SimulationSession.replay(copy.deepcopy(record))   # 正常记录可回放

    def test_tampered_seed_is_rejected_even_with_zero_actions(self):
        """task-18 结论 #2：只逐步校验动作不够 ⇒ 补 `deck_signature`／`state_signature`。

        多张牌库时洗牌可观测：0/1 动作的短记录上篡改 `seed`／`shuffle_deck` 的**值**必须被拒。
        """
        import copy
        from facts import CardFacts
        from match_session import SimulationSession
        facts = CardFacts()
        scenario = {'self': {'cp': 0, 'hq': 4,
                             'deck': ['production_order', 'balloon_bombs',
                                      'the_land_girls', 'the_bleeders']},
                    'opp': {'cp': 0, 'hq': 4,
                            'deck': ['production_order', 'balloon_bombs',
                                     'the_land_girls', 'the_bleeders']}}
        for actions in (0, 1):
            for mutate in (lambda r: r.__setitem__('seed', 4),
                           lambda r: r.__setitem__('shuffle_deck', False)):
                sim = SimulationSession(copy.deepcopy(scenario), facts=facts, seed=3,
                                        shuffle_deck=True)
                for _ in range(actions):
                    sim.execute('self', {'kind': 'end_turn'})
                record = copy.deepcopy(sim.export_replay())
                mutate(record)
                with self.assertRaises(ValueError, msg='actions=%d' % actions):
                    SimulationSession.replay(record, facts=facts)
                # 未篡改必须仍可回放
                sim = SimulationSession(copy.deepcopy(scenario), facts=facts, seed=3,
                                        shuffle_deck=True)
                for _ in range(actions):
                    sim.execute('self', {'kind': 'end_turn'})
                SimulationSession.replay(sim.export_replay(), facts=facts)

    def test_unobservable_tamper_is_documented(self):
        """单张牌库时洗牌**不可观测**（签名相同）⇒ 接受该记录是正确行为，不是漏洞。

        task-18 的最小复现用的是单张牌库；此处把这个边界钉住，避免以后有人把"接受"当成闸门失效。
        """
        import copy
        from facts import CardFacts
        from match_session import SimulationSession
        facts = CardFacts()
        scenario = {'self': {'cp': 0, 'hq': 1, 'deck': ['production_order']},
                    'opp': {'cp': 0, 'hq': 1, 'deck': ['production_order']}}
        first = SimulationSession(copy.deepcopy(scenario), facts=facts, seed=3,
                                  shuffle_deck=True).export_replay()
        other = SimulationSession(copy.deepcopy(scenario), facts=facts, seed=4,
                                  shuffle_deck=True).export_replay()
        self.assertEqual(first['deck_signature'], other['deck_signature'],
                         '单张牌库洗牌不可观测 ⇒ 签名相同')
        record = copy.deepcopy(first)
        record['seed'] = 4
        SimulationSession.replay(record, facts=facts)     # 不抛错：确实无差别

    def test_cli_writes_json_report(self):
        target = ROOT / 'artifacts' / 'sim' / 'batch-matches-20261008' / 'smoke.json'
        target.parent.mkdir(parents=True, exist_ok=True)
        out = subprocess.run(
            [sys.executable, '-X', 'utf8', str(ROOT / 'tools' / 'sim' / 'batch_matches.py'),
             '--seeds', '2', '--json', str(target)],
            capture_output=True, text=True, encoding='utf-8', cwd=str(ROOT))
        self.assertEqual(out.returncode, 0, out.stderr[-600:])
        data = json.loads(target.read_text(encoding='utf-8'))
        self.assertEqual(data['summary']['matches'], 2)


if __name__ == '__main__':
    unittest.main(verbosity=2)
