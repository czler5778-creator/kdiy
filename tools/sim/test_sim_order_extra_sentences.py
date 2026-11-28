"""指令的**额外句**（goal 轮 55）：`shelling`「…对其造成 1 点伤害。敌方失去 1 个指挥点槽。」
与 `anders_army`「抽 2 张牌。对友方总部造成 2 点伤害。」。

此前两句里只有一句被执行（整段编译只认领一句），另一句**静默丢失**（审计 `multi_sentence_audit`
实测 66 张）。本批用**显式允许清单**（逐卡验证、`expected_template` 不符即记日志跳过），清单外一行不动。
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state
import order_extra_sentences

SHELLING = 'shelling'
ANDERS = 'anders_army'
UNLISTED = 'against_the_odds'          # 有丢句但**不在清单**：一行不动（反例）


class OrderExtraSentenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _setup(self, hand):
        gs = build_state(self.facts, {'self': {'cp': 30, 'slots': 6, 'deck': ['102nd_rifles'] * 4,
                                               'hand': list(hand)},
                                      'opp': {'cp': 30, 'slots': 6,
                                              'support': ['irish_guards', '101_infantry_regiment']}})
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def test_whitelist_is_explicit_and_verified(self):
        # 轮 55 实测：`lose_cp` 管的是**指挥点**（`command_points`），而本条是**槽**（`slots`）
        # ⇒ 已在 `effects_cp_slot_loss` 补正确模板并把清单改指它（旧期望按事实同步，不是放宽判据）。
        self.assertEqual([e['expected_template'] for e in order_extra_sentences.extras_for(SHELLING)],
                         ['lose_cp_slot'])
        # goal 轮 62：「首句优先」**只**在"胜者要求目标、首句模板不要求"时生效 ⇒ `anders_army`
        # 的主句仍是 `damage_own_hq`（第二句），额外句仍是「抽 2 张牌。」（与实测一致）
        self.assertEqual([e['expected_template'] for e in order_extra_sentences.extras_for(ANDERS)],
                         ['draw'])
        self.assertEqual(order_extra_sentences.extras_for(UNLISTED), [],
                         '清单外不得有额外句（反例）')

    def test_shelling_also_takes_an_enemy_cp_slot(self):
        gs, actions = self._setup([SHELLING])
        order = next(i for i in gs.players['self'].hand if i.card_id == SHELLING)
        enemy_slots_before = gs.players['opp'].slots
        result = actions.play_order('self', order)
        self.assertTrue(result['ok'], result)
        self.assertEqual(len(result.get('extra_sentences') or []), 1,
                         '额外句必须真的执行（此前静默丢失）')
        self.assertEqual(gs.players['opp'].slots, enemy_slots_before - 1,
                         '「敌方失去 1 个指挥点槽」应真的生效')
        # 主句仍生效：敌方单位被压制
        pinned = [i for i in gs.players['opp'].units_on_board() if i.suppressed]
        self.assertTrue(pinned, '主句（压制所有敌方单位）仍须生效')

    def test_anders_army_also_draws(self):
        gs, actions = self._setup([ANDERS])
        order = next(i for i in gs.players['self'].hand if i.card_id == ANDERS)
        hand_before = len(gs.players['self'].hand)
        hq_before = gs.players['self'].hq
        result = actions.play_order('self', order)
        self.assertTrue(result['ok'], result)
        self.assertEqual(len(result.get('extra_sentences') or []), 1)
        # 打出的指令离手（-1）、额外句抽 2（+2） ⇒ 净 +1
        self.assertEqual(len(gs.players['self'].hand), hand_before + 1,
                         '「抽 2 张牌」应真的生效（净 +1＝打出 −1、抽 +2）')
        self.assertEqual(gs.players['self'].hq, hq_before - 2, '主句仍生效（对友方总部造成 2 点）')

    def test_unlisted_card_gains_nothing(self):
        gs, actions = self._setup([UNLISTED])
        card = next(i for i in gs.players['self'].hand if i.card_id == UNLISTED)
        result = actions.play_countermeasure('self', card) if hasattr(actions, 'play_countermeasure') \
            else actions.play_order('self', card)
        self.assertNotIn('extra_sentences', result,
                         '清单外的卡不得被额外句执行器动到（反例）')

    def test_same_seed_replay_is_identical(self):
        snaps = []
        for _ in range(2):
            gs, actions = self._setup([SHELLING])
            order = next(i for i in gs.players['self'].hand if i.card_id == SHELLING)
            actions.play_order('self', order)
            snaps.append((gs.players['opp'].slots,
                          tuple(sorted(i.card_id for i in gs.players['opp'].units_on_board()))))
        self.assertEqual(snaps[0], snaps[1])


if __name__ == '__main__':
    unittest.main(verbosity=2)
