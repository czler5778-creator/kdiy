"""状态真实结果回归，预期来自归档词条，不从实现计算。"""
import pathlib, sys, unittest, copy
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from facts import CardFacts, SUPPORT, FRONTLINE
from scenario import build_state
from actions import Actions
from combat import Combat
from movement import Movement
from turn_flow import TurnFlow
from effect_lang import _suppress, _suppress_target, _suppress_all, _suppress_adjacent

class PinTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.cid = next(cid for cid,c in cls.facts.catalog.cards.items()
                       if c.get('type')=='infantry' and c.get('faction')=='Germany'
                       and 'shock' not in (c.get('attributes') or []))
    def arena(self):
        gs=build_state(self.facts, {'self':{'cp':20,'support':[self.cid]},
                                   'opp':{'cp':20,'support':[self.cid]}})
        a=Actions(gs, {})
        return gs,a,TurnFlow(gs,a),gs.players['self'].support[0],gs.players['opp'].support[0]
    def pin(self, gs,a,target):
        return _suppress(a,'self','压制 1 个单位',None)['run'](a,'self',target)
    def test_pinned_actions_have_no_side_effects(self):
        for op in ('act','move','attack','face'):
            with self.subTest(op=op):
                gs,a,_,inst,target=self.arena();self.pin(gs,a,inst)
                if op in ('attack', 'face'):
                    gs.players['self'].remove_from_board(inst)
                    gs.players['self'].place(inst, FRONTLINE, 0)
                before=copy.deepcopy((gs.players['self'].command_points,gs.action_index,
                                      gs.log,inst.action_used,target.damage,gs.players['opp'].hq))
                if op=='act':out=a.act('self',inst)
                elif op=='move':out=Movement(a).move('self',inst,FRONTLINE,0)
                else:out=Combat(a).attack('self',inst,target=target,face=(op=='face'))
                self.assertFalse(out['ok'])
                self.assertIn('压制',out['reason'])
                self.assertEqual(before,(gs.players['self'].command_points,gs.action_index,
                                      gs.log,inst.action_used,target.damage,gs.players['opp'].hq))
                self.assertEqual(a.mutations,[])
    def test_own_turn_pin_lasts_through_next_own_turn(self):
        gs,a,flow,inst,_=self.arena();self.pin(gs,a,inst)
        flow.end('self');self.assertTrue(inst.suppressed)
        flow.end('opp');self.assertTrue(inst.suppressed)
        flow.end('self');self.assertFalse(inst.suppressed)
        self.assertTrue(a.act('self',inst)['ok'])
    def test_enemy_turn_pin_expires_at_owner_next_end(self):
        gs,a,flow,_,target=self.arena();self.pin(gs,a,target)
        flow.end('self');self.assertTrue(target.suppressed)
        flow.end('opp');self.assertFalse(target.suppressed)
    def test_repin_during_owner_next_turn_extends_expiry(self):
        gs,a,flow,inst,_=self.arena();self.pin(gs,a,inst)
        flow.end('self');flow.end('opp');gs.active='self'
        self.pin(gs,a,inst)
        flow.end('self');self.assertTrue(inst.suppressed)
        flow.end('opp');self.assertTrue(inst.suppressed)
        flow.end('self');self.assertFalse(inst.suppressed)
    def test_cleared_pin_allows_move(self):
        gs,a,flow,_,target=self.arena();self.pin(gs,a,target)
        flow.end('self');flow.end('opp')
        self.assertTrue(Movement(a).move('opp',target,FRONTLINE,0)['ok'])
    def test_pinned_defender_can_counter(self):
        gs,a,_,inst,target=self.arena();self.pin(gs,a,target)
        gs.players['self'].remove_from_board(inst)
        gs.players['self'].place(inst, FRONTLINE, 0)
        out=Combat(a).attack('self',inst,target)
        self.assertTrue(out['ok']);self.assertGreater(out['counter'],0)
    def test_all_pin_templates_register_expiry(self):
        cases=[(_suppress,'压制 1 个单位'),(_suppress_target,'将其压制'),
               (_suppress_adjacent,'压制 1 个敌方单位和其相邻单位')]
        for compiler,text in cases:
            with self.subTest(text=text):
                gs,a,flow,_,target=self.arena()
                compiler(a,'self',text,None)['run'](a,'self',target)
                flow.end('self');self.assertTrue(target.suppressed)
                flow.end('opp');self.assertFalse(target.suppressed)
    def test_group_pin_from_opponent_targets_self(self):
        gs,a,flow,inst,target=self.arena();gs.active='opp'
        _suppress_all(a,'opp','压制所有敌方单位',None)['run'](a,'opp')
        self.assertTrue(inst.suppressed);self.assertFalse(target.suppressed)
        flow.end('opp');self.assertTrue(inst.suppressed)
        flow.end('self');self.assertFalse(inst.suppressed)
    def test_own_turn_removed_pin_remains_until_next_owner_end(self):
        from second_front import SecondFront
        gs,a,flow,inst,_=self.arena();self.pin(gs,a,inst)
        SecondFront(a,flow.turns).resolve('self',inst)
        flow.end('self');flow.end('opp')
        self.assertIn(inst,gs.players['self'].units_on_board())
        self.assertTrue(inst.suppressed)
        self.assertFalse(a.act('self',inst)['ok'])
        flow.end('self');self.assertFalse(inst.suppressed)
    def test_removed_pin_expires_before_return(self):
        from second_front import SecondFront
        gs,a,flow,inst,_=self.arena();gs.active='opp'
        self.pin(gs,a,inst)
        SecondFront(a,flow.turns).resolve('self',inst)
        flow.end('opp');flow.end('self')
        self.assertIn(inst,gs.players['self'].units_on_board())
        self.assertFalse(inst.suppressed)


class InhibitTests(unittest.TestCase):
    setUpClass = classmethod(PinTests.setUpClass.__func__)
    arena = PinTests.arena
    def inhibit(self, gs,a,inst):
        from effect_lang import _inhibit
        return _inhibit(a,'self','抑制 1 个单位',None)['run'](a,'self',inst)
    def test_reset_preserves_damage_and_deploy_cost(self):
        gs,a,flow,inst,_=self.arena()
        inst.attack_delta,inst.defense_delta,inst.action_cost_delta=4,5,-1
        inst.cost_delta=-2;inst.damage=1
        inst.temporary_buffs.append((gs.turn,3,4))
        self.inhibit(gs,a,inst)
        self.assertEqual((inst.attack_delta,inst.defense_delta,inst.action_cost_delta),(0,0,0))
        self.assertEqual((inst.damage,inst.cost_delta),(1,-2))
        self.assertEqual(inst.temporary_buffs,[])
        flow.end('self');self.assertEqual((inst.attack_delta,inst.defense_delta),(0,0))
    def test_original_keywords_removed_new_grants_work(self):
        import keywords
        gs,a,_,inst,_=self.arena()
        inst.card_id=next(cid for cid,c in self.facts.catalog.cards.items() if 'blitz' in (c.get('attributes') or []))
        inst.granted_keywords.add('guard');inst.immunity=True
        self.inhibit(gs,a,inst)
        self.assertFalse(keywords.has(self.facts,inst,'blitz'))
        self.assertFalse(keywords.has(self.facts,inst,'guard'));self.assertFalse(inst.immunity)
        inst.granted_keywords.add('blitz');inst.deployed_turn=gs.turn
        self.assertTrue(keywords.has(self.facts,inst,'blitz'))
        self.assertTrue(Movement(a).can_act(inst)[0])
    def test_combat_and_targeting_use_effective_keywords(self):
        import targeting
        gs,a,_,inst,target=self.arena()
        target.card_id=next(cid for cid,c in self.facts.catalog.cards.items() if 'heavyArmor1' in (c.get('attributes') or []))
        self.assertEqual(Combat(a).heavy_armor(target),1)
        self.inhibit(gs,a,target);self.assertEqual(Combat(a).heavy_armor(target),0)
        target.granted_keywords.add('guard')
        self.assertTrue(targeting.has_keyword(self.facts,target,'guard'))
    def test_inhibited_deployment_still_triggers_other_sources(self):
        from triggers import RuleRegistry
        gs,a,_,inst,_=self.arena();inst.card_id=next(cid for cid,c in self.facts.catalog.cards.items() if c.get('name')=='别-4')
        self.assertIn('友方部署单位时',self.facts.get(inst.card_id)['effect'])
        deploying=gs.new_instance(self.cid,'self','hand');gs.players['self'].hand.append(deploying)
        deploying.inhibit();a.rules=RuleRegistry().as_actions_rules()
        out=a.deploy('self',deploying);a.drain_events(out['event'])
        self.assertIn(inst,gs.players['self'].hand)
    def test_smokescreen_regrant_clears_old_loss(self):
        from effect_lang import _grant_keyword
        import targeting
        gs,a,_,inst,target=self.arena();inst.lost_smokescreen=True
        gs.players['opp'].remove_from_board(target)
        gs.players['opp'].place(target, FRONTLINE, 0)
        self.inhibit(gs,a,inst)
        _grant_keyword(a,'self','使其获得烟幕',None)['run'](a,'self',inst)
        self.assertTrue(Movement(a).is_protected_by_smokescreen(inst))
        self.assertFalse(targeting.can_target(self.facts,target,inst)[0])
        inst.lost_smokescreen=True
        self.assertTrue(targeting.can_target(self.facts,target,inst)[0])
    def test_invalid_smokescreen_grant_skips_only_grant(self):
        from effect_lang import _grant_keyword
        grant = _grant_keyword(None, 'self', '使其获得烟幕', None)['run']
        for reason in ('frontline', 'guard', 'fighter'):
            with self.subTest(reason=reason):
                gs, a, _, inst, _ = self.arena()
                if reason == 'frontline':
                    gs.players['self'].remove_from_board(inst)
                    gs.players['self'].place(inst, FRONTLINE, 0)
                elif reason == 'guard':
                    inst.granted_keywords.add('guard')
                else:
                    inst.card_id = next(cid for cid, card in self.facts.catalog.cards.items()
                                        if card.get('type') == 'fighter')
                inst.lost_smokescreen = True
                out = grant(a, 'self', inst)
                self.assertTrue(out['ok'])
                self.assertFalse(out['granted'])
                self.assertNotIn('smokescreen', inst.granted_keywords)
                self.assertTrue(inst.lost_smokescreen)
    def test_invalid_adjacent_target_no_reset(self):
        gs,a,_,inst,_=self.arena();inst.attack_delta=3
        result=_suppress_adjacent(a,'self','抑制 1 个敌方单位和其相邻单位',None)['run'](a,'self',inst)
        self.assertFalse(result['ok']);self.assertEqual(inst.attack_delta,3)
        self.assertEqual(a.mutations,[])
    def test_inhibited_trigger_source_no_longer_pays(self):
        from triggers import RuleRegistry
        gs,a,_,inst,_=self.arena()
        inst.card_id='kanazawa_regiment'
        other=gs.new_instance(self.cid,'self',SUPPORT);gs.players['self'].place(other,SUPPORT,1)
        a.rules=RuleRegistry().as_actions_rules()
        self.inhibit(gs,a,inst)
        out=a.retreat('self',other);a.drain_events(out['event'])
        self.assertEqual(gs.players['opp'].hq,20)
    def test_defense_reset_can_kill_without_inventing_damage(self):
        gs,a,_,inst,_=self.arena()
        base=self.facts.get(inst.card_id)['defense']
        inst.defense_delta=3;inst.damage=base
        result=self.inhibit(gs,a,inst)
        self.assertTrue(result['destroyed'])
        self.assertEqual(inst.damage,base)
        self.assertIn(inst,gs.players['self'].discard)
        self.assertNotIn(inst,gs.players['self'].units_on_board())
    def test_inhibit_protection_rejects_without_reset(self):
        gs,a,_,inst,_=self.arena();inst.protect_flags.add('无法被抑制');inst.attack_delta=3
        result=self.inhibit(gs,a,inst)
        self.assertFalse(result['ok']);self.assertFalse(inst.inhibited)
        self.assertEqual(inst.attack_delta,3);self.assertEqual(a.mutations,[])
    def test_inhibit_enemy_relative_to_caster(self):
        from effect_lang import _inhibit
        gs,a,_,inst,target=self.arena()
        rule=_inhibit(a,'opp','抑制 1 个敌方单位',None)
        self.assertTrue(rule['run'](a,'opp',inst)['ok'])
        self.assertFalse(rule['run'](a,'opp',target)['ok'])
    def test_inhibit_adjacent_and_target_reset(self):
        gs,a,_,inst,target=self.arena()
        neighbour=gs.new_instance(self.cid,'opp',SUPPORT);gs.players['opp'].place(neighbour,SUPPORT,1)
        for unit in (target,neighbour):unit.attack_delta=3
        _suppress_adjacent(a,'self','抑制 1 个敌方单位和其相邻单位',None)['run'](a,'self',target)
        self.assertEqual((target.attack_delta,neighbour.attack_delta),(0,0))
        inst.defense_delta=4
        _suppress_target(a,'self','将其抑制',None)['run'](a,'self',inst)
        self.assertEqual(inst.defense_delta,0)

if __name__=='__main__':unittest.main(verbosity=2)
