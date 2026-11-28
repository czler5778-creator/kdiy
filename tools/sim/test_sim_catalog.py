"""L2 效果目录 ＋ 空中规则回归。

跑：python -X utf8 tools/sim/test_sim_catalog.py
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from air import can_attack_air, can_intercept  # noqa: E402
from effects_catalog import (IMPLEMENTED_CARD_IDS, EffectCatalog, classify_effect,  # noqa: E402
                             classify_trigger)
from facts import CardFacts  # noqa: E402
from targeting import can_target  # noqa: E402


def id_where(facts, predicate, label):
    for i, c in facts.catalog.cards.items():
        if predicate(c):
            return i
    raise AssertionError('卡池里找不到%s' % label)


class Stub:
    def __init__(self, card_id, zone='support'):
        self.card_id = card_id
        self.zone = zone


class AirTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.ground = id_where(cls.facts, lambda c: c.get('type') == 'infantry', '步兵')
        cls.fighter = id_where(cls.facts, lambda c: c.get('type') == 'fighter', '战斗机')
        cls.bomber = id_where(cls.facts, lambda c: c.get('type') == 'bomber', '轰炸机')
        cls.arty = id_where(cls.facts, lambda c: c.get('type') == 'artillery', '炮兵')

    def test_ground_can_attack_air(self):
        # R67（2026-10-22 所有者）：陆军一直可以攻击空军。
        for ground in (self.ground, self.arty):
            ok, why = can_attack_air(self.facts, Stub(ground), Stub(self.fighter))
            self.assertTrue(ok, '陆军可以攻击空军（%s）' % (why,))

    def test_fighter_can_attack_bomber(self):
        ok, _ = can_attack_air(self.facts, Stub(self.fighter), Stub(self.bomber))
        self.assertTrue(ok)

    def test_only_fighter_can_intercept_air(self):
        self.assertTrue(can_intercept(self.facts, Stub(self.fighter), Stub(self.bomber))[0])
        self.assertFalse(can_intercept(self.facts, Stub(self.ground), Stub(self.bomber))[0])
        self.assertFalse(can_intercept(self.facts, Stub(self.fighter), Stub(self.ground))[0])

    def test_targeting_allows_ground_attacking_air(self):
        # R67：选靶层同样放开（烟幕等限制由既有层处理）。
        gs_attacker = Stub(self.ground, zone='frontline')  # 陆军需在前线才能打敌方支援阵线
        ok, why = can_target(self.facts, gs_attacker, Stub(self.fighter))
        self.assertTrue(ok, '选靶层应允许陆军打空军（%s）' % (why,))


class CatalogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.catalog = EffectCatalog(cls.facts)

    def test_every_card_is_classified(self):
        stats = self.catalog.stats()
        self.assertEqual(stats['total_cards'], len(self.facts.catalog.cards))
        self.assertTrue(all(r['trigger'] for r in self.catalog.rows), '每张牌都要有触发分类')

    def test_implemented_set_matches_real_rules(self):
        """目录里标为已实现的牌，必须真的能在 facts 里查到（防止标了却不存在）。"""
        for card_id in IMPLEMENTED_CARD_IDS:
            self.assertIn(card_id, self.facts.catalog.cards, card_id)
        implemented_ids = {r['card_id'] for r in self.catalog.rows if r['implemented']}
        self.assertEqual(implemented_ids, set(IMPLEMENTED_CARD_IDS.keys()))

    def test_implemented_rate_is_honest(self):
        """实现率必须如实反映缺口（不得因"有词条"就算实现）。"""
        stats = self.catalog.stats()
        self.assertLess(stats['implemented_rate'], 0.05, '当前实现率应仍很低')
        self.assertEqual(stats['implemented'], len(IMPLEMENTED_CARD_IDS))

    def test_classify_trigger_reads_text_prefix(self):
        self.assertEqual(classify_trigger('部署：抽 1 张牌。'), '部署时')
        self.assertEqual(classify_trigger('亡计：抽 1 张牌。'), '亡计（被消灭时）')
        self.assertEqual(classify_trigger('行动后，升为老兵。'), '行动后')
        self.assertEqual(classify_trigger(''), '无牌文')

    def test_classify_effect_is_multi_tag(self):
        tags = classify_effect('部署：对 1 个敌方单位造成 2 点伤害，抽 1 张牌。')
        self.assertIn('伤害', tags)
        self.assertIn('抽牌', tags)

    def test_unclassified_is_flagged_not_dropped(self):
        """每张牌都必须至少有一个标签；不得因为没分类就丢掉它。

        （我原来的断言写成了"未分类的牌不能是已实现"，那是恒真式——没测到任何东西。）
        """
        untagged = [r['card_id'] for r in self.catalog.rows if not r['tags']]
        self.assertEqual(untagged, [], '不得有零标签的牌')
        unclassified = [r for r in self.catalog.rows if r['tags'] == ['未分类']]
        # 未分类必须能被统计看见（而不是被静默并入其它类）
        if unclassified:
            self.assertTrue(all(r['card_id'] for r in unclassified))

    def test_query_filters(self):
        deploy = self.catalog.query(trigger='部署时', limit=500)
        self.assertTrue(deploy)
        self.assertTrue(all(r['trigger'] == '部署时' for r in deploy))
        damage = self.catalog.query(tag='伤害', limit=500)
        self.assertTrue(all('伤害' in r['tags'] for r in damage))

    def test_priority_list_for_implementation(self):
        rows = self.catalog.unimplemented_with_tags(('伤害', '抽牌'), limit=10)
        self.assertTrue(rows)
        self.assertTrue(all(not r['implemented'] for r in rows))
        self.assertTrue(all(('伤害' in r['tags'] or '抽牌' in r['tags']) for r in rows))


if __name__ == '__main__':
    unittest.main(verbosity=2)
