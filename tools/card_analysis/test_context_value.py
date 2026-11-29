"""G2–G4 contract tests for read-only contextual valuation."""
import unittest

from tools.card_analysis import context_value


class ContextValueTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.records, cls.generated = context_value.load()

    def test_all_events_have_explicit_status(self):
        result = context_value.coverage(records=self.records, generated=self.generated)
        self.assertEqual((result["source_cards"], result["events"]), (216, 248))
        self.assertEqual(sum(result["unpriced_reasons"].values()) + result["priced"], 248)

    def test_same_card_path_for_official_derivative(self):
        result = context_value.card_value("blast", records=self.records,
                                          generated=self.generated)
        self.assertEqual(result["source"], "platform/local/card-occupancy-v0.json")
        self.assertIsNotNone(result["value"])

    def test_weather_needs_evidence_and_uses_same_context_path(self):
        weather = "wx_blue_sky_2a"
        unknown = context_value.card_value(weather, records=self.records,
                                            generated=self.generated)
        self.assertEqual(unknown["unpriced_reason"], "effect_model_missing")
        context = {"deck_counts": {"79th_infantry_regiment": 1},
                   "assumed_single_values": {weather: {"value": 3.0, "evidence": "test_scenario"}},
                   "edges": [{"id": "sun_79", "cards": [weather, "79th_infantry_regiment"],
                              "axis": "weather", "package": "sun", "weight": 2.0}]}
        value = context_value.card_value(weather, records=self.records,
                                          generated=self.generated, context=context)
        self.assertEqual(value["value"], 5.0)
        context["deck_counts"][weather] = 1
        self.assertEqual(context_value.marginal_edges("79th_infantry_regiment", context), 0)

    def test_deck_context_keeps_generated_and_payoff_separate(self):
        cards = [{"card_id": "raaf_walrus", "count": 2},
                 {"card_id": "task_force_44", "count": 4},
                 {"card_id": "79th_infantry_regiment", "count": 1},
                 {"card_id": "158_nachschub", "count": 1}]
        context = context_value.deck_context(cards, records=self.records,
                                             generated=self.generated)
        weather = context["axes"]["weather"]
        self.assertEqual(sum(row["count"] for row in weather["derivative_sources"]), 6)
        self.assertEqual(len(weather["generated_candidate_ids"]), 27)
        self.assertEqual(weather["payoffs"][0]["card_id"],
                         "79th_infantry_regiment")
        self.assertIn("158_nachschub", [row["card_id"] for row in
                                       context["axes"]["ramp_high"]["direct_supply"]])
        self.assertIsNone(weather["value"])

    def test_bpf_priced_event_credited_once_without_legacy_double_count(self):
        scenario = {"trigger_probability": 1, "space_probability": 1,
                    "delivery_probability": 1, "use_probability": 1,
                    "expected_trigger_count": 1, "hand_space_cost": 0,
                    "cp_shadow_price": 1}
        result = context_value.source_value("bpf", records=self.records,
                                            generated=self.generated,
                                            scenarios={0: scenario})
        self.assertEqual(result["priced_events"], 1)
        self.assertIsNotNone(result["derivative_contribution"])
        self.assertIsNone(result["combined_value"])
        self.assertFalse(result["occupancy_modified"])

        complete = context_value.source_value("102nd_rifles_vet", records=self.records,
                                               generated=self.generated,
                                               scenarios={0: scenario})
        self.assertEqual(complete["generation_prior_removed"], 1.5)
        self.assertEqual(complete["combined_value"], 14.6)
        self.assertEqual(complete["combined_value"],
                         complete["legacy_included_points"] - 1.5
                         + complete["derivative_contribution"])

    def test_invalid_scenario_refuses_instead_of_zero(self):
        result = context_value.event_value("bpf", 0, records=self.records,
                                           generated=self.generated,
                                           scenario={"trigger_probability": 1})
        self.assertIsNone(result["value"])
        self.assertEqual(result["unpriced_reason"], "scenario_incomplete")

    def test_named_rule_uses_resolved_identity(self):
        scenario = {"trigger_probability": 1, "space_probability": 1,
                    "delivery_probability": 1, "use_probability": 1,
                    "expected_trigger_count": 1, "hand_space_cost": 0,
                    "cp_shadow_price": 1}
        row = context_value.event_value("38th_guard_rifles", 0,
                                        records=self.records, generated=self.generated,
                                        scenario=scenario)
        self.assertNotEqual(row.get("detail"), "unsupported selection: named")
        self.assertEqual(row["candidate_ids"], ["t34_1942", "t34_1942_b"])


if __name__ == "__main__":
    unittest.main()
