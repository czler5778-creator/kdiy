"""计数缩放模板 + 自指实例约定的行为回归（第 16 轮，口径 A ① 接线）。

两件事：
  ①**计数缩放** `self_buff_scaled`：「[部署：][前线]每有 1 个[其他][友方|敌方]<筛选>单位，
     获得一次 +N+M」→ 按**满足条件的单位个数**重复施加一次性 buff（数不到就不加）。
     覆盖实测卡：`infantry_regiment_13`（敌方单位）／`ruffians`（其他友方步兵）／
     `macchi_c_200`（其他友方空军）／`78th_steel_regiment`（**前线**敌方单位）。
  ②**自指实例约定**：形如 `buff_self_by_spent_cp`／`self_buff_scaled` 的模板声明
     `self_instance: True`，由 `DeployEffectRule` 把**被部署的卡本体**当 target 传入——
     此前这些卡永远停在「该效果需要自身实例（本单位）」（第 8～14 轮记录的"无害 11 张"的一类）。

判据（不猜）：筛选词无依据、既无阵营词又无筛选词、目标缺失 ⇒ 拒绝且**零状态改动**。
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions  # noqa: E402
from facts import CardFacts  # noqa: E402
from scenario import build_state  # noqa: E402
from triggers import RuleRegistry  # noqa: E402

import effect_lang  # noqa: E402


class CountScalingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def deploy(self, card, own_board=(), opp_board=(), opp_front=(), cp=20):
        spec = {'self': {'slots': 12, 'cp': cp, 'hand': [card], 'support': list(own_board)},
                'opp': {'slots': 12, 'cp': cp, 'hq': 20, 'support': list(opp_board),
                        'frontline': list(opp_front)}}
        gs = build_state(self.facts, spec)
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        inst = gs.players['self'].hand[0]
        result = actions.deploy('self', inst)
        if result.get('event'):
            actions.drain_events(result['event'])
        record = next((row for row in getattr(gs, 'deploy_triggers', []) or []
                       if row['card_id'] == card), None)
        return gs, inst, record

    def test_counts_enemy_units(self):
        gs, inst, record = self.deploy('infantry_regiment_13',
                                       opp_board=('102nd_rifles', '102nd_rifles'))
        self.assertEqual(record['template'], 'self_buff_scaled')
        self.assertEqual((inst.attack_delta, inst.defense_delta), (2, 2))
        self.assertEqual(record['result']['times'], 2)

    def test_zero_count_adds_nothing(self):
        gs, inst, record = self.deploy('infantry_regiment_13')
        self.assertEqual((inst.attack_delta, inst.defense_delta), (0, 0))
        self.assertEqual(record['result']['times'], 0)

    def test_other_friendly_filter_and_self_exclusion(self):
        """「其他友方步兵」必须**排除自己**（自己就是步兵，不排除会多算 1）。"""
        gs, inst, record = self.deploy('ruffians', own_board=('102nd_rifles', '102nd_rifles'))
        self.assertEqual((inst.attack_delta, inst.defense_delta), (2, 2),
                         '两个其他友方步兵 ⇒ +2+2（不把自己算进去）')

    def test_air_filter_is_by_type(self):
        gs, inst, _ = self.deploy('macchi_c_200',
                                  own_board=('hurricane_mk_i', 'hurricane_mk_i'))
        self.assertEqual((inst.attack_delta, inst.defense_delta), (2, 2))
        # 反例：友方步兵不算空军
        gs2, inst2, _ = self.deploy('macchi_c_200', own_board=('102nd_rifles',))
        self.assertEqual((inst2.attack_delta, inst2.defense_delta), (0, 0))

    def test_frontline_scope(self):
        gs, inst, record = self.deploy('78th_steel_regiment', opp_front=('102nd_rifles',))
        self.assertEqual((inst.attack_delta, inst.defense_delta), (2, 2),
                         '前线有 1 个敌方单位 ⇒ +2+2')
        self.assertIn('前线', record['result']['basis'])

    def test_self_instance_convention(self):
        """`buff_self_by_spent_cp` 此前永远拒绝；自指约定后按"花掉的剩余指挥点"加成。"""
        gs, inst, record = self.deploy('12th_infantry_regiment', cp=5)
        self.assertEqual(record['template'], 'buff_self_by_spent_cp')
        self.assertTrue(record['result']['ok'])
        cost = record['result']['spent']
        self.assertGreater(cost, 0, '必须真的花掉剩余指挥点')
        self.assertEqual((inst.attack_delta, inst.defense_delta), (cost, cost))
        self.assertEqual(gs.players['self'].command_points, 0)

    def test_ambiguous_and_unsupported_forms_are_refused(self):
        for text in ('部署：每有 1 个单位，获得一次 +1+1。',        # 无阵营词无筛选词 ⇒ 含糊
                     '部署：每有 1 个友方海军牌，获得一次 +1+1。'):  # 筛选词无依据
            with self.subTest(text=text):
                self.assertIsNone(effect_lang.compile_effect(text, 'infantry'), text)

    def test_template_declares_self_instance(self):
        compiled = effect_lang.compile_effect(
            self.facts.get('ruffians')['effect'], 'infantry')
        self.assertEqual(compiled['name'], 'self_buff_scaled')
        self.assertTrue(compiled.get('self_instance'),
                        '自指实例约定必须由模板显式声明，执行器才敢传 target')


if __name__ == '__main__':
    unittest.main(verbosity=2)
