"""`effects_enemy_draw` 的正反用例（ITEM-0091 第二十九批，Lead 写域）。

一条模板 `damage_enemy_hq_on_draw`：「敌方每抽 N 张牌，对其总部造成 M 点伤害。」
重点：①3 张真实牌编译；②整句锚定拒绝变体；③`run` 缺 `drawn=` 时拒绝且零状态改动；
④给了 `drawn=` 时按 `drawn // N` 次触发、伤害落在**敌方**总部。
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from effect_lang import compile_all, compile_effect
from facts import CardFacts
import receipt_execution_coverage as execution_coverage
from scenario import build_state

REAL_CARDS = {'125th_rifle_regiment': (1, 1), 'bt7_1937_vet': (1, 2), 'kv1_1941': (1, 2)}
REFUSED_TEXTS = (
    '若在手中，敌方每抽 1 张牌，获得 -1 花费。',          # 同族但语义不同（手牌花费）
    '敌方每抽 1 张牌，对其总部造成 2 点伤害，并抽 1 张牌。',  # 多一个子句
    '敌方每抽 1 张牌，对友方总部造成 2 点伤害。',           # 打错总部
    '敌方每抽 1 张牌，对其总部造成伤害。',                 # 没有数值
)


class EnemyDrawPunishTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def test_real_cards_compile(self):
        for card_id, (draws, damage) in REAL_CARDS.items():
            with self.subTest(card_id=card_id):
                row = self.facts.get(card_id)
                compiled = compile_effect(row['effect'].strip(), row['type'])
                self.assertIsNotNone(compiled, row['effect'])
                self.assertEqual(compiled['name'], 'damage_enemy_hq_on_draw')
                self.assertEqual((compiled['draws'], compiled['damage']), (draws, damage))
                self.assertFalse(compiled.get('partial'),
                                 '触发（敌方抽牌时）已归类，不应是 partial')

    def test_execution_audit_recognizes_the_complete_family(self):
        rows = {row['card_id']: row for row in execution_coverage.audit(self.facts)['rows']}
        for card_id in REAL_CARDS:
            with self.subTest(card_id=card_id):
                self.assertEqual(rows[card_id]['state'], '抽牌观察者已接线')

    def test_anchor_refuses_variants(self):
        for text in REFUSED_TEXTS:
            with self.subTest(text=text):
                names = [item['name'] for item in compile_all(text)]
                self.assertNotIn('damage_enemy_hq_on_draw', names, text)

    def test_run_refuses_without_the_draw_count(self):
        gs = build_state(self.facts, {'self': {'cp': 20}, 'opp': {'cp': 20}})
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        compiled = compile_effect('敌方每抽 1 张牌，对其总部造成 2 点伤害。', 'tank')
        before = gs.players['opp'].hq
        result = compiled['run'](actions, 'self')
        self.assertFalse(result['ok'], '缺 drawn 必须拒绝')
        self.assertIn('张数', result['reason'])
        self.assertEqual(gs.players['opp'].hq, before, '拒绝时不得改动任何总部')
        self.assertEqual(actions.mutations, [])

    def test_run_damages_the_enemy_hq_per_draw(self):
        gs = build_state(self.facts, {'self': {'cp': 20}, 'opp': {'cp': 20}})
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        compiled = compile_effect('敌方每抽 1 张牌，对其总部造成 2 点伤害。', 'tank')
        own_before, enemy_before = gs.players['self'].hq, gs.players['opp'].hq
        result = compiled['run'](actions, 'self', drawn=3)
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['triggers'], 3, '抽 3 张、每 1 张触发一次')
        self.assertEqual(gs.players['opp'].hq, enemy_before - 6, '伤害必须落在敌方总部')
        self.assertEqual(gs.players['self'].hq, own_before, '本方总部不得受影响')

    def test_zero_triggers_below_the_rate(self):
        gs = build_state(self.facts, {'self': {'cp': 20}, 'opp': {'cp': 20}})
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        compiled = compile_effect('敌方每抽 3 张牌，对其总部造成 2 点伤害。', 'tank')
        self.assertIsNotNone(compiled)
        before = gs.players['opp'].hq
        result = compiled['run'](actions, 'self', drawn=2)
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['triggers'], 0)
        self.assertEqual(gs.players['opp'].hq, before, '没抽够 N 张就不该触发')


class EnemyDrawWiringTests(unittest.TestCase):
    """第三十二批：「敌方每抽 N 张牌」真的由 `Deck.draw` 派发。

    每个用例都用**新状态抽 1 张**：牌库非空 → 没有疲劳伤害，断言只反映触发本身。
    """

    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _fresh(self):
        from deck import Deck
        gs = build_state(self.facts, {'self': {'cp': 20, 'support': ['bt7_1937_vet']},
                                      'opp': {'cp': 20}})
        deck = Deck(gs, None, seed=3)
        deck.load('opp', ['102nd_rifles'] * 3)      # 给敌方一副真牌库，抽牌才不是疲劳
        deck.load('self', ['102nd_rifles'] * 3)
        return gs, deck

    def test_enemy_draw_fires_the_punisher(self):
        gs, deck = self._fresh()
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        before = gs.players['opp'].hq
        result = deck.draw('opp', 1, actions)
        self.assertEqual(result['fatigue_damage'], 0, '牌库非空，本次不该有疲劳伤害')
        self.assertEqual(len(result['drawn']), 1)
        self.assertEqual(gs.players['opp'].hq, before - 2,
                         '我方场上的 bt7（每抽 1 张 → 其总部 2 点）应造成 2 点')
        self.assertEqual(gs.draw_triggers[0]['template'], 'damage_enemy_hq_on_draw')

    def test_without_actions_the_old_behaviour_is_kept(self):
        gs, deck = self._fresh()
        before = gs.players['opp'].hq
        deck.draw('opp', 1)                   # 不传 actions
        self.assertEqual(gs.players['opp'].hq, before, '不传 actions 时不得派发任何触发')
        self.assertFalse(getattr(gs, 'draw_triggers', None))

    def test_own_draw_does_not_punish_the_enemy(self):
        gs, deck = self._fresh()
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        before = gs.players['opp'].hq
        deck.draw('self', 1, actions)          # 自己抽牌 → 罚的是"敌方抽牌"，不该触发
        self.assertEqual(gs.players['opp'].hq, before)
        self.assertFalse(getattr(gs, 'draw_triggers', None))


if __name__ == '__main__':
    unittest.main(verbosity=2)
