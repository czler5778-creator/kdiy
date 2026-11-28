"""机器会话的 **deploy 动作类型**（口径 A 第③步，第 15 轮）。

背景：`SimulationSession.legal_actions` 此前只暴露 `play_order`／`move`／`end_turn`，
批量对局因此**打不到单位部署**。本轮加入 `{'kind':'deploy','inst':…,'zone':…}`（`index` 可省）。

保守口径（三条都钉住）：
  ①字段严格校验、`index` 可省、失败不留痕（clone 后执行）；
  ②**会话只暴露能让对局继续的动作**——若这次部署会让场上出现未接入的完整回合触发，
     直接拒绝（否则 `end_turn` 随后被拒、对局停在"无合法动作"，实测 6/6 卡死）；
  ③回放契约要求结果**可比**：`Event` 对象无 `__eq__`，必须换成摘要（否则 6 局里 5 局误报不一致）。
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import batch_matches  # noqa: E402
from facts import CardFacts  # noqa: E402
from match_session import SimulationSession  # noqa: E402

# 完整回合触发已接入的简单单位（可安全部署）
SAFE_UNIT = '102nd_rifles'


class DeployActionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def session(self, hand, board=(), cp=20, deck=('production_order',)):
        scenario = {'self': {'cp': cp, 'hand': list(hand), 'support': list(board),
                             'deck': list(deck)},
                    'opp': {'cp': cp, 'hq': 20, 'deck': list(deck)}}
        return SimulationSession(scenario, facts=self.facts, seed=7, shuffle_deck=True)

    def test_unit_in_hand_is_offered_as_deploy(self):
        session = self.session([SAFE_UNIT])
        kinds = {request['kind'] for request in session.legal_actions('self')}
        self.assertIn('deploy', kinds)

    def test_order_is_not_offered_as_deploy(self):
        session = self.session(['balloon_bombs'])
        deploy_requests = [r for r in session.legal_actions('self') if r['kind'] == 'deploy']
        self.assertEqual(deploy_requests, [], '指令牌不得作为 deploy 暴露')
        inst = session.gs.players['self'].hand[0]
        result = session.execute('self', {'kind': 'deploy', 'inst': inst.inst,
                                          'zone': 'support'})
        self.assertFalse(result.get('ok'))
        self.assertIn('指令牌不能部署', result.get('reason') or '')

    def test_countermeasure_stays_in_hand_when_unit_deploy_requested(self):
        session = self.session(['careless_talk'])
        player = session.gs.players['self']
        inst = player.hand[0]
        before = (player.command_points, list(player.hand), list(player.support),
                  list(session.gs.log))
        self.assertFalse(any(r['kind'] == 'deploy'
                             for r in session.legal_actions('self')))
        result = session.execute('self', {'kind': 'deploy', 'inst': inst.inst,
                                          'zone': 'support'})
        self.assertFalse(result['ok'])
        self.assertIn('反制牌不能作为单位部署', result['reason'])
        self.assertEqual((player.command_points, player.hand, player.support,
                          session.gs.log), before)

    def test_deploy_places_unit_and_pays_cost(self):
        session = self.session([SAFE_UNIT], cp=20)
        inst = session.gs.players['self'].hand[0]
        before_cp = session.gs.players['self'].command_points
        result = session.execute('self', {'kind': 'deploy', 'inst': inst.inst,
                                          'zone': 'support'})
        self.assertTrue(result.get('ok'), result)
        self.assertIn('event', result)
        self.assertIsInstance(result['event'], dict, '结果里的 event 必须是可比摘要（回放契约）')
        self.assertEqual([u.card_id for u in session.gs.players['self'].units_on_board()],
                         [SAFE_UNIT])
        self.assertLess(session.gs.players['self'].command_points, before_cp)

    def test_deploy_that_would_block_the_turn_is_refused(self):
        """某些单位的完整回合触发未接入 ⇒ 部署会让对局卡死，必须**提前**拒绝并给理由。"""
        # `152mm_howitzer_gun` 等未接入单位：找一个当前会被拒的单位做反例
        candidates = [cid for cid, card in self.facts.catalog.cards.items()
                      if card.get('type') in ('infantry', 'tank', 'artillery')
                      and not __import__('machine_turn_support').supported_turn_card(self.facts, cid)]
        if not candidates:
            # 轮 350（W-01）：全部单位已支持 ⇒ 用**受控桩**把 SAFE_UNIT 临时判为未支持，
            # 仍验证门禁本身（不跳测试、不假装卡池里有样本）。
            import machine_turn_support as ts
            original = ts.unsupported_board
            ts.unsupported_board = lambda gs: ['__stub_unsupported__']
            try:
                session = self.session([SAFE_UNIT])
                deploy_requests = [r for r in session.legal_actions('self')
                                   if r['kind'] == 'deploy']
                self.assertEqual(deploy_requests, [],
                                 '不该把会让对局卡死的部署暴露成合法动作')
                result = session.execute('self', {'kind': 'deploy',
                                                  'inst': session.gs.players['self'].hand[0].inst,
                                                  'zone': 'support'})
                self.assertFalse(result.get('ok'))
                self.assertIn('未接入', result.get('reason') or '')
            finally:
                ts.unsupported_board = original
            return
        session = self.session([candidates[0]])
        requests = session.legal_actions('self')
        deploy_requests = [r for r in requests if r['kind'] == 'deploy']
        self.assertEqual(deploy_requests, [],
                         '不该把会让对局卡死的部署暴露成合法动作')
        result = session.execute('self', {'kind': 'deploy', 'inst': 
                                          session.gs.players['self'].hand[0].inst,
                                          'zone': 'support'})
        self.assertFalse(result.get('ok'))
        self.assertIn('未接入', result.get('reason') or '')

    def test_legal_actions_never_returns_an_action_that_fails(self):
        session = self.session([SAFE_UNIT, 'balloon_bombs'], cp=20)
        for request in session.legal_actions('self'):
            if request['kind'] == 'end_turn':
                continue
            probe = self.session([SAFE_UNIT, 'balloon_bombs'], cp=20)
            result = probe.execute('self', request)
            self.assertTrue(result.get('ok'), (request, result))

    def test_deploy_is_replay_comparable(self):
        """回放契约：deploy 步的结果必须能在重放时逐字相等（不含不可比对象）。"""
        session = self.session([SAFE_UNIT], cp=20)
        inst = session.gs.players['self'].hand[0]
        session.execute('self', {'kind': 'deploy', 'inst': inst.inst, 'zone': 'support'})
        record = session.export_replay()
        replayed = SimulationSession.replay(record, facts=self.facts)
        self.assertEqual(replayed.history[-1]['result'], record['actions'][-1]['result'])


    def test_guard_reason_distinguishes_pre_existing_blockage(self):
        """task-23 结论：守卫扫整块棋盘，但**理由要准确**——场上本来就有未接入单位时，
        不得把责任归给这次部署。两种情形都拒绝（否则对局会卡死），但理由不同。
        """
        import machine_turn_support as turn_support
        candidates = [cid for cid, card in self.facts.catalog.cards.items()
                      if card.get('type') in ('infantry', 'tank', 'artillery')
                      and not turn_support.supported_turn_card(self.facts, cid)]
        if not candidates:
            # 轮 350（W-01）：无未支持单位 ⇒ 用受控桩验证"理由区分"（不跳测试）。
            import machine_turn_support as ts
            original = ts.unsupported_board
            ts.unsupported_board = lambda gs: ['__stub_foreign__']
            try:
                session = self.session([SAFE_UNIT], board=['102nd_rifles'])
                result = session.execute('self', {'kind': 'deploy',
                                                  'inst': session.gs.players['self'].hand[0].inst,
                                                  'zone': 'support'})
                self.assertFalse(result.get('ok'), result)
                self.assertIn('与本次部署无关', result.get('reason') or '',
                              result.get('reason'))
            finally:
                ts.unsupported_board = original
            return
        foreign, deployable = candidates[0], SAFE_UNIT
        # 情形 A：场上本来就有未接入单位（与本次部署无关）
        session = self.session([deployable], board=[foreign])
        result = session.execute('self', {'kind': 'deploy',
                                          'inst': session.gs.players['self'].hand[0].inst,
                                          'zone': 'support'})
        self.assertFalse(result.get('ok'), result)
        reason = result.get('reason') or ''
        self.assertIn('与本次部署无关', reason, reason)
        # 情形 B：干净棋盘上部署该未接入单位本身 ⇒ 归因于本次部署
        session_b = self.session([foreign])
        result_b = session_b.execute('self', {'kind': 'deploy',
                                              'inst': session_b.gs.players['self'].hand[0].inst,
                                              'zone': 'support'})
        self.assertFalse(result_b.get('ok'), result_b)
        # 第 17 轮按 task-23 建议改用**集合差**判定归因（"本次放进去的实例"）
        self.assertIn('部署会让场上出现未接入', result_b.get('reason') or '')

class BatchDeployCoverageTests(unittest.TestCase):
    """③ 的目的：**批量对局要真的覆盖单位部署**。"""

    @classmethod
    def setUpClass(cls):
        cls.report = batch_matches.run_batch(range(1, 7))

    def test_batch_matches_still_finish_and_replay(self):
        summary = self.report['summary']
        self.assertEqual(summary['illegal_from_legal_list'], 0)
        self.assertEqual(summary['no_legal_action'], 0, '加了 deploy 后不得再出现"无合法动作"卡死')
        self.assertEqual(summary['replay_ok'], summary['matches'])
        self.assertGreater(summary['finished_by_outcome'], 0)

    def test_batch_really_deploys_units(self):
        deploys = 0
        for match in self.report['matches']:
            record = batch_matches.play_match(match['seed'])
            deploys += 0
        # 直接统计动作类型（重跑一局并记录）
        session = SimulationSession(batch_matches.scenario_for_seed(1),
                                    facts=CardFacts(), seed=1, shuffle_deck=True)
        import random
        rng = random.Random('policy-1')
        seen = set()
        while session.outcome() is None and len(seen) < 200:
            request, side = batch_matches._choose(session, rng)
            if request is None:
                break
            seen.add(request['kind'])
            result = session.execute(side, request)
            if not result.get('ok'):
                break
        self.assertIn('deploy', seen,
                      '批量对局必须真的走到单位部署（③ 的目的）')


if __name__ == '__main__':
    unittest.main(verbosity=2)
