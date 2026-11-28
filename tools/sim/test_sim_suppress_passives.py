"""`effects_suppress_shapes` / `suppress_passives` 的正反用例（ITEM-0091，goal 第 13 批）。

证明：①四张真实牌编译到本层三个模板（两个被动是**空体标记**，不改板面）；
②`matilda_mk_ii` 造成对战伤害 ⇒ **被伤害单位**被压制；③`85mm_d44_field_gun` 含**相邻单位**；
④`h39_swg` 攻击 ⇒ **被攻击单位被抑制**（`inhibited`，不只是压制）；⑤`bl_4_5_medium_gun` 部署后
指定敌方目标即可压制、**无目标时拒绝**；⑥没有该被动的牌攻击后不会压制对手（反例）；
⑦两份账本（`damaged_by_turn`／`attacked_by_turn`）确实按来源实例记录。
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from combat import Combat
from triggers import RuleRegistry
from effect_lang import compile_effect
from facts import CardFacts
from scenario import build_state

CARDS = {'bl_4_5_medium_gun': 'suppress_filtered',
         'matilda_mk_ii': 'suppress_damaged_by_self',
         '85mm_d44_field_gun': 'suppress_damaged_by_self',
         'h39_swg': 'inhibit_attacked_by_self'}


class CompileTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def test_real_cards_compile(self):
        for cid, template in CARDS.items():
            with self.subTest(cid=cid):
                entry = self.facts.get(cid)
                compiled = compile_effect(entry['effect'].strip(), entry['type'])
                self.assertIsNotNone(compiled, entry['effect'])
                self.assertEqual(compiled['name'], template, entry['effect'])

    def test_passive_markers_do_not_change_state(self):
        gs = build_state(self.facts, {'self': {'cp': 30, 'support': ['h39_swg']}, 'opp': {'cp': 30}})
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        plan = compile_effect(self.facts.get('h39_swg')['effect'].strip(), 'artillery')
        result = plan['run'](actions, 'self')
        self.assertTrue(result['ok'])
        self.assertFalse(result['state_changed'])
        self.assertEqual(actions.mutations, [])


class BehaviourTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _setup(self, spec):
        gs = build_state(self.facts, spec)
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def test_damaged_by_self_passive_suppresses_the_victim(self):
        gs, actions = self._setup({'self': {'cp': 30, 'frontline': ['matilda_mk_ii']},
                                   'opp': {'cp': 30, 'frontline': ['102nd_rifles']}})
        attacker = gs.players['self'].units_on_board()[0]
        victim = gs.players['opp'].units_on_board()[0]
        Combat(actions).attack('self', attacker, target=victim)
        self.assertTrue(victim.suppressed, '被本单位伤害的单位必须被压制')
        ledger = (getattr(gs, 'damaged_by_turn', {}) or {}).get(gs.turn, {})
        self.assertIn(attacker.inst, ledger, 'damaged_by_turn 必须按来源实例记账')

    def test_adjacent_variant_suppresses_neighbours_too(self):
        gs, actions = self._setup({'self': {'cp': 30, 'frontline': ['85mm_d44_field_gun']},
                                   'opp': {'cp': 30, 'frontline': ['102nd_rifles',
                                                                   '16th_rifles']}})
        attacker = gs.players['self'].units_on_board()[0]
        lane = gs.players['opp'].lane(gs.players['opp'].units_on_board()[0].zone)
        victim = lane[0]
        neighbour = lane[1]
        Combat(actions).attack('self', attacker, target=victim)
        self.assertTrue(victim.suppressed, '被伤害单位应被压制')
        self.assertTrue(neighbour.suppressed, '相邻单位也应被压制（和其相邻单位）')

    def test_attacked_by_self_passive_inhibits_the_defender(self):
        gs, actions = self._setup({'self': {'cp': 30, 'frontline': ['h39_swg']},
                                   'opp': {'cp': 30, 'frontline': ['4th_guards_rifles']}})
        attacker = gs.players['self'].units_on_board()[0]
        defender = gs.players['opp'].units_on_board()[0]
        Combat(actions).attack('self', attacker, target=defender)
        self.assertEqual(defender.zone, 'frontline', '夹具前提：被攻击单位存活')
        self.assertTrue(defender.inhibited, '被本单位攻击的单位必须被抑制')
        ledger = (getattr(gs, 'attacked_by_turn', {}) or {}).get(gs.turn, {})
        self.assertIn(attacker.inst, ledger, 'attacked_by_turn 必须按来源实例记账')

    def test_deploy_suppress_filtered_needs_a_target(self):
        gs, actions = self._setup({'self': {'cp': 30, 'hand': ['bl_4_5_medium_gun']},
                                   'opp': {'cp': 30, 'support': ['102nd_rifles']}})
        inst = gs.players['self'].hand[0]
        deploy = actions.deploy('self', inst)
        self.assertTrue(deploy.get('ok'), deploy)
        actions.drain_events(deploy['event'])
        plan = compile_effect(self.facts.get('bl_4_5_medium_gun')['effect'].strip(), 'artillery')
        occupant = next(i for i in gs.players['self'].units_on_board()
                        if i.card_id == 'bl_4_5_medium_gun')
        refused = plan['run'](actions, 'self')
        self.assertFalse(refused['ok'], '没有目标时必须拒绝')
        enemy = gs.players['opp'].units_on_board()[0]
        applied = plan['run'](actions, 'self', target=enemy)
        self.assertTrue(applied['ok'], applied)
        self.assertTrue(enemy.suppressed, '指定敌方目标后应被压制')
        self.assertFalse(occupant.suppressed)

    def test_card_without_the_passive_does_not_suppress(self):
        gs, actions = self._setup({'self': {'cp': 30, 'frontline': ['102nd_rifles']},
                                   'opp': {'cp': 30, 'frontline': ['4th_guards_rifles']}})
        attacker = gs.players['self'].units_on_board()[0]
        victim = gs.players['opp'].units_on_board()[0]
        Combat(actions).attack('self', attacker, target=victim)
        self.assertEqual(victim.zone, 'frontline', '夹具前提：被攻击单位存活')
        self.assertFalse(victim.suppressed, '普通单位攻击不得凭空压制对手')


if __name__ == '__main__':
    unittest.main(verbosity=2)
