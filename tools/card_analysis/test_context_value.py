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

    def test_weather_uses_same_context_path(self):
        weather = "wx_blue_sky_2b"
        base = context_value.card_value(weather, records=self.records,
                                        generated=self.generated)
        self.assertEqual(base["scope"], "theoretical_weather_utility")
        self.assertIsNotNone(base["value"])
        context = {"deck_counts": {"79th_infantry_regiment": 1},
                   "assumed_single_values": {weather: {"value": 3.0, "evidence": "test_scenario"}},
                   "edges": [{"id": "sun_79", "cards": [weather, "79th_infantry_regiment"],
                              "axis": "weather", "package": "sun", "weight": 2.0}]}
        value = context_value.card_value(weather, records=self.records,
                                         generated=self.generated, context=context)
        self.assertEqual(value["value"], 5.0)
        context["deck_counts"][weather] = 1
        self.assertEqual(context_value.marginal_edges("79th_infantry_regiment", context), 0)

    def test_symmetric_weather_refuses_without_both_sides_state(self):
        for weather in ("wx_blue_sky_2a", "wx_blue_sky_4a", "wx_gale_4a",
                        "wx_gale_6a", "wx_gale_6b", "wx_mist_6a", "wx_mist_6b"):
            with self.subTest(weather=weather):
                result = context_value.card_value(weather, records=self.records,
                                                   generated=self.generated)
                self.assertIsNone(result["value"])
                self.assertEqual(result["unpriced_reason"],
                                 "opposing_or_hand_state_required")
        unknown = context_value.weather_utility({
            "card_id": "synthetic", "effects": {"components": [{"kind": "new_effect"}]}})
        self.assertIsNone(unknown["value"])
        self.assertEqual(unknown["unpriced_reason"], "unsupported_weather_effect_kind")

    def test_theoretical_coverage_has_no_silent_null(self):
        result = context_value.coverage(records=self.records, generated=self.generated,
                                        theoretical=True)
        self.assertGreater(result["priced"], 100)
        self.assertEqual(sum(result["unpriced_reasons"].values()) + result["priced"], 248)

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
        self.assertNotIn("158_nachschub", [row["card_id"] for row in
                                          context["axes"]["ramp_high"]["direct_supply"]])
        self.assertIn("158_nachschub", [row["card_id"] for row in
                                       context["axes"]["ramp_high"]["command_points"]])
        self.assertIsNone(weather["value"])

    def test_forecast_uses_weather_candidates_when_scenario_supplies_utility(self):
        weather = {card_id: {"value": 10, "evidence": "synthetic_test_only"}
                   for card_id, card in self.generated.items()
                   if card["source"]["kind"] == "weather_variant"}
        context = {"assumed_single_values": weather}
        scenario = {"trigger_probability": 1, "space_probability": 1,
                    "delivery_probability": 1, "use_probability": 1,
                    "expected_trigger_count": 1, "hand_space_cost": 0,
                    "cp_shadow_price": 1, "direction": "mist",
                    "weather_cost_discount": 0}
        result = context_value.source_value("raaf_walrus", records=self.records,
                                            generated=self.generated,
                                            scenarios={0: scenario}, context=context)
        self.assertEqual(result["events"][0]["scenario"]["selection_detail"]["outcomes"], 27)
        self.assertEqual(result["derivative_contribution"], 8)
        self.assertEqual(result["combined_value"], 14.1)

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

    def test_nested_generated_card_is_valued_once_and_cycle_refuses(self):
        scenario = {"trigger_probability": 1, "space_probability": 1,
                    "delivery_probability": 1, "use_probability": 1,
                    "expected_trigger_count": 1, "hand_space_cost": 0,
                    "cp_shadow_price": 1}
        context = {"event_scenarios": {"hms_hermes": {0: scenario}}}
        value = context_value.card_value("hms_hermes", records=self.records,
                                          generated=self.generated, context=context)
        self.assertEqual(value["scope"], "nested_derivative_scenario")
        self.assertEqual(value["value"], 3.6)
        loop = {"id": "loop", "total_points": 5, "effect_points": 1,
                "effects_detail": [{"class": "summon", "template": "copy_self",
                                    "points": 1}],
                "derivatives": {"events": [{"kind": "copy_self", "resolution": "self_copy",
                                            "candidate_ids": ["loop"], "destination": "board",
                                            "selection": "same_card", "quantity": 1}]}}
        generated = {"loop": {"source": {"path": "test", "kind": "official_card"}}}
        refusal = context_value.card_value("loop", records={"loop": loop},
                                            generated=generated,
                                            context={"event_scenarios": {"loop": {0: scenario}}})
        self.assertIsNone(refusal["value"])
        self.assertEqual(refusal["unpriced_reason"], "recursive_derivative_prior")


if __name__ == "__main__":
    unittest.main()
