"""攻击时反制通道认账＋运行时回归（W-05 第六批，轮 129）。

14 张 `combat.ATTACK_COUNTER_TEXT` 反制在 `Combat.attack` 的激活反制循环里逐张硬编码消费；本轮只做
**认账**（编译尺 `attack_counter` 通道＋执行尺「攻击时反制已接线」），并给「敌方单位攻击时」子族补运行时回归：
  · `cold_trap`「敌方单位攻击时，加入 1 张“游击队员”，使其成为攻击目标。」→ 改打新 token
  · `sniped`「敌方单位攻击时，将其变为 2/2。」→ 攻击者先被改成 2/2，本次伤害 2
  · `friendly_fire`「敌方单位攻击时，随机将攻击伤害转移至 1 个其他敌方目标。」→ 伤害转到攻击者一方
判据：真实入口 `Combat.attack`；消费者证据串必须仍在 `combat.py`；未激活反制不触发。
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import card_rule_channels as channels  # noqa: E402
import effect_lang  # noqa: E402
import receipt_execution_coverage as rec  # noqa: E402
from actions import Actions  # noqa: E402
from combat import ATTACK_COUNTER_EVIDENCE, ATTACK_COUNTER_TEXT, Combat  # noqa: E402
from facts import CardFacts  # noqa: E402
from randomness import Rng  # noqa: E402
from scenario import build_state  # noqa: E402
from triggers import RuleRegistry  # noqa: E402

COMBAT_SOURCE = (pathlib.Path(__file__).resolve().parent / 'combat.py').read_text(encoding='utf-8')


def make(counter_id, *, activate=True, attacker_card='t34_1942', seed=3):
    facts = CardFacts()
    gs = build_state(facts, {
        'self': {'cp': 30, 'frontline': [attacker_card],
                 'support': ['102nd_rifles'], 'deck': ['production_order'] * 6},
        'opp': {'cp': 30, 'support': ['t34_1942'],
                'deck': ['production_order'] * 6}})
    actions = Actions(gs, RuleRegistry().as_actions_rules())
    actions.deck.rng = Rng(seed)
    card = gs.new_instance(counter_id, 'opp', 'hand')
    gs.players['opp'].hand.append(card)
    card.counter_activated = activate
    attacker = gs.players['self'].frontline[0]
    target = gs.players['opp'].support[0]
    result = Combat(actions).attack('self', attacker, target=target)
    return gs, actions, attacker, target, result, card


class ChannelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.report = rec.audit(cls.facts)
        cls.rows = {row['card_id']: row for row in cls.report['rows']}

    def test_every_attack_counter_has_living_consumer_evidence(self):
        self.assertEqual(len(ATTACK_COUNTER_TEXT), 13)  # 219 迁移：tactical_retreat 改指令
        for counter_id, evidence in ATTACK_COUNTER_EVIDENCE.items():
            with self.subTest(counter=counter_id):
                self.assertIn(evidence, COMBAT_SOURCE,
                              '消费者证据串被删还认账就是空头：%s' % counter_id)

    def test_all_attack_counters_recognised_and_marked_wired(self):
        for counter_id, text in ATTACK_COUNTER_TEXT.items():
            with self.subTest(counter=counter_id):
                recognised = channels.recognized(text)
                self.assertIsNotNone(recognised, counter_id)
                self.assertEqual(recognised['channel'], 'attack_counter')
                self.assertEqual(self.rows[counter_id]['state'], '攻击时反制已接线')

    def test_compiler_ruler_counts_channel(self):
        coverage = effect_lang.coverage_multi(self.facts)
        # 轮 231：让位守卫收窄后，编译不出、必须走通道认账的反制卡为 5 张。
        self.assertEqual(coverage['channel_matched'].get('attack_counter'), 5,
                         '编译不出的 5 张走通道认账（其余编译可命中模板）')

    def test_unknown_text_is_not_recognised(self):
        self.assertIsNone(channels.recognized('敌方单位攻击时，抽 1 张牌。'))
        self.assertIsNone(channels.recognized(''))


class RuntimeTests(unittest.TestCase):
    def test_cold_trap_redirects_attack_to_new_token(self):
        gs, actions, attacker, target, result, card = make('cold_trap')
        self.assertTrue(result['ok'], result)
        self.assertEqual(card.zone, 'discard', '反制被消费')
        self.assertEqual(result['target'], 'sissi#%s' % result['target'].split('#')[1]
                         if isinstance(result['target'], str) and '#' in result['target']
                         else result['target'])
        self.assertTrue(str(result['target']).startswith('sissi'), result['target'])
        self.assertEqual(target.damage, 0, '原目标未被攻击')
        self.assertIn('counter_redirect_attack', [row[0] for row in gs.log])

    def test_sniped_sets_attacker_to_two_two_before_damage(self):
        gs, actions, attacker, target, result, card = make('sniped')
        self.assertTrue(result['ok'], result)
        stats = attacker.current_stats(gs.facts, gs)
        self.assertEqual((stats['attack'], stats['defense']), (2, 2))
        self.assertEqual(result['damage'], 2, '本次攻击伤害取 2')
        self.assertEqual(result['damage_dealt'], 2)
        self.assertEqual(target.damage, 2)

    def test_friendly_fire_moves_damage_to_attacker_side(self):
        gs, actions, attacker, target, result, card = make('friendly_fire')
        self.assertTrue(result['ok'], result)
        self.assertEqual(card.zone, 'discard')
        self.assertIn('redirected_to', result)
        self.assertEqual(target.damage, 0, '原目标未被伤害')
        redirected = result['redirected_to']
        if redirected == 'self:HQ':
            self.assertEqual(gs.players['self'].hq, 15)
        else:
            victim = gs.find(redirected.split(':')[1] if ':' in redirected else redirected)
            self.assertIsNotNone(victim)

    def test_same_seed_replays_identically(self):
        readings = []
        for _ in range(2):
            gs, actions, attacker, target, result, card = make('friendly_fire', seed=11)
            readings.append((result.get('redirected_to'), gs.players['self'].hq))
        self.assertEqual(readings[0], readings[1])

    def test_inactive_counter_does_not_trigger(self):
        gs, actions, attacker, target, result, card = make('sniped', activate=False)
        self.assertTrue(result['ok'], result)
        self.assertEqual(card.zone, 'hand')
        self.assertNotIn('counter_set_stats', [row[0] for row in gs.log])
        self.assertEqual(result['damage'], 5, '未激活反制不改变攻击')


if __name__ == '__main__':
    unittest.main(verbosity=2)
