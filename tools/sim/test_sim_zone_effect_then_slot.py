"""「群体/过滤效果 + 失去指挥点槽」两张（goal 轮 155，半执行纠正）。

**缺陷**：`strategic_bombing` 与 `commit_the_reserves` 此前整卡都被**第二句** `lose_cp_slot` 认领 ⇒
打出只失槽、**首句（群体伤害／过滤消灭）静默丢失**。
**修法**：新层 `effects_zone_effect_then_slot_batch` 用 `declare_combined` 整句锚定：
① 敌方支援阵线群体伤害 + 敌方失槽；② 攻击力 ≤ 己方指挥点槽数的目标消灭 + 己方失槽。
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state
from effect_lang import compile_effect

AOE = 'strategic_bombing'
DESTROY = 'commit_the_reserves'


class ZoneEffectThenSlotTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _setup(self, order_card, support=('101_infantry_regiment', '102nd_rifles'),
               frontline=('a34_comet',), slots=5):
        gs = build_state(self.facts, {'self': {'cp': 20, 'slots': slots,
                                               'deck': ['102nd_rifles'] * 6,
                                               'hand': [order_card]},
                                      'opp': {'cp': 20, 'slots': 5,
                                              'deck': ['102nd_rifles'] * 6,
                                              'support': list(support),
                                              'frontline': list(frontline)}})
        gs.active = 'self'
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    # ① 绑定（反向断言：不得再被第二句认领）
    def test_both_cards_bind_to_the_compound_templates(self):
        for card_id, template in ((AOE, 'aoe_enemy_support_then_enemy_lose_slot'),
                                  (DESTROY, 'destroy_by_attack_slots_then_lose_slot')):
            with self.subTest(card=card_id):
                text = (self.facts.get(card_id).get('effect') or '').strip()
                compiled = compile_effect(text, 'order')
                self.assertIsNotNone(compiled)
                self.assertEqual(compiled['name'], template)
                self.assertNotEqual(compiled['name'], 'lose_cp_slot')

    # ② 群体伤害真的结算（支援线每个都吃，前线不吃）
    def test_aoe_damages_the_whole_enemy_support_line(self):
        gs, actions = self._setup(AOE)
        order = next(i for i in gs.players['self'].hand if i.card_id == AOE)
        supports = [u for u in gs.players['opp'].support if u is not None]
        front = next(i for i in gs.players['opp'].frontline if i is not None)
        result = actions.play_order('self', order)
        actions.drain_events()
        self.assertTrue(result['ok'], result)
        self.assertEqual([step['step'] for step in result['steps']],
                         ['damage_enemy_support', 'enemy_lose_cp_slots'])
        self.assertEqual([u.damage for u in supports], [3] * len(supports),
                         '支援阵线每个单位各吃 3 点')
        self.assertEqual(front.damage, 0, '前线不受影响（反例）')

    # ③ 槽的方向：敌方失槽、己方不失
    def test_enemy_loses_the_slot_not_the_caster(self):
        gs, actions = self._setup(AOE)
        order = next(i for i in gs.players['self'].hand if i.card_id == AOE)
        enemy_before, own_before = gs.players['opp'].slots, gs.players['self'].slots
        actions.play_order('self', order)
        actions.drain_events()
        self.assertEqual(gs.players['opp'].slots, enemy_before - 1)
        self.assertEqual(gs.players['self'].slots, own_before, '己方不失槽（反例）')

    # ④ 过滤消灭：攻击力 ≤ 槽数才消灭
    def test_destroy_kills_target_and_caster_loses_slot(self):
        gs, actions = self._setup(DESTROY, support=('101_infantry_regiment',), frontline=())
        order = next(i for i in gs.players['self'].hand if i.card_id == DESTROY)
        target = next(i for i in gs.players['opp'].units_on_board())
        slots_before = gs.players['self'].slots
        result = actions.play_order('self', order, target=target)
        actions.drain_events()
        self.assertTrue(result['ok'], result)
        self.assertEqual([step['step'] for step in result['steps']],
                         ['destroy_unit', 'lose_cp_slots'])
        self.assertEqual(target.zone, 'discard', '目标应被消灭')
        self.assertEqual(gs.players['self'].slots, slots_before - 1, '己方失 1 槽')

    def test_destroy_refuses_when_attack_exceeds_slots(self):
        """反例：槽数不足时拒绝，且**零状态改动**（不消灭、不失槽、卡不弃）。"""
        gs, actions = self._setup(DESTROY, support=(), frontline=('a34_comet',), slots=2)
        order = next(i for i in gs.players['self'].hand if i.card_id == DESTROY)
        target = next(i for i in gs.players['opp'].units_on_board())
        slots_before, hand_before = gs.players['self'].slots, len(gs.players['self'].hand)
        result = actions.play_order('self', order, target=target)
        actions.drain_events()
        self.assertFalse(result.get('ok'), result)
        self.assertIn('指挥点槽', result.get('reason', ''))
        self.assertNotEqual(target.zone, 'discard')
        self.assertEqual(gs.players['self'].slots, slots_before)
        self.assertEqual(len(gs.players['self'].hand), hand_before)

    # ⑤ 回归：上一轮的 dawn_operations 仍绑自己的模板（不被本层抢走）
    def test_previous_round_card_still_binds_its_own_template(self):
        text = (self.facts.get('dawn_operations').get('effect') or '').strip()
        compiled = compile_effect(text, 'order')
        self.assertEqual(compiled['name'], 'group_action_cost_zero_then_lose_slot')

    # ⑥ 同种子
    def test_same_seed_replay_is_identical(self):
        snaps = []
        for _ in range(2):
            gs, actions = self._setup(AOE)
            order = next(i for i in gs.players['self'].hand if i.card_id == AOE)
            supports = [u for u in gs.players['opp'].support if u is not None]
            result = actions.play_order('self', order)
            actions.drain_events()
            snaps.append((result.get('ok'), [u.damage for u in supports],
                          gs.players['opp'].slots))
        self.assertEqual(snaps[0], snaps[1])


if __name__ == '__main__':
    unittest.main(verbosity=2)
