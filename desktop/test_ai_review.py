import json
import tempfile
import unittest
from pathlib import Path

from desktop import ai_review

SAMPLE = "%%38|5ChHjQp2s0zjzq;5Z6wpetFzw;5Bp1p6pczpzs;zi"


class FakeChat:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def __call__(self, messages):
        self.calls.append(messages)
        return self.responses.pop(0)


def final_review():
    return {
        "schema": "kdiy.ai-review/1",
        "status": "ok",
        "verdict": "结构可用，但过牌偏薄",
        "summary": "卡组有明确主轴；证据显示过牌不足，建议补资源。",
        "dimensions": {"strategy": {"judgement": "主轴清晰", "confidence": "medium"}},
        "evidence": [
            {"kind": "card", "card_id": "bpf", "field": "text", "quote": "开发"},
            {"kind": "tool", "tool": "review_deck", "field": "summary", "quote": "39"},
        ],
        "disagreements": [{"with": "program_grade", "program": "A-", "ai": "B", "reason": "证据弱"}],
        "confidence": "low",
        "proposed_changes": [],
        "prior_audit": [{
            "card_id": "bpf", "status": "challenged",
            "base_prior": {"band": "略高", "confidence": "low"},
            "ai_reading": {"functions": ["develop"]},
            "evidence": [{"field": "text", "quote": "开发"}],
            "proposed_changes": [], "writeback": False, "confidence": "low",
        }],
        "unverified": ["天气包是否值得保留"],
    }


class AIReviewTest(unittest.TestCase):
    def test_prompt_requires_resource_and_matchup_context(self):
        self.assertEqual(ai_review.PROMPT_VERSION, "ai-review/25")
        self.assertIn("axis_weighted", ai_review.SYSTEM_PROMPT)
        self.assertIn("抽牌/回手回收", ai_review.SYSTEM_PROMPT)
        self.assertIn("不能称某个替换普遍更优", ai_review.SYSTEM_PROMPT)
        self.assertIn("owner_note 是所有者裁决", ai_review.SYSTEM_PROMPT)
        self.assertIn("unit_viability", ai_review.SYSTEM_PROMPT)
        self.assertIn("combo_context", ai_review.SYSTEM_PROMPT)
        self.assertIn("nation_context", ai_review.SYSTEM_PROMPT)
        self.assertIn("board_width", ai_review.SYSTEM_PROMPT)
        self.assertIn("weather.payoff", ai_review.SYSTEM_PROMPT)
        self.assertIn("PACKAGE_INCOMPLETE", ai_review.SYSTEM_PROMPT)
        self.assertIn("attack_delta", ai_review.SYSTEM_PROMPT)
        self.assertNotIn('"dimensions":{}', ai_review.SYSTEM_PROMPT)
        self.assertIn("不要输出 dimensions", ai_review.SYSTEM_PROMPT)

    def test_named_swap_candidates_enter_evidence_before_model(self):
        packet = ai_review._evidence_packet({
            "code": SAMPLE,
            "question": "为什么把暂避锋芒换成虎式坦克 H 型？",
        })
        names = {card["name"] for card in packet["mentioned_cards"]}
        self.assertIn("暂避锋芒", names)
        self.assertIn("虎式坦克 H 型", names)
        self.assertTrue(all(card["card_id"] for card in packet["mentioned_cards"]))
        self.assertTrue(any(card.get("owner_note", {}).get("verdict") == "not_qualified"
                            for card in packet["mentioned_cards"]))

    def test_owner_note_filters_tiger_h_as_slow_finisher(self):
        code = "%%1a|3N4zDJeYgUiaoKq8q9qfu0vgwFxr;3f3XvhwJwMyczx;yd;tsy9"
        review = final_review()
        review["proposed_changes"] = [{
            "remove": "tactical_retreat", "add": "tiger_ih", "reason": "慢速高费终结",
            "when": "慢速环境", "keep_when": "快攻压力大时保留", "validated": False,
        }]
        result = ai_review._guardrails(review, code, "standard", "控制慢速")
        self.assertEqual(result["proposed_changes"], [])
        self.assertTrue(any("不适合慢速大件" in item for item in result["unverified"]))

    def test_owner_note_is_exposed_on_get_card(self):
        from tools.ai_review import tools as ai_tools
        card = ai_tools.get_card("tiger_ih")["data"]
        self.assertEqual(card["owner_note"]["verdict"], "not_qualified")
        self.assertEqual(card["unit_viability"]["slow_deck_fit"], "not_qualified")

    def test_general_pure_stat_big_unit_is_filtered(self):
        code = "%%1a|3N4zDJeYgUiaoKq8q9qfu0vgwFxr;3f3XvhwJwMyczx;yd;tsy9"
        review = final_review()
        review["proposed_changes"] = [{
            "remove": "tactical_retreat", "add": "lancaster_mk_i", "reason": "慢速大件",
            "when": "慢速环境", "keep_when": "快攻压力大时保留", "validated": False,
        }]
        result = ai_review._guardrails(review, code, "standard", "控制慢速")
        self.assertEqual(result["proposed_changes"], [])
        self.assertTrue(any("纯身材" in item for item in result["unverified"]))

    def test_model_packet_is_valid_json_under_budget(self):
        code = "%%1a|3N4zDJeYgUiaoKq8q9qfu0vgwFxr;3f3XvhwJwMyczx;yd;tsy9"
        packet = ai_review._evidence_packet({"code": code})
        text = ai_review._evidence_text(packet)
        self.assertLessEqual(len(text), 24000)
        json.loads(text)
        compact = json.loads(text)
        cards = {row["card_id"]: row for row in
                 compact["review_deck"]["data"]["cards"]}
        self.assertEqual(cards["henschel_hs_129"]["roles"], ["pressure"])
        self.assertIn("对抗陆军", cards["henschel_hs_129"]["effect"])

    def test_review_deck_recognizes_slot_cards_as_ramp(self):
        code = "%%1a|3N4zDJeYgUiaoKq8q9qfu0vgwFxr;3f3XvhwJwMyczx;yd;tsy9"
        packet = ai_review._evidence_packet({"code": code})
        graph = {row["axis"]: row for row in
                 packet["review_deck"]["data"]["package_graph"]}
        ramp = graph["ramp_high"]
        self.assertEqual(ramp["status"], "完整")
        ids = {entry["card_id"] for entry in ramp["enablers"]}
        self.assertIn("nzans", ids)
        self.assertIn("the_anzac_spirit", ids)
        cards = {row["card_id"]: row["roles"] for row in
                 packet["review_deck"]["data"]["cards"]}
        self.assertIn("ramp", cards["nzans"])
        self.assertIn("ramp", cards["the_anzac_spirit"])
        self.assertNotIn("ramp", cards["158_nachschub"])
        hs = next(row for row in packet["review_deck"]["data"]["cards"]
                  if row["card_id"] == "henschel_hs_129")
        self.assertIn("pressure", hs["roles"])
        self.assertNotIn("buff", hs["roles"])
        self.assertIn("对抗陆军", hs["effect"])
        self.assertEqual(hs["meta_effects"][0]["source_template"], "attack_delta")
        he = next(row for row in packet["review_deck"]["data"]["cards"]
                  if row["card_id"] == "heinkel_he_115")
        self.assertIn("卡组顶 3 张", he["derivatives"][0]["text"])
        sal = next(row for row in packet["review_deck"]["data"]["cards"]
                   if row["card_id"] == "salamander")
        self.assertIn("mobility", sal["roles"])
        self.assertNotIn("removal", sal["roles"])
        self.assertEqual(sal["temporary_return"], "next_friendly_turn")
        self.assertTrue(sal["recurring_attack"])
        from tools.card_analysis import context_value, deck_review
        records, _ = context_value.load()
        spoil_profile = deck_review._role_profile(records["spoils_of_war"])
        self.assertIn("draw", spoil_profile)
        self.assertGreater(context_value.card_value(
            "reich_research", records=records, generated=_, theoretical=True)["value"], 10)
        reich_profile = deck_review._role_profile(records["reich_research"])
        self.assertIn("research", reich_profile)

    def test_swap_requires_an_alternative(self):
        code = "%%1a|3N4zDJeYgUiaoKq8q9qfu0vgwFxr;3f3XvhwJwMyczx;yd;tsy9"
        review = final_review()
        review["proposed_changes"] = [{
            "remove": "maus", "add": "crossfire", "reason": "test",
            "expected_effect": "test", "when": "宽场", "keep_when": "慢速",
            "validated": False,
        }]
        review["alternatives"] = []
        with self.assertRaises(ai_review.AIConfigError):
            ai_review._guardrails(review, code, "standard", "控制慢速",
                                  question="给我一个可执行换卡")

    def test_negated_resource_shortage_is_not_flagged(self):
        review = final_review()
        review["summary"] = "资源证据不支持笼统称资源薄；实际有 5 个跳费槽。"
        result = ai_review._guardrails(review, SAMPLE, "standard", "控制慢速")
        self.assertFalse(result.get("resource_claim_conflict"))

    def test_redundancy_context_prefers_cheap_removal(self):
        code = "%%36|5C5F636BhHjjqDrkvcwXx3znzv;2h2lE7zm;7etK;2p7ag3"
        packet = ai_review._evidence_packet({"code": code})
        redundancy = packet["redundancy_context"]
        self.assertGreaterEqual(redundancy["cheap_removal_copies"], 8)
        self.assertGreaterEqual(len(redundancy["high_cost_core_cards"]), 3)
        self.assertGreaterEqual(len(redundancy["air_unit_cards"]), 4)

    def test_derivative_draw_sources_are_exposed(self):
        code = "%%28|0d0m19DRgvhDoosQsRw2yEyJ;0leFjophqYs0tyw8;1V;u5yH"
        packet = ai_review._evidence_packet({"code": code})
        resource = packet["resource_context"]
        outputs = {row["output_card_id"] for row in resource["derivative_draw_sources"]}
        self.assertIn("plan", outputs)
        self.assertIn("convoy_hx_175", outputs)
        self.assertGreaterEqual(resource["draw_bundle"]["derivative_source_count"], 4)

    def test_alternatives_are_validated_but_not_applied(self):
        code = "%%1a|3N4zDJeYgUiaoKq8q9qfu0vgwFxr;3f3XvhwJwMyczx;yd;tsy9"
        review = final_review()
        review["alternatives"] = [{
            "remove": "maus", "add": "crossfire",
            "pros": "更低费清场", "cons": "失去 12 费终结",
            "when": "对手偏宽场", "keep_when": "需要高费终结时保留鼠式",
        }]
        result = ai_review._guardrails(review, code, "standard", "控制慢速")
        self.assertEqual(result["proposed_changes"], [])
        self.assertEqual(len(result["alternatives"]), 1)
        self.assertFalse(result["alternatives"][0].get("applied"))
        self.assertTrue(result["alternatives"][0].get("validated"))

    def test_alternatives_require_pros_cons_and_scenarios(self):
        bad = final_review()
        bad["alternatives"] = [{"remove": "maus", "add": "crossfire"}]
        ok, _ = ai_review.schema.validate_final(bad)
        self.assertFalse(ok)

    def test_combo_and_nation_context_reach_the_packet(self):
        code = "%%1a|3N4zDJeYgUiaoKq8q9qfu0vgwFxr;3f3XvhwJwMyczx;yd;tsy9"
        packet = ai_review._evidence_packet({"code": code, "question": "虎王坦克适合慢速吗？"})
        self.assertEqual(packet["nation_context"]["main"]["tendency"],
                         "board_flood_midrange_otk")
        self.assertEqual(packet["board_width"]["category"], "weak")
        king = next(card for card in packet["mentioned_cards"]
                    if card["card_id"] == "king_tiger")
        combos = {item["id"]: item["status"] for item in king["combo_context"]["combos"]}
        self.assertEqual(combos["king_tiger_german_wide"], "not_active")
        self.assertEqual(combos["king_tiger_otk"], "not_active")

    def test_resource_packet_lists_all_relevant_supply_channels(self):
        code = "%%1a|3N4zDJeYgUiaoKq8q9qfu0vgwFxr;3f3XvhwJwMyczx;yd;tsy9"
        packet = ai_review._evidence_packet({"code": code})
        resource = packet["resource_context"]
        self.assertEqual(resource["draw_package"]["status"], "充足")
        self.assertEqual(sum(x["count"] for x in resource["ramp_slots"]), 5)
        self.assertEqual(sum(x["count"] for x in resource["forecast_sources"]), 6)
        self.assertEqual(resource["burst_resource_summary"]["production_cards"], 4)
        self.assertEqual(resource["burst_resource_summary"]["temporary_command_points"], 1)
        self.assertEqual(resource["burst_resource_summary"]["ramp_slots"], 5)
        self.assertIn("957_volksgrenadier",
                      {x["card_id"] for x in resource["production_sources"]})
        self.assertEqual(packet["weather_context"]["explicit_payoff"], 0)
        self.assertEqual(packet["weather_context"]["forecast"], 6)
        self.assertEqual(packet["weather_context"]["variant_utility"]["total"], 27)
        self.assertEqual(packet["weather_context"]["variant_utility"]["priced"], 19)
        self.assertIn("不是天气弱", packet["weather_context"]["caution"])
        self.assertIn("tactical_retreat", {x["card_id"] for x in
                                          resource["friendly_return_reuse_text_candidates"]})
        fake = FakeChat([json.dumps(final_review(), ensure_ascii=False)])
        with tempfile.TemporaryDirectory() as tmp:
            ai_review.review({"code": code, "question": "最大短板？"}, chat=fake,
                             use_cache=False, queue_path=Path(tmp) / "queue.json")
        sent = fake.calls[0][1]["content"]
        self.assertIn("资源与环境证据", sent)
        self.assertIn("tactical_retreat", sent)

    def test_resource_shortage_claim_conflicts_with_supply_evidence(self):
        code = "%%1a|3N4zDJeYgUiaoKq8q9qfu0vgwFxr;3f3XvhwJwMyczx;yd;tsy9"
        packet = ai_review._evidence_packet({"code": code})
        self.assertIn("临时指挥点", packet["resource_context"]["labels"]
                      ["temporary_command_points"])
        review = final_review()
        review["verdict"] = "最大短板是资源支撑薄。"
        review["summary"] = "卡组资源不足，缺少续航。"
        review["confidence"] = "high"
        result = ai_review._guardrails(review, code, "standard", "",
                                       resource=packet["resource_context"])
        self.assertTrue(result["resource_claim_conflict"])
        self.assertEqual(result["confidence"], "medium")
        self.assertTrue(any("资源不足" in item for item in result["unverified"]))

    def test_negated_resource_claim_is_not_flagged(self):
        code = "%%1a|3N4zDJeYgUiaoKq8q9qfu0vgwFxr;3f3XvhwJwMyczx;yd;tsy9"
        packet = ai_review._evidence_packet({"code": code})
        review = final_review()
        review["verdict"] = "资源本身并不薄，不能据此断言资源不足。"
        review["summary"] = "跳费槽存在，不应称为资源支撑薄。"
        result = ai_review._guardrails(review, code, "standard", "",
                                       resource=packet["resource_context"])
        self.assertFalse(result.get("resource_claim_conflict"))
        self.assertFalse(any("AI 称资源不足" in item for item in result["unverified"]))

    def test_negated_absolute_claim_is_not_flagged(self):
        review = final_review()
        review["verdict"] = "不能断言该替换普遍更优。"
        result = ai_review._guardrails(review, SAMPLE, "standard", "")
        self.assertFalse(any("绝对结论" in item for item in result["unverified"]))

    def test_negated_swap_text_does_not_claim_unapplied_change(self):
        review = final_review()
        review["verdict"] = "不建议把暂避锋芒换成虎式坦克 H 型：前提不成立。"
        review["summary"] = "虎式 H 不适合作为慢速大件。"
        result = ai_review._guardrails(review, SAMPLE, "standard", "")
        self.assertFalse(any("文字给出具体换卡" in item for item in result["unverified"]))

    def test_hypothetical_swap_wording_is_not_flagged(self):
        review = final_review()
        review["verdict"] = "换成 8 费虎式会砍掉低费交互，这个换法不成立。"
        review["summary"] = "暂避锋芒可将 1 张复制加入手中，但换成虎式不成立。"
        result = ai_review._guardrails(review, SAMPLE, "standard", "")
        self.assertFalse(any("文字给出具体换卡" in item for item in result["unverified"]))

    def test_card_text_removal_is_not_a_swap(self):
        review = final_review()
        review["summary"] = "蝾螈卡文：攻击后移除本单位，直到下个友方回合开始。"
        result = ai_review._guardrails(review, SAMPLE, "standard", "控制慢速")
        self.assertFalse(any("文字给出具体换卡" in item for item in result["unverified"]))

    def test_action_verb_text_only_swap_is_still_flagged(self):
        review = final_review()
        review["verdict"] = "去掉 1 张鼠式，补入 1 张交叉火力。"
        result = ai_review._guardrails(review, SAMPLE, "standard", "")
        self.assertTrue(any("文字给出具体换卡" in item for item in result["unverified"]))

    def test_vague_swap_environment_is_filtered(self):
        review = final_review()
        review["proposed_changes"] = [{
            "remove": "tactical_retreat", "add": "tiger_ih", "reason": "测试换卡",
            "when": "任何情况", "keep_when": "不需要", "validated": False,
        }]
        result = ai_review._guardrails(review, SAMPLE, "standard", "")
        self.assertEqual(result["proposed_changes"], [])
        self.assertTrue(any("过于笼统" in item for item in result["unverified"]))

    def test_ramp_shortage_claim_is_flagged_when_ramp_slots_exist(self):
        code = "%%1a|3N4zDJeYgUiaoKq8q9qfu0vgwFxr;3f3XvhwJwMyczx;yd;tsy9"
        packet = ai_review._evidence_packet({"code": code})
        review = final_review()
        review["verdict"] = "高费偏多，跳费支撑偏薄。"
        review["summary"] = "曲线偏高，跳费不足。"
        result = ai_review._guardrails(review, code, "standard", "",
                                       resource=packet["resource_context"])
        self.assertTrue(result["resource_claim_conflict"])

    def test_tool_loop_and_final_schema(self):
        fake = FakeChat([
            json.dumps({"action": "tool", "tool": "get_card", "args": {"card_id": "bpf"}}),
            json.dumps(final_review(), ensure_ascii=False),
        ])
        with tempfile.TemporaryDirectory() as tmp:
            result = ai_review.review({"code": SAMPLE, "goal": "控制慢速",
                                       "question": "为什么过牌不足？"}, chat=fake,
                                      use_cache=False,
                                      queue_path=Path(tmp) / "queue.json")
        self.assertEqual(result["status"], "ok", result)
        self.assertEqual(result["review"]["schema"], "kdiy.ai-review/1")
        self.assertEqual(result["tool_calls"][0]["tool"], "get_card")
        self.assertFalse(result["review"]["prior_audit"][0]["writeback"])

    def test_missing_card_is_rejected(self):
        bad = final_review()
        bad["evidence"][0]["card_id"] = "not_a_card"
        fake = FakeChat([json.dumps(bad, ensure_ascii=False),
                         json.dumps(bad, ensure_ascii=False)])
        result = ai_review.review({"code": SAMPLE}, chat=fake, use_cache=False)
        self.assertEqual(result["status"], "error")
        self.assertEqual(result["error"]["code"], "AI_EVIDENCE_INVALID")

    def test_invalid_change_is_rejected(self):
        bad = final_review()
        bad["proposed_changes"] = [{"remove": "not_a_card", "add": "bpf",
                                    "reason": "x", "validated": False}]
        fake = FakeChat([json.dumps(bad, ensure_ascii=False)])
        result = ai_review.review({"code": SAMPLE}, chat=fake, use_cache=False)
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["review"]["proposed_changes"], [])
        self.assertTrue(any("换卡被过滤" in item for item in result["review"]["unverified"]))

    def test_cache_and_prior_queue(self):
        with tempfile.TemporaryDirectory() as tmp:
            cache = Path(tmp) / "cache.json"
            queue = Path(tmp) / "queue.json"
            first = FakeChat([json.dumps(final_review(), ensure_ascii=False)])
            one = ai_review.review({"code": SAMPLE}, chat=first, use_cache=True,
                                   cache_path=cache, queue_path=queue)
            self.assertEqual(one["status"], "ok")
            self.assertTrue(queue.exists())
            second = FakeChat([])
            two = ai_review.review({"code": SAMPLE}, chat=second, use_cache=True,
                                   cache_path=cache, queue_path=queue)
            self.assertTrue(two.get("cached"))
            self.assertEqual(len(second.calls), 0)

    def test_prior_overlay_is_versioned_and_does_not_touch_occupancy(self):
        with tempfile.TemporaryDirectory() as tmp:
            queue = Path(tmp) / "queue.json"
            overlay = Path(tmp) / "overlay.json"
            review = final_review()
            ai_review._record_prior_audit(review, path=queue)
            item = ai_review.prior_queue(queue)["items"][0]
            ai_review.decide_prior(item["dedupe"], "accepted", path=queue)
            result = ai_review.apply_prior(item["dedupe"], path=queue,
                                           overlay_path=overlay)
            self.assertEqual(result["writeback"], "overlay_only")
            self.assertFalse(result["occupancy_modified"])
            data = json.loads(overlay.read_text(encoding="utf-8"))
            self.assertEqual(data["schema"], 1)
            self.assertTrue(data["version"])
            self.assertEqual(len(data["items"]), 1)

    def test_card_review_schema(self):
        card = {
            "schema": "kdiy.ai-card-review/1", "status": "ok", "card_id": "bpf",
            "verdict": "低费步兵，适合早期节奏。",
            "function_reading": "2 费部署，提供早期单位。",
            "meta_functions": ["tempo"], "context_fit": "适合快攻。",
            "strength_prior": {"band": "同组正常", "confidence": "low",
                               "agreement": "uncertain", "reason": "先验未校准"},
            "alternatives": [], "evidence": [
                {"kind": "card", "card_id": "bpf", "field": "cost", "quote": "2"},
                {"kind": "tool", "tool": "review_card", "field": "band", "quote": "同组正常"}],
            "prior_audit": [], "unverified": ["未实战"], "confidence": "low",
        }
        fake = FakeChat([json.dumps(card, ensure_ascii=False)])
        result = ai_review.review_card({"card_id": "bpf"}, chat=fake, use_cache=False)
        self.assertEqual(result["status"], "ok", result)
        self.assertEqual(result["review"]["schema"], "kdiy.ai-card-review/1")

    def test_followup_schema(self):
        answer = {
            "schema": "kdiy.ai-followup/1", "status": "ok",
            "answer": "优先换掉低分卡。",
            "evidence": [{"kind": "tool", "tool": "review_deck", "field": "summary",
                          "quote": "low confidence"}],
            "confidence": "low", "unverified": [],
        }
        fake = FakeChat([json.dumps(answer, ensure_ascii=False)])
        result = ai_review.followup({"code": SAMPLE, "question": "哪张最该换？",
                                     "review": final_review()}, chat=fake, use_cache=False)
        self.assertEqual(result["status"], "ok", result)
        self.assertEqual(result["followup"]["schema"], "kdiy.ai-followup/1")

    def test_card_followup_schema(self):
        answer = {
            "schema": "kdiy.ai-followup/1", "status": "ok",
            "answer": "它适合资源型卡组。",
            "evidence": [{"kind": "card", "card_id": "bpf", "field": "text", "quote": "开发"}],
            "confidence": "low", "unverified": [],
        }
        fake = FakeChat([json.dumps(answer, ensure_ascii=False)])
        result = ai_review.card_followup({"card_id": "bpf", "question": "适合什么卡组？",
                                          "review": {"verdict": "资源"}}, chat=fake,
                                         use_cache=False)
        self.assertEqual(result["status"], "ok", result)
        self.assertEqual(result["followup"]["schema"], "kdiy.ai-followup/1")

    def test_contradictory_negative_change_is_filtered(self):
        bad = final_review()
        bad["verdict"] = "没有可靠证据支持这个换卡。"
        bad["proposed_changes"] = [{"remove": "shinyo_motorboats", "add": "bpf",
                                    "reason": "x", "validated": False}]
        fake = FakeChat([json.dumps(bad, ensure_ascii=False)])
        result = ai_review.review({"code": SAMPLE}, chat=fake, use_cache=False)
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["review"]["proposed_changes"], [])
        self.assertTrue(any("文字否定换卡" in item
                            for item in result["review"]["unverified"]))

    def test_validated_swap_reconciles_model_stale_caveat(self):
        from tools.card_analysis import common
        catalog = common.load_catalog()
        deck = catalog.parse(SAMPLE)
        present = next(entry["card_id"] for entry in deck["cards"]
                       if entry["count"] > 0)
        other = next(card_id for card_id, card in catalog.cards.items()
                     if card_id not in {entry["card_id"] for entry in deck["cards"]}
                     and card.get("faction") == deck["main"]
                     and card.get("collectible") is True
                     and card.get("reserved") is not True
                     and card.get("type") != "hq")
        review = final_review()
        review["proposed_changes"] = [{"remove": present, "add": other,
                                       "reason": "测试换卡", "validated": False}]
        review["unverified"] = ["未执行改动后的 validate_deck，无法确认是否合法。"]
        filtered = ai_review._guardrails(review, SAMPLE, "standard", "")
        self.assertEqual(filtered["proposed_changes"], [])
        self.assertTrue(any("缺少适用环境" in x for x in filtered["unverified"]))
        review = final_review()
        review["proposed_changes"] = [{"remove": present, "add": other,
                                       "reason": "测试换卡", "when": "需要低费曲线时",
                                       "keep_when": "需要原卡后期作用时", "validated": False}]
        review["unverified"] = ["未执行改动后的 validate_deck，无法确认是否合法。",
                                "换卡后的卡组未重新运行 validator，validated=false。"]
        result = ai_review._guardrails(review, SAMPLE, "standard", "")
        self.assertTrue(result["proposed_changes"][0]["validated"])
        self.assertNotIn("未执行改动后的 validate_deck，无法确认是否合法。",
                         result["unverified"])
        self.assertNotIn("换卡后的卡组未重新运行 validator，validated=false。",
                         result["unverified"])
        self.assertIn("已由程序执行 validate_deck", result["validation_note"])

    def test_text_only_fourth_copy_is_flagged(self):
        bad = final_review()
        bad["proposed_changes"] = []
        bad["summary"] = "建议补第4张新西兰陆军护理队。"
        fake = FakeChat([json.dumps(bad, ensure_ascii=False)])
        result = ai_review.review({"code": SAMPLE}, chat=fake, use_cache=False)
        self.assertEqual(result["status"], "ok")
        self.assertTrue(any("第 4 张以上" in item
                            for item in result["review"]["unverified"]))

    def test_no_config_is_explicit(self):
        from unittest import mock
        with mock.patch.object(ai_review, "_model_chat",
                               side_effect=ai_review.AIConfigError("AI_DISABLED", "test")):
            result = ai_review.review({"code": SAMPLE}, chat=None, use_cache=False)
        self.assertEqual(result["status"], "error")
        self.assertEqual(result["error"]["code"], "AI_DISABLED")


if __name__ == "__main__":
    unittest.main()
