"""「对 1 个敌方陆军或总部造成 N 点伤害，对其相邻目标造成 M 点伤害」回归（W-01 余量，轮 149）。

修复点：此前 `aerosani` 被 `adjacent_damage`（只匹配后半从句）认领 ⇒ **主目标伤害整段丢失**却仍记
「打出即结算」（半执行 + 认账偏乐观）。新模板 `damage_ground_or_hq_then_adjacent` 以**
priority_head＋combined** 吃掉整句，丢弃子句命中。
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import effect_lang  # noqa: E402
from actions import Actions  # noqa: E402
from facts import CardFacts  # noqa: E402
from scenario import build_state  # noqa: E402
from triggers import RuleRegistry  # noqa: E402

CARD = 'aerosani'


def build(opp_support=('102nd_rifles', 't34_1942', '101st_airborne')):
    facts = CardFacts()
    gs = build_state(facts, {
        'self': {'cp': 30, 'hand': [CARD], 'deck': ['production_order'] * 8},
        'opp': {'cp': 10, 'support': list(opp_support),
                'deck': ['production_order'] * 6}})
    actions = Actions(gs, RuleRegistry().as_actions_rules())
    return facts, gs, actions


def fighter(facts):
    for cid, card in facts.catalog.cards.items():
        if card.get('type') == 'fighter':
            return cid
    raise AssertionError('no fighter')


class CompileTests(unittest.TestCase):
    def test_whole_sentence_template_wins(self):
        facts = CardFacts()
        compiled = effect_lang.compile_effect(facts.get(CARD)['effect'], 'order')
        self.assertEqual(compiled['name'], 'damage_ground_or_hq_then_adjacent')
        names = [item['name'] for item in effect_lang.compile_all(facts.get(CARD)['effect'])
                 if isinstance(item, dict) and item.get('name')]
        self.assertEqual(names, ['damage_ground_or_hq_then_adjacent'],
                         '整句已完整解释，子句命中必须被丢弃')


class RuntimeTests(unittest.TestCase):
    def test_primary_and_adjacent_damage(self):
        facts, gs, actions = build()
        lane = gs.players['opp'].support
        left, tank, right = lane[0], lane[1], lane[2]
        result = actions.play_order('self', gs.players['self'].hand[0], target=tank)
        self.assertTrue(result['ok'], result)
        self.assertEqual(tank.damage, 2, '主目标受 2')
        self.assertEqual(left.damage, 2, '左相邻受 2')
        self.assertEqual(right.damage, 2, '右相邻受 2')

    def test_hq_target_hits_hq_only(self):
        facts, gs, actions = build()
        tank = gs.players['opp'].support[0]
        before = {'hq': gs.players['opp'].hq, 'tank': tank.damage}
        result = actions.play_order('self', gs.players['self'].hand[0], target='HQ')
        self.assertTrue(result['ok'], result)
        self.assertEqual(gs.players['opp'].hq, before['hq'] - 2)
        self.assertEqual(tank.damage, before['tank'], '总部目标不触发相邻伤害')

    def test_aircraft_target_refused(self):
        facts, gs, actions = build(('t34_1942', fighter(CardFacts())))
        aircraft = gs.players['opp'].support[1]
        result = actions.play_order('self', gs.players['self'].hand[0], target=aircraft)
        self.assertFalse(result['ok'], result)

    def test_missing_target_refused(self):
        facts, gs, actions = build()
        result = actions.play_order('self', gs.players['self'].hand[0])
        self.assertFalse(result['ok'], result)
        self.assertEqual([u.damage for u in gs.players['opp'].units_on_board()], [0, 0, 0])


if __name__ == '__main__':
    unittest.main(verbosity=2)
