"""共享晋升效果标准回合入口，保留机器会话尚不支持场上回合的边界。"""
import json
import os
import pathlib
import sys
import unittest
ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from facts import CardFacts
from scenario import build_state
from actions import Actions
from turn_flow import TurnFlow
from match_session import SimulationSession


class PromotedFlowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def test_standard_turn_begin_promotes_and_applies_once_for_both_sides(self):
        traces = []
        for owner in ('self', 'opp'):
            with self.subTest(owner=owner):
                gs = build_state(self.facts, {owner: {'support': ['102nd_rifles'],
                                                     'deck': ['production_order'] * 3}})
                flow = TurnFlow(gs, Actions(gs))
                result = flow.begin(owner, draw=False)
                self.assertEqual(gs.players[owner].support[0].card_id, '102nd_rifles_vet')
                self.assertEqual([i.card_id for i in gs.players[owner].hand], ['the_hammer'])
                self.assertEqual(len(gs.promotion_triggers), 1)
                flow.begin(owner, draw=False)
                self.assertEqual([i.card_id for i in gs.players[owner].hand], ['the_hammer'])
                self.assertEqual(len(gs.promotion_triggers), 1)
                traces.append({'side': owner, 'turn_begin': result,
                               'triggers': gs.promotion_triggers,
                               'hand': [i.card_id for i in gs.players[owner].hand]})
        evidence = pathlib.Path(os.environ.get('KARDS_SIM_EVIDENCE_DIR', str(ROOT / 'artifacts/sim/throughput-pilot-20261007')))
        evidence.mkdir(parents=True, exist_ok=True)
        out = evidence / 'standard-flow-traces.json'
        out.write_text(json.dumps(traces, ensure_ascii=False, indent=2), encoding='utf-8')

    def test_machine_session_keeps_full_board_turn_boundary(self):
        """未接线单位的 board 必须**故障安全拒绝且零提交**；已接线单位（派生口径）必须能推进。

        第六批（口径 A 第②项）：`machine_turn_support` 由逐卡白名单改为按已接线能力派生，
        于是 `64_panzergrenadier` 这类已接线卡从"被拒"变成"可推进"。这里把**两条**都钉住：
        反例改为**程序化挑仍未被支持的单位**（口径继续放宽时反例自动跟着换），
        正例证明放宽确实生效（提交恰好一次）。
        """
        from machine_turn_support import turn_support_report
        unwired = [row['card_id'] for row in turn_support_report(self.facts)
                   if not row['supported'] and row['reason'].startswith('state=')]
        # 轮 350（W-01）：亡计 17 张接入后**不支持单位已清零**；反例集为空时下述循环自然为空。
        if unwired:
            for card_id in unwired[:3]:
                sim = SimulationSession({'self': {'support': [card_id],
                                                  'deck': ['production_order'] * 3}},
                                        facts=self.facts)
                before = sim.observe('self')
                result = sim.execute('self', {'kind': 'end_turn'})
                self.assertFalse(result['ok'], card_id)
                self.assertEqual(result['reason'], '场上单位完整回合触发尚未接入')
                self.assertEqual(sim.observe('self'), before)
                self.assertEqual(sim.history, [])
        sim = SimulationSession({'self': {'support': ['64_panzergrenadier'],
                                          'deck': ['production_order'] * 3}},
                                facts=self.facts)
        result = sim.execute('self', {'kind': 'end_turn'})
        self.assertTrue(result['ok'], result)
        self.assertEqual(len(sim.history), 1)


if __name__ == '__main__':
    unittest.main(verbosity=2)
