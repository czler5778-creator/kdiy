"""「主句之后的授予句」（goal 轮 48）——`special_attack`
「失去 1 个指挥点槽。使所有友方单位获得：“亡计：对敌方总部造成 1 点伤害。获得 1 个指挥点槽。”」。

此前：授予是**第二句**，`GRANT_RE` 锚定句首、`plan_grant_tail` 只认「，且：」⇒ 整段被 strip **静默丢弃**
（编译尺与执行尺都看不见）。本批新增 `grant_ability.plan_embedded_grant`（在原文里搜**未锚定**授予形状，
要求不在句首），`play_order` 在主句成功后走既有 `_grant_to_board`／`_grant_to_target`。
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state
from damage import destroy_unit
import grant_ability

CARD = 'special_attack'
FRIENDLY = ('101_infantry_regiment', '102nd_rifles')


class EmbeddedGrantTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _setup(self):
        gs = build_state(self.facts, {'self': {'cp': 30, 'slots': 3, 'hand': [CARD],
                                               'support': list(FRIENDLY)},
                                      'opp': {'cp': 30, 'support': ['irish_guards']}})
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        return gs, actions

    def test_planner_finds_the_second_sentence_grant(self):
        row = self.facts.get(CARD)
        got = grant_ability.plan_embedded_grant(row['effect'].strip())
        self.assertIsNotNone(got, '第二句的授予必须被识别（此前整段被静默丢弃）')
        _segment, plan, targets = got
        self.assertEqual(plan['kind'], 'deathrattle')
        self.assertEqual(targets, 'all_friendly')
        # 反面：句首整句授予归既有通道；无授予形状的牌返回 None
        self.assertIsNone(grant_ability.plan_embedded_grant('使所有友方单位获得：“亡计：抽 1 张牌。”'))
        self.assertIsNone(grant_ability.plan_embedded_grant('随机消灭 1 个敌方单位。'))

    def test_play_order_grants_the_deathrattle_to_friendlies_only(self):
        gs, actions = self._setup()
        order = next(i for i in gs.players['self'].hand if i.card_id == CARD)
        result = actions.play_order('self', order)
        self.assertTrue(result['ok'], result)
        granted = gs.granted_deathrattles or {}
        owners = {inst for inst, rows in granted.items() if rows}
        for unit in gs.players['self'].units_on_board():
            self.assertIn(unit.inst, owners, '%s 应获得授予亡计' % unit.card_id)
        enemy = next(i for i in gs.players['opp'].units_on_board())
        self.assertNotIn(enemy.inst, owners, '授予不得外溢到敌方')

    def test_granted_deathrattle_fires_on_a_real_death(self):
        gs, actions = self._setup()
        order = next(i for i in gs.players['self'].hand if i.card_id == CARD)
        actions.play_order('self', order)
        self.assertTrue(gs.granted_deathrattles, '先确认授予已挂上')
        victim = next(i for i in gs.players['self'].units_on_board()
                      if i.card_id == FRIENDLY[0])
        hq_before = gs.players['opp'].hq
        slots_before = gs.players['self'].slots
        destroy_unit(actions, victim, reason='守卫测试：授予亡计')
        actions.drain_events()
        self.assertEqual(gs.players['opp'].hq, hq_before - 1,
                         '亡计内层应真的对敌方总部造成 1 点伤害')
        # goal 轮 49：**多句内层已逐片段执行**（此前只跑第一句 ⇒ 轮 48 在此钉住缺口）。
        # 修法＝`death_rules` 复用印刷亡计的 `death_clause.death_fragments` 逐片段执行，
        # 片段编译不出时**记日志**（`granted_deathrattle_fragment_uncompiled`）而不是静默整条丢弃。
        # 第二句「获得 1 个指挥点槽。」依赖 `grant_cp_slot` 接受无「额外」写法（记为假设，所有者未单独裁定）。
        self.assertEqual(gs.players['self'].slots, slots_before + 1,
                         '第二句（获得 1 个指挥点槽）在逐片段执行后应真的生效')

    def test_without_the_order_nothing_is_granted(self):
        gs, _actions = self._setup()
        self.assertFalse(getattr(gs, 'granted_deathrattles', None),
                         '未打出指令时不得有授予（反例；该字段首次授予才创建）')

    def test_same_seed_replay_is_identical(self):
        snaps = []
        for _ in range(2):
            gs, actions = self._setup()
            order = next(i for i in gs.players['self'].hand if i.card_id == CARD)
            actions.play_order('self', order)
            snaps.append(tuple(sorted((inst, tuple(sorted(str(r) for r in rows)))
                                      for inst, rows in (gs.granted_deathrattles or {}).items())))
        self.assertEqual(snaps[0], snaps[1])


if __name__ == '__main__':
    unittest.main(verbosity=2)
