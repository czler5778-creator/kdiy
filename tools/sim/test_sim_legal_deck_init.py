"""W-19 合法 39 张卡组初始化回归。

断言：
  ① 生成的卡组通过 deck_rules 官方校验器（同一规则配置）；
  ② 尺寸 39、主国/盟国、稀有度副本上限、盟国 ≤12 且无盟国精英（抽查）；
  ③ 同种子确定性（两次生成逐字节相同）；
  ④ 可直接初始化对局（scenario.build_state 的 deck 为 39 张，抽牌后减少）；
  ⑤ 非法输入被拒（38/40 张、盟国=主国、超稀有度副本）。
"""
import json
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "sim"))
sys.path.insert(0, str(ROOT / "tools" / "deck_rules"))

import deckbuilder  # noqa: E402
import validator  # noqa: E402
from facts import CardFacts  # noqa: E402
from scenario import build_state  # noqa: E402


class LegalDeckInitTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.profile = deckbuilder.load_profile()
        cls.rules = cls.profile["rules"]
        cls.payload = deckbuilder.build_deck("Germany", ally=None, seed=7)
        cls.facts = CardFacts()

    def test_generated_deck_is_officially_valid(self):
        result = validator.validate(self.payload, self.profile)
        self.assertTrue(result["valid"], json.dumps(result["issues"], ensure_ascii=False))
        self.assertEqual(result["status"], "valid")

    def test_deck_size_nation_and_copies(self):
        ids = deckbuilder.deck_ids(self.payload)
        self.assertEqual(len(ids), self.rules["non_hq_count"], "必须 39 张非总部卡")
        cards = self.profile["cards"]
        limits = self.rules["copy_limits"]
        from collections import Counter
        counts = Counter(ids)
        for cid, n in counts.items():
            row = cards[cid]
            self.assertEqual(row["faction"], "Germany", "无盟国时全部为本国卡")
            self.assertLessEqual(n, limits[row["rarity"]], "%s 超副本上限" % cid)
        self.assertEqual(self.payload["deck"]["hq"], self.profile["nations"]["Germany"]["hq"])

    def test_ally_constraints_when_ally_given(self):
        payload = deckbuilder.build_deck("Germany", ally="Italy", seed=3)
        result = validator.validate(payload, self.profile)
        self.assertTrue(result["valid"], json.dumps(result["issues"], ensure_ascii=False))
        cards = self.profile["cards"]
        ally_ids = [cid for cid in deckbuilder.deck_ids(payload)
                    if cards[cid]["faction"] == "Italy"]
        self.assertLessEqual(len(ally_ids), self.rules["ally_max"], "盟国卡 ≤12")
        self.assertFalse(any(cards[cid]["rarity"] == "Elite" for cid in ally_ids),
                         "盟国不得含精英")

    def test_seed_determinism(self):
        again = deckbuilder.build_deck("Germany", ally=None, seed=7)
        self.assertEqual(again, self.payload, "同种子必须逐字节相同")

    def test_deck_initializes_a_match(self):
        from actions import Actions
        from triggers import RuleRegistry
        opp = deckbuilder.build_deck("Soviet", ally=None, seed=11)
        players = deckbuilder.scenario_players(self.payload, opp)
        gs = build_state(self.facts, {"self": dict(players["self"], cp=6, slots=5, hand=[]),
                                      "opp": dict(players["opp"], cp=6, slots=5)})
        self.assertEqual(len(gs.players["self"].deck), 39, "初始牌库 39 张")
        self.assertEqual(len(gs.players["opp"].deck), 39)
        self.assertEqual(gs.players["self"].hq, 20, "总部 HP 默认 20")
        self.assertEqual(self.payload["deck"]["hq"],
                         self.profile["nations"]["Germany"]["hq"])
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        drawn = actions.deck.draw("self", 5, actions)
        self.assertEqual(len(drawn["drawn"]), 5, "可正常抽起手牌")
        self.assertEqual(len(gs.players["self"].deck), 34, "抽 5 张后牌库 34 张")

    def test_illegal_inputs_are_refused(self):
        bad = json.loads(json.dumps(self.payload))
        bad["deck"]["cards"][0]["count"] += 1  # 40 张
        self.assertFalse(validator.validate(bad, self.profile)["valid"], "40 张必须拒绝")
        short = json.loads(json.dumps(self.payload))
        short["deck"]["cards"] = short["deck"]["cards"][:-1]
        total = sum(e["count"] for e in short["deck"]["cards"])
        if total != 39:
            self.assertFalse(validator.validate(short, self.profile)["valid"])
        with self.assertRaises(ValueError):
            deckbuilder.build_deck("Germany", ally="Germany", seed=1)
        # 超稀有度副本：Elite 2 张（总数仍 39）
        elite = next(cid for cid, row in self.profile["cards"].items()
                     if row["collectible"] and row["faction"] == "Germany"
                     and row["rarity"] == "Elite" and not row["reserved"])
        payload = json.loads(json.dumps(self.payload))
        cards = [{"card_id": cid, "count": 1}
                 for cid in deckbuilder.deck_ids(self.payload)[:37]]
        cards.append({"card_id": elite, "count": 2})
        self.assertEqual(sum(e["count"] for e in cards), 39)
        payload["deck"]["cards"] = cards
        result = validator.validate(payload, self.profile)
        self.assertFalse(result["valid"], "精英 2 张必须被拒")
        self.assertTrue(any(i["code"] in ("COPY_LIMIT", "RARITY_COPY_LIMIT", "COPY_LIMIT_EXCEEDED")
                            for i in result["issues"]), result["issues"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
