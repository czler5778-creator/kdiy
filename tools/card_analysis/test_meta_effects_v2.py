"""Semantic classification checks for the staged v2 meta-effect contract."""

import unittest

from . import ability_model, audit_meta, meta_effects


class MetaEffectV2Test(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        db_path = sorted(ability_model.ROOT.glob(ability_model.DB_GLOB))[0]
        cls.cards = {card["id"]: card for card in ability_model.load_cards(db_path)}
        cls.templates = ability_model.load_templates()

    def effect(self, card_id, template_name):
        template = next(item for item in self.templates[card_id]["templates"]
                        if item["name"] == template_name)
        return meta_effects.meta_from_template_v2(template, self.cards[card_id])

    def test_every_current_template_has_v2_classification(self):
        kinds = set()
        for card_id, facts in self.templates.items():
            card = self.cards[card_id]
            for template in facts.get("templates") or []:
                effect = meta_effects.meta_from_template_v2(template, card)
                self.assertEqual(effect["schema"], "kdiy.meta-effect/2")
                self.assertTrue(effect["verb"])
                kinds.add(effect["classification_source"])
        self.assertNotIn("unknown", kinds)
        self.assertIn("fallback", kinds)  # Still needs semantic review.

    def test_keyword_condition_is_a_false_positive_template(self):
        for card_id in ("1st_airborne", "2e_brigade"):
            with self.subTest(card_id=card_id):
                effect = self.effect(card_id, "grant_keyword")
                self.assertEqual(effect["verb"], "false_positive_template")
                self.assertEqual(effect["quantity"], 0)
                self.assertEqual(effect["points"], None)

    def test_retired_false_bridge_is_accounted_for_without_pricing(self):
        report = audit_meta.audit()
        self.assertEqual(report["baseline_templates_total"], 471)
        self.assertEqual(report["templates_total"], 471)
        self.assertEqual(report["post_baseline_templates"], ["turn_start_group_buff_non_french"])
        self.assertEqual(report["baseline_templates_accounted"], 471)
        self.assertIn("static_edge_hand_grant_bridge", report["retired_baseline_templates"])
        self.assertEqual(report["retired_template_still_active"], [])
        self.assertEqual(report["l1_compiler_drift_count"], 0)

    def test_turn_start_buff_and_static_group_auras_have_distinct_timings(self):
        triggered = self.effect("2e_rmt", "turn_start_group_buff_non_french")
        self.assertEqual((triggered["timing"], triggered["condition"], triggered["duration"]),
                         ("own_turn_start", "source_in_play", "match"))
        self.assertEqual([part["verb"] for part in triggered["components"]],
                         ["buff_attack", "buff_defense"])
        self.assertIsNone(triggered["quantity"])
        for card_id in ("214th_amur", "panzer_iiif", "royal_west_kents",
                        "type_4_chito", "yak_9_pl", "909th_roslavl"):
            with self.subTest(card_id=card_id):
                aura = self.effect(card_id, "group_aura_modifier")
                self.assertEqual(aura["timing"], "continuous")
                self.assertEqual(aura["condition"], "source_in_play")
                self.assertTrue(aura["components"])
                self.assertIsNone(aura["quantity"])
                self.assertIsNone(aura["points"])
        self.assertEqual(self.effect("214th_amur", "group_aura_modifier")
                         ["components"][1]["sign"], -1)

    def test_compound_preserves_clause_order_without_fake_price(self):
        effect = self.effect("retribution_i", "retribution_compound")
        self.assertEqual([part["verb"] for part in effect["components"]],
                         ["damage", "draw", "gain_cp_slot", "buff"])
        self.assertIsNone(effect["points"])
        self.assertEqual(effect["pricing_source"], "unpriced")

    def test_named_quantity_uses_card_instance(self):
        self.assertEqual(self.effect("air_strips", "named_to_deck_top")["quantity"], 1)
        self.assertEqual(self.effect("imperial_weapon_no_2", "named_to_deck_top")["quantity"], 4)

    def test_dynamic_quantity_is_not_invented(self):
        effect = self.effect("air_escort", "trigger_all_nontargeted_deploys")
        self.assertIsNone(effect["quantity"])
        self.assertIn("uncertainty_reason", effect)

    def test_legacy_implicit_one_is_not_carried_forward(self):
        effect = self.effect("123s", "123s_compile")
        self.assertIsNone(effect["quantity"])
        self.assertEqual(effect["quantity_source"], "unknown")

    def test_cp_slot_is_not_misclassified_as_current_cp(self):
        effect = self.effect("14th_brigade_nz", "deploy_leftmost_extra_cp_slot")
        self.assertEqual(effect["verb"], "gain_cp_slot")
        self.assertEqual(effect["condition"], "leftmost_hand")

    def test_card_cost_and_action_cost_are_distinct(self):
        card_cost = self.effect("185th_folgore", "cost_delta")
        action_cost = self.effect("104_panzergrenadier", "action_cost_delta")
        self.assertEqual((card_cost["verb"], card_cost["quantity"], card_cost["sign"]),
                         ("card_cost_delta", 1.0, 1))
        self.assertEqual((action_cost["verb"], action_cost["quantity"], action_cost["sign"]),
                         ("action_cost_delta", 1.0, -1))
        self.assertEqual(card_cost["unit"], "cp")
        self.assertEqual(action_cost["unit"], "cp")
        self.assertIsNone(action_cost["points"])

    def test_common_mechanisms_are_not_coarse_fallback_verbs(self):
        cases = (
            ("40_panzergrenadier", "bounce_to_hand", "return_to_hand"),
            ("close_call", "counter", "counter_action"),
            ("15th_motor_rifles", "immunity", "grant_immunity"),
            ("a_few_good_men", "develop_filtered", "develop_card"),
            ("6_pounder", "double_damage_vs_type", "damage_multiplier"),
            ("b24j", "inhibit_unit", "inhibit"),
        )
        for card_id, template_name, verb in cases:
            with self.subTest(card_id=card_id):
                effect = self.effect(card_id, template_name)
                self.assertEqual(effect["verb"], verb)
                self.assertIsNone(effect["points"])

    def test_aoe_damage_keeps_template_quantity(self):
        effect = self.effect("desperate_measures", "aoe_damage_all")
        self.assertEqual(effect["quantity"], 2.0)
        self.assertEqual(effect["quantity_source"], "template_value")

    def test_aura_control_and_pincer_wrapper_remain_distinct(self):
        aura = self.effect("1st_london_brigade", "static_stat_aura")
        control = self.effect("confusion", "control_unit")
        pincer = self.effect("101_infantry_regiment", "pincer_ability_marker")
        self.assertEqual((aura["verb"], aura["quantity"], aura["timing"]),
                         ("buff_attack", 2.0, "continuous"))
        self.assertEqual((control["verb"], control["quantity"]), ("take_control", 1))
        self.assertEqual((pincer["verb"], pincer["condition"]),
                         ("conditional_wrapper", "pincer_active"))
        self.assertIsNone(pincer["points"])

    def test_promotion_observer_does_not_claim_to_promote(self):
        observer = self.effect("heinkel_he_59", "promote")
        promoted = self.effect("102_grenadier", "promote")
        self.assertEqual(observer["verb"], "observe_promotion")
        self.assertEqual(observer["timing"], "on_friendly_promotion")
        self.assertEqual(promoted["verb"], "promote")
        self.assertEqual(self.effect("battle_valor", "promote")["target"], "chosen_unit")
        self.assertEqual(self.effect("266th_guard_rifles_vet", "promote")["target"],
                         "deployed_friendly_unit")
        self.assertEqual(self.effect("179th_tomahawks", "promote")["target"],
                         "generated_copy")

    def test_temporary_attack_restriction_keeps_its_window(self):
        temporary = self.effect("fw_200_condor", "cannot_attack_hq")
        standing = self.effect("28cm_coastal_howitzer", "cannot_attack_hq")
        self.assertEqual((temporary["timing"], temporary["duration"]),
                         ("deploy", "until_turn_end"))
        self.assertEqual(standing["duration"], "while_in_play")

    def test_review_hash_mismatch_never_counts_as_verified(self):
        hashes = {"a": "current"}
        base = {"decision": "verified", "sha256": "current",
                "reviewer": "reviewer", "evidence": "source:test"}
        self.assertEqual(audit_meta.verified_review_names(hashes, {"a": base}), {"a"})
        self.assertEqual(audit_meta.verified_review_names(
            hashes, {"a": {**base, "sha256": "old"}}), set())
        self.assertEqual(audit_meta.verified_review_names(
            hashes, {"a": {**base, "evidence": ""}}), set())

    def test_static_passthrough_does_not_price_unrelated_rules_as_buff(self):
        expected = {
            "60th_cavalry_regiment": "limit_orders_per_turn",
            "a6m221_zero": "first_card_cost_multiplier",
            "big_red_one": "set_card_cost",
            "finnish_boys": "protect_from_discard",
            "kagoshima_regiment": "block_hq_defense_gain",
            "m26_pershing": "hq_defense_floor",
            "no_3_commando": "restrict_attack",
            "pzl_p_11": "card_cost_delta",
            "stug_iiig": "ignore_heavy_armor",
            "t3485_1945": "compound",
            "tottori_regiment": "block_repair",
        }
        for card_id, verb in expected.items():
            with self.subTest(card_id=card_id):
                effect = self.effect(card_id, "static_rule_passthrough")
                self.assertEqual(effect["verb"], verb)
                self.assertEqual(effect["pricing_source"], "unpriced")
                self.assertEqual(effect["review_status"], "candidate")
        self.assertEqual(len(self.effect("t3485_1945", "static_rule_passthrough")["components"]), 2)

    def test_retreat_is_not_discard_or_unconditional_hand_bounce(self):
        for cid in ("panzer_iv_f2", "pursuit", "u16", "zamo_uprising"):
            with self.subTest(card_id=cid):
                effect = self.effect(cid, "retreat_one")
                self.assertEqual((effect["verb"], effect["quantity"], effect["target"]),
                                 ("retreat", 1, "chosen_unit"))
                self.assertEqual(effect["timing"], "deploy" if cid == "panzer_iv_f2" else "play")
                self.assertIsNone(effect["points"])

    def test_adjacent_attack_aura_keeps_filter_and_quantity(self):
        cases = {"10th_engineers_battalion": (2, "adjacent_friendly_land_units"),
                 "31e_algriens": (2, "adjacent_friendly_non_french_units"),
                 "sd_kfz_222": (1, "adjacent_friendly_land_units")}
        for cid, expected in cases.items():
            with self.subTest(card_id=cid):
                effect = self.effect(cid, "adjacent_filter_attack_aura")
                self.assertEqual((effect["verb"], effect["quantity"], effect["target"]),
                                 ("buff_attack", *expected))
                self.assertEqual(effect["condition"], "same_lane_adjacent")

    def test_conditional_damage_multiplier_keeps_condition(self):
        conditions = {"22nd_marines_vet": "top_deck_card_is_naval",
                      "238th_regiment": "own_cp_slots_at_most_3",
                      "blenheim_mk_i": "enemy_frontline_empty"}
        for cid, condition in conditions.items():
            with self.subTest(card_id=cid):
                effect = self.effect(cid, "double_damage_conditional")
                self.assertEqual((effect["verb"], effect["quantity"], effect["unit"]),
                                 ("damage_multiplier", 2, "multiplier"))
                self.assertEqual(effect["condition"], condition)
                self.assertEqual(effect["timing"], "combat")
                self.assertIsNone(effect["points"])
                if cid != "22nd_marines_vet":
                    self.assertEqual(effect["confidence"], "low")
                    self.assertIn("uncertainty_reason", effect)

    def test_dispatch_markers_are_not_generic_buffs(self):
        cases = {
            "114th_infantry_regiment": ("trigger_multiplier", 2, "friendly_deathrattle"),
            "b26_marauder": ("trigger_multiplier", 2, "friendly_nontargeted_deploy"),
            "petlyakov_pe2ft": ("suppress_trigger", 1, "both_players_deploy"),
        }
        for cid, expected in cases.items():
            with self.subTest(card_id=cid):
                effect = self.effect(cid, "dispatch_marker")
                self.assertEqual((effect["verb"], effect["quantity"], effect["target"]),
                                 expected)
                self.assertEqual(effect["duration"], "while_in_play")
                self.assertIsNone(effect["points"])

    def test_live_v0_pricing_still_unchanged(self):
        card = self.cards["retribution_i"]
        template = self.templates["retribution_i"]["templates"][0]
        self.assertIsNone(meta_effects.meta_from_template(template, card))


if __name__ == "__main__":
    unittest.main()
