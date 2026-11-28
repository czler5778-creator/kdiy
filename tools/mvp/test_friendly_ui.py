import unittest
from engine import Catalog,InputError
from friendly_ui import metadata,parse,Names
from build import construct

C=Catalog();CARD='102_grenadier';NAME=C.cards[CARD]['name']
class Friendly(unittest.TestCase):
    def test_official_chinese_nations_and_anzac_build(self):
        nations=metadata(C)['nations'];a=next(n for n in nations if n['value']=='Anzac')
        self.assertEqual(a['name'],'澳新军团');self.assertTrue(a['ally_only'])
        ident=next(i for i,c in C.cards.items() if c['faction']=='Anzac' and c['collectible'] and not c['reserved'])
        r=construct(C,{'main':'Britain','ally':'Anzac','mode':'standard','core':[{'card_id':ident,'count':1}]})
        self.assertEqual(r['status'],'proposed');self.assertTrue(r['validation']['valid']);self.assertTrue(any(e['card_id']==ident for e in r['deck']['cards']))
        self.assertEqual(C.parse(r['code'])['ally'],'Anzac')
    def test_core_and_inventory_names(self):
        self.assertEqual(parse(C,{'kind':'core','text':'保留 '+NAME+' 2张'}),[{'card_id':CARD,'count':2}])
        self.assertEqual(parse(C,{'kind':'inventory','text':NAME+' 0张'}),{CARD:0})
        for text in ['不认识的自定义卡 2张',NAME+' -2张',NAME+' 1张\n'+NAME+' 2张',NAME+' 0张']:
            with self.assertRaises(InputError):parse(C,{'kind':'core','text':text})
    def test_ambiguity_never_guessed(self):
        names=Names(C);names.by['同名牌']=[CARD,'other']
        with self.assertRaisesRegex(InputError,'多张牌'):names.resolve('同名牌')
    def test_chinese_axes_conditions_and_refs(self):
        rows=parse(C,{'kind':'axes','text':'主轴：来源到收益\n来源：'+NAME+'\n收益：'+NAME+'\n条件：实际部署后\n说明：需要满足费用'})
        self.assertEqual(rows[0]['sources'],[CARD]);self.assertEqual(rows[0]['role'],'main');self.assertEqual(rows[0]['conditions'],'实际部署后')
        free=parse(C,{'kind':'axes','text':'补牌用于运转，空手收益需要有足够的卸牌费用。'})
        self.assertEqual(free[0]['sources'],[]);self.assertIn('尚未明确',free[0]['conditions'])
        with self.assertRaises(InputError):parse(C,{'kind':'axes','text':'主轴：错误\n来源：DIY_CARD'})
    def test_chinese_resource_order(self):
        r=parse(C,{'kind':'resource','text':'指挥点：2\n手牌：'+NAME+' 1张\n部署 '+NAME+'\n行动 '+NAME})
        self.assertEqual(r['hand'],{CARD:1});self.assertEqual([x['kind'] for x in r['actions']],['deploy','operate'])
        with self.assertRaises(InputError):parse(C,{'kind':'resource','text':'部署 '+NAME})
    def test_limits_and_old_backup_compatibility(self):
        self.assertEqual(parse(C,{'kind':'constraints','text':'允许合成\n普通万能牌 3张'}),{'inventory_policy':'craft','wildcards':{'Standard':3}})
        with self.assertRaises(InputError):parse(C,{'kind':'constraints','text':'预算随便'})
        self.assertEqual(parse(C,{'kind':'core','text':'[{"card_id":"102_grenadier","count":2}]'}),[{'card_id':CARD,'count':2}])
if __name__=='__main__':unittest.main()
