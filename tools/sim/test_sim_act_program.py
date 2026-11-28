"""Shared action source/target/cost bindings and conservative machine movement."""
import json
import os
from pathlib import Path
import unittest
from actions import Actions, Event
from combat import Combat
from event_program import plan_event, execute_program, ACTION_REFUND_TEXT
from facts import CardFacts
from interface import Simulator
from match_session import SimulationSession
from movement import Movement
from scenario import build_state


class ActProgramTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts=CardFacts();cls.traces=[]
    @classmethod
    def tearDownClass(cls):
        root=Path(os.environ.get('KARDS_SIM_EVIDENCE_DIR','artifacts/sim/act-program-20261007'))
        root.mkdir(parents=True,exist_ok=True)
        (root/'action-traces.json').write_text(json.dumps(cls.traces,ensure_ascii=False,indent=2),encoding='utf-8')

    def make(self,side='self',sources=1,actor='104th_infantry_regiment',cp=10):
        spec={side:{'support':[actor]+['182_landwehr_vet']*sources,'cp':cp},
              'opp' if side=='self' else 'self':{'cp':10}}
        gs=build_state(self.facts,spec)
        return gs,Actions(gs),gs.players[side].support[0]

    def test_refund_real_move_both_sides_cost_deltas_and_source_counts(self):
        for side in ('self','opp'):
            for delta in (0,-1,-9,2):
                for sources in (1,2):
                    gs,a,u=self.make(side,sources)
                    u.action_cost_delta=delta
                    paid=max(0,self.facts.get(u.card_id)['operation_cost']+delta)
                    result=Movement(a).move(side,u,'frontline',0)
                    self.assertTrue(result['ok'],result)
                    self.assertEqual(result['action_cost'],paid)
                    self.assertEqual(gs.players[side].command_points,10-paid+paid*sources)
                    self.assertEqual(len(gs.friendly_act_triggers),sources)
                    self.traces.append({'side':side,'delta':delta,'sources':sources,
                         'result':result,'cp_after':gs.players[side].command_points,
                         'triggers':gs.friendly_act_triggers})

    def test_self_observer_can_refund_its_own_move(self):
        gs,a,u=self.make(sources=0,actor='182_landwehr_vet')
        result=Movement(a).move('self',u,'frontline',0)
        self.assertTrue(result['ok'])
        self.assertEqual(gs.players['self'].command_points,10)
        self.assertEqual(gs.friendly_act_triggers[0]['source'],u.inst)

    def test_no_refund_at_payment_or_failed_action(self):
        gs,a,u=self.make()
        paid=a.act('self',u)
        a.drain_events(paid['event'])
        self.assertEqual(gs.players['self'].command_points,10-paid['cost'])
        self.assertEqual(getattr(gs,'friendly_act_triggers',[]),[])
        gs,a,u=self.make(cp=0)
        result=Movement(a).move('self',u,'frontline',0)
        self.assertFalse(result['ok'])
        self.assertEqual(getattr(gs,'friendly_act_triggers',[]),[])

    def test_enemy_and_inhibited_observer_do_not_refund(self):
        for inhibited in (False,True):
            gs,a,u=self.make()
            observer=gs.players['self'].support[1]
            if inhibited:observer.inhibited=True
            else:
                gs.players['self'].support[1]=None
                observer.owner='opp';gs.players['opp'].place(observer,'support',0)
            result=Movement(a).move('self',u,'frontline',0)
            self.assertTrue(result['ok'])
            self.assertEqual(gs.players['self'].command_points,10-result['action_cost'])
            self.assertEqual(getattr(gs,'friendly_act_triggers',[]),[])

    def test_completed_guard_rejects_bad_cost_and_enemy_actor(self):
        gs,a,u=self.make();source=gs.players['self'].support[1]
        p=plan_event('action_completed',ACTION_REFUND_TEXT,self.facts)
        for cost in (None,-1,True,1.5):
            result=execute_program(a,Event('action_completed',side='self',inst=u,cost=cost),p,source=source)
            self.assertFalse(result['ok'])
        u.owner='opp'
        self.assertFalse(execute_program(a,Event('action_completed',side='self',inst=u,cost=1),p,source=source)['ok'])
        self.assertEqual(gs.players['self'].command_points,10)

    def test_refund_hq_and_unit_attack_after_resolution(self):
        for face in (True,False):
            gs,a,u=self.make()
            gs.players['self'].remove_from_board(u)
            gs.players['self'].place(u,'frontline',0)
            foe=gs.new_instance('104th_infantry_regiment','opp','support')
            gs.players['opp'].place(foe,'support',0)
            foe.lost_smokescreen=True
            seen=[]
            class CompletionObserver:
                def matches(inner,gs,event):return True
                def apply(inner,actions,event):
                    seen.append((gs.players['opp'].hq,foe.damage,event.data['cost']))
                    return ()
            a.rules['action_completed'].append(CompletionObserver())
            result=Combat(a).attack('self',u,target=None if face else foe,face=face)
            self.assertTrue(result['ok'])
            self.assertEqual(gs.players['self'].command_points,10)
            self.assertEqual(len(gs.friendly_act_triggers),1)
            self.assertEqual(len(seen),1)
            self.assertTrue(seen[0][0]<20 if face else seen[0][1]>0)

    def test_completed_move_observers_see_destination_and_dead_actor_attack_refunds(self):
        gs,a,u=self.make()
        seen=[]
        class Observer:
            def matches(inner,gs,event):return True
            def apply(inner,actions,event):
                seen.append(event.inst.zone)
                return ()
        a.rules['action_completed'].append(Observer())
        self.assertTrue(Movement(a).move('self',u,'frontline',0)['ok'])
        self.assertEqual(seen,['frontline'])
        gs,a,u=self.make()
        foe=gs.new_instance('104th_infantry_regiment','opp','support')
        foe.lost_smokescreen=True;foe.attack_delta=20;foe.defense_delta=20
        gs.players['opp'].place(foe,'support',0)
        gs.players['self'].remove_from_board(u)
        gs.players['self'].place(u,'frontline',0)
        result=Combat(a).attack('self',u,target=foe)
        self.assertTrue(result['ok'])
        self.assertEqual(u.zone,'discard')
        self.assertEqual(gs.players['self'].command_points,10)
        self.assertEqual(len(gs.friendly_act_triggers),1)

    def test_machine_capacity_and_cp_refusal_preserve_state(self):
        for cp,occupy in ((0,False),(5,True)):
            sim=self.session();sim.gs.players['self'].command_points=cp
            if occupy:
                for index in range(5):
                    i=sim.gs.new_instance('104th_infantry_regiment','self','frontline')
                    sim.gs.players['self'].place(i,'frontline',index)
            before=sim.observe('self');u=sim.gs.players['self'].support[0]
            self.assertFalse(sim.execute('self',{'kind':'move','inst':u.inst,'zone':'frontline','index':0})['ok'])
            self.assertEqual(sim.observe('self'),before);self.assertEqual(sim.history,[])

    def test_source_target_binding_promotes_only_actor_once(self):
        gs,a,u=self.make(sources=0,actor='102_grenadier')
        result=Movement(a).move('self',u,'frontline',0)
        self.assertTrue(result['ok'])
        self.assertEqual(u.card_id,'102_grenadier_vet')
        self.assertEqual(len(gs.act_triggers),1)
        self.assertTrue(gs.act_triggers[0]['result']['ok'])
        self.assertEqual(sum(x[0]=='promote' for x in gs.log),1)

    def test_unknown_action_clause_is_wholly_rejected(self):
        for text in ('行动后，获得 +1+1。抽 1 张牌。',
                     ACTION_REFUND_TEXT+'并抽 1 张牌。',
                     '行动后，若有坦克，获得 +1+1。'):
            self.assertIsNone(plan_event('act',text,self.facts))
            self.assertIsNone(plan_event('action_completed',text,self.facts))

    def session(self,cid='102_grenadier',side='self'):
        spec={'active':side,side:{'support':[cid,'182_landwehr_vet'],'cp':5},
              'opp' if side=='self' else 'self':{'deck':['production_order']*3}}
        return Simulator(self.facts).session(spec,seed=11)

    def test_machine_move_legal_probe_and_json_replay_both_views(self):
        for side in ('self','opp'):
            sim=self.session(side=side);before=sim.observe(side)
            requests=[x for x in sim.legal_actions(side) if x['kind']=='move']
            self.assertTrue(requests)
            self.assertEqual(sim.observe(side),before)
            self.assertEqual(sim.history,[])
            u=sim.gs.players[side].support[0]
            request={'kind':'move','inst':u.inst,'zone':'frontline','index':0}
            self.assertIn(request,requests)
            self.assertTrue(sim.execute(side,request)['ok'])
            self.assertEqual(sim.gs.players[side].frontline[0].card_id,'102_grenadier_vet')
            self.assertEqual(sim.gs.players[side].command_points,5)
            record=json.loads(json.dumps(sim.export_replay()))
            replay=SimulationSession.replay(record,facts=self.facts)
            for viewer in ('self','opp'):self.assertEqual(sim.observe(viewer),replay.observe(viewer))
            self.assertEqual(sim.history,replay.history)
            self.traces.append({'machine_replay':record,'observations':{v:sim.observe(v) for v in ('self','opp')}})

    def test_machine_unknown_scope_and_illegal_requests_zero_commit(self):
        """未接线单位：机器移动必须拒绝且零提交。已接线单位（派生口径）：现在允许移动。

        第六批（口径 A 第②项）：`machine_action_support` 建在派生口径上，`64_panzergrenadier`
        这类已接线卡从"被拒"变成"可移动"。反例改为**程序化挑仍未被支持的单位**，
        另加正例证明已接线卡真能提交（恰好一次）。
        """
        from machine_turn_support import turn_support_report
        unwired=[row['card_id'] for row in turn_support_report(self.facts)
                 if not row['supported'] and row['reason'].startswith('state=')]
        # 轮 350（W-01）：不支持单位已清零 ⇒ 反例集为空时下述循环自然为空。
        if unwired:
            for cid in unwired[:2]:
                sim=self.session(cid);u=sim.gs.players['self'].support[0]
                before=sim.observe('self')
                self.assertFalse(sim.execute('self',{'kind':'move','inst':u.inst,'zone':'frontline','index':0})['ok'],cid)
                self.assertEqual(sim.observe('self'),before);self.assertEqual(sim.history,[])
        for cid in ('64_panzergrenadier','182_landwehr_vet'):
            sim=self.session(cid);u=sim.gs.players['self'].support[0]
            result=sim.execute('self',{'kind':'move','inst':u.inst,'zone':'frontline','index':0})
            self.assertTrue(result['ok'],(cid,result))
            self.assertEqual(len(sim.history),1)
        sim=self.session();u=sim.gs.players['self'].support[0];before=sim.observe('self')
        for index in (True,-1,5,'0'):
            self.assertFalse(sim.execute('self',{'kind':'move','inst':u.inst,'zone':'frontline','index':index})['ok'])
        self.assertEqual(sim.observe('self'),before);self.assertEqual(sim.history,[])

    def test_machine_move_cannot_repeat_without_another_turn(self):
        sim=self.session();u=sim.gs.players['self'].support[0]
        request={'kind':'move','inst':u.inst,'zone':'frontline','index':0}
        self.assertTrue(sim.execute('self',request)['ok'])
        before=sim.observe('self')
        self.assertFalse(sim.execute('self',request)['ok'])
        self.assertEqual(sim.observe('self'),before);self.assertEqual(len(sim.history),1)

if __name__=='__main__':unittest.main(verbosity=2)
