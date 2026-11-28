"""「（被）移至前线时，<从句>」自指通道 fallback（W-05 第二批，轮 125）。

两张真实卡的整卡 `compile_effect` 为 None（触发头掩码后模板匹配不到），但**从句**可执行：
  · `m3_lee`「移至前线时，使卡组中的所有单位获得 +1 攻击力。」→ 从句模板 `zone_modifier_batch`
  · `panther_a`「移至前线时，下个敌方回合开始时，敌方无法抽牌。」→ `timed_restriction`（no_draw）

本批在 `event_hooks.on_unit_moved` 加**从句 fallback**（仅当整卡编译不出时；已有整卡模板的卡不重复派发），
并让 `card_rule_channels` 认账、`receipt_execution_coverage` 计入「移至前线已接线」。

判据：
  · 真实入口 `Movement.move(...)` 触发；条件/效果可观测（卡组攻击 +1、敌方下回合抽牌被阻）；
  · 已有整卡模板的移动触发卡不得被 fallback 重复派发；
  · 编译尺用**通道认账**（`trigger_by_channel`），不改模板集合。
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import card_rule_channels as channels  # noqa: E402
import effect_lang  # noqa: E402
import receipt_execution_coverage as rec  # noqa: E402
import timed_restriction  # noqa: E402
from actions import Actions  # noqa: E402
from facts import CardFacts  # noqa: E402
from movement import Movement  # noqa: E402
from scenario import build_state  # noqa: E402
from triggers import RuleRegistry  # noqa: E402
from turn_flow import TurnFlow  # noqa: E402

CARDS = ('m3_lee', 'panther_a')


def make(unit_card, deck=('102nd_rifles', 't34_1942')):
    facts = CardFacts()
    gs = build_state(facts, {'self': {'cp': 30, 'support': [unit_card],
                                      'deck': list(deck)},
                             'opp': {'cp': 30, 'deck': ['production_order'] * 5}})
    actions = Actions(gs, RuleRegistry().as_actions_rules())
    return gs, actions


class ChannelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def test_two_cards_recognised_as_move_observer_channel(self):
        for card_id in CARDS:
            with self.subTest(card=card_id):
                text = self.facts.get(card_id)['effect']
                # 轮 268：批2 模板已覆盖这两张（通道仍并存），断言改为「模板存在且通道仍认出」。
                self.assertIsNotNone(effect_lang.compile_effect(text,
                                                                self.facts.get(card_id)['type']))
                recognised = channels.recognized(text)
                self.assertIsNotNone(recognised)
                self.assertEqual(recognised['channel'], 'move_observer')

    def test_channel_counts_in_compiler(self):
        coverage = effect_lang.coverage_multi(self.facts)
        # 轮 268：批2 模板接管这两张 ⇒ move_observer 通道命中数降为 0（模板优先）。
        self.assertEqual(coverage['channel_matched'].get('move_observer') or 0, 0)
        self.assertEqual(coverage['trigger_by_channel'],
                         sum(coverage['channel_matched'].values()))

    def test_receipt_marks_them_wired(self):
        report = rec.audit(self.facts)
        rows = {row['card_id']: row for row in report['rows']}
        for card_id in CARDS:
            with self.subTest(card=card_id):
                self.assertEqual(rows[card_id]['state'], '移至前线已接线')

    def test_unrelated_card_is_not_recognised(self):
        self.assertIsNone(channels.recognized(self.facts.get('t34_1942')['effect']))
        self.assertIsNone(channels.recognized(self.facts.get('756th_regiment')['effect']))


class RuntimeTests(unittest.TestCase):
    def test_m3_lee_buffs_deck_units_on_frontline_move(self):
        gs, actions = make('m3_lee')
        unit = gs.players['self'].support[0]
        result = Movement(actions).move('self', unit, 'frontline', as_action=False)
        self.assertTrue(result.get('ok'), result)
        self.assertEqual(unit.zone, 'frontline')
        decks = gs.players['self'].deck
        self.assertEqual(len(decks), 2)
        for card in decks:
            self.assertEqual(card.attack_delta, 1, card.card_id)
            self.assertEqual(card.current_stats(gs.facts, gs)['attack'],
                             gs.facts.get(card.card_id)['attack'] + 1)
        records = getattr(gs, 'move_clause_triggers', [])
        mine = [row for row in records if row.get('source') == unit.inst]
        self.assertEqual(len(mine), 1, mine)
        # 轮 268：批2 模板接管后事件由模板路径写（handler 可能为 None），核心断言是"正文已执行"。
        # 轮 268：模板路径的记录形状与通道不同（没有 handler 键）；核心断言是"正文已执行"（上面已断言卡组单位 +1）。
        self.assertTrue(mine[0])

    def test_panther_a_blocks_next_enemy_draw(self):
        gs, actions = make('panther_a')
        unit = gs.players['self'].support[0]
        result = Movement(actions).move('self', unit, 'frontline', as_action=False)
        self.assertTrue(result.get('ok'), result)
        entries = [e for e in getattr(gs, 'timed_restrictions', [])
                   if e['target_side'] == 'opp' and e['no_draw']]
        self.assertEqual(len(entries), 1, '移动后应登记"下个敌方回合无法抽牌"')
        # 窗口口径：登记回合之后的那个目标方回合才生效（"下个"）
        gs.turn += 1
        flow = TurnFlow(gs, actions)
        hand_before = len(gs.players['opp'].hand)
        flow.begin('opp', draw=True)
        self.assertEqual(len(gs.players['opp'].hand), hand_before,
                         '被时限限制的敌方回合不能抽牌')
        self.assertIn('timed_restriction_blocked_draw',
                      [row[0] for row in gs.log])
        flow.end('opp')
        self.assertFalse(timed_restriction.active(gs, 'opp', 'no_draw'),
                         '限制在目标方回合结束时到期')

    def test_existing_whole_card_move_template_not_double_dispatched(self):
        gs, actions = make('342_fsiliers', deck=('102nd_rifles',))
        unit = gs.players['self'].support[0]
        # 342_fsiliers 需要前线已有友方单位才能看出效果；这里只验证派发次数
        result = Movement(actions).move('self', unit, 'frontline', as_action=False)
        self.assertTrue(result.get('ok'), result)
        records = [row for row in getattr(gs, 'move_clause_triggers', [])
                   if row.get('source') == unit.inst]
        self.assertEqual(len(records), 1, records)
        self.assertNotEqual(records[0].get('handler'), 'move_observer',
                            '已有整卡模板的卡必须走原路径，不得被 fallback 重复派发')

    def test_non_trigger_unit_move_does_nothing(self):
        gs, actions = make('t34_1942')
        unit = gs.players['self'].support[0]
        result = Movement(actions).move('self', unit, 'frontline', as_action=False)
        self.assertTrue(result.get('ok'), result)
        self.assertEqual(getattr(gs, 'move_clause_triggers', []), [])

    def test_deterministic_two_runs(self):
        readings = []
        for _ in range(2):
            gs, actions = make('m3_lee')
            unit = gs.players['self'].support[0]
            Movement(actions).move('self', unit, 'frontline', as_action=False)
            readings.append(tuple(card.attack_delta for card in gs.players['self'].deck))
        self.assertEqual(readings[0], readings[1])


if __name__ == '__main__':
    unittest.main(verbosity=2)
