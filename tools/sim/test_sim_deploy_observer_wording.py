"""部署观察者措辞族（第 13 轮）：`careless_talk`／`pak_36` 的**行为**验证。

依据（口径 A 第 13 轮，最低风险措辞族）：task-20 把这两张归为 EMb「已接线头缺正文形状」——
观察者头（「敌方单位部署时」）本来就有派发点，缺的是**正文形状**与模板的**同义宾语位**：
  · 牌文「…，**对其**造成 N 点伤害。」此前整卡编译为 None（模板只吃「对 1 个…造成」）；
  · `BODY_SHAPES` 也缺「对其造成 N 点伤害」这一条（目标绑定＝actor）。

本测试不看桶，只看**行为**：
  ①己方场上放 `careless_talk`，对手部署一个单位 → 该单位应受 3 点伤害；
  ②`pak_36`：对手部署**坦克**受 1 点伤害；部署**步兵**不受影响（筛选词生效）；
  ③无观察者时对手部署不受影响（反例）；
  ④`retaliation`（「友方总部受到伤害后…」）**保持未接线**——它要的是总部受击事件账本，不是措辞。
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions  # noqa: E402
from facts import CardFacts  # noqa: E402
from scenario import build_state  # noqa: E402
from triggers import RuleRegistry  # noqa: E402


class DeployObserverDamageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _deploy_enemy(self, observer, enemy_card_id):
        spec = {'self': {'slots': 12, 'cp': 20, 'hand': []},
                'opp': {'slots': 12, 'cp': 20, 'hand': [enemy_card_id]}}
        if observer:
            spec['self']['support'] = [observer]
        gs = build_state(self.facts, spec)
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        target = gs.players['opp'].hand[0]
        before_damage = target.damage
        result = actions.deploy('opp', target)
        if result.get('event'):
            actions.drain_events(result['event'])
        return gs, actions, result, before_damage

    def test_careless_talk_damages_any_enemy_unit(self):
        """3 点伤害对 1 防单位＝直接消灭（伤害记在 `inst.damage`，`current_stats` 不含伤害）。"""
        gs, actions, result, before = self._deploy_enemy('careless_talk', '102nd_rifles')
        self.assertTrue(result.get('ok'), result)
        triggers = getattr(gs, 'deploy_observer_triggers', []) or []
        self.assertTrue(triggers, '观察者必须被触发')
        self.assertEqual(triggers[0]['card_id'], 'careless_talk')
        self.assertEqual(triggers[0]['result'].get('damage'), 3)
        destroyed = [row for row in gs.log if row[0] == 'event' and row[1] == 'destroyed']
        self.assertTrue(destroyed, '3 点伤害应消灭 1 防的 102nd_rifles')
        self.assertEqual(destroyed[0][4]['damage'], 3)

    def test_pak_36_only_hits_tanks(self):
        gs, _, result, before = self._deploy_enemy('pak_36', '3_7cm_flak_37')
        self.assertTrue(result.get('ok'), result)
        tank = next(inst for inst in gs.players['opp'].units_on_board()
                    if inst.card_id == '3_7cm_flak_37')
        self.assertEqual(tank.damage, 1, 'pak_36 对敌方坦克造成 1 点伤害（记在 damage）')

        gs2, _, result2, before2 = self._deploy_enemy('pak_36', '102nd_rifles')
        self.assertTrue(result2.get('ok'), result2)
        infantry = next(inst for inst in gs2.players['opp'].units_on_board()
                        if inst.card_id == '102nd_rifles')
        self.assertEqual(infantry.damage, 0,
                         'pak_36 的筛选词是坦克 ⇒ 步兵不受伤害')

    def test_without_observer_nothing_happens(self):
        gs, _, result, before = self._deploy_enemy(None, '102nd_rifles')
        self.assertTrue(result.get('ok'), result)
        deployed = next(inst for inst in gs.players['opp'].units_on_board()
                        if inst.card_id == '102nd_rifles')
        self.assertEqual(deployed.damage, 0, '没有观察者时不得有人受伤')
        self.assertFalse(getattr(gs, 'deploy_observer_triggers', None),
                         '没有观察者时不得有观察者触发记录')

    def test_retaliation_stays_unwired(self):
        """`retaliation`「友方总部受到伤害后，对敌方总部造成同等伤害。」缺的是**事件账本**，不是措辞。"""
        from event_program import plan_deploy, plan_event
        text = self.facts.get('retaliation')['effect']
        self.assertIsNone(plan_deploy(text), 'retaliation 不得被部署观察者规则吃掉')
        self.assertIsNone(plan_event('deploy', text))

    def test_shapes_and_templates_agree(self):
        """形状表的 target 绑定必须与模板的 `requires_target` 一致（同 `plan_body` 的口径）。"""
        import effect_lang
        from event_program import plan_body
        steps = plan_body('对其造成 3 点伤害。')
        self.assertIsNotNone(steps)
        template, _, binding = steps[0]
        self.assertEqual(template, 'damage_any_unit')
        self.assertEqual(binding, 'actor')
        compiled = effect_lang.compile_effect('对其造成 3 点伤害。', 'order')
        self.assertTrue(compiled.get('requires_target'),
                        '绑定 actor 的模板必须真的需要目标')


if __name__ == '__main__':
    unittest.main(verbosity=2)
