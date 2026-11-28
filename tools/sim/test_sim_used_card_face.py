"""「使用某类牌时/后」触发面（goal 轮 82）：
`the_holy_boys`「一回合一次，友方使用**中立**牌后，使所有友方单位获得 +1+1。」（EN: "after you play a neutral card"）
`thunder_division`「一回合一次，友方使用**情报**牌时，使**其他**友方单位获得 +2+2。」（EN: "when you play an Intel card,
your **other** units get +2+2"）

数据依据（本轮实测，不猜）：**中立**＝卡池 `faction == "Neutral"`（16 张）；
**情报**＝`attributes` 含 `intel1/2/3`（24 张）。触发时机＝一张牌被"使用"（`play_order`/`deploy`）之后。
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state
import used_card_face

HOLY = 'the_holy_boys'
THUNDER = 'thunder_division'


class UsedCardFaceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        # 找一张**中立**指令 与 一张**情报**指令（都要求"无目标"，避免被拒绝）
        cls.neutral_order = None
        cls.intel_order = None
        for cid in cls.facts.catalog.cards:
            card = cls.facts.get(cid)
            if card.get('type') != 'order':
                continue
            attrs = card.get('attributes') or []
            from effect_lang import compile_effect
            compiled = compile_effect((card.get('effect') or '').strip(), 'order')
            if compiled is None or compiled.get('requires_target'):
                continue
            if cls.neutral_order is None and card.get('faction') == 'Neutral':
                cls.neutral_order = cid
            # 轮 163：新接的三张"明牌"指令（需要明牌账本才可结算）不得作为本测试的情报牌夹具
            # （否则 play_order 会如实拒绝 ⇒ 测试红/跳过）；其余条件沿用原选卡口径。
            _revealed_templates = {'intel_revealed_damage', 'copy_random_enemy_revealed',
                                   'revealed_cost_delta', 'infiltrate_commando_revealed_damage'}
            if (cls.intel_order is None and any(str(a).startswith('intel') for a in attrs)
                    and compiled.get('name') not in _revealed_templates):
                cls.intel_order = cid

    def _setup(self, hand, support):
        gs = build_state(self.facts, {'self': {'cp': 60, 'slots': 10, 'deck': ['102nd_rifles'] * 8,
                                               'hand': list(hand), 'support': list(support)},
                                      'opp': {'cp': 60, 'slots': 10, 'deck': ['102nd_rifles'] * 8}})
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def test_planners_read_both_faces(self):
        neutral = used_card_face.plan('一回合一次，友方使用中立牌后，使所有友方单位获得 +1+1。')
        self.assertEqual(neutral['filter'], ('faction', 'Neutral'))
        self.assertTrue(neutral['once_per_turn'])
        intel = used_card_face.plan('一回合一次，友方使用情报牌时，使其他友方单位获得 +2+2。')
        self.assertEqual(intel['filter'], ('attribute', 'intel'))
        self.assertIsNone(used_card_face.plan('抽 1 张牌。'))

    def test_neutral_order_buffs_all_friendlies(self):
        if self.neutral_order is None:
            self.skipTest('卡池里没有无目标的中立指令')
        gs, actions = self._setup([self.neutral_order], [HOLY, '102nd_rifles'])
        holy = next(i for i in gs.players['self'].units_on_board() if i.card_id == HOLY)
        other = next(i for i in gs.players['self'].units_on_board() if i.card_id == '102nd_rifles')
        order = next(i for i in gs.players['self'].hand if i.card_id == self.neutral_order)
        result = actions.play_order('self', order)
        self.assertTrue(result['ok'], result)
        receipts = result.get('used_card_face') or []
        self.assertTrue(receipts, '使用中立牌后应触发该面')
        # 轮 86：回执改为 runs／templates（支持复合正文逐句执行）
        self.assertIn('aoe_buff_friendly', receipts[0]['templates'])
        self.assertEqual((holy.attack_delta, holy.defense_delta), (1, 1), '所有友方（含自身）+1+1')
        self.assertEqual((other.attack_delta, other.defense_delta), (1, 1))

    def test_intel_order_buffs_other_units_only(self):
        if self.intel_order is None:
            self.skipTest('卡池里没有无目标的情报指令')
        gs, actions = self._setup([self.intel_order], [THUNDER, '102nd_rifles'])
        thunder = next(i for i in gs.players['self'].units_on_board() if i.card_id == THUNDER)
        other = next(i for i in gs.players['self'].units_on_board() if i.card_id == '102nd_rifles')
        order = next(i for i in gs.players['self'].hand if i.card_id == self.intel_order)
        result = actions.play_order('self', order)
        self.assertTrue(result['ok'], result)
        receipts = result.get('used_card_face') or []
        self.assertTrue(receipts, '使用情报牌时应触发该面')
        self.assertIn('aoe_buff_other', receipts[0]['templates'])
        self.assertEqual((other.attack_delta, other.defense_delta), (2, 2), '其他友方 +2+2')
        self.assertEqual((thunder.attack_delta, thunder.defense_delta), (0, 0),
                         '「**其他**友方单位」不含观察者自身（反例）')

    def test_non_matching_card_does_not_trigger(self):
        """反例：使用**非**中立/情报牌不触发。"""
        if self.neutral_order is None:
            self.skipTest('缺少中立指令')
        gs, actions = self._setup(['sincerely_yours'], [HOLY])
        order = next(i for i in gs.players['self'].hand if i.card_id == 'sincerely_yours')
        faction = (self.facts.get('sincerely_yours') or {}).get('faction')
        if faction == 'Neutral':
            self.skipTest('夹具指令是中立牌，无法作为反例')
        result = actions.play_order('self', order)
        self.assertTrue(result['ok'], result)
        self.assertNotIn('used_card_face', result, '不匹配的牌不得触发（反例）')

    def test_same_seed_replay_is_identical(self):
        if self.intel_order is None:
            self.skipTest('缺少情报指令')
        snaps = []
        for _ in range(2):
            gs, actions = self._setup([self.intel_order], [THUNDER, '102nd_rifles'])
            order = next(i for i in gs.players['self'].hand if i.card_id == self.intel_order)
            actions.play_order('self', order)
            snaps.append([(i.card_id, i.attack_delta, i.defense_delta)
                          for i in gs.players['self'].units_on_board()])
        self.assertEqual(snaps[0], snaps[1])


if __name__ == '__main__':
    unittest.main(verbosity=2)
