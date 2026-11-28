"""`contest_doctrine` 与**所有者裁定 R31**回归（W-02 收官，轮 145）。

所有者原话（2026-10-18）：「德国轻型坦克是花费1-3k的坦克，中或重型是4k及以上」
⇒ 重量按**费用**判定：轻型＝1–3；中型/重型＝≥4（卡池数据集没有 weight 字段，此前正因此未接线）。

卡片：`contest_doctrine`「开发 1 张德国中型或重型坦克。使友方总部获得：“友方坦克部署时，使其获得 +1+1。”」
  · 主句 → `develop_weight_filtered`（阵营＋兵种＋费用区间，随机 3 选 1，必须显式 choice）；
  · 授予句 → `gs.hq_abilities`（friendly_deploy，filter=tank），由 deploy_observers 派发。
"""
import pathlib
import sys
import unittest

import ruler_snapshot as _snapshot

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import effect_lang  # noqa: E402
import effects_develop_weight as edw  # noqa: E402
import grant_ability  # noqa: E402
import receipt_execution_coverage as rec  # noqa: E402
from actions import Actions  # noqa: E402
from facts import CardFacts  # noqa: E402
from scenario import build_state  # noqa: E402
from triggers import RuleRegistry  # noqa: E402


def build():
    facts = CardFacts()
    gs = build_state(facts, {
        'self': {'cp': 30, 'hand': ['contest_doctrine'], 'deck': ['production_order'] * 10},
        'opp': {'cp': 10, 'deck': ['production_order'] * 6}})
    return facts, gs, Actions(gs, RuleRegistry().as_actions_rules())


class RulingTests(unittest.TestCase):
    def test_owner_ruling_cost_mapping(self):
        # 裁定原文：轻型＝1-3k；中或重型＝4k 及以上
        self.assertEqual(edw.LIGHT_MAX_COST, 3)
        self.assertEqual(edw.WEIGHT_RANGES['轻型'], (1, 3))
        self.assertEqual(edw.WEIGHT_RANGES['中型或重型'], (4, 99))

    def test_spec_parses_faction_weight_type(self):
        spec = edw._spec('开发 1 张德国中型或重型坦克')
        self.assertEqual(spec['faction'], 'Germany')
        self.assertEqual(spec['unit'], 'tank')
        self.assertEqual(spec['cost_range'], (4, 99))
        # 裁定未覆盖的组合整体拒绝
        self.assertIsNone(edw._spec('开发 1 张德国轻型或中型坦克'))


class CompileAndPlanTests(unittest.TestCase):
    def test_main_sentence_compiles_and_plan_accepted(self):
        facts = CardFacts()
        compiled = effect_lang.compile_effect('开发 1 张德国中型或重型坦克', 'order')
        self.assertEqual(compiled['name'], 'develop_weight_filtered')
        plan = grant_ability.plan_hq_deploy_grant(facts.get('contest_doctrine')['effect'])
        self.assertIsNotNone(plan)
        self.assertEqual(plan['entry']['filter'], 'tank')
        self.assertEqual(plan['entry']['template'], 'hq_deploy_buff')


class RuntimeTests(unittest.TestCase):
    def test_play_develops_only_german_medium_heavy_tanks_and_stores_ability(self):
        facts, gs, actions = build()
        result = actions.play_order('self', gs.players['self'].hand[0], choice=0)
        self.assertTrue(result['ok'], result)
        main = result['main'][0]['result']
        self.assertTrue(main['ok'], main)
        self.assertEqual(main['faction'], 'Germany')
        self.assertEqual(main['cost_range'], [4, 99])
        for card_id in main['options']:
            row = facts.get(card_id)
            self.assertEqual(row['faction'], 'Germany')
            self.assertEqual(row['type'], 'tank')
            self.assertGreaterEqual(row['cost'], 4, '中/重型＝费用 ≥4（裁定 R31）')
        self.assertIn('developed', main)
        self.assertEqual(gs.hq_abilities['self'][0]['trigger'], 'friendly_deploy')

    def test_tank_deploy_gets_buff_infantry_does_not(self):
        facts, gs, actions = build()
        actions.play_order('self', gs.players['self'].hand[0], choice=0)
        tank = gs.new_instance('panzer_35t', 'self', 'hand')
        gs.players['self'].hand.append(tank)
        actions.drain_events(actions.deploy('self', tank)['event'])
        self.assertEqual(tank.current_stats(facts, gs)['attack'],
                         facts.get('panzer_35t')['attack'] + 1)
        infantry = gs.new_instance('102nd_rifles', 'self', 'hand')
        gs.players['self'].hand.append(infantry)
        actions.drain_events(actions.deploy('self', infantry)['event'])
        self.assertEqual(infantry.current_stats(facts, gs)['attack'],
                         facts.get('102nd_rifles')['attack'])

    def test_rulers_count_it(self):
        facts = CardFacts()
        rows = {row['card_id']: row for row in rec.audit(facts)['rows']}
        self.assertEqual(rows['contest_doctrine']['state'], '总部部署能力已接线')
        coverage = effect_lang.coverage_multi(facts)
        # 轮 189：long_range_desert_group 的被动授予接通 ⇒ grant_ability 通道计数 19→20
        # 轮 190：授予通道计数收敛到快照单一读数（不再各自硬编码）
        self.assertEqual(coverage['channel_matched'].get('grant_ability'), 
                         _snapshot.expected('grant_channel'))


if __name__ == '__main__':
    unittest.main(verbosity=2)
