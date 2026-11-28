"""条件型回合结束观察者（W-05 第一批）回归：`effects_turn_end_condition_batch.py`。

四张真实卡（牌文从卡池取）：
  · `24th_uan`「友方回合结束时，若本回合没有单位被消灭，对本单位造成 1 点伤害。」
  · `cannone_da_47`「…若友方单位数不大于敌方单位，对本单位造成 1 点伤害。」
  · `macchi_c_202`「…若友方总部防御力小于敌方总部，对本单位造成 2 点伤害。」
  · `43_infantry_regiment`「…若卡组顶是偶数花费的牌，将其抽取。」

口径：编译（整句模板 + `needs_turn_end_hook` + `condition_modeled`）；运行时走真实入口
`TurnFlow.end('self')`：条件真＝效果真的发生、条件假＝零状态改动、`trigger_side='self'` 不得在
敌方回合结束触发；两次同构运行一致。
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import damage  # noqa: E402
import effect_lang  # noqa: E402
from actions import Actions  # noqa: E402
from facts import CardFacts  # noqa: E402
from scenario import build_state  # noqa: E402
from triggers import RuleRegistry  # noqa: E402
from turn_flow import TurnFlow  # noqa: E402

CARDS = {
    'turn_end_self_damage_if_no_death': '24th_uan',
    'turn_end_self_damage_if_unit_parity': 'cannone_da_47',
    'turn_end_self_damage_if_hq_behind': 'macchi_c_202',
    'turn_end_draw_if_deck_top_even': '43_infantry_regiment',
}
EVEN_CARD = '101st_airborne'     # 花费 4（偶）
ODD_CARD = '102nd_rifles'       # 花费 3（奇）


class CompileTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def test_four_cards_compile_to_condition_aware_turn_end_templates(self):
        for template, card_id in CARDS.items():
            with self.subTest(card=card_id):
                card = self.facts.get(card_id)
                compiled = effect_lang.compile_effect(card['effect'], card.get('type'))
                self.assertIsNotNone(compiled)
                self.assertEqual(compiled['name'], template)
                self.assertTrue(compiled.get('needs_turn_end_hook'))
                self.assertEqual(compiled.get('trigger_side'), 'self')
                self.assertTrue(compiled.get('condition_modeled'))
                self.assertFalse(compiled.get('partial'))


def make(unit_card, *, opp_units=(), own_deck=('production_order',), opp_hq=20,
         actions_rules=True):
    facts = CardFacts()
    gs = build_state(facts, {'self': {'cp': 30, 'support': [unit_card],
                                      'deck': list(own_deck)},
                             'opp': {'cp': 30, 'hq': opp_hq,
                                     'support': list(opp_units),
                                     'deck': ['production_order'] * 5}})
    actions = Actions(gs, RuleRegistry().as_actions_rules())
    return gs, actions, TurnFlow(gs, actions)


def triggered(flow_result, card_id):
    rows = [row for row in flow_result.get('turn_end_board_triggers', [])
            if row.get('template') and row.get('result') is not None]
    return rows


class RuntimeTests(unittest.TestCase):
    def test_24th_uan_damages_self_when_no_death_this_turn(self):
        gs, actions, flow = make('24th_uan')
        unit = gs.players['self'].support[0]
        result = flow.end('self')
        rows = [row for row in result['turn_end_board_triggers']
                if row.get('template') == 'turn_end_self_damage_if_no_death']
        self.assertEqual(len(rows), 1, result['turn_end_board_triggers'])
        self.assertTrue(rows[0]['result']['ok'], rows[0])
        self.assertEqual(unit.damage, 1, '条件真 ⇒ 对本单位造成 1 点伤害')

    def test_24th_uan_skips_when_a_unit_died_this_turn(self):
        gs, actions, flow = make('24th_uan', opp_units=['102nd_rifles'])
        unit = gs.players['self'].support[0]
        damage.destroy_unit(actions, gs.players['opp'].support[0], reason='probe')
        result = flow.end('self')
        rows = [row for row in result['turn_end_board_triggers']
                if row.get('template') == 'turn_end_self_damage_if_no_death']
        self.assertEqual(len(rows), 1)
        self.assertFalse(rows[0]['result'].get('condition', True), rows[0])
        self.assertEqual(unit.damage, 0, '本回合有单位被消灭 ⇒ 不受伤')

    def test_cannone_da_47_unit_parity_true_and_false(self):
        gs, actions, flow = make('cannone_da_47', opp_units=['102nd_rifles', '102nd_rifles'])
        unit = gs.players['self'].support[0]
        result = flow.end('self')
        rows = [row for row in result['turn_end_board_triggers']
                if row.get('template') == 'turn_end_self_damage_if_unit_parity']
        self.assertEqual(len(rows), 1)
        self.assertTrue(rows[0]['result']['condition'], rows[0])
        self.assertEqual(unit.damage, 1, '1 对 2 ⇒ 友方单位数不大于敌方 ⇒ 受伤')

        gs2, actions2, flow2 = make('cannone_da_47')
        unit2 = gs2.players['self'].support[0]
        result2 = flow2.end('self')
        rows2 = [row for row in result2['turn_end_board_triggers']
                 if row.get('template') == 'turn_end_self_damage_if_unit_parity']
        self.assertFalse(rows2[0]['result'].get('condition', True))
        self.assertEqual(unit2.damage, 0, '1 对 0 ⇒ 条件不成立')

    def test_macchi_c_202_hq_comparison(self):
        gs, actions, flow = make('macchi_c_202')
        gs.players['opp'].hq = 22
        unit = gs.players['self'].support[0]
        result = flow.end('self')
        rows = [row for row in result['turn_end_board_triggers']
                if row.get('template') == 'turn_end_self_damage_if_hq_behind']
        self.assertEqual(len(rows), 1)
        self.assertTrue(rows[0]['result']['condition'], rows[0])
        self.assertEqual(unit.damage, 2, '20 < 22 ⇒ 受 2 点')

        gs2, actions2, flow2 = make('macchi_c_202')
        gs2.players['opp'].hq = 20
        unit2 = gs2.players['self'].support[0]
        result2 = flow2.end('self')
        rows2 = [row for row in result2['turn_end_board_triggers']
                 if row.get('template') == 'turn_end_self_damage_if_hq_behind']
        self.assertFalse(rows2[0]['result'].get('condition', True))
        self.assertEqual(unit2.damage, 0, '20 对 20 ⇒ 不小于，不受伤')

    def test_43_infantry_regiment_draws_only_even_top(self):
        gs, actions, flow = make('43_infantry_regiment', own_deck=(EVEN_CARD, ODD_CARD))
        hand_before = len(gs.players['self'].hand)
        result = flow.end('self')
        rows = [row for row in result['turn_end_board_triggers']
                if row.get('template') == 'turn_end_draw_if_deck_top_even']
        self.assertEqual(len(rows), 1)
        self.assertTrue(rows[0]['result']['condition'], rows[0])
        self.assertEqual(len(gs.players['self'].hand), hand_before + 1, '偶数花费 ⇒ 抽 1 张')

        gs2, actions2, flow2 = make('43_infantry_regiment', own_deck=(ODD_CARD, EVEN_CARD))
        hand_before2 = len(gs2.players['self'].hand)
        result2 = flow2.end('self')
        rows2 = [row for row in result2['turn_end_board_triggers']
                 if row.get('template') == 'turn_end_draw_if_deck_top_even']
        self.assertFalse(rows2[0]['result'].get('condition', True))
        self.assertEqual(len(gs2.players['self'].hand), hand_before2, '奇数花费 ⇒ 不抽')

    def test_trigger_side_is_owner_turn_only(self):
        gs, actions, flow = make('24th_uan')
        unit = gs.players['self'].support[0]
        result = flow.end('opp')          # 敌方回合结束：友方回合结束触发器不得结算
        rows = [row for row in result['turn_end_board_triggers']
                if row.get('template') == 'turn_end_self_damage_if_no_death']
        self.assertEqual(rows, [], 'trigger_side=self ⇒ 只在友方回合结束触发')
        self.assertEqual(unit.damage, 0)

    def test_deterministic_two_runs(self):
        readings = []
        for _ in range(2):
            gs, actions, flow = make('24th_uan')
            unit = gs.players['self'].support[0]
            flow.end('self')
            readings.append((unit.damage, gs.players['self'].hq))
        self.assertEqual(readings[0], readings[1])


if __name__ == '__main__':
    unittest.main(verbosity=2)
