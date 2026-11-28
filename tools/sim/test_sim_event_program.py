"""Real shared event routes and fail-closed planning, with bound official text."""
import json
import os
from pathlib import Path
import unittest
from actions import Actions, Event
from damage import damage_unit
from facts import CardFacts
from event_program import Program, Step, plan_event, execute_program
from promotion import Promotion
from scenario import build_state


class EventProgramTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.traces = []

    @classmethod
    def tearDownClass(cls):
        root = Path(os.environ.get('KARDS_SIM_EVIDENCE_DIR', 'artifacts/sim/shared-dispatch-20261007'))
        root.mkdir(parents=True, exist_ok=True)
        (root/'shared-event-traces.json').write_text(json.dumps(cls.traces,ensure_ascii=False,indent=2),encoding='utf-8')

    def make(self, cid, owner='self'):
        spec = {side: {'support': [cid] if side == owner else [],
                       'deck': ['production_order']*4, 'hq':20}
                for side in ('self','opp')}
        gs = build_state(self.facts, spec)
        return gs, Actions(gs), gs.players[owner].support[0], spec

    def test_real_damage_cards_both_owners_and_repeated_events(self):
        for cid in ('33rd_recon','zaza_division'):
            for side in ('self','opp'):
                gs,a,u,spec=self.make(cid,side)
                self.assertIsNotNone(plan_event('damaged',self.facts.get(cid)['effect'],self.facts))
                self.assertEqual(damage_unit(a,u,1),1)
                self.assertEqual(len(gs.players[side].hand),1)
                self.assertEqual(len(gs.players[side].deck),3)
                self.assertEqual(len(gs.players['opp' if side=='self' else 'self'].hand),0)
                self.assertTrue(gs.damage_triggers[0]['result']['ok'])
                self.traces.append({'card_id':cid,'side':side,'input':spec,'damage':1,
                                    'hand':[i.card_id for i in gs.players[side].hand],
                                    'trigger':gs.damage_triggers})
                if u.current_stats(self.facts,gs)['defense']>2:
                    damage_unit(a,u,1)
                    self.assertEqual(len(gs.players[side].hand),2)

    def test_zero_damage_inhibition_and_wrong_event_do_not_draw(self):
        gs,a,u,_=self.make('33rd_recon')
        damage_unit(a,u,0)
        self.assertEqual(len(gs.players['self'].hand),0)
        p=plan_event('damaged',self.facts.get(u.card_id)['effect'],self.facts)
        for event in (Event('promoted',side='self',inst=u,amount=1),
                      Event('damaged',side='opp',inst=u,amount=1),
                      Event('damaged',side='self',inst=u,amount=0),
                      Event('damaged',side='self',inst=u,amount=True)):
            self.assertFalse(execute_program(a,event,p)['ok'])
        self.assertEqual(len(gs.players['self'].hand),0)
        u.inhibited=True
        damage_unit(a,u,1)
        self.assertEqual(len(gs.players['self'].hand),0)

    def test_unknown_suffix_and_conditions_reject_whole_program(self):
        for text in ('升为老兵时，抽 1 张牌。然后做未知动作。',
                     '本单位受到伤害时，若有友方坦克，抽 1 张牌。',
                     '升为老兵时，使其他友方单位和友方总部获得 +3 防御力并抽 1 张牌。'):
            self.assertIsNone(plan_event('promoted',text,self.facts))
            self.assertIsNone(plan_event('damaged',text,self.facts))

    def test_all_steps_prepared_before_mutation(self):
        gs,a,u,_=self.make('216th_guards_vet')
        p=Program('promoted','invalid',(
            Step('other_friendly_defense','', 'other_friendly',3),
            Step('unknown','未知动作')))
        before=(gs.players['self'].hq,u.defense_delta,len(a.mutations))
        self.assertFalse(execute_program(a,Event('promoted',side='self',inst=u),p)['ok'])
        self.assertEqual((gs.players['self'].hq,u.defense_delta,len(a.mutations)),before)

    def test_offboard_binding_and_unknown_guard_refuse(self):
        gs,a,u,_=self.make('33rd_recon')
        p=plan_event('damaged',self.facts.get(u.card_id)['effect'],self.facts)
        gs.players['self'].support[0]=None
        self.assertFalse(execute_program(a,Event('damaged',side='self',inst=u,amount=1),p)['ok'])
        gs.players['self'].support[0]=u
        bad=Program('damaged',p.body,p.steps,('unknown',))
        self.assertFalse(execute_program(a,Event('damaged',side='self',inst=u,amount=1),bad)['ok'])
        self.assertEqual(len(gs.players['self'].hand),0)

    def test_compound_both_lanes_excludes_source_and_opponent(self):
        for owner in ('self','opp'):
            gs,a,u,spec=self.make('216th_guards',owner)
            other='opp' if owner=='self' else 'self'
            friend=gs.new_instance('104th_infantry_regiment',owner,'frontline')
            gs.players[owner].place(friend,'frontline',0)
            foe=gs.new_instance('104th_infantry_regiment',other,'support')
            gs.players[other].place(foe,'support',0)
            result=Promotion(gs).promote(u)
            self.assertTrue(result['ok'])
            self.assertEqual((u.defense_delta,friend.defense_delta,foe.defense_delta),(0,3,0))
            self.assertEqual((gs.players[owner].hq,gs.players[other].hq),(23,20))
            self.assertTrue(gs.promotion_triggers[0]['result']['ok'])
            self.assertEqual(len(gs.promotion_triggers),1)
            self.traces.append({'card_id':'216th_guards_vet','side':owner,
                'trigger':gs.promotion_triggers,'friend_defense_delta':3,'source_defense_delta':0})

    def test_hq_observer_sees_both_changes_at_once(self):
        gs,a,u,_=self.make('216th_guards')
        friend=gs.new_instance('104th_infantry_regiment','self','frontline')
        gs.players['self'].place(friend,'frontline',0)
        seen=[]
        class Observer:
            def matches(inner,gs,event):return True
            def apply(inner,actions,event):
                seen.append((event.data['amount'],friend.defense_delta,gs.players['self'].hq))
                return ()
        a.rules['hq_defense_gained']=[Observer()]
        Promotion(gs).promote(u)
        self.assertEqual(seen,[(3,3,23)])

    def test_damage_draw_continues_enemy_draw_observer(self):
        gs,a,u,_=self.make('33rd_recon','opp')
        punisher=gs.new_instance('bt7_1937_vet','self','support')
        gs.players['self'].place(punisher,'support',0)
        damage_unit(a,u,1)
        self.assertEqual(len(gs.players['opp'].hand),1)
        self.assertEqual(gs.players['opp'].hq,18)
        self.assertEqual(gs.draw_triggers[0]['template'],'damage_enemy_hq_on_draw')

    def test_damage_rerun_deterministic(self):
        results=[]
        for _ in range(2):
            gs,a,u,_=self.make('zaza_division','opp')
            damage_unit(a,u,1)
            results.append({'hand':[i.card_id for i in gs.players['opp'].hand],
                            'damage':u.damage,'trigger':gs.damage_triggers,'log':gs.log})
        self.assertEqual(results[0],results[1])

if __name__=='__main__':unittest.main(verbosity=2)
