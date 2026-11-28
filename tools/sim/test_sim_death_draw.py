import pathlib,sys,unittest
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parent))
from facts import CardFacts,SUPPORT
from scenario import build_state
from actions import Actions
from turn_flow import TurnFlow
from deck import Deck
from effect_lang import compile_effect
class DeathDrawTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.facts=CardFacts()
    def arena(self,cid='61st_infantry_regiment',side='self',hand=None,cards=None):
        gs=build_state(self.facts,{side:{'support':[cid],'hand':hand or [],'deck':cards or []}})
        a=Actions(gs,{});flow=TurnFlow(gs,a)
        return gs,a,flow,gs.players[side].support[0]
    def kill(self,a,inst):return compile_effect('消灭 1 个单位')['run'](a,'self',inst)
    def test_two_frozen_death_cards_draw_from_real_deck(self):
        for cid in ['61st_infantry_regiment','shoge_detachment']:
            with self.subTest(cid=cid):
                gs,a,flow,inst=self.arena(cid,cards=['mito_regiment'])
                top=gs.players['self'].deck[0]
                self.kill(a,inst)
                self.assertIn(top,gs.players['self'].hand)
                self.assertEqual(top.zone,'hand');self.assertEqual(gs.players['self'].deck,[])
                self.assertEqual(flow.deck.drawn['self'],1)
    def test_repeated_death_and_turn_share_fatigue(self):
        gs,a,flow,inst=self.arena()
        other=gs.new_instance('shoge_detachment','self',SUPPORT);gs.players['self'].place(other,SUPPORT,1)
        self.kill(a,inst);self.kill(a,other)
        self.assertEqual(gs.players['self'].hq,17)
        other_flow=TurnFlow(gs,a);other_flow.begin('self')
        self.assertIs(other_flow.deck,flow.deck)
        self.assertEqual(gs.players['self'].hq,14);self.assertEqual(flow.deck.fatigue_count('self'),3)
    def test_opponent_death_draw_uses_opponent_deck(self):
        gs,a,_,inst=self.arena(side='opp',cards=['mito_regiment'])
        self.kill(a,inst)
        self.assertEqual([c.card_id for c in gs.players['opp'].hand],['mito_regiment'])
        self.assertEqual(gs.players['self'].hand,[])
    def test_overflow_uses_existing_deck_policy(self):
        gs,a,_,inst=self.arena(hand=['mito_regiment']*9,cards=['mito_regiment'])
        top=gs.players['self'].deck[0];self.kill(a,inst)
        self.assertEqual(len(gs.players['self'].hand),9);self.assertEqual(top.zone,'discard')
        receipts=[row for row in gs.log if row[0]=='death_draw']
        self.assertEqual(receipts[0][2]['overflow'],1)
    def test_inhibit_prevents_death_draw(self):
        gs,a,_,inst=self.arena(cards=['mito_regiment']);inst.inhibit()
        self.kill(a,inst)
        self.assertEqual(gs.players['self'].hand,[]);self.assertEqual(len(gs.players['self'].deck),1)
    def test_bare_actions_death_draw_and_recreated_actions_share_fatigue(self):
        gs=build_state(self.facts,{'self':{'support':['61st_infantry_regiment','shoge_detachment']}})
        first,second=list(gs.players['self'].support[:2])
        self.kill(Actions(gs,{}),first)
        self.kill(Actions(gs,{}),second)
        TurnFlow(gs,Actions(gs,{})).begin('self')
        self.assertEqual(gs.players['self'].hq,14)
        self.assertEqual(len(gs.players['self'].discard),2)
        self.assertFalse(any(row[0]=='unwired_death_draw_context' for row in gs.log))
    def test_existing_explicit_deck_is_reused(self):
        gs,a,flow,_=self.arena();self.assertIs(a.deck,flow.deck)
        self.assertIs(TurnFlow(gs,a).deck,flow.deck)
    def test_foreign_deck_is_rejected(self):
        gs,a,_,_=self.arena();other=build_state(self.facts,{})
        with self.assertRaises(ValueError):TurnFlow(gs,a,deck=Deck(other,None))
    def test_used_context_replacement_rejects_without_resetting_fatigue(self):
        gs,a,flow,inst=self.arena()
        self.kill(a,inst)
        with self.assertRaises(ValueError):a.deck=Deck(gs,None)
        self.assertEqual(gs.players['self'].hq,19)
        TurnFlow(gs,Actions(gs,{})).begin('self')
        self.assertEqual(gs.players['self'].hq,17)
    def test_overflow_context_cannot_be_replaced(self):
        gs,a,_,inst=self.arena(hand=['mito_regiment']*9,cards=['mito_regiment'])
        self.kill(a,inst)
        with self.assertRaises(ValueError):a.deck=Deck(gs,None)
    def test_foreign_deck_assignment_does_not_change_game(self):
        gs,a,_,inst=self.arena(cards=['mito_regiment']);other=build_state(self.facts,{})
        with self.assertRaises(ValueError):a.deck=Deck(other,None)
        self.kill(a,inst)
        self.assertEqual([c.card_id for c in gs.players['self'].hand],['mito_regiment'])
    def test_existing_flow_follows_game_context_initialization(self):
        gs,a,flow,_=self.arena()
        explicit=Deck(gs,None,seed=42)
        TurnFlow(gs,Actions(gs,{}),deck=explicit)
        flow.begin('self')
        self.assertEqual(explicit.fatigue_count('self'),1)
        self.assertEqual(Actions(gs,{}).deck.fatigue_count('self'),1)
if __name__=='__main__':unittest.main(verbosity=2)
