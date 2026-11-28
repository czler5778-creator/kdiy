"""W-12 反制牌回归（轮 357）：50/50 状态明确（219：tactical_retreat 反制→指令） ＋ 生命周期（激活/撤销/触发/同事件顺序）。"""
import json
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "sim"))

import receipt_execution_coverage as rc  # noqa: E402
from actions import Actions  # noqa: E402
from damage import damage_hq  # noqa: E402
from facts import CardFacts  # noqa: E402
from scenario import build_state  # noqa: E402

ARTIFACT = ROOT / "artifacts" / "sim" / "full-pool-20261016" / "counter-status-357.json"


class CounterLifecycleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        audit = rc.audit(cls.facts)
        cls.rows = {r["card_id"]: r for r in audit["rows"]}
        cls.counters = sorted(cid for cid in cls.facts.catalog.cards
                              if cls.facts.get(cid).get("type") == "countermeasure")

    def test_50_counters_have_explicit_states(self):
        self.assertEqual(len(self.counters), 50)  # 219 迁移：反制 51→50
        rows = []
        for cid in self.counters:
            state = self.rows.get(cid, {}).get("state", "缺失")
            rows.append({"card_id": cid, "state": state,
                         "wired": ('已接线' in state or state == '打出即结算')})
        payload = {"schema": 1, "task": "W-12", "count": len(rows), "rows": rows,
                   "wired": sum(1 for r in rows if r["wired"]),
                   "unwired": [r for r in rows if not r["wired"]]}
        ARTIFACT.parent.mkdir(parents=True, exist_ok=True)
        ARTIFACT.write_text(json.dumps(payload, ensure_ascii=False, indent=1) + "\n",
                            encoding="utf-8")
        self.assertEqual(payload["wired"], 50, "50 张反制必须全部有明确已接线状态（219：tactical_retreat 改指令）")
        self.assertEqual(payload["unwired"], [])

    def test_activate_then_deactivate_at_own_turn_start(self):
        from match_session import SimulationSession
        sim = SimulationSession({'active': 'self',
                                 'self': {'cp': 20, 'slots': 8, 'deck': ['production_order'] * 2,
                                          'hand': ['sisu']},
                                 'opp': {'cp': 20, 'slots': 8, 'deck': ['production_order'] * 2}},
                                facts=self.facts)
        counter = sim.gs.players['self'].hand[0]
        self.assertTrue(sim.execute('self', {'kind': 'activate_counter',
                                             'inst': counter.inst})['ok'])
        self.assertTrue(sim.gs.players['self'].hand[0].counter_activated)
        self.assertTrue(sim.execute('self', {'kind': 'end_turn'})['ok'])
        self.assertTrue(sim.execute('opp', {'kind': 'end_turn'})['ok'])
        self.assertFalse(sim.gs.players['self'].hand[0].counter_activated,
                         'R50：回到自己回合开始仍激活则取消')

    def test_trigger_and_single_use(self):
        from match_session import SimulationSession
        sim = SimulationSession({'active': 'self',
                                 'self': {'cp': 20, 'slots': 8, 'deck': ['production_order'] * 2,
                                          'hand': ['sisu'], 'hq': 3},
                                 'opp': {'cp': 20, 'slots': 8, 'deck': ['production_order'] * 2}},
                                facts=self.facts)
        counter = sim.gs.players['self'].hand[0]
        sim.execute('self', {'kind': 'activate_counter', 'inst': counter.inst})
        actions = Actions(sim.gs)
        damage_hq(actions, 'self', 2)
        triggered = [row for row in sim.gs.log if row[0] == 'counter_triggered']
        self.assertTrue(triggered, '激活的反制应在 HQ 伤害事件触发')
        self.assertIn(counter.inst, [c.inst for c in sim.gs.players['self'].discard],
                      '触发后反制进弃牌（一次性）')

    def test_multiple_activated_counters_keep_order_and_untouched(self):
        from match_session import SimulationSession
        sim = SimulationSession({'active': 'self',
                                 'self': {'cp': 20, 'slots': 8, 'deck': ['production_order'] * 2,
                                          'hand': ['sisu', 'counter_strike'], 'hq': 3},
                                 'opp': {'cp': 20, 'slots': 8, 'deck': ['production_order'] * 2}},
                                facts=self.facts)
        hand = list(sim.gs.players['self'].hand)
        for inst in hand:
            self.assertTrue(sim.execute('self', {'kind': 'activate_counter',
                                                 'inst': inst.inst})['ok'])
        actions = Actions(sim.gs)
        damage_hq(actions, 'self', 2)
        triggered = [row[2] for row in sim.gs.log if row[0] == 'counter_triggered']
        self.assertEqual(triggered, [hand[0].inst], '同事件只消耗实际触发的反制')
        # 未被事件命中的反制保持激活（不是全部被消费）。
        remaining = {c.inst: c.counter_activated for c in sim.gs.players['self'].hand}
        self.assertTrue(remaining.get(hand[1].inst), remaining)


if __name__ == "__main__":
    unittest.main(verbosity=2)
