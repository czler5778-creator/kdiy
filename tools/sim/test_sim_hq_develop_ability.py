"""总部开发触发能力（W-02 余量，轮 143）回归：yank。

`yank`「使友方总部获得：“每回合，友方首次开发时，再开发 1 张“惩戒”。”」
  · 授予：`plan_hq_develop_grant` → `play_order` 存 `gs.hq_abilities`（trigger=friendly_develop）；
  · 消费者：`effects_develop_event.after_resolve` 在**真·开发族模板**（`develop_*`）成功后，
    该方本回合**首次**开发触发一次，把「惩戒」加入手牌；`turn_flow.begin` 重置 fired_this_turn。

口径（assumption）：同名多版本取**基础 id**（`retribution` 而非 `retribution_b`…）；开发池沿用既有
develop 族＝卡池随机而非卡组；非 play_order 路径的开发未覆盖（limitation）。
"""
import pathlib
import sys
import unittest

import ruler_snapshot as _snapshot

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import effect_lang  # noqa: E402
import grant_ability  # noqa: E402
import grant_consumer_audit  # noqa: E402
import receipt_execution_coverage as rec  # noqa: E402
from actions import Actions  # noqa: E402
from facts import CardFacts  # noqa: E402
from scenario import build_state  # noqa: E402
from triggers import RuleRegistry  # noqa: E402
from turn_flow import TurnFlow  # noqa: E402


def build():
    facts = CardFacts()
    gs = build_state(facts, {
        'self': {'cp': 30, 'hand': ['yank', 'ingenuity'], 'deck': ['production_order'] * 12},
        'opp': {'cp': 10, 'deck': ['production_order'] * 6}})
    return facts, gs, Actions(gs, RuleRegistry().as_actions_rules())


def play_yank(gs, actions):
    result = actions.play_order('self', gs.players['self'].hand[0])
    assert result['ok'], result
    return result


def develop(gs, actions):
    card = [c for c in gs.players['self'].hand if c.card_id == 'ingenuity'][0]
    return actions.play_order('self', card, choice=0)


class PlannerTests(unittest.TestCase):
    def test_plan_and_audit(self):
        facts = CardFacts()
        plan = grant_ability.plan_hq_develop_grant(facts.get('yank')['effect'])
        self.assertIsNotNone(plan)
        self.assertEqual(plan['kind'], 'hq_develop_ability')
        self.assertEqual(plan['card_name'], '惩戒')
        checks = grant_consumer_audit.consumer_checks()
        self.assertTrue(checks['hq_develop_ability']['ok'], checks['hq_develop_ability'])
        self.assertTrue(grant_consumer_audit.check_plan(plan, checks)['ok'])


class RuntimeTests(unittest.TestCase):
    def test_yank_stores_ability_and_first_develop_grants_retribution(self):
        facts, gs, actions = build()
        play_yank(gs, actions)
        entries = gs.hq_abilities['self']
        self.assertEqual(entries[0]['trigger'], 'friendly_develop')
        self.assertEqual(entries[0]['card_name'], '惩戒')
        develop(gs, actions)
        self.assertEqual(sum(1 for c in gs.players['self'].hand if c.card_id == 'retribution'), 1,
                         '首次开发后额外加入 1 张基础版「惩戒」')
        self.assertTrue(any(row[0] == 'hq_develop_extra' for row in gs.log))

    def test_second_develop_same_turn_does_not_trigger(self):
        facts, gs, actions = build()
        play_yank(gs, actions)
        develop(gs, actions)
        gs.players['self'].hand.append(gs.new_instance('ingenuity', 'self', 'hand'))
        develop(gs, actions)
        self.assertEqual(sum(1 for c in gs.players['self'].hand if c.card_id == 'retribution'), 1)

    def test_next_turn_resets_and_triggers_again(self):
        facts, gs, actions = build()
        play_yank(gs, actions)
        develop(gs, actions)
        TurnFlow(gs, actions).begin('self', draw=False)
        gs.players['self'].command_points = 30   # 回合开始会重置指挥点，测试只需验证重置后能力可再触发
        gs.players['self'].hand.append(gs.new_instance('ingenuity', 'self', 'hand'))
        develop(gs, actions)
        self.assertEqual(sum(1 for c in gs.players['self'].hand if c.card_id == 'retribution'), 2)

    def test_rulers_count_it(self):
        facts = CardFacts()
        rows = {row['card_id']: row for row in rec.audit(facts)['rows']}
        self.assertEqual(rows['yank']['state'], '总部开发能力已接线')
        coverage = effect_lang.coverage_multi(facts)
        # 轮 189：long_range_desert_group 的被动授予接通 ⇒ grant_ability 通道计数 19→20
        # 轮 190：授予通道计数收敛到快照单一读数（不再各自硬编码）
        self.assertEqual(coverage['channel_matched'].get('grant_ability'), 
                         _snapshot.expected('grant_channel'))


if __name__ == '__main__':
    unittest.main(verbosity=2)
