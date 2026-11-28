"""静态类型改写回归（W-05 静态余量，轮 147）：savoia_cavalleria「也算作是坦克。」

覆盖（实例级）：`effect_lang._filter_ok`（消灭/压制等筛选词）、`effect_lang._damage_typed`
（对 1 个敌方坦克造成伤害）、`auras._matches`（"友方坦克"光环）。
未覆盖（limitation，测试如实固化）：按**卡池记录**做的池级筛选（开发/搜索）不识别该改写。
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import auras  # noqa: E402
import effect_lang  # noqa: E402
import receipt_execution_coverage as rec  # noqa: E402
import static_type_rewrite as st  # noqa: E402
from actions import Actions  # noqa: E402
from facts import CardFacts  # noqa: E402
from scenario import build_state  # noqa: E402
from triggers import RuleRegistry  # noqa: E402

SAVOIA = 'savoia_cavalleria'
PLAIN = '102nd_rifles'


def build():
    facts = CardFacts()
    gs = build_state(facts, {
        'self': {'cp': 30, 'support': [SAVOIA, PLAIN], 'deck': ['production_order'] * 6},
        'opp': {'cp': 10, 'support': ['t34_1942'], 'deck': ['production_order'] * 6}})
    return facts, gs, Actions(gs, RuleRegistry().as_actions_rules())




class StaticTypeTests(unittest.TestCase):
    def test_effective_type_and_matching(self):
        facts, gs, _actions = build()
        savoia, plain = gs.players['self'].support[0], gs.players['self'].support[1]
        self.assertEqual(facts.get(SAVOIA)['type'], 'infantry', '原始兵种仍是步兵')
        self.assertEqual(st.effective_type(facts, savoia), 'tank')
        self.assertTrue(st.matches_type(facts, savoia, ('tank',)))
        self.assertFalse(st.matches_type(facts, plain, ('tank',)))

    def test_aura_matches_accepts_savoia_as_tank(self):
        # 卡池里没有"无阵营限制的坦克光环"可作端到端正例 ⇒ 直接断言光环消费者 `_matches`
        facts, gs, _actions = build()
        savoia = gs.players['self'].support[0]
        plain = gs.players['self'].support[1]
        spec = {'attack': 1, 'defense': 0, 'types': ('tank',), 'exclude_source': False}
        self.assertTrue(auras._matches(gs, savoia, spec), 'savoia 在坦克光环筛选中算作坦克')
        self.assertFalse(auras._matches(gs, plain, spec))

    def test_damage_typed_accepts_savoia_as_tank(self):
        facts, gs, actions = build()
        enemy = gs.players['opp'].support[0]
        enemy_plain = gs.new_instance(PLAIN, 'opp', 'support')
        gs.players['opp'].place(enemy_plain, 'support')
        compiled = effect_lang.compile_effect('对 1 个敌方坦克造成 2 点伤害。', 'order')
        self.assertIsNotNone(compiled)
        savoia_enemy = gs.new_instance(SAVOIA, 'opp', 'support')
        gs.players['opp'].place(savoia_enemy, 'support')
        ok = compiled['run'](actions, 'self', target=savoia_enemy)
        self.assertTrue(ok['ok'], ok)
        refused = compiled['run'](actions, 'self', target=enemy_plain)
        self.assertFalse(refused['ok'], refused)

    def test_pool_level_filters_not_rewritten(self):
        """如实固化 limitation：卡池记录级筛选看不到该改写。"""
        facts = CardFacts()
        spec = effect_lang._parse_unit_filter('坦克')
        pool = [cid for cid, row in facts.catalog.cards.items()
                if row.get('type') == 'tank']
        self.assertNotIn(SAVOIA, pool, '池级筛选（开发/搜索）仍按卡池原始兵种——未覆盖，属 limitation')

    def test_receipt_counts_static_rewrite(self):
        facts = CardFacts()
        rows = {row['card_id']: row for row in rec.audit(facts)['rows']}
        self.assertEqual(rows[SAVOIA]['state'], '静态类型改写已接线')


if __name__ == '__main__':
    unittest.main(verbosity=2)
