import unittest

from tools.card_analysis import derivative_value, weather_eval


def scenario(values, **overrides):
    row = {"utilities": values, "cp_shadow_price": 0,
           "trigger_probability": 1, "space_probability": 1,
           "delivery_probability": 1, "use_probability": 1,
           "expected_trigger_count": 1, "hand_space_cost": 0}
    row.update(overrides)
    return row


class DerivativeValueTests(unittest.TestCase):
    def test_named_choice_and_random_pool_are_distinct(self):
        base = {"kind": "develop_named_pool", "resolution": "named_pool",
                "candidate_ids": ["a", "b", "c", "d"], "destination": "hand",
                "quantity": 1}
        utility = {"a": 1, "b": 2, "c": 3, "d": 4}
        prices = dict.fromkeys(utility, 0)
        choice = derivative_value.evaluate_event(
            {**base, "selection": "show_up_to_three_then_choose_one"},
            scenario(utility), prices)
        random = derivative_value.evaluate_event(
            {**base, "selection": "random_one"}, scenario(utility), prices)
        self.assertEqual(choice["expected_contribution"], 3.75)
        self.assertEqual(random["expected_contribution"], 2.5)
        self.assertFalse(choice["included_in_card_total"])

    def test_use_cost_and_hand_space_have_separate_probabilities(self):
        event = {"kind": "add_named", "resolution": "unique",
                 "candidate_ids": ["a"], "destination": "hand",
                 "selection": "named", "quantity": 1}
        result = derivative_value.evaluate_event(event, scenario(
            {"a": 10}, cp_shadow_price=1, use_probability=0.5,
            hand_space_cost=1), {"a": 2})
        self.assertEqual(result["expected_per_output"], 8)
        self.assertEqual(result["hand_space_penalty"], 1)
        self.assertEqual(result["expected_contribution"], 3)

    def test_forced_board_output_can_have_negative_value(self):
        event = {"kind": "add_named", "resolution": "unique",
                 "candidate_ids": ["a"], "destination": "board",
                 "selection": "named", "quantity": 2}
        value = derivative_value.evaluate_event(event, scenario({"a": -2}), {})
        self.assertEqual(value["expected_contribution"], -4)

    def test_transform_subtracts_replaced_unit(self):
        event = {"kind": "transform", "resolution": "unique",
                 "candidate_ids": ["a"], "destination": "board",
                 "selection": "named", "quantity": 1}
        with self.assertRaises(KeyError):
            derivative_value.evaluate_event(event, scenario({"a": 5}), {})
        result = derivative_value.evaluate_event(
            event, scenario({"a": 5}, replaced_utility=7), {})
        self.assertEqual(result["expected_contribution"], -2)

    def test_shuffle_requires_draw_probability(self):
        event = {"kind": "shuffle_or_add_deck", "resolution": "unique",
                 "candidate_ids": ["a"], "destination": "deck",
                 "selection": "named", "quantity": 1}
        with self.assertRaises(KeyError):
            derivative_value.evaluate_event(event, scenario({"a": 8}), {"a": 2})
        result = derivative_value.evaluate_event(
            event, scenario({"a": 8}, draw_probability=0.25), {"a": 2})
        self.assertEqual(result["expected_contribution"], 2)

    def test_unresolved_state_or_missing_utility_fails_closed(self):
        event = {"kind": "develop_catalog", "resolution": "state_required",
                 "candidate_ids": ["a"], "destination": "hand",
                 "selection": "random_one", "quantity": 1}
        with self.assertRaisesRegex(ValueError, "unresolved"):
            derivative_value.evaluate_event(event, scenario({"a": 1}), {"a": 0})
        event["resolution"] = "catalog_filter"
        with self.assertRaisesRegex(ValueError, "missing utilities"):
            derivative_value.evaluate_event(event, scenario({}), {"a": 0})

    def test_forecast_uses_same_entrypoint_and_exact_tier_enumeration(self):
        event = {"kind": "forecast", "resolution": "direction_and_random_tier_pool"}
        variants = weather_eval.catalogue()["variants"]
        utilities = {row["id"]: 10 if row["tier"] == 2 else 0
                     for row in variants if row["direction"] == "mist"}
        params = scenario(utilities, direction="mist", cp_shadow_price=1,
                          weather_cost_discount=0)
        result = derivative_value.evaluate_event(event, params, {})
        self.assertEqual(result["selection_detail"]["outcomes"], 27)
        self.assertEqual(result["expected_contribution"], 8)


if __name__ == "__main__":
    unittest.main()
