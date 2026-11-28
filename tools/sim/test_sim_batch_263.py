"""轮 263 守卫：族 E（部署筛选头 4 张）+ 族 F（战斗头 5 张）真实流程验证。"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state
from combat import Combat
from damage import destroy_unit
import receipt_execution_coverage as receipt

BASE = '102nd_rifles'


class Batch263Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.states = {row['card_id']: row['state'] for row in receipt.audit(cls.facts)['rows']}

    def _mk(self, spec):
        gs = build_state(self.facts, spec)
        gs.active = 'self'
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    # ── 族 E（部署筛选头）──
    def test_199th_buffs_self_on_allied_deploy(self):
        gs, actions = self._mk({'self': {'cp': 40, 'slots': 12,
                                         'support': ['199th_rifle_regiment'],
                                         'hand': ['a34_comet']},
                                'opp': {'cp': 10, 'slots': 12}})
        observer = next(u for u in gs.players['self'].units_on_board()
                        if u.card_id == '199th_rifle_regiment')
        actions.deploy('self', gs.players['self'].hand[0])
        self.assertEqual((observer.attack_delta, observer.defense_delta), (1, 1))

    def test_186th_grants_blitz_to_alpine(self):
        gs, actions = self._mk({'self': {'cp': 40, 'slots': 12,
                                         'support': ['186th_folgore'],
                                         'hand': ['13_gebirgsjger']},
                                'opp': {'cp': 10, 'slots': 12}})
        result = actions.deploy('self', gs.players['self'].hand[0])
        deployed = result['event'].inst
        self.assertIn('blitz', Combat(actions).keywords(deployed))

    def test_dornier_moves_deployed_to_frontline(self):
        gs, actions = self._mk({'self': {'cp': 40, 'slots': 12,
                                         'support': ['dornier_do_18g'], 'hand': [BASE]},
                                'opp': {'cp': 10, 'slots': 12}})
        result = actions.deploy('self', gs.players['self'].hand[0])
        self.assertEqual(result['event'].inst.zone, 'frontline')

    def test_battle_mk_i_pl_buffs_other_exile(self):
        gs, actions = self._mk({'self': {'cp': 40, 'slots': 12,
                                         'support': ['battle_mk_i_pl'],
                                         'hand': ['1st_grenadier_regiment']},
                                'opp': {'cp': 10, 'slots': 12}})
        result = actions.deploy('self', gs.players['self'].hand[0])
        deployed = result['event'].inst
        self.assertEqual((deployed.attack_delta, deployed.defense_delta), (1, 1))

    # ── 族 F（战斗头）──
    def test_su85_hq_defense_on_tank_attack(self):
        gs, actions = self._mk({'self': {'cp': 30, 'slots': 12, 'support': ['su85'],
                                         'frontline': ['bt7_1937']},
                                'opp': {'cp': 10, 'slots': 12, 'support': [BASE]}})
        Combat(actions).attack('self',
                               next(u for u in gs.players['self'].units_on_board()
                                    if u.card_id == 'bt7_1937'),
                               target=gs.players['opp'].units_on_board()[0])
        self.assertEqual(gs.players['self'].hq, 23)

    def test_avro_anson_draws_on_spitfire_attack(self):
        spits = [cid for cid, card in self.facts.catalog.cards.items()
                 if card.get('type') == 'fighter' and '喷火' in (card.get('name') or '')][:1]
        gs, actions = self._mk({'self': {'cp': 30, 'slots': 12, 'support': ['avro_anson'],
                                         'frontline': spits, 'deck': [BASE] * 5},
                                'opp': {'cp': 10, 'slots': 12, 'support': [BASE]}})
        hand_before = len(gs.players['self'].hand)
        Combat(actions).attack('self',
                               next(u for u in gs.players['self'].units_on_board()
                                    if u.card_id == spits[0]),
                               target=gs.players['opp'].units_on_board()[0])
        self.assertEqual(len(gs.players['self'].hand), hand_before + 1)

    def test_ki51_destroys_suppressed_target(self):
        gs, actions = self._mk({'self': {'cp': 30, 'slots': 12, 'frontline': ['ki51_sonia']},
                                'opp': {'cp': 10, 'slots': 12, 'support': [BASE]}})
        target = gs.players['opp'].units_on_board()[0]
        target.pin(gs)
        Combat(actions).attack('self',
                               next(u for u in gs.players['self'].units_on_board()
                                    if u.card_id == 'ki51_sonia'),
                               target=target)
        self.assertEqual(target.zone, 'discard')

    def test_beaufighter_damages_attacker_before_damage(self):
        fighter = next(cid for cid, card in self.facts.catalog.cards.items()
                       if card.get('type') == 'fighter' and (card.get('faction') or '') == 'Germany')
        gs, actions = self._mk({'self': {'cp': 20, 'slots': 12,
                                         'support': ['beaufighter_tf_mk_x']},
                                'opp': {'cp': 20, 'slots': 12, 'frontline': [fighter]}})
        target = next(u for u in gs.players['self'].units_on_board()
                      if u.card_id == 'beaufighter_tf_mk_x')
        attacker = gs.players['opp'].units_on_board()[0]
        Combat(actions).attack('opp', attacker, target=target)
        self.assertEqual(attacker.damage, 3)

    def test_p40_k_random_destroy_on_friendly_bomber_death(self):
        bomber = next(cid for cid, card in self.facts.catalog.cards.items()
                      if card.get('type') == 'bomber')
        gs, actions = self._mk({'self': {'cp': 30, 'slots': 12, 'support': ['p40_k'],
                                         'frontline': [bomber]},
                                'opp': {'cp': 10, 'slots': 12,
                                        'support': [BASE, BASE], 'frontline': ['bt7_1937']}})
        before = len(gs.players['opp'].units_on_board())
        destroy_unit(actions,
                     next(u for u in gs.players['self'].units_on_board()
                          if u.card_id == bomber), reason='test')
        self.assertEqual(len(gs.players['opp'].units_on_board()), before - 1)

    def test_receipt_states(self):
        for card_id in ('199th_rifle_regiment', '186th_folgore',
                        'battle_mk_i_pl', 'su85', 'avro_anson', 'ki51_sonia',
                        'beaufighter_tf_mk_x', 'p40_k'):
            with self.subTest(card=card_id):
                self.assertEqual(self.states.get(card_id), '触发派发已接线')
        # dornier_do_18g 由既有 card_rules 层认账（状态=卡片规则已接线（逐卡））⇒ 只要求离开缺口
        self.assertNotEqual(self.states.get('dornier_do_18g'), '触发已归类但未接线')


if __name__ == '__main__':
    unittest.main(verbosity=2)
