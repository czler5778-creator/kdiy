"""部署路径的「未建模条件」fail-closed 守卫回归（第十批）。

依据 task-16 的逐卡行为裁定（`artifacts/sim/condition-drop-adjudication-20261008/adjudication.json`）：
本层此前**没有** `_UNMODELED_COND_RE` 守卫（`turn_flow`／`event_hooks`／`death_rules` 都有），
于是含条件的部署正文会被编译成**次句**的模板并无条件执行。实测四张：
`17_pounder`（无条件抽牌、首句压制不执行）／`15th_wolves_regiment`（友敌两支都抽 2 张）／
`62nd_armored_infantry`（条件为假仍加牌）／`yokosuka_e14y`（cp=3 仍抽牌）。

判据：**带条件标记的部署正文一律零状态改动**；不带条件的部署正文行为不变。
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions  # noqa: E402
from facts import CardFacts  # noqa: E402
from scenario import build_state  # noqa: E402
from triggers import RuleRegistry  # noqa: E402

import deploy_effects  # noqa: E402

# task-16 确认丢条件的 4 张（此前会无条件执行次句）
CONDITION_DROP_CARDS = ('17_pounder', '15th_wolves_regiment',
                        '62nd_armored_infantry')  # 219 迁移：yokosuka 条件句移除
# 不带条件标记的对照卡（行为必须不变）
UNCONDITIONAL_CONTROLS = ('15_cm_autokanone', '35_grenadier_vet')


class DeployConditionGuardTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def deploy(self, card_id, extra=None):
        spec = {'self': {'slots': 12, 'cp': 20, 'hand': [card_id]},
                'opp': {'slots': 12, 'cp': 20, 'hq': 20}}
        for side, block in (extra or {}).items():
            spec[side].update(block)
        gs = build_state(self.facts, spec)
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        result = actions.deploy('self', gs.players['self'].hand[0])
        if result.get('event'):
            actions.drain_events(result['event'])
        return gs, actions, result

    def test_condition_bearing_deploy_effects_change_nothing(self):
        for card_id in CONDITION_DROP_CARDS:
            with self.subTest(card=card_id):
                gs, actions, result = self.deploy(card_id)
                records = [row for row in getattr(gs, 'deploy_triggers', []) or []
                           if row['card_id'] == card_id]
                self.assertTrue(result.get('ok'), (card_id, result))
                self.assertTrue(records, card_id)
                for record in records:
                    self.assertFalse((record['result'] or {}).get('ok'),
                                     '%s 含未建模条件，必须 fail-closed' % card_id)
                    self.assertIn('未建模条件', (record['result'] or {}).get('reason', ''))
                self.assertEqual(gs.players['opp'].hq, 20,
                                 '%s 的部署效果必须零状态改动' % card_id)
                self.assertEqual(len(gs.players['self'].hand), 0,
                                 '%s 不得抽牌/加牌' % card_id)

    def test_17_pounder_no_longer_draws_unconditionally(self):
        """task-16 点名的案例：此前三支（无目标/步兵/坦克）读数完全一致都抽 1 张。"""
        gs, _, _ = self.deploy('17_pounder')
        self.assertEqual(len(gs.players['self'].hand), 0,
                         '条件未建模 ⇒ 不得无条件抽牌（改前 hand=1）')

    def test_unconditional_deploy_effects_still_execute(self):
        """对照：不带条件标记的部署正文行为不变（否则就是把守卫做成一刀切）。

        用 `332nd_engineer_regiment`（「部署：额外获得 1 个指挥点槽。使友方总部获得 +2 防御力。」，
        无 若/如果/否则）——它的部署效果应照常执行；同时断言**没有**被判成未建模条件。
        """
        gs, _, result = self.deploy('332nd_engineer_regiment')
        self.assertTrue(result.get('ok'), result)
        records = [row for row in getattr(gs, 'deploy_triggers', []) or []
                   if row['card_id'] == '332nd_engineer_regiment']
        self.assertTrue(records, '无条件的部署效果必须有执行记录')
        outcome = records[0]['result'] or {}
        self.assertNotIn('未建模条件', outcome.get('reason') or '',
                         '无条件的部署正文不得被守卫挡下')
        self.assertTrue(outcome.get('ok'), outcome)

    def test_guard_source_matches_the_other_paths(self):
        """守卫必须与 turn_flow 的同名常量同源（同口径），不是本层另写一份。"""
        import turn_flow
        self.assertEqual(deploy_effects._UNMODELED_COND_RE.pattern,
                         turn_flow._UNMODELED_COND_RE.pattern)


if __name__ == '__main__':
    unittest.main(verbosity=2)
