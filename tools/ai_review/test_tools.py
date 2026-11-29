import unittest

from tools.ai_review import registry, schema

SAMPLE = "%%38|5ChHjQp2s0zjzq;5Z6wpetFzw;5Bp1p6pczpzs;zi"


class ToolsTest(unittest.TestCase):
    def test_whitelist_and_card(self):
        denied = registry.call("shell", {"cmd": "dir"})
        self.assertFalse(denied["ok"])
        self.assertEqual(denied["error"]["code"], "TOOL_DENIED")
        card = registry.call("get_card", {"card_id": "bpf"})
        self.assertTrue(card["ok"])
        self.assertEqual(card["data"]["card_id"], "bpf")
        self.assertIn("text", card["data"])
        reviewed = registry.call("review_card", {"card_id": "bpf"})
        self.assertTrue(reviewed["ok"])
        events = reviewed["data"]["derivative_context"]["events"]
        self.assertEqual(len(events), 2)
        self.assertTrue(all(event["value"] is not None or event["unpriced_reason"]
                            for event in events))

    def test_search_and_effect(self):
        result = registry.call("search_cards", {"query": "太平洋", "limit": 5})
        self.assertTrue(result["ok"])
        self.assertGreaterEqual(result["data"]["count"], 1)
        ast = registry.call("get_effect_ast", {"card_id": "bpf"})
        self.assertTrue(ast["ok"])
        self.assertTrue(ast["data"]["functions"])

    def test_deck_tools(self):
        review = registry.call("review_deck", {"code": SAMPLE, "goal": "控制慢速"})
        self.assertTrue(review["ok"])
        self.assertIn("grade", review["data"])
        self.assertEqual(review["data"]["context_state"]["schema"],
                         "kdiy.deck-context/1")
        signals = registry.call("get_deck_signals", {"code": SAMPLE})
        self.assertTrue(signals["ok"])
        valid = registry.call("validate_deck", {"code": SAMPLE})
        self.assertTrue(valid["ok"])
        self.assertTrue(valid["data"]["valid"])
        weather_deck = "%%1a|3N4zDJeYgUiaoKq8q9qfu0vgwFxr;3f3XvhwJwMyczx;yd;tsy9"
        weather = registry.call("review_deck", {"code": weather_deck, "goal": "控制慢速"})
        self.assertTrue(weather["ok"])
        raaf = [card for card in weather["data"]["cards"]
                if card["card_id"] == "raaf_walrus"][0]
        self.assertIsNone(raaf["derivative_value"])
        self.assertEqual(raaf["derivative_unpriced_reason"], "event_unpriced")
        self.assertEqual(raaf["derivative_events"], 1)
        elite = [card for card in weather["data"]["cards"]
                 if card["card_id"] == "158_nachschub"][0]
        self.assertEqual(elite["copy_limit"], 1)
        limited = [card for card in weather["data"]["cards"]
                   if card["card_id"] == "nzans"][0]
        self.assertEqual(limited["copy_limit"], 3)
        derivative = weather["data"]["derivative_summary"]
        self.assertEqual(derivative["cards_with_events"],
                         derivative["priced_cards"] + derivative["partial_cards"]
                         + derivative["unpriced_cards"])
        self.assertGreaterEqual(derivative["unpriced_cards"], 2)

    def test_optimizer_returns_valid_candidates(self):
        result = registry.call("optimize_deck", {"code": SAMPLE, "max_changes": 1})
        self.assertTrue(result["ok"])
        self.assertGreaterEqual(len(result["data"]["suggestions"]), 1)
        for item in result["data"]["suggestions"]:
            self.assertTrue(item["validation"]["valid"])

    def test_schema(self):
        final = {
            "schema": "kdiy.ai-review/1", "status": "ok",
            "verdict": "结构可用", "summary": "有证据的总结。", "confidence": "low",
            "evidence": [{"kind": "card", "card_id": "bpf"}, {"kind": "tool", "tool": "review_deck"}],
            "proposed_changes": [],
            "prior_audit": [],
        }
        self.assertTrue(schema.validate_final(final)[0])
        bad = dict(final)
        bad["confidence"] = "certain"
        self.assertFalse(schema.validate_final(bad)[0])


if __name__ == "__main__":
    unittest.main()
