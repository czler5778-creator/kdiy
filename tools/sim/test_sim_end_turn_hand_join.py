"""轮 173 守卫：`ki61ii_tony`——敌方回合结束按指挥点从手牌加入战场（R43）。"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts, SUPPORT
from scenario import build_state
from effect_lang import compile_effect
import effects_end_turn_hand_join as etj

CARD = 'ki61ii_tony'
FILLER = '101_infantry_regiment'


class EndTurnHandJoinTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _setup(self, cp=7, support=()):
        gs = build_state(self.facts, {'self': {'cp': cp, 'slots': 12,
                                               'deck': ['102nd_rifles'] * 6,
                                               'hand': [CARD], 'support': list(support)},
                                      'opp': {'cp': 20, 'slots': 12,
                                              'deck': ['102nd_rifles'] * 6}})
        gs.active = 'self'
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def test_binds_to_end_turn_join_template(self):
        text = (self.facts.get(CARD).get('effect') or '').strip()
        compiled = compile_effect(text, 'fighter')
        self.assertIsNotNone(compiled, '触发从句掩码形必须被接受（〇+ 分支）')
        self.assertEqual(compiled['name'], 'end_turn_hand_join')
        self.assertEqual(compiled['cost'], 7)

    def test_joins_and_pays_when_enemy_turn_ends(self):
        gs, actions = self._setup(cp=7)
        rows = etj.resolve(actions, ended_side='opp')      # 敌方回合结束 ⇒ 我方手牌加入
        actions.drain_events()
        self.assertEqual(len(rows), 1)
        self.assertTrue(rows[0]['result']['ok'], rows)
        self.assertEqual(rows[0]['result']['paid'], 7)
        self.assertEqual(gs.players['self'].command_points, 0)
        units = [i.card_id for i in gs.players['self'].units_on_board()]
        self.assertIn(CARD, units)
        self.assertNotIn(CARD, [i.card_id for i in gs.players['self'].hand])

    def test_stays_in_hand_when_command_points_insufficient(self):
        gs, actions = self._setup(cp=6)
        rows = etj.resolve(actions, ended_side='opp')
        actions.drain_events()
        self.assertFalse(rows[0]['result']['ok'])
        self.assertIn('指挥点不足', rows[0]['result']['reason'])
        self.assertEqual(gs.players['self'].command_points, 6, '不足 ⇒ 不扣费')
        self.assertIn(CARD, [i.card_id for i in gs.players['self'].hand], '不足 ⇒ 留在手牌')

    def test_stays_in_hand_when_support_is_full(self):
        gs, actions = self._setup(cp=7)
        # 编程填满支援阵线（阵线容量随引擎配置，不硬编码张数）
        lane = gs.players['self'].support
        while any(slot is None for slot in lane):
            index = lane.index(None)
            unit = gs.new_instance(FILLER, 'self', SUPPORT)
            gs.players['self'].place(unit, SUPPORT, index)
        self.assertEqual(gs.players['self'].free_slots(SUPPORT), 0, '夹具体检：支援阵线已满')
        rows = etj.resolve(actions, ended_side='opp')
        actions.drain_events()
        self.assertFalse(rows[0]['result']['ok'])
        self.assertIn('支援阵线已满', rows[0]['result']['reason'])
        self.assertEqual(gs.players['self'].command_points, 7, '满 ⇒ 不扣费')
        self.assertIn(CARD, [i.card_id for i in gs.players['self'].hand])

    def test_turn_flow_end_calls_the_join_layer(self):
        source = (pathlib.Path(__file__).resolve().parent / 'turn_flow.py').read_text(encoding='utf-8')
        self.assertIn('end_turn_hand_join', source,
                      '回合结束派发点必须真实调用本层（否则"已接线"没有落点）')

    def test_same_seed_replay_is_identical(self):
        snaps = []
        for _ in range(2):
            gs, actions = self._setup(cp=7)
            rows = etj.resolve(actions, ended_side='opp')
            actions.drain_events()
            snaps.append((rows[0]['result'].get('ok'), gs.players['self'].command_points,
                          tuple(i.card_id for i in gs.players['self'].units_on_board())))
        self.assertEqual(snaps[0], snaps[1])


if __name__ == '__main__':
    unittest.main(verbosity=2)
