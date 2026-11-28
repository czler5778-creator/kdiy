"""U001–U013 解决验收（轮 370）：官方数值上限＋无人工上限＋终局。"""
import json
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "sim"))

import effect_lang  # noqa: E402
from actions import Actions  # noqa: E402
from facts import CardFacts, HAND_LIMIT, LANE_CAPACITY  # noqa: E402
from match_session import SimulationSession  # noqa: E402
from scenario import build_state  # noqa: E402
from state import SLOT_MAX, SLOT_HARD_CAP, CP_PER_TURN_CAP  # noqa: E402
from triggers import RuleRegistry  # noqa: E402

ARTIFACT = ROOT / "artifacts" / "sim" / "full-pool-20261016" / "unresolved-resolution-370.json"


class UnresolvedResolutionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.payload = json.loads(ARTIFACT.read_text(encoding="utf-8"))

    def test_no_unknown_left(self):
        self.assertEqual(self.payload["counts"]["unknown_open"], 0)
        self.assertEqual(self.payload["counts"]["total"], 13)
        verdicts = {row["id"]: row["verdict"] for row in self.payload["resolutions"]}
        self.assertEqual(verdicts["U012"], "resolved_official_caps")
        self.assertEqual(verdicts["U013"], "cancelled_scope")
        self.assertNotIn("unknown_open", verdicts.values())

    def test_caps_are_official_sourced(self):
        for value in (HAND_LIMIT, SLOT_MAX, SLOT_HARD_CAP, CP_PER_TURN_CAP):
            with self.subTest(hint=getattr(value, "basis", str(value))):
                self.assertIn("官方", value.source)
        self.assertEqual(HAND_LIMIT.value, 9)
        self.assertEqual(SLOT_MAX.value, 12)
        self.assertEqual(SLOT_HARD_CAP.value, 24)
        self.assertEqual(CP_PER_TURN_CAP.value, 12)
        self.assertEqual(LANE_CAPACITY, {"support": 4, "frontline": 5})

    def test_hand_overflow_burns(self):
        sim = SimulationSession({"active": "self",
                                 "self": {"hand": ["101_infantry_regiment"] * 9,
                                          "deck": ["102nd_rifles"] * 2},
                                 "opp": {"deck": ["102nd_rifles"] * 2}}, facts=self.facts)
        actions = Actions(sim.gs, RuleRegistry().as_actions_rules())
        draw = sim.deck.draw("self", 2, actions)
        self.assertEqual(draw["overflow"], 2)
        self.assertEqual(len(sim.gs.players["self"].hand), 9)
        self.assertTrue(any(row[0] == "draw_overflow_discard" for row in sim.gs.log))

    def test_lane_capacity_refuses(self):
        gs = build_state(self.facts, {"self": {"hand": ["101_infantry_regiment"],
                                               "support": ["101_infantry_regiment"] * 4,
                                               "deck": ["102nd_rifles"] * 3}, "opp": {}})
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        result = actions.deploy("self", gs.players["self"].hand[0])
        self.assertFalse(result.get("ok"))
        self.assertEqual(len(gs.players["self"].units_on_board()), 4)

    def test_hq_has_no_artificial_cap(self):
        gs = build_state(self.facts, {"self": {"hand": ["101_infantry_regiment"], "deck": []},
                                      "opp": {}})
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        plan = effect_lang.compile_effect("使友方总部获得 +5 防御力。", "order")
        result = plan["run"](actions, "self")
        self.assertTrue(result.get("ok", True))
        self.assertEqual(gs.players["self"].hq, 25, "HQ 治疗/加防不受人工上限截断")

    def test_endgame_only_hq_and_no_turn_cap(self):
        sim = SimulationSession({"active": "self",
                                 "self": {"hq": 20, "deck": ["102nd_rifles"] * 2},
                                 "opp": {"hq": 20, "deck": ["102nd_rifles"] * 2}},
                                facts=self.facts)
        for _ in range(6):
            self.assertIsNone(sim.outcome())
            self.assertTrue(sim.execute("self", {"kind": "end_turn"})["ok"])
            self.assertTrue(sim.execute("opp", {"kind": "end_turn"})["ok"])
        self.assertIsNone(sim.outcome(), "HQ 未归零时没有人工回合上限终局")
        sim.gs.players["self"].hq = 0
        self.assertEqual(sim.outcome()["reason"], "hq_defeated")


if __name__ == "__main__":
    unittest.main(verbosity=2)
