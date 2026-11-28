import pathlib,sys,unittest
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parent))
from facts import CardFacts,SUPPORT
from scenario import build_state
from actions import Actions
from damage import damage_hq,damage_unit
from effect_lang import compile_effect
from turn_flow import TurnFlow
class ImmunityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.facts=CardFacts()
    def arena(self,cid='8th_cavalry_regiment',side='self'):
        gs=build_state(self.facts,{side:{'cp':20,'support':[cid]}})
        a=Actions(gs,{});return gs,a,TurnFlow(gs,a),gs.players[side].support[0]
    def grant(self,a,text,target=None,side='self'):
        return compile_effect(text)['run'](a,side,target)
    def test_friendly_turn_hq_passive_changes_with_turn(self):
        gs,a,flow,_=self.arena()
        self.assertEqual(damage_hq(a,'self',2),0)
        flow.end('self');flow.begin('opp',draw=False)
        self.assertEqual(damage_hq(a,'self',2),2)
        flow.end('opp');flow.begin('self',draw=False)
        self.assertEqual(damage_hq(a,'self',2),0)
    def test_enemy_turn_hq_passive(self):
        gs,a,_,_=self.arena('15th_motor_rifles')
        self.assertEqual(damage_hq(a,'self',2),2)
        gs.active='opp';self.assertEqual(damage_hq(a,'self',2),0)
    def test_opponent_source_uses_its_own_side(self):
        gs,a,_,_=self.arena(side='opp')
        self.assertEqual(damage_hq(a,'opp',2),2)
        gs.active='opp';self.assertEqual(damage_hq(a,'opp',2),0)
        self.assertEqual(damage_hq(a,'self',2),2)
    def test_hq_passive_ends_on_source_inhibit_or_leave(self):
        for inhibit in (False,True):
            with self.subTest(inhibit=inhibit):
                gs,a,_,inst=self.arena()
                if inhibit:inst.inhibit()
                else:gs.players['self'].remove_from_board(inst);inst.move_to('hand')
                self.assertEqual(damage_hq(a,'self',2),2)
    def test_unit_passive_changes_and_inhibit_cancels(self):
        gs,a,_,inst=self.arena('ki100_goshikisen')
        self.assertEqual(damage_unit(a,inst,1),0)
        gs.active='opp';self.assertEqual(damage_unit(a,inst,1),1)
        gs.active='self';inst.inhibit();self.assertEqual(damage_unit(a,inst,1),1)
    def test_temporary_unit_expires_at_current_end(self):
        gs,a,flow,inst=self.arena('15th_motor_rifles')
        self.grant(a,'本回合，使 1 个友方单位具有免疫。',inst)
        self.assertEqual(damage_unit(a,inst,1),0)
        flow.end('self');self.assertEqual(damage_unit(a,inst,1),1)
    def test_temporary_grant_does_not_clear_permanent(self):
        gs,a,flow,inst=self.arena('15th_motor_rifles');inst.immunity=True
        self.grant(a,'本回合，使 1 个友方单位具有免疫。',inst)
        flow.end('self');self.assertEqual(damage_unit(a,inst,1),0)
    def test_temporary_hq_expires_and_opponent_caster_targets_self(self):
        gs,a,flow,_=self.arena('15th_motor_rifles',side='opp')
        self.grant(a,'本回合，敌方总部具有免疫。',side='opp')
        self.assertEqual(damage_hq(a,'self',2),0)
        flow.end('self');self.assertEqual(damage_hq(a,'self',2),2)
    def test_permanent_hq_survives_temporary_expiry(self):
        gs,a,flow,_=self.arena('15th_motor_rifles')
        self.grant(a,'友方总部具有免疫。')
        self.grant(a,'本回合，友方总部具有免疫。')
        flow.end('self');self.assertEqual(damage_hq(a,'self',2),0)
        self.assertIsNone(gs.players['self'].immunity_until)
    def test_temporary_immunity_cleared_when_removed_unit_returns(self):
        from second_front import SecondFront
        cid=next(cid for cid,c in self.facts.catalog.cards.items()
                 if c.get('type')=='infantry' and c.get('faction')=='Germany')
        gs,a,flow,inst=self.arena(cid)
        self.grant(a,'本回合，使 1 个友方单位具有免疫。',inst)
        SecondFront(a,flow.turns).resolve('self',inst)
        flow.end('self');flow.end('opp')
        self.assertIn(inst,gs.players['self'].units_on_board())
        self.assertIsNone(inst.immunity_until)
        self.assertEqual(damage_unit(a,inst,1),1)
    def test_inhibit_clears_temporary_but_later_grant_works(self):
        gs,a,_,inst=self.arena('15th_motor_rifles')
        self.grant(a,'本回合，使 1 个友方单位具有免疫。',inst)
        inst.inhibit();self.assertIsNone(inst.immunity_until)
        self.assertEqual(damage_unit(a,inst,1),1)
        self.grant(a,'本回合，使 1 个友方单位具有免疫。',inst)
        self.assertEqual(damage_unit(a,inst,1),0)
    def test_bad_target_has_no_temporary_state(self):
        gs,a,_,inst=self.arena('15th_motor_rifles',side='opp')
        out=self.grant(a,'本回合，使 1 个友方单位具有免疫。',inst)
        self.assertFalse(out['ok']);self.assertIsNone(inst.immunity_until)
    def test_dynamic_run_requires_real_source(self):
        gs,a,_,inst=self.arena('15th_motor_rifles')
        out=self.grant(a,'友方回合中，友方总部具有免疫。',inst)
        self.assertFalse(out['ok']);self.assertNotIn('免疫',gs.players['self'].protect_flags)
    def test_temporary_enemy_side_group_expires(self):
        gs,a,flow,inst=self.arena('15th_motor_rifles',side='opp')
        self.grant(a,'本回合，所有友方步兵具有免疫。',side='opp')
        self.assertEqual(damage_unit(a,inst,1),0)
        flow.end('self');self.assertEqual(damage_unit(a,inst,1),1)
if __name__=='__main__':unittest.main(verbosity=2)
