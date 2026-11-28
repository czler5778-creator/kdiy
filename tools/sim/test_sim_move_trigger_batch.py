"""「移至前线时」纯触发批（goal 轮 70）：族内 **16 张**单位卡的触发面。

实测缺陷（本轮证据）：这些卡**在部署时毫无反应**——不是"时机提前生效"，而是**编译到模板却没有任何
执行路径**（效果从未触发）。本轮把 `move_observer` 从白名单推广为"牌文仅一句且自指移动"的通用规则：
进入前线时，从句正文按牌文执行（时限限制层优先）。
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts, SUPPORT, FRONTLINE
from scenario import build_state
import move_observer

CASES = {
    '25_panzergrenadier': 'guard',
    '28_jger_regiment': 'ambush',
    'panzer_i_dak': 'shock',
}


class MoveTriggerBatchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _setup(self, cid, support=None):
        gs = build_state(self.facts, {'self': {'cp': 30, 'slots': 6, 'deck': ['102nd_rifles'] * 5,
                                               'hand': [cid], 'support': list(support or [])},
                                      'opp': {'cp': 30, 'slots': 6,
                                              'support': ['irish_guards'],
                                              'deck': ['102nd_rifles'] * 5}})
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def test_seventeen_cards_are_pure_move_triggers(self):
        """族清单口径：纯触发卡必须被 `pure_move_trigger` 认出来（至少覆盖本轮实测的 16 张）。"""
        ids = []
        for cid in self.facts.catalog.cards:
            card = self.facts.get(cid)
            if card.get('type') not in ('infantry', 'tank', 'artillery', 'fighter'):
                continue
            if move_observer.pure_move_trigger((card.get('effect') or '').strip()):
                ids.append(cid)
        self.assertGreaterEqual(len(ids), 16, '族内纯触发单位卡应不少于 16 张（实测）')
        for cid in ('25_panzergrenadier', 'panzer_i_dak', '7th_regiment', 'panther_a'):
            self.assertIn(cid, ids)

    def test_deploy_does_not_fire_but_move_does(self):
        for cid in CASES:
            with self.subTest(card=cid):
                gs, actions = self._setup(cid)
                unit = next(i for i in gs.players['self'].hand if i.card_id == cid)
                actions.deploy('self', unit)
                actions.drain_events()
                deployed = [i for i in gs.players['self'].units_on_board() if i.card_id == cid][-1]
                before = set(deployed.granted_keywords or ())
                self.assertNotIn(CASES[cid], before, '部署时**不得**提前生效（旧缺陷的镜像）')
                out = actions.move_zone('self', deployed, FRONTLINE)
                self.assertTrue(out['ok'], out)
                fired = out.get('move_observer') or {}
                self.assertEqual(fired.get('card_id'), cid)
                self.assertEqual(fired.get('handler'), 'body_template')
                self.assertEqual(fired['result']['keyword'], CASES[cid], '从句应授予该关键词')
                actions.drain_events()
                self.assertIn(CASES[cid], set(deployed.granted_keywords or ()),
                              '移至前线时必须真的获得该关键词')

    def test_draw_trigger_fires_on_move(self):
        cid = '7th_regiment'
        gs, actions = self._setup(cid)
        unit = next(i for i in gs.players['self'].hand if i.card_id == cid)
        actions.deploy('self', unit)
        actions.drain_events()
        deployed = [i for i in gs.players['self'].units_on_board() if i.card_id == cid][-1]
        hand_before = len(gs.players['self'].hand)
        out = actions.move_zone('self', deployed, FRONTLINE)
        actions.drain_events()
        self.assertEqual((out.get('move_observer') or {}).get('template'), 'draw')
        self.assertEqual(len(gs.players['self'].hand), hand_before + 1, '「抽 1 张牌」应真的抽到')

    def test_buff_trigger_fires_on_move(self):
        cid = '5th_infantry_regiment'
        gs, actions = self._setup(cid)
        unit = next(i for i in gs.players['self'].hand if i.card_id == cid)
        actions.deploy('self', unit)
        actions.drain_events()
        deployed = [i for i in gs.players['self'].units_on_board() if i.card_id == cid][-1]
        out = actions.move_zone('self', deployed, FRONTLINE)
        actions.drain_events()
        self.assertEqual((out.get('move_observer') or {}).get('template'), 'self_buff')
        self.assertEqual((deployed.attack_delta, deployed.defense_delta), (1, 1))

    def test_moving_back_to_support_does_not_fire(self):
        cid = '25_panzergrenadier'
        gs, actions = self._setup(cid)
        unit = next(i for i in gs.players['self'].hand if i.card_id == cid)
        actions.deploy('self', unit)
        actions.drain_events()
        deployed = [i for i in gs.players['self'].units_on_board() if i.card_id == cid][-1]
        actions.move_zone('self', deployed, FRONTLINE)
        actions.drain_events()
        out = actions.move_zone('self', deployed, SUPPORT)
        self.assertNotIn('move_observer', out, '只有**进入前线**才触发（反例）')

    def test_same_seed_replay_is_identical(self):
        snaps = []
        for _ in range(2):
            gs, actions = self._setup('25_panzergrenadier')
            unit = next(i for i in gs.players['self'].hand if i.card_id == '25_panzergrenadier')
            actions.deploy('self', unit)
            actions.drain_events()
            deployed = [i for i in gs.players['self'].units_on_board()
                        if i.card_id == '25_panzergrenadier'][-1]
            out = actions.move_zone('self', deployed, FRONTLINE)
            actions.drain_events()
            snaps.append(((out.get('move_observer') or {}).get('template'),
                          tuple(sorted(getattr(deployed, 'keywords', None) or ()))))
        self.assertEqual(snaps[0], snaps[1])


if __name__ == '__main__':
    unittest.main(verbosity=2)
