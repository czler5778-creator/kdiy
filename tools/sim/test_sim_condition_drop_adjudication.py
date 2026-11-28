"""条件丢弃族逐卡行为裁定（task-16 交付；第十批由 Lead **重定向到修好后的行为**）。

重定向原因（必读）
------------------
task-16 用真实执行读数裁定出：**确认丢条件 4 张／无害 11 张／误报 1 张**，并定位根因——
`_UNMODELED_COND_RE` 守卫存在于 `turn_flow`／`event_hooks`／`death_rules`，**`deploy_effects` 独缺**，
于是「部署：压制 1 个敌方单位。若是坦克，抽 1 张牌。」被编译成次句 `draw` 并**无条件抽牌**
（`17_pounder` 三支读数完全一致、`15th_wolves_regiment` 友敌两支都抽 2 张、
`62nd_armored_infantry` 条件为假仍加牌、`yokosuka_e14y` cp=3 仍抽牌）。

Lead 据此给 `DeployEffectRule.apply` 接上同一守卫（同源常量＋测试钉住）。因此本文件随之重定向：
**原先作为"缺陷读数"的断言，现在改为"缺陷已修"的断言**；task-16 的原始逐字读数与三档结论
保留在 `artifacts/sim/condition-drop-adjudication-20261008/adjudication.json`（历史留档，不改写）。

现在钉住五件事
--------------
  ①4 张确认丢条件卡在部署路径上**零状态改动**（理由含「未建模条件」）；
  ②11 张"无害"卡同样被守卫挡下（它们本来就不改状态，属另一类缺口：缺目标/选择机制）；
  ③`stubborn_defense` 仍由受击路径的条件守卫 fail-closed（条件被**尊重**，不是丢弃）；
  ④"首句无落点"那 15 张由 `turn_flow` 的守卫 fail-closed，**与部署路径不同族**；
  ⑤原始证据文件存在、且记录的是历史读数（`source_stable_during_run`）。
"""
import json
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions  # noqa: E402
from facts import CardFacts  # noqa: E402
from scenario import build_state  # noqa: E402
from triggers import RuleRegistry  # noqa: E402

EVIDENCE = pathlib.Path(__file__).resolve().parents[2] / 'artifacts' / 'sim' \
    / 'condition-drop-adjudication-20261008' / 'adjudication.json'
CONFIRMED_DROP = ('17_pounder', '15th_wolves_regiment', '62nd_armored_infantry')  # 219 迁移：yokosuka 条件句移除，部署即预报
HARMLESS = ('327th_pathfinders', '40_panzergrenadier', '74_panzergrenadier',
            'b6n_tenzan', 'barracuda', 'blackburn_skua_mk_ii', 'devils_brigade',
            'kings_african_rifles', 'pak_40', '17th_infantry_brigade')


class ConditionDropAdjudicationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def deploy(self, card_id):
        gs = build_state(self.facts, {'self': {'slots': 12, 'cp': 20, 'hand': [card_id]},
                                      'opp': {'slots': 12, 'cp': 20, 'hq': 20}})
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        result = actions.deploy('self', gs.players['self'].hand[0])
        if result.get('event'):
            actions.drain_events(result['event'])
        records = [row for row in getattr(gs, 'deploy_triggers', []) or []
                   if row['card_id'] == card_id]
        return gs, result, records

    def test_confirmed_drop_cards_are_now_fail_closed(self):
        for card_id in CONFIRMED_DROP:
            with self.subTest(card=card_id):
                gs, result, records = self.deploy(card_id)
                self.assertTrue(result.get('ok'), (card_id, result))
                self.assertTrue(records, card_id)
                outcome = records[0]['result'] or {}
                self.assertFalse(outcome.get('ok'), (card_id, outcome))
                # 轮 272：这批卡改由静态批2 的部署组合执行（先预检后执行）⇒ 拒绝理由变为
                # 「分句需要目标但未给出（不半执行）」；共同约束仍是**零状态改动**。
                self.assertTrue(('未建模条件' in (outcome.get('reason') or ''))
                                or ('不半执行' in (outcome.get('reason') or '')), card_id)
                self.assertEqual(gs.players['opp'].hq, 20, card_id)
                self.assertEqual(len(gs.players['self'].hand), 0, card_id)

    def test_17_pounder_no_longer_draws(self):
        gs, _, _ = self.deploy('17_pounder')
        self.assertEqual(len(gs.players['self'].hand), 0, '条件未建模 ⇒ 不得无条件抽牌')

    def test_harmless_cards_are_also_guarded(self):
        for card_id in HARMLESS:
            with self.subTest(card=card_id):
                gs, result, records = self.deploy(card_id)
                self.assertTrue(result.get('ok'), (card_id, result))
                for record in records:
                    outcome = record['result'] or {}
                    self.assertFalse(outcome.get('ok'), (card_id, outcome))
                    # 轮 272：这批卡改由静态批2 的部署组合执行（先预检后执行）⇒ 拒绝理由变为
                    # 「分句需要目标但未给出（不半执行）」；共同约束仍是**零状态改动**。
                    self.assertTrue(('未建模条件' in (outcome.get('reason') or ''))
                                    or ('不半执行' in (outcome.get('reason') or '')), card_id)

    def test_46th_indian_brigade_condition_is_modeled_now(self):
        """轮 247：`46th_indian_brigade` 不再走 fail-closed——模板 `draw_outside_deck_card` 声明
        `condition_modeled=True`，在 run 内求值「若如此做」（成功抽到构筑之外的牌才 +1+1 和闪击）。"""
        gs, result, records = self.deploy('46th_indian_brigade')
        self.assertTrue(result.get('ok'), result)
        self.assertTrue(records, '部署效果应有记录')
        outcome = records[0]['result'] or {}
        self.assertFalse(outcome.get('ok'), '本场景卡组无「构筑之外的牌」⇒ 前提不成立、零改动拒绝')
        self.assertIn('构筑之外的牌', outcome.get('reason') or '')

    def test_stubborn_defense_path_keeps_its_condition_guard(self):
        source = (pathlib.Path(__file__).resolve().parent / 'event_hooks.py').read_text(
            encoding='utf-8')
        self.assertIn('_UNMODELED_COND_RE', source,
                      '受击路径必须保留条件守卫（task-16 的"误报"结论依据）')

    def test_turn_start_family_is_a_different_class(self):
        source = (pathlib.Path(__file__).resolve().parent / 'turn_flow.py').read_text(
            encoding='utf-8')
        self.assertGreaterEqual(source.count('_UNMODELED_COND_RE'), 2,
                                'turn_flow 的回合开始/结束路径都要保留条件守卫')

    def test_evidence_written_and_not_rewritten(self):
        self.assertTrue(EVIDENCE.exists(), 'task-16 的裁定证据必须留存')
        data = json.loads(EVIDENCE.read_text(encoding='utf-8'))
        self.assertTrue(data.get('source_stable_during_run') is True)


if __name__ == '__main__':
    unittest.main(verbosity=2)
