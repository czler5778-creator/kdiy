import pathlib,sys,unittest
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parent))
from facts import CardFacts,SUPPORT
from scenario import build_state
from actions import Actions
from effect_lang import compile_effect
from damage import damage_unit
class DeathTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.facts=CardFacts()
    def arena(self,cid='mito_regiment'):
        gs=build_state(self.facts,{'self':{'cp':20,'support':[cid]}})
        return gs,Actions(gs,{}),gs.players['self'].support[0]
    def effect(self,a,text,target):return compile_effect(text)['run'](a,'self',target)
    def test_destroy_preserves_damage_and_ignores_immunity(self):
        gs,a,inst=self.arena();inst.damage=1;inst.immunity=True
        self.effect(a,'消灭 1 个单位',inst)
        self.assertEqual(inst.damage,1);self.assertEqual(inst.zone,'discard')
        self.assertIn(inst,gs.players['self'].discard)
    def test_exact_three_cards_death_payoff(self):
        for cid in ['1st_taipei_regiment','ki43_hayabusa','mito_regiment']:
            with self.subTest(cid=cid):
                gs,a,inst=self.arena(cid);self.effect(a,'消灭 1 个单位',inst)
                self.assertEqual(gs.players['opp'].hq,18)
    def test_damage_death_uses_same_payoff(self):
        gs,a,inst=self.arena();damage_unit(a,inst,99)
        self.assertEqual(gs.players['opp'].hq,18)
    def test_suppressed_death_has_no_old_payoff(self):
        gs,a,inst=self.arena();inst.inhibit()
        self.effect(a,'消灭 1 个单位',inst)
        self.assertEqual(gs.players['opp'].hq,20)
    def test_repeat_destroy_does_not_repeat_payoff(self):
        gs,a,inst=self.arena();self.effect(a,'消灭 1 个单位',inst)
        out=self.effect(a,'消灭 1 个单位',inst)
        self.assertFalse(out['ok']);self.assertEqual(gs.players['opp'].hq,18)
        self.assertEqual(gs.players['self'].discard.count(inst),1)
    def test_death_payoff_honours_hq_immunity(self):
        gs,a,inst=self.arena();gs.players['opp'].protect_flags.add('免疫')
        self.effect(a,'消灭 1 个单位',inst)
        self.assertEqual(gs.players['opp'].hq,20)
    def test_inhibit_defense_reset_death_no_payoff(self):
        gs,a,inst=self.arena();inst.defense_delta=3
        inst.damage=self.facts.get(inst.card_id)['defense']
        out=self.effect(a,'抑制 1 个单位',inst)
        self.assertTrue(out['destroyed']);self.assertEqual(inst.zone,'discard')
        self.assertEqual(gs.players['opp'].hq,20)
    def test_opponent_caster_enemy_filter_targets_self(self):
        gs=build_state(self.facts,{'self':{'support':['mito_regiment']},
                                  'opp':{'support':['mito_regiment']}})
        a=Actions(gs,{});target=gs.players['self'].support[0]
        out=compile_effect('消灭 1 个敌方单位')['run'](a,'opp',target)
        self.assertTrue(out['ok']);self.assertEqual(target.zone,'discard')
        self.assertEqual(len(gs.players['opp'].units_on_board()),1)
    def test_opponent_caster_group_enemy_targets_self(self):
        gs=build_state(self.facts,{'self':{'support':['mito_regiment']},
                                  'opp':{'support':['mito_regiment']}})
        a=Actions(gs,{})
        out=compile_effect('消灭所有敌方单位')['run'](a,'opp')
        self.assertEqual(out['count'],1)
        self.assertEqual(len(gs.players['self'].units_on_board()),0)
        self.assertEqual(len(gs.players['opp'].units_on_board()),1)
    def test_group_removes_immunity_source_before_payoffs(self):
        gs=build_state(self.facts,{'self':{'support':['mito_regiment']},
                                  'opp':{'support':['8th_cavalry_regiment']}})
        gs.active='opp';a=Actions(gs,{})
        out=compile_effect('消灭所有单位')['run'](a,'opp')
        self.assertEqual(out['count'],2)
        self.assertEqual(gs.players['opp'].hq,18)
        self.assertEqual(len(gs.players['opp'].units_on_board()),0)
    def test_reentrant_death_events_are_queued(self):
        from damage import destroy_unit
        gs,a,inst=self.arena()
        other=gs.new_instance('mito_regiment','self',SUPPORT)
        gs.players['self'].place(other,SUPPORT,1)
        order=[]
        class Observer:
            def matches(self,gs,event):return True
            def apply(self,actions,event):
                order.append(('start',event.inst.inst))
                if event.inst is inst:destroy_unit(actions,other)
                order.append(('end',event.inst.inst))
                return []
        a.rules={'destroyed':[Observer()]}
        self.effect(a,'消灭 1 个单位',inst)
        self.assertEqual(order,[('start',inst.inst),('end',inst.inst),
                                ('start',other.inst),('end',other.inst)])
        self.assertEqual(gs.players['opp'].hq,16)
        self.assertEqual(a.event_queue,[])
    def test_death_snapshot_is_not_read_from_later_changed_instance(self):
        from damage import destroy_unit
        gs,a,inst=self.arena()
        destroy_unit(a,inst,dispatch=False)
        inst.inhibit()
        a.drain_events()
        self.assertEqual(gs.players['opp'].hq,18)
        events=[row for row in gs.log if row[0]=='event' and row[1]=='destroyed']
        self.assertEqual(len(events),1)
        self.assertEqual(events[0][4]['effective_text'],'亡计：对敌方总部造成 2 点伤害。')
    def test_non_damage_death_does_not_emit_damage_mutation(self):
        gs,a,inst=self.arena();self.effect(a,'消灭 1 个单位',inst)
        self.assertFalse(any(m.kind=='damage' for m in a.mutations))
        self.assertEqual(sum(m.kind=='destroyed' for m in a.mutations),1)
if __name__=='__main__':unittest.main(verbosity=2)
