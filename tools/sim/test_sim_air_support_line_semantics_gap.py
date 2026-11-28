"""R67 空地基线契约（2026-10-22 所有者裁定，取代轮 123 的"语义缺口"契约）。

所有者原话：
1. **「陆军一直可以攻击空军（不考虑烟幕时）」** —— 引擎旧全局禁则「地面单位不能攻击空军」被推翻；
2. `c6n_saiun` 的「在支援阵线时，无法被陆军攻击」**只有本卡**；
3. 「双方反制无法触发」是本单位持续特效：特效存在期间（未被转化/抑制/死亡/移除/离开战场）双方反制均无法触发。

本套件钉住三件事：空战规则已放开、c6n 两条限制都有真实消费者、反制封印可观测。
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import air  # noqa: E402
import c6n_and_seized_kill as c6n  # noqa: E402
import receipt_execution_coverage as receipt  # noqa: E402
import targeting  # noqa: E402
from facts import CardFacts  # noqa: E402
from scenario import build_state  # noqa: E402

AIR_PROTECTED = ('f1m2_pete', 'c6n_saiun')


class R67BaselineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.states = {row["card_id"]: row["state"] for row in receipt.audit(cls.facts)["rows"]}

    def test_ground_can_attack_air(self):
        gs = build_state(self.facts, {'self': {'frontline': ['102nd_rifles']},
                                      'opp': {'support': ['f1m2_pete']}})
        attacker = gs.players['self'].frontline[0]
        target = gs.players['opp'].support[0]
        ok, why = air.can_attack_air(self.facts, attacker, target)
        self.assertTrue(ok, 'R67：陆军可以攻击空军（%s）' % (why,))
        ok, why = targeting.can_target(self.facts, attacker, target, target_index=0)
        self.assertTrue(ok, '选靶层也必须允许地面打空军（%s）' % (why,))

    def test_air_source_claim_matches_ruling(self):
        claim = air.SOURCE_AIR.text if hasattr(air.SOURCE_AIR, 'text') else str(air.SOURCE_AIR)
        self.assertIn('可以攻击空军', claim)

    def test_c6n_restriction_only_applies_to_itself(self):
        gs = build_state(self.facts, {'self': {'support': ['c6n_saiun', '102nd_rifles']},
                                      'opp': {'support': ['101_infantry_regiment']}})
        own = gs.players['self'].support[0]
        other = gs.players['self'].support[1]
        enemy_land = gs.players['opp'].support[0]
        self.assertTrue(c6n.cannot_be_attacked(gs, own, enemy_land), '本体在支援阵线时受限')
        self.assertFalse(c6n.cannot_be_attacked(gs, other, enemy_land), '只有本卡受限，不扩散')
        own.zone = 'frontline'
        self.assertFalse(c6n.cannot_be_attacked(gs, own, enemy_land), '前线不受限')

    def test_c6n_blocks_both_sides_counters_while_on_board(self):
        gs = build_state(self.facts, {'self': {'support': ['c6n_saiun']},
                                      'opp': {'support': []}})
        self.assertTrue(c6n.counters_blocked(gs), '本体在场时双方反制无法触发')
        unit = gs.players['self'].support[0]
        gs.players['self'].remove_from_board(unit)
        self.assertFalse(c6n.counters_blocked(gs), '离场后恢复')

    def test_c6n_is_classified_wired(self):
        self.assertEqual(self.states.get('c6n_saiun'), '静态规则已接线')
        multi = [cid for cid, state in self.states.items()
                 if state == receipt.MULTI_TRIGGER_UNWIRED_STATE]
        self.assertEqual(multi, [], '多触发缺口必须清空')

    def test_both_cards_carry_the_support_line_clause(self):
        for card_id in AIR_PROTECTED:
            with self.subTest(card=card_id):
                self.assertIn('在支援阵线时，无法被陆军攻击',
                              self.facts.get(card_id)['effect'])


if __name__ == '__main__':
    unittest.main(verbosity=2)
