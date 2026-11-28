"""`resistance_council`（goal 轮 102）：
EN「Pin target unit. Deal 1 damage to the enemy HQ. Add a RESISTANCE card to the enemy deck.」
中「压制 1 个单位。对敌方总部造成 1 点伤害。将 1 张“抵抗”加入敌方卡组。」

修复前：整卡被单句模板 `suppress` 吃掉 ⇒ **后两句静默丢失**（轮 98 探针确认）。
现在：整卡锚定 `pin_then_hq_damage_then_enemy_deck`（`declare_combined`）⇒ 三句按牌文顺序全执行。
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

CARD = 'resistance_council'


class ResistanceCouncilTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _setup(self):
        gs = build_state(self.facts, {'self': {'cp': 60, 'slots': 10,
                                               'deck': ['102nd_rifles'] * 6,
                                               'hand': [CARD]},
                                      'opp': {'cp': 60, 'slots': 10,
                                              'deck': ['102nd_rifles'] * 6,
                                              # 轮 258：换用无触发头目标——1005th 现在「被敌方指令指向 ⇒ 抽 1」会干扰三句断言
                                              'support': ['102nd_rifles']}})
        gs.active = 'self'
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def test_card_compiles_to_the_three_clause_template(self):
        text = (self.facts.get(CARD).get('effect') or '').strip()
        compiled = compile_effect(text, 'order')
        self.assertIsNotNone(compiled)
        self.assertEqual(compiled['name'], 'pin_then_hq_damage_then_enemy_deck',
                         '旧赢家是 suppress（只结算第一句）')
        self.assertTrue(compiled['requires_target'])

    def test_all_three_clauses_execute_in_order(self):
        gs, actions = self._setup()
        target = next(i for i in gs.players['opp'].units_on_board())
        opp_hq_before = gs.players['opp'].hq
        opp_deck_before = len(gs.players['opp'].deck)
        own_deck_before = len(gs.players['self'].deck)
        order = next(i for i in gs.players['self'].hand if i.card_id == CARD)
        res = actions.play_order('self', order, target=target)
        actions.drain_events()
        self.assertTrue(res['ok'], res)
        self.assertEqual([s['step'] for s in res['steps']],
                         ['suppress', 'damage_enemy_hq', 'named_into_enemy_deck'])
        self.assertTrue(getattr(target, 'suppressed', False), '① 压制必须生效')
        self.assertEqual(gs.players['opp'].hq, opp_hq_before - 1, '② 敌方总部 -1')
        self.assertEqual(len(gs.players['opp'].deck), opp_deck_before + 1, '③ 敌方卡组 +1')
        self.assertEqual(len(gs.players['self'].deck), own_deck_before, '塞到**敌方**卡组（反例）')

    def test_without_target_refuses(self):
        gs, actions = self._setup()
        target = next(i for i in gs.players['opp'].units_on_board())
        order = next(i for i in gs.players['self'].hand if i.card_id == CARD)
        res = actions.play_order('self', order)
        self.assertFalse(res.get('ok'), res)
        self.assertFalse(getattr(target, 'suppressed', False), '零改动')

    def test_same_seed_replay_is_identical(self):
        snaps = []
        for _ in range(2):
            gs, actions = self._setup()
            target = next(i for i in gs.players['opp'].units_on_board())
            order = next(i for i in gs.players['self'].hand if i.card_id == CARD)
            actions.play_order('self', order, target=target)
            actions.drain_events()
            snaps.append((getattr(target, 'suppressed', None), gs.players['opp'].hq,
                          len(gs.players['opp'].deck)))
        self.assertEqual(snaps[0], snaps[1])


if __name__ == '__main__':
    unittest.main(verbosity=2)
