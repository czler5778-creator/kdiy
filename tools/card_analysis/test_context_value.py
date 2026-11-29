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

    def test_invalid_scenario_refuses_instead_of_zero(self):
        result = context_value.event_value("bpf", 0, records=self.records,
                                           generated=self.generated,
                                           scenario={"trigger_probability": 1})
        self.assertIsNone(result["value"])
        self.assertEqual(result["unpriced_reason"], "scenario_incomplete")


if __name__ == "__main__":
    unittest.main()
