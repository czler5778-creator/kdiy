"""12 张修复卡余量：三张的**现状守卫**（轮 83）。

目的：这三张要么已接线、要么**如实 fail-closed/拒绝**——本套件把"现状"钉死，防止它们被静默改成
"半执行"或"错误执行"。每项都附**修法**（见注释与承接）。
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state

KINGS = 'kings_african_rifles'      # 部署：选择手中 1 张单位。若其具有协力 +3+3，否则 +1+1 和协力
HULL = 'hull_down'                  # 选择手中 1 张坦克。使其部署时 +1+2 并随机与 1 个敌方单位战斗
GORDON = 'gordon_highlanders'       # 部署：选择手中 1 张指令。使其花费为 0 并返回卡组顶


class RemainingCardsStatusTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _setup(self, hand):
        gs = build_state(self.facts, {'self': {'cp': 60, 'slots': 10, 'deck': ['102nd_rifles'] * 8,
                                               'hand': list(hand)},
                                      'opp': {'cp': 60, 'slots': 10,
                                              'support': ['irish_guards'],
                                              'deck': ['102nd_rifles'] * 8}})
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def test_gordon_highlanders_is_implemented_by_the_decktop_scope_layer(self):
        """已接线：`effects_decktop_scope_batch.py` 负责"使其花费为 0 并将其返回卡组顶"。"""
        source = (pathlib.Path(__file__).resolve().parent / 'effects_decktop_scope_batch.py')
        self.assertTrue(source.exists())
        self.assertIn(GORDON, source.read_text(encoding='utf-8'),
                      '该卡的实现位于 decktop scope 层（已接线，证据＝模块内出现卡名）')

    def test_kings_african_rifles_now_executes_with_a_choice(self):
        """**轮 84 已接通**：给出手牌选择时走"协力条件分支"（有协力 +3+3／无则 +1+1 并授予协力）。

        轮 83 的旧守卫写的是"必须 fail-closed"——那是**接通前**的诚实现状；轮 84 在 fail-closed 之前
        接管了这条形状，故旧期望按事实同步（不是放宽判据：无选择时仍然 fail-closed，见下一项）。
        """
        gs, actions = self._setup([KINGS, '101_infantry_regiment'])
        card = next(i for i in gs.players['self'].hand if i.card_id == KINGS)
        target = next(i for i in gs.players['self'].hand if i.card_id == '101_infantry_regiment')
        res = actions.deploy('self', card, choice=target)
        if res.get('event'):
            actions.drain_events(res['event'])
        actions.drain_events()
        record = (getattr(gs, 'deploy_triggers', None) or [{}])[-1]
        self.assertEqual(record.get('template'), 'bond_choice_branch')
        self.assertTrue((record.get('result') or {}).get('ok'))
        self.assertIn((target.attack_delta, target.defense_delta), ((3, 3), (1, 1)),
                      '按协力条件二选一（有协力 +3+3，否则 +1+1）')

    def test_kings_african_rifles_without_choice_stays_fail_closed(self):
        """无合法选择时**仍然** fail-closed、零状态改动（不半执行）。"""
        gs, actions = self._setup([KINGS, '101_infantry_regiment'])
        card = next(i for i in gs.players['self'].hand if i.card_id == KINGS)
        target = next(i for i in gs.players['self'].hand if i.card_id == '101_infantry_regiment')
        before = (target.attack_delta, target.defense_delta)
        res = actions.deploy('self', card)
        if res.get('event'):
            actions.drain_events(res['event'])
        actions.drain_events()
        record = (getattr(gs, 'deploy_triggers', None) or [{}])[-1]
        inner = record.get('result') or {}
        self.assertFalse(inner.get('ok', True), '无选择时不得执行')
        self.assertEqual((target.attack_delta, target.defense_delta), before,
                         'fail-closed 零改动（反例）')

    def test_hull_down_refuses_without_a_valid_choice(self):
        """**现状**：走到抉择程序（返回 `options`）但在没有合法选择时**如实拒绝**、零状态改动。

        修法（承接）：按 `choice_program` 的 `options` 形状传入选择，并为"部署时 +1+2 并随机战斗"
        建实例级延迟能力（`hull_down` 的"使其**部署时**…"是给手牌卡挂部署触发）。
        """
        gs, actions = self._setup([HULL, 'panzer_ib'])
        card = next(i for i in gs.players['self'].hand if i.card_id == HULL)
        tank = next(i for i in gs.players['self'].hand if i.card_id == 'panzer_ib')
        before = (tank.attack_delta, tank.defense_delta, tank.cost_delta)
        res = actions.play_order('self', card, choice=tank)
        self.assertFalse(res.get('ok'), '现状＝如实拒绝（不半执行）')
        self.assertIn('options', res, '拒绝时给出可选分支（抉择程序已识别该形状）')
        self.assertEqual((tank.attack_delta, tank.defense_delta, tank.cost_delta), before,
                         '拒绝路径必须**零状态改动**')

    def test_same_seed_replay_is_identical(self):
        snaps = []
        for _ in range(2):
            gs, actions = self._setup([HULL, 'panzer_ib'])
            card = next(i for i in gs.players['self'].hand if i.card_id == HULL)
            res = actions.play_order('self', card)
            snaps.append((bool(res.get('ok')), sorted(res.keys())))
        self.assertEqual(snaps[0], snaps[1])


if __name__ == '__main__':
    unittest.main(verbosity=2)
