"""被指向／被攻击触发的常驻能力（goal 轮 52）：`decoy_tactics`
「使 1 个单位获得伏击和冲击，且：“被敌方指向或攻击时，敌方随机弃 1 张牌。”」。

此前：尾句不是限制分句 ⇒ `plan_grant_tail` 返回 None ⇒ 静默丢弃（审计 `silent_loss`）。
本批：触发头 `被敌方指向或攻击时` 注册为授予通道（执行体 `enemy_discard`）＋新模块
`targeted_passives.on_targeted`（读印刷文本与授予片段**逐段**判定；只对**敌方**触发），
挂在**既有**两个判定点：`actions.play_order`（指向）与 `combat.attack`（攻击）。
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state
import grant_ability
import targeted_passives

CARD = 'decoy_tactics'
# 轮 149：`aerosani` 主目标伤害接通（此前主句丢失）⇒ 目标单位必须能在 2 点伤害下存活；
# 原 `102nd_rifles`（1 防）会被打死、被动判定前就离场，改用 5 防坦克。
GUARDED = 't34_1942'
# 轮 149：攻击用例保留原 1 防步兵（旧基线：目标被击杀后只触发 1 次）。
# 轮 150 复核结论："目标存活时弃牌 +2"**不是二次触发**——`decoy_tactics` 同时授予**伏击**，
# 攻击者被伏击消灭后其单位牌进入弃牌堆（+1），加上被动弃 1 张（+1）＝+2；
# `targeted_passive` 日志实测**只有 1 条**（判定点无重复）。见下方专项用例。
ATTACK_GUARDED = '102nd_rifles'
CONTROL = '101_infantry_regiment'
OPP_ORDER = 'aerosani'                 # cost 0、需要目标、无未建模条件（打在守卫单位上）
OPP_ATTACKER = 'irish_guards'


class TargetedPassiveTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _setup(self, play_card=True):
        gs = build_state(self.facts, {'self': {'cp': 30, 'hand': [CARD],
                                               'support': [GUARDED, CONTROL]},
                                      'opp': {'cp': 30, 'hand': [OPP_ORDER, 'air_superiority'],
                                              'support': [OPP_ATTACKER]}})
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        guarded = next(i for i in gs.players['self'].units_on_board() if i.card_id == GUARDED)
        if play_card:
            order = next(i for i in gs.players['self'].hand if i.card_id == CARD)
            result = actions.play_order('self', order, target=guarded)
            assert result['ok'], result
        return gs, actions, guarded

    def test_planner_takes_the_targeted_head(self):
        _main, plan = grant_ability.plan_grant_tail(self.facts.get(CARD)['effect'].strip())
        self.assertEqual(plan['kind'], 'unit_ability')
        self.assertEqual(plan['trigger_head'], '被敌方指向或攻击时')

    def test_granted_unit_exposes_the_inner(self):
        gs, _actions, guarded = self._setup()
        inner = targeted_passives.find_inner(gs, guarded)
        self.assertIsNotNone(inner, '被授予的单位应暴露内层（供判定点读取）')
        self.assertIn('弃', inner)
        control = next(i for i in gs.players['self'].units_on_board() if i.card_id == CONTROL)
        self.assertIsNone(targeted_passives.find_inner(gs, control), '未获授予的单位不得有内层（反例）')

    def test_enemy_order_targeting_it_makes_the_enemy_discard(self):
        gs, actions, guarded = self._setup()
        # 判据用**弃牌堆**：打出指令本身也会让手牌 −1，手牌计数会被污染
        before = len(gs.players['opp'].discard)
        order = next(i for i in gs.players['opp'].hand if i.card_id == OPP_ORDER)
        result = actions.play_order('opp', order, target=guarded)
        self.assertTrue(result['ok'], result)
        actions.drain_events()
        # 弃牌堆 +2＝**打出的指令牌自身**（+1）＋被动弃掉的 1 张（+1）；对照例只 +1。
        self.assertEqual(len(gs.players['opp'].discard), before + 2,
                         '敌方指向被授予单位 ⇒ 指令牌 + 随机弃 1 张')

    def test_enemy_attack_on_it_makes_the_enemy_discard(self):
        # 攻击需要前线位置（步兵/坦克须在前线才能打前线）：这里双方都上**前线**
        gs = build_state(self.facts, {'self': {'cp': 30, 'hand': [CARD],
                                               'frontline': [ATTACK_GUARDED]},
                                      'opp': {'cp': 30, 'hand': [OPP_ORDER, 'air_superiority'],
                                              'frontline': [OPP_ATTACKER]}})
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        guarded = next(i for i in gs.players['self'].units_on_board()
                       if i.card_id == ATTACK_GUARDED)
        order = next(i for i in gs.players['self'].hand if i.card_id == CARD)
        assert actions.play_order('self', order, target=guarded)['ok']
        from combat import Combat
        attacker = next(i for i in gs.players['opp'].units_on_board()
                        if i.card_id == OPP_ATTACKER)
        before = len(gs.players['opp'].discard)
        from combat import Combat
        Combat(actions).attack('opp', attacker, guarded)
        actions.drain_events()
        self.assertEqual(len(gs.players['opp'].discard), before + 1,
                         '敌方攻击被授予单位 ⇒ 随机弃 1 张（攻击不带指令牌入弃牌堆）')

    def test_passive_fires_exactly_once_when_target_survives(self):
        """轮 150 专项：目标存活时**判定点只触发一次**；弃牌 +2 的构成＝被动弃 1 ＋ 伏击消灭的攻击者牌。"""
        gs = build_state(self.facts, {'self': {'cp': 30, 'hand': [CARD],
                                               'frontline': [GUARDED]},
                                      'opp': {'cp': 30, 'hand': [OPP_ORDER, 'air_superiority'],
                                              'frontline': [OPP_ATTACKER]}})
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        guarded = next(i for i in gs.players['self'].units_on_board() if i.card_id == GUARDED)
        order = next(i for i in gs.players['self'].hand if i.card_id == CARD)
        assert actions.play_order('self', order, target=guarded)['ok']
        attacker = next(i for i in gs.players['opp'].units_on_board()
                        if i.card_id == OPP_ATTACKER)
        before = len(gs.players['opp'].discard)
        from combat import Combat
        Combat(actions).attack('opp', attacker, guarded)
        actions.drain_events()
        triggers = [row for row in gs.log if row[0] == 'targeted_passive']
        self.assertEqual(len(triggers), 1, '判定点必须只触发一次（play_order 与 combat.attack 不重复派发）')
        self.assertEqual(guarded.damage, 0, '伏击取消了对战伤害 ⇒ 目标存活')
        discarded = [card.card_id for card in gs.players['opp'].discard][:len(gs.players['opp'].discard)]
        self.assertEqual(len(gs.players['opp'].discard), before + 2)
        self.assertIn(OPP_ATTACKER, discarded, '其中 1 张是**被伏击消灭的攻击者**的单位牌')
        self.assertEqual(triggers[0][2], 'attack')

    def test_without_the_grant_nothing_is_discarded(self):
        gs, actions, _guarded = self._setup(play_card=False)
        control = next(i for i in gs.players['self'].units_on_board() if i.card_id == CONTROL)
        before = len(gs.players['opp'].discard)
        order = next(i for i in gs.players['opp'].hand if i.card_id == OPP_ORDER)
        actions.play_order('opp', order, target=control)
        actions.drain_events()
        self.assertEqual(len(gs.players['opp'].discard), before + 1,
                         '未打出 `decoy_tactics` 时只有指令牌自身进弃牌堆（反例）')

    def test_same_seed_replay_is_identical(self):
        snaps = []
        for _ in range(2):
            gs, actions, guarded = self._setup()
            order = next(i for i in gs.players['opp'].hand if i.card_id == OPP_ORDER)
            actions.play_order('opp', order, target=guarded)
            actions.drain_events()
            snaps.append(tuple(sorted(i.card_id for i in gs.players['opp'].hand)))
        self.assertEqual(snaps[0], snaps[1])


if __name__ == '__main__':
    unittest.main(verbosity=2)
