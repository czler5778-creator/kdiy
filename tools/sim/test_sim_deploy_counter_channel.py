"""部署反制通道认账＋运行时回归（W-05 第七批，轮 130）。

11 张 `actions.POST_DEPLOY_COUNTER_TEXT` 反制在 `_resolve_post_deploy_counter` 里逐张硬编码消费；
本轮认账（编译尺 `deploy_counter` 通道＋执行尺「部署反制已接线」），并给「敌方单位部署时」子族补运行时回归：
  · `km_prinz_eugen`「敌方单位部署时，将其返回卡组顶并转换为“生产”。」→ 部署单位离场、牌库顶变“生产”
  · `stranglehold`「敌方部署单位时，失去剩余指挥点。」→ 部署方指挥点归 0
  · `radar_alert`「敌方单位部署时，随机将 1 个与其花费相近的英国空军加入战场。」→ 反制方获得英国空军
判据：真实入口 `Actions.deploy` + `drain_events`；消费者证据串必须仍在 `actions.py`；未激活反制不触发。
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import actions as actions_module  # noqa: E402
import card_rule_channels as channels  # noqa: E402
import receipt_execution_coverage as rec  # noqa: E402
from actions import Actions, POST_DEPLOY_COUNTER_EVIDENCE, POST_DEPLOY_COUNTER_TEXT  # noqa: E402
from facts import CardFacts  # noqa: E402
from randomness import Rng  # noqa: E402
from scenario import build_state  # noqa: E402
from triggers import RuleRegistry  # noqa: E402

ACTIONS_SOURCE = (pathlib.Path(__file__).resolve().parent / 'actions.py').read_text(encoding='utf-8')


def make(counter_id, *, activate=True, seed=5):
    facts = CardFacts()
    gs = build_state(facts, {
        'self': {'cp': 30, 'hand': ['102nd_rifles'], 'deck': ['production_order'] * 6},
        'opp': {'cp': 10, 'deck': ['production_order'] * 6}})
    actions = Actions(gs, RuleRegistry().as_actions_rules())
    actions.deck.rng = Rng(seed)
    card = gs.new_instance(counter_id, 'opp', 'hand')
    gs.players['opp'].hand.append(card)
    card.counter_activated = activate
    inst = gs.players['self'].hand[0]
    result = actions.deploy('self', inst)
    actions.drain_events(result['event'])
    return gs, actions, inst, result, card


class ChannelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.report = rec.audit(cls.facts)
        cls.rows = {row['card_id']: row for row in cls.report['rows']}

    def test_every_deploy_counter_has_living_consumer_evidence(self):
        self.assertEqual(len(POST_DEPLOY_COUNTER_TEXT), 11)
        for counter_id, evidence in POST_DEPLOY_COUNTER_EVIDENCE.items():
            with self.subTest(counter=counter_id):
                self.assertIn(evidence, ACTIONS_SOURCE,
                              '消费者证据串被删还认账就是空头：%s' % counter_id)

    def test_all_deploy_counters_recognised_and_marked_wired(self):
        for counter_id, text in POST_DEPLOY_COUNTER_TEXT.items():
            with self.subTest(counter=counter_id):
                recognised = channels.recognized(text)
                self.assertIsNotNone(recognised, counter_id)
                self.assertEqual(recognised['channel'], 'deploy_counter')
                self.assertEqual(self.rows[counter_id]['state'], '部署反制已接线')

    def test_unknown_text_is_not_recognised(self):
        self.assertIsNone(channels.recognized('敌方单位部署时，抽 1 张牌。'))
        self.assertIsNone(channels.recognized(''))


class RuntimeTests(unittest.TestCase):
    def test_km_prinz_eugen_converts_deployed_unit_to_production(self):
        gs, actions, inst, result, card = make('km_prinz_eugen')
        self.assertTrue(result['ok'], result)
        self.assertEqual(card.zone, 'discard', '反制被消费')
        self.assertEqual(gs.players['self'].units_on_board(), [], '部署单位被移出战场')
        self.assertEqual(gs.players['self'].deck[0].card_id, 'production', '牌库顶转换为“生产”')
        self.assertIn('counter_convert_to_deck_top', [row[0] for row in gs.log])

    def test_stranglehold_zeroes_remaining_command_points(self):
        gs, actions, inst, result, card = make('stranglehold')
        self.assertTrue(result['ok'], result)
        self.assertEqual(gs.players['self'].command_points, 0)
        self.assertIn('counter_cp_lost', [row[0] for row in gs.log])
        self.assertEqual(inst.zone, 'support', '单位本身仍在场上')

    def test_radar_alert_adds_british_air_unit(self):
        gs, actions, inst, result, card = make('radar_alert')
        self.assertTrue(result['ok'], result)
        board = gs.players['opp'].units_on_board()
        self.assertEqual(len(board), 1, board)
        added = gs.facts.get(board[0].card_id)
        self.assertEqual(added.get('type') in ('fighter', 'bomber'), True, board[0].card_id)
        self.assertIn('counter_random_add', [row[0] for row in gs.log])

    def test_from_the_deep_still_destroys_deployed_unit(self):
        gs, actions, inst, result, card = make('from_the_deep')
        self.assertTrue(result['ok'], result)
        self.assertEqual(inst.zone, 'discard')
        self.assertEqual(gs.players['self'].units_on_board(), [])

    def test_inactive_counter_does_not_trigger(self):
        gs, actions, inst, result, card = make('km_prinz_eugen', activate=False)
        self.assertEqual(card.zone, 'hand')
        self.assertEqual(inst.zone, 'support', '未激活反制不改变部署')
        self.assertNotIn('counter_convert_to_deck_top', [row[0] for row in gs.log])

    def test_radar_alert_same_seed_replays_identically(self):
        readings = []
        for _ in range(2):
            gs, actions, inst, result, card = make('radar_alert', seed=9)
            readings.append([unit.card_id for unit in gs.players['opp'].units_on_board()])
        self.assertEqual(readings[0], readings[1])


if __name__ == '__main__':
    unittest.main(verbosity=2)
