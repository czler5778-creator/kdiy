"""额外句第三批（goal 轮 61–62，按当前允许清单）：`template_coverage_audit` 候选里"**第一句被丢**"的卡。

覆盖（清单实测一致）：`nzans`／`field_hospital`／`free_french_navy`／`pressurized_cabin`／`shelling` 等。
另含**轮 62 的修复回归**：4 张此前"整卡打不出"的卡（`mobile_defense`／`audacity`／
`imperial_weapon_no_2`／`ijn_akagi`）经"首句优先"（只在胜者要求目标、首句模板不要求时生效）修好后**都能打出**。
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts, SUPPORT
from scenario import build_state
from effect_lang import compile_effect
import order_extra_sentences

DECK_UNITS = ['102nd_rifles'] * 3
OP_COST3_UNIT = '116th_infantry_regiment'      # 行动花费恰为 3（实测卡池字段 operation_cost）


class ExtraSentenceBatch3Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _setup(self, hand, deck=None, support=None):
        gs = build_state(self.facts, {
            'self': {'cp': 30, 'slots': 6, 'deck': list(deck or DECK_UNITS),
                     'hand': list(hand), 'support': list(support or [])},
            'opp': {'cp': 30, 'slots': 6, 'support': ['irish_guards']}})
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def _play(self, card_id, **kw):
        gs, actions = self._setup([card_id], **kw)
        order = next(i for i in gs.players['self'].hand if i.card_id == card_id)
        return gs, actions, actions.play_order('self', order)

    def test_whitelist_declarations(self):
        expect = {'nzans': 'hq_defense', 'field_hospital': 'heal_group_filtered',
                  'free_french_navy': 'draw_deck_top_filtered',
                  'pressurized_cabin': 'add_named_to_hand',
                  '316th_engineer_battalion': None}
        for cid, template in expect.items():
            if template is None:
                continue
            with self.subTest(card=cid):
                self.assertEqual([e['expected_template']
                                  for e in order_extra_sentences.extras_for(cid)], [template])

    def test_nzans_gains_hq_defense(self):
        gs, _a, result = self._play('nzans')
        self.assertTrue(result['ok'], result)
        self.assertEqual([e['template'] for e in result['extra_sentences']], ['hq_defense'])
        self.assertEqual(gs.players['self'].hq, 20 + 3, '额外句：友方总部 +3 防御力')

    def test_field_hospital_fully_heals_all_friendlies(self):
        gs, actions = self._setup(['field_hospital'], support=['102nd_rifles'])
        unit = next(i for i in gs.players['self'].units_on_board())
        unit.damage = 2
        order = next(i for i in gs.players['self'].hand if i.card_id == 'field_hospital')
        result = actions.play_order('self', order)
        self.assertTrue(result['ok'], result)
        self.assertEqual([e['template'] for e in result['extra_sentences']],
                         ['heal_group_filtered'])
        self.assertEqual(unit.damage, 0, '额外句：完全修复所有友方单位')

    def test_free_french_navy_draws_from_the_deck(self):
        gs, actions = self._setup(['free_french_navy'], deck=[OP_COST3_UNIT, '102nd_rifles'])
        order = next(i for i in gs.players['self'].hand if i.card_id == 'free_french_navy')
        before_hand, before_deck = len(gs.players['self'].hand), len(gs.players['self'].deck)
        result = actions.play_order('self', order)
        self.assertTrue(result['ok'], result)
        self.assertEqual([e['template'] for e in result['extra_sentences']],
                         ['draw_deck_top_filtered'])
        self.assertEqual(len(gs.players['self'].hand), before_hand, '打出 −1、额外句 +1')
        self.assertEqual(len(gs.players['self'].deck), before_deck - 1,
                         '额外句应真的从牌库取走 1 张')

    def test_pressurized_cabin_adds_the_named_card(self):
        gs, _a, result = self._play('pressurized_cabin')
        self.assertTrue(result['ok'], result)
        self.assertEqual([e['template'] for e in result['extra_sentences']],
                         ['add_named_to_hand'])
        self.assertIn('B-29 超级堡垒',
                      [self.facts.get(i.card_id)['name'] for i in gs.players['self'].hand])

    def test_former_wrong_template_cards_are_now_playable(self):
        """轮 61 记录的 4 张「整卡打不出」：轮 63「首句优先」（经公共服务启用）修好 ⇒ 都能打出且编译到首句模板。"""
        expect = {'mobile_defense': 'add_named_to_support',
                  'audacity': 'add_named_to_support',
                  'imperial_weapon_no_2': 'named_to_deck_top',
                  'ijn_akagi': 'draw'}
        for cid, template in expect.items():
            with self.subTest(card=cid):
                row = self.facts.get(cid)
                compiled = compile_effect((row['effect'] or '').strip(), row['type'])
                self.assertEqual(compiled['name'], template)
                self.assertFalse(compiled.get('requires_target'),
                                 '首句模板不应要求目标（旧缺陷正是宽模板要求目标导致打不出）')
                gs, actions = self._setup([cid])
                order = next(i for i in gs.players['self'].hand if i.card_id == cid)
                result = actions.play_order('self', order)
                self.assertTrue(result['ok'], '%s 现在应能打出：%s' % (cid, result))

    def test_unlisted_card_still_gets_nothing(self):
        gs, actions = self._setup(['honor'])
        order = next(i for i in gs.players['self'].hand if i.card_id == 'honor')
        result = actions.play_order('self', order)
        self.assertNotIn('extra_sentences', result, '清单外的卡不得被额外句执行器动到（反例）')

    def test_same_seed_replay_is_identical(self):
        snaps = []
        for _ in range(2):
            gs, _a, result = self._play('nzans')
            snaps.append(([e['template'] for e in result['extra_sentences']],
                          gs.players['self'].hq))
        self.assertEqual(snaps[0], snaps[1])


if __name__ == '__main__':
    unittest.main(verbosity=2)
