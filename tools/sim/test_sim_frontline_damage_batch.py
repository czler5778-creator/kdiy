"""「对前线 1 个敌方单位造成 N 点伤害。」族（goal 轮 152，半执行纠正）。

**缺陷**：`awoken_giant` 整卡此前被第二句 `draw` 认领（伤害静默丢失）；`gunboat_raid` 被
`add_named_to_hand` 认领（伤害丢失）。玩家打出只抽牌/加牌、不掉血，而 receipt 仍记已接线。
**修法**：新层 `effects_frontline_damage_batch` 用 `declare_combined` 整句锚定独家结算——
先对**前线敌方目标**造成伤害，再按条件执行尾句（击杀→抽牌；或加入指定牌到手牌）。
`awoken_giant` 含「若」，需在 `actions._CONDITION_AWARE_TEMPLATES` 登记为条件感知模板。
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

AWOKEN = 'awoken_giant'
GUNBOAT = 'gunboat_raid'


class FrontlineDamageBatchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _setup(self, order_card, enemy_card='101_infantry_regiment', enemy_frontline=True):
        opp = {'cp': 60, 'slots': 10, 'deck': ['102nd_rifles'] * 6}
        if enemy_frontline:
            opp['frontline'] = [enemy_card]
        else:
            opp['support'] = [enemy_card]
        gs = build_state(self.facts, {'self': {'cp': 60, 'slots': 10,
                                               'deck': ['102nd_rifles'] * 6,
                                               'hand': [order_card], 'support': []},
                                      'opp': opp})
        gs.active = 'self'
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    # ① 编译绑定（反向：不再被第二句模板认领）
    def test_awoken_giant_binds_to_the_combined_template(self):
        text = (self.facts.get(AWOKEN).get('effect') or '').strip()
        compiled = compile_effect(text, 'order')
        self.assertIsNotNone(compiled)
        self.assertEqual(compiled['name'], 'frontline_damage_then_draw')
        self.assertNotEqual(compiled['name'], 'draw', '不得再被第二句 draw 认领（半执行）')

    def test_gunboat_raid_binds_to_the_combined_template(self):
        text = (self.facts.get(GUNBOAT).get('effect') or '').strip()
        compiled = compile_effect(text, 'order')
        self.assertIsNotNone(compiled)
        self.assertEqual(compiled['name'], 'frontline_damage_then_add_named')

    # ② 伤害真的结算
    def test_damage_is_applied_to_frontline_enemy(self):
        gs, actions = self._setup(AWOKEN)
        order = next(i for i in gs.players['self'].hand if i.card_id == AWOKEN)
        enemy = next(i for i in gs.players['opp'].units_on_board())
        result = actions.play_order('self', order, target=enemy)
        actions.drain_events()
        self.assertTrue(result['ok'], result)
        self.assertEqual(enemy.damage, 2, '前句伤害必须真的结算（旧行为为 0）')
        self.assertEqual([step['step'] for step in result['steps']], ['damage_frontline'])

    # ③ 条件分支：击杀 ⇒ 抽牌；未击杀 ⇒ 不抽（正反例）
    def test_draws_only_when_the_damage_destroys(self):
        gs, actions = self._setup(AWOKEN)
        order = next(i for i in gs.players['self'].hand if i.card_id == AWOKEN)
        enemy = next(i for i in gs.players['opp'].units_on_board())
        enemy.defense_delta = -10                       # 让 2 点伤害必杀
        deck_before = len(gs.players['self'].deck)
        result = actions.play_order('self', order, target=enemy)
        actions.drain_events()
        self.assertTrue(result['ok'], result)
        self.assertTrue(result.get('destroyed'), '应判定为消灭')
        self.assertEqual(len(gs.players['self'].deck), deck_before - 1, '击杀后应抽 1 张')

    def test_no_draw_when_target_survives(self):
        gs, actions = self._setup(AWOKEN)
        order = next(i for i in gs.players['self'].hand if i.card_id == AWOKEN)
        enemy = next(i for i in gs.players['opp'].units_on_board())
        enemy.defense_delta = +10                       # 2 点伤害打不死
        deck_before = len(gs.players['self'].deck)
        result = actions.play_order('self', order, target=enemy)
        actions.drain_events()
        self.assertTrue(result['ok'], result)
        self.assertFalse(result.get('destroyed'))
        self.assertEqual(len(gs.players['self'].deck), deck_before, '未击杀不得抽牌（反例）')

    # ④ 目标合法性（零状态改动）
    def test_non_frontline_target_is_refused(self):
        gs, actions = self._setup(AWOKEN, enemy_frontline=False)
        order = next(i for i in gs.players['self'].hand if i.card_id == AWOKEN)
        enemy = next(i for i in gs.players['opp'].units_on_board())
        result = actions.play_order('self', order, target=enemy)
        actions.drain_events()
        self.assertFalse(result.get('ok'), result)
        self.assertIn('前线', result.get('reason', ''))
        self.assertEqual(enemy.damage, 0, '拒绝路径零状态改动')

    # ⑤ gunboat_raid：伤害 + 加入指定牌
    def test_gunboat_raid_damages_and_adds_named_card(self):
        gs, actions = self._setup(GUNBOAT)
        order = next(i for i in gs.players['self'].hand if i.card_id == GUNBOAT)
        enemy = next(i for i in gs.players['opp'].units_on_board())
        enemy.defense_delta = +20
        result = actions.play_order('self', order, target=enemy)
        actions.drain_events()
        self.assertTrue(result['ok'], result)
        self.assertEqual(enemy.damage, 3)
        self.assertIn([step['step'] for step in result['steps']],
                      (['damage_frontline', 'add_named'],))
        self.assertIn('gunboat_hit', [i.card_id for i in gs.players['self'].hand])

    # ⑥ 同种子回放
    def test_same_seed_replay_is_identical(self):
        snaps = []
        for _ in range(2):
            gs, actions = self._setup(AWOKEN)
            order = next(i for i in gs.players['self'].hand if i.card_id == AWOKEN)
            enemy = next(i for i in gs.players['opp'].units_on_board())
            result = actions.play_order('self', order, target=enemy)
            actions.drain_events()
            snaps.append((result.get('ok'), enemy.damage, result.get('destroyed')))
        self.assertEqual(snaps[0], snaps[1])


if __name__ == '__main__':
    unittest.main(verbosity=2)
