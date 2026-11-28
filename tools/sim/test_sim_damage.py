import pathlib,sys,unittest
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parent))
from facts import CardFacts,SUPPORT
from scenario import build_state
from actions import Actions
from combat import Combat
from effect_lang import compile_effect
class DamageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts=CardFacts()
        cls.cid=next(cid for cid,c in cls.facts.catalog.cards.items() if c.get('type')=='infantry' and not c.get('attributes'))
    def arena(self):
        gs=build_state(self.facts,{'self':{'cp':20,'frontline':[self.cid]},'opp':{'support':[self.cid,self.cid]}})
        return gs,Actions(gs,{}),gs.players['self'].frontline[0],gs.players['opp'].support[0]
    def effect(self,a,text,target=None):return compile_effect(text)['run'](a,'self',target)
    def test_immune_unit_blocks_combat(self):
        gs,a,atk,target=self.arena();target.immunity=True
        out=Combat(a).attack('self',atk,target)
        self.assertEqual(target.damage,0);self.assertEqual(out['damage_dealt'],0)
    def test_immune_unit_blocks_effect(self):
        gs,a,_,target=self.arena();target.immunity=True
        self.effect(a,'对 1 个敵方单位造成 2 点伤害'.replace('敵','敌'),target)
        self.assertEqual(target.damage,0)
    def test_immune_hq_blocks_combat(self):
        gs,a,atk,_=self.arena();gs.players['opp'].protect_flags.add('免疫')
        Combat(a).attack('self',atk,face=True)
        self.assertEqual(gs.players['opp'].hq,20)
    def test_immune_hq_blocks_effect(self):
        gs,a,_,_=self.arena();gs.players['opp'].protect_flags.add('免疫')
        self.effect(a,'对敌方总部造成 3 点伤害')
        self.assertEqual(gs.players['opp'].hq,20)
    def test_aoe_checks_each_unit(self):
        gs,a,_,target=self.arena();target.immunity=True
        other=gs.players['opp'].support[1]
        self.effect(a,'对所有敌方单位造成 2 点伤害')
        self.assertEqual((target.damage,other.damage),(0,2))
    def test_effect_damage_settles_death(self):
        gs,a,_,target=self.arena()
        self.effect(a,'对 1 个敌方单位造成 99 点伤害',target)
        self.assertEqual(target.damage,99)
        self.assertIn(target,gs.players['opp'].discard)
        self.assertNotIn(target,gs.players['opp'].units_on_board())
    def test_inhibit_cancels_immunity(self):
        gs,a,_,target=self.arena();target.immunity=True
        self.effect(a,'抑制 1 个敌方单位',target)
        self.effect(a,'对 1 个敌方单位造成 2 点伤害',target)
        self.assertEqual(target.damage,2)
    def test_immune_hq_scaled_reports_actual_zero(self):
        gs,a,_,_=self.arena();gs.players['opp'].protect_flags.add('免疫')
        result=self.effect(a,'对敌方总部造成等同于剩余指挥点的伤害')
        self.assertEqual(result['damage'],0);self.assertEqual(result['damage_requested'],20)
        self.assertEqual(gs.hq_damage['opp'],0)
    def test_immune_attacker_counter_reports_actual_zero(self):
        for ambush in (False,True):
            with self.subTest(ambush=ambush):
                gs,a,atk,target=self.arena();atk.immunity=True
                target.defense_delta=20  # 先存活，才有普通反击可供免疫验证
                if ambush:target.granted_keywords.add('ambush')
                result=Combat(a).attack('self',atk,target)
                self.assertEqual(result['counter'],0);self.assertGreater(result['counter_requested'],0)
                self.assertEqual(atk.damage,0)
    def test_group_reports_mixed_actual_damage(self):
        gs,a,_,target=self.arena();target.immunity=True;other=gs.players['opp'].support[1]
        result=self.effect(a,'对所有敌方单位造成 2 点伤害')
        self.assertEqual(result['actual_damage'],{target.inst:0,other.inst:2})
    def test_destroy_immune_unit_is_not_blocked(self):
        gs,a,_,target=self.arena();target.immunity=True
        self.effect(a,'消灭 1 个单位',target)
        self.assertEqual(target.zone,'discard');self.assertEqual(target.damage,0)
if __name__=='__main__':unittest.main(verbosity=2)
