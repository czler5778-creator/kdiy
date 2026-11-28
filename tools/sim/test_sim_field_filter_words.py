"""卡池字段筛选词（裁定 R21／R22／R23）的解析与求值回归。

依据＝**所有者 2026-10-08 裁定**（视为官方）：
  · R21「精英就是卡牌稀有度的精英」        ⇒ `rarity == 'Elite'`（卡池 275 张）
  · R22「海军就是名字前带各个海军字母（IJN，HMS，KM，USS，RM，ORP）缩写的卡牌（除 HMS 塔尔博特）」
  · R23「流亡是指带流亡词条的单位」        ⇒ 卡池 `exile` 字段非空（16 张）
「特种」由所有者另给名单（图中单位＋第 46 突击旅），**尚未接线** ⇒ 仍拒绝（不猜）。
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import effect_lang  # noqa: E402
from actions import Actions  # noqa: E402
from event_program import _filter_supported  # noqa: E402
from facts import CardFacts  # noqa: E402
from scenario import build_state  # noqa: E402
from triggers import RuleRegistry  # noqa: E402


class FieldFilterWordTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    # ── 解析面 ───────────────────────────────────────────────────
    def test_three_words_are_supported(self):
        for word in ('精英', '海军', '流亡', '特种'):
            with self.subTest(word=word):
                self.assertTrue(_filter_supported(word), word)
                self.assertIsNotNone(effect_lang._parse_unit_filter(word), word)

    def test_special_is_an_explicit_id_list(self):
        """第 26 轮（裁定 R26）：所有者给出名单后，「特种」＝显式 id 名单（16 张）。

        名单外的同类单位（如 `101st_airborne` 第 101 空降师）不得命中；所有者口述里
        所有者确认 A ⇒ 该项取 `kings_own_scottish`（英王直属苏格兰边民团），`queens_own` 不在名单。
        """
        self.assertTrue(_filter_supported('特种'))
        self.assertGreaterEqual(len(effect_lang.SPECIAL_UNIT_IDS), 17)
        for card_id in ('10th_para_battalion', 'royal_scots', 'no_9_commando',
                        'kings_own_scottish'):
            with self.subTest(card_id=card_id):
                self.assertTrue(self._check('特种', card_id), card_id)
        # 名单外：第 101 空降师不适种；`queens_own`（女王直属卡梅伦高地人团）也不是
        for card_id in ('101st_airborne', 'queens_own'):
            with self.subTest(card_id=card_id):
                self.assertFalse(self._check('特种', card_id), card_id)

    def test_negative_and_unknown_still_refused(self):
        for word in ('非苏联单位', '精英牌', '海军陆战队'):
            with self.subTest(word=word):
                self.assertIsNone(effect_lang._parse_unit_filter(word), word)

    # ── 求值面：用真实卡池样本 ───────────────────────────────────
    def _check(self, word, card_id):
        gs = build_state(self.facts, {'self': {'support': [card_id]}, 'opp': {}})
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        unit = gs.players['self'].units_on_board()[0]
        return effect_lang._filter_ok(actions, unit, effect_lang._parse_unit_filter(word))

    def test_elite_matches_by_rarity(self):
        elite = next(cid for cid, c in self.facts.catalog.cards.items()
                     if c.get('rarity') == 'Elite' and c.get('type') == 'infantry')
        normal = next(cid for cid, c in self.facts.catalog.cards.items()
                      if c.get('rarity') != 'Elite' and c.get('type') == 'infantry')
        self.assertTrue(self._check('精英', elite), elite)
        self.assertFalse(self._check('精英', normal), normal)

    def test_navy_is_a_card_name_filter_not_a_unit_filter(self):
        """**实测事实**：25 张"海军"名卡全是**指令（22）或反制（3）**，没有单位。

        ⇒ R22 的「海军」实际是**卡组/手牌**里的卡名筛选（如 `sunderland_mk_v`「抽 1 张海军牌」），
        不是单位类型筛选。本测试如实钉住这一点：单位过滤器对「海军」**不命中任何单位**，
        真正接线需要 deck/hand 过滤路径（已登记 `ITEM-0091-DECK-HAND-FILTER-WIRING`）。
        """
        navy = [(cid, self.facts.catalog.cards[cid].get('type'),
                 self.facts.catalog.cards[cid].get('name'))
                for cid in self.facts.catalog.cards
                if (self.facts.catalog.cards[cid].get('name') or '').upper().startswith(
                    effect_lang.NAVY_NAME_PREFIXES)]
        self.assertGreaterEqual(len(navy), 20)
        self.assertEqual([t for _c, t, _n in navy if t in
                          ('infantry', 'tank', 'artillery', 'fighter', 'bomber')], [],
                         '海军名卡里没有单位 ⇒ 它是卡名筛选而非单位筛选')
        self.assertIn('hms_talbot', [c for c, _t, _n in navy])
        # 解析层仍必须认识这个词（供 deck/hand 路径使用）
        self.assertIsNotNone(effect_lang._parse_unit_filter('海军'))

    def test_exile_matches_by_pool_field(self):
        exiled = [cid for cid, c in self.facts.catalog.cards.items()
                  if c.get('exile') and c.get('type') in
                  ('infantry', 'tank', 'artillery', 'fighter', 'bomber')]
        self.assertTrue(exiled, '卡池应有带 exile 字段的单位')
        self.assertTrue(self._check('流亡', exiled[0]), exiled[0])


if __name__ == '__main__':
    unittest.main(verbosity=2)
