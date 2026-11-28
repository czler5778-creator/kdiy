"""半执行审计批次（轮 152）：`37mm_m1_aa_gun` 攻击时重置被攻击单位攻击力；`tropic_lightning_vet` 回合开始具名开发。

两张都是"receipt 记已接线、运行时因无 target/choice 槽而零效果"的实例（审计口径延续轮 149/151）：
  · `37mm_m1_aa_gun`：专用攻击时派发（target＝被攻击单位）；
  · `tropic_lightning_vet`：回合开始 headless 策略（无交互选择槽 ⇒ 具名候选中均匀 RNG 选 1，同种子可复现）。
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import effects_attack_reset_target_power as arp  # noqa: E402
import effects_turn_start_develop_named as tsdn  # noqa: E402
import receipt_execution_coverage as rec  # noqa: E402
from actions import Actions  # noqa: E402
from combat import Combat  # noqa: E402
from facts import CardFacts  # noqa: E402
from scenario import build_state  # noqa: E402
from triggers import RuleRegistry  # noqa: E402
from turn_flow import TurnFlow  # noqa: E402

RESET_CARD = '37mm_m1_aa_gun'
DEVELOP_CARD = 'tropic_lightning_vet'


class ResetAttackTests(unittest.TestCase):
    def test_plan(self):
        facts = CardFacts()
        self.assertIsNotNone(arp.plan(facts.get(RESET_CARD)['effect']))

    def test_attack_clears_target_attack_delta(self):
        facts = CardFacts()
        gs = build_state(facts, {'self': {'cp': 30, 'frontline': [RESET_CARD],
                                          'deck': ['production_order'] * 6},
                                 'opp': {'cp': 10, 'frontline': ['t34_1942'],
                                         'deck': ['production_order'] * 6}})
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        attacker = gs.players['self'].frontline[0]
        target = gs.players['opp'].frontline[0]
        target.attack_delta = 3          # 模拟已被增益
        result = Combat(actions).attack('self', attacker, target)
        actions.drain_events()
        row = result.get('attack_reset_target_power')
        self.assertIsNotNone(row)
        self.assertEqual(row['cleared'], 3)
        self.assertEqual(target.attack_delta, 0)

    def test_generic_attack_hook_yields(self):
        facts = CardFacts()
        gs = build_state(facts, {'self': {'cp': 30, 'frontline': [RESET_CARD],
                                          'deck': ['production_order'] * 6},
                                 'opp': {'cp': 10, 'frontline': ['t34_1942'],
                                         'deck': ['production_order'] * 6}})
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        Combat(actions).attack('self', gs.players['self'].frontline[0],
                               gs.players['opp'].frontline[0])
        actions.drain_events()
        self.assertFalse(getattr(gs, 'attack_clause_triggers', None),
                         '专用派发接管后，通用攻击时执行器不得再记无目标拒绝')


class TurnDevelopTests(unittest.TestCase):
    def test_plan_names(self):
        facts = CardFacts()
        plan = tsdn.plan(facts.get(DEVELOP_CARD)['effect'])
        self.assertEqual(plan['names'], ['好人寥寥', '胁迫', '为了自由'])

    def test_turn_start_develops_one_of_candidates(self):
        facts = CardFacts()
        gs = build_state(facts, {'self': {'cp': 30, 'support': [DEVELOP_CARD],
                                          'deck': ['production_order'] * 8},
                                 'opp': {'cp': 10, 'deck': ['production_order'] * 6}})
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        before = len(gs.players['self'].hand)
        begin = TurnFlow(gs, actions).begin('self', draw=False)
        rows = [row for row in begin['turn_start_board_triggers']
                if row.get('template') == 'turn_start_develop_named']
        self.assertEqual(len(rows), 1)
        self.assertTrue(rows[0]['result']['ok'], rows[0])
        self.assertEqual(rows[0]['result']['developed'] in rows[0]['result']['candidates'], True)
        self.assertEqual(len(gs.players['self'].hand), before + 1, '开发的 1 张加入手牌')

    def test_hand_full_is_zero_change(self):
        facts = CardFacts()
        gs = build_state(facts, {'self': {'cp': 30, 'support': [DEVELOP_CARD],
                                          'deck': ['production_order'] * 20},
                                 'opp': {'cp': 10, 'deck': ['production_order'] * 6}})
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        while len(gs.players['self'].hand) < 10:
            gs.players['self'].hand.append(gs.new_instance('production_order', 'self', 'hand'))
        before = len(gs.players['self'].hand)
        begin = TurnFlow(gs, actions).begin('self', draw=False)
        rows = [row for row in begin['turn_start_board_triggers']
                if row.get('template') == 'turn_start_develop_named']
        self.assertFalse(rows[0]['result']['ok'])
        self.assertEqual(len(gs.players['self'].hand), before)

    def test_receipt_labels_preserved(self):
        facts = CardFacts()
        rows = {row['card_id']: row for row in rec.audit(facts)['rows']}
        self.assertEqual(rows[RESET_CARD]['state'], '攻击时已接线')
        self.assertEqual(rows[DEVELOP_CARD]['state'], '回合开始已接线')


if __name__ == '__main__':
    unittest.main(verbosity=2)
