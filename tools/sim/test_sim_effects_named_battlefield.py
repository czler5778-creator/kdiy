"""具名加入战场族（effects_named_battlefield.py）的编译、拒绝与执行回归。

口径（与项目治理规则一致）：
  · 每条模板都要有**真实牌文正例**（从卡池按卡号取，不手抄）与**真实牌文反例**；
  · "若可能，加入前线"必须按空格位判定：前线有空位就进前线，否则进支援阵线；
    前线＋支援阵线都不够 count 张时**整条拒绝且零状态改动**；
  · 未核实口径（入场区优先级、是否免部署费、满员处理）必须在返回值 `assumption` 里写明；
  · 本层不得抢走既有模板的牌，也不得用 Python 全局 random。
跑：python -X utf8 test_sim_effects_named_battlefield.py
"""
import pathlib
import re
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import effect_lang  # noqa: E402
import effect_registry  # noqa: E402
import effects_named_battlefield as layer  # noqa: E402
from actions import Actions  # noqa: E402
from facts import FRONTLINE, SUPPORT, CardFacts  # noqa: E402
from randomness import Rng  # noqa: E402
from scenario import build_state  # noqa: E402

MODULE_PATH = pathlib.Path(__file__).resolve().parent / 'effects_named_battlefield.py'
MINE = layer.PRIORITY

# 逐牌冻结清单：本层在真实卡池里的全部命中（卡池或模板一变就先红）
PINNED_HITS = {'add_named_to_battlefield': ('air_cover', 'uss_yorktown')}

# 相似但语义不同的**真实牌文**：本层必须不命中（拒绝也要有据可查）
REFUSED = (
    ('line_of_engagement', '最接近的反例：落点写成"若可能，将其中 1 张加入前线"（只放其中一张）'),
    ('radar_alert', '不是具名引号卡名，且带"随机"＋"花费相近"限定'),
    ('scorching_sun', '对象是"手中所有单位"，不是具名卡'),
    ('ki61ii_tony', '“花费友方剩余的 7 个指挥点加入战场”，没有具名引号卡名'),
    ('eagle_day', '"加入战场并使其获得闪击"，带未建模附加子句'),
    ('35th_mountain_rifles', '"被从卡组中移除时，改为加入战场"：不是具名生成'),
    ('m36_jackson', '"因敌方弃掉时，改为加入战场"：同上'),
)

# 历史模板必须继续赢（本层不得抢走既有语义）
HISTORICAL_OWNS = (
    ('亡计：将 2 个“步兵第 16 团”加入支援阵线。', 'add_named_to_support'),
    ('亡计：将 1 张“铁锤”加入手中。', 'add_named_to_hand'),
)

# 合成边界句（卡池里没有同形的真实牌文，仅用于钉住形状判据）
SYNTHETIC_NEGATIVES = (
    ('将 1 个“F2A 水牛”加入战场。', '裸写法没写落点（战场＝前线还是支援阵线）'),
    ('将 0 个“F2A 水牛”加入战场，若可能，加入前线。', 'count 不是正整数'),
    ('将 2 个“F2A 水牛”加入战场，若可能，加入前线。然后抽 1 张牌。', '命中片段之后还有子句'),
    ('部署：将 2 个“F2A 水牛”加入战场，若可能，加入前线。抽 1 张牌。', '同一张牌还有别的句子'),
)


# goal round 63: these 12 cards are the INTENDED consequence of the first-sentence preference
# (winner required a target but the first sentence's template does not => the card was unplayable).
INTENDED_FIRST_SENTENCE_20261017 = ['audacity', 'gordon_highlanders', 'hull_down', 'ijn_akagi', 'imperial_weapon_no_2', 'iron_division', 'jet_prototype', 'kings_african_rifles', 'maus', 'mobile_defense', 'the_silent_seventh', 'the_white_death']


class CompileTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def text(self, card_id):
        text = self.facts.get(card_id)['effect'] or ''
        self.assertTrue(text.strip(), '%s 牌文为空（卡池版本变了？）' % card_id)
        return text

    def names(self, text):
        return [item['name'] for item in effect_lang.compile_all(text)]

    def test_positive_cards_are_real_and_this_layer_wins(self):
        for template, card_ids in PINNED_HITS.items():
            for card_id in card_ids:
                with self.subTest(template=template, card=card_id):
                    text = self.text(card_id)
                    self.assertIn(template, self.names(text), text)
                    compiled = effect_lang.compile_effect(text)
                    self.assertEqual(compiled['name'], template, text)

    def test_hit_set_is_pinned(self):
        got = set()
        for card_id in self.facts.catalog.cards:
            if 'add_named_to_battlefield' in self.names(self.facts.get(card_id)['effect'] or ''):
                got.add(card_id)
        self.assertEqual(got, set(PINNED_HITS['add_named_to_battlefield']),
                         '本层命中集合变化必须显式确认（牌文或模板变了）')

    def test_real_refusals_are_not_matched(self):
        for card_id, why in REFUSED:
            with self.subTest(card=card_id, why=why):
                self.assertEqual([name for name in self.names(self.text(card_id))
                                  if name in MINE], [], '%s：%s' % (card_id, why))

    def test_synthetic_negative_shapes_are_not_matched(self):
        for text, why in SYNTHETIC_NEGATIVES:
            with self.subTest(text=text, why=why):
                self.assertEqual([name for name in self.names(text) if name in MINE], [], why)

    def test_historical_named_templates_keep_winning(self):
        for text, expected in HISTORICAL_OWNS:
            with self.subTest(text=text):
                compiled = effect_lang.compile_effect(text)
                self.assertIsNotNone(compiled, text)
                self.assertEqual(compiled['name'], expected, text)

    def test_compiled_metadata(self):
        for card_id, count in (('air_cover', 2), ('uss_yorktown', 4)):
            with self.subTest(card=card_id):
                item = next(i for i in effect_lang.compile_all(self.text(card_id))
                            if i['name'] == 'add_named_to_battlefield')
                self.assertEqual(item['count'], count)
                self.assertEqual(item['card_name'], 'F2A 水牛')
                self.assertFalse(item['requires_target'])
                self.assertIn('未核实', item['assumption'])
                self.assertIn('不扣指挥点', item['assumption'])
                self.assertIn('不消耗 rng', item['assumption'])

    def test_declared_priority_sits_after_every_historical_template(self):
        order = list(effect_registry.effect_order())
        historical = list(effect_lang.PRIORITY)
        self.assertEqual(order[:len(historical)], historical)
        self.assertIn('add_named_to_battlefield', effect_registry.state()['priority_extra'])
        self.assertGreater(order.index('add_named_to_battlefield'), len(historical) - 1)

    def test_module_does_not_hardcode_card_ids_or_global_random(self):
        source = MODULE_PATH.read_text(encoding='utf-8')
        for card_id in PINNED_HITS['add_named_to_battlefield']:
            self.assertNotIn(card_id, source, '具名解析不得硬编码卡号：%s' % card_id)
        self.assertNotIn('brewster_f2a', source, '具名解析不得硬编码卡号')
        self.assertIsNone(re.search(r'^\s*(?:import random|from random import)', source, re.M))
        self.assertNotIn('random.', source)


class DriftTests(unittest.TestCase):
    """漂移守卫：本层只允许赢在"此前没有任何模板命中"的牌上。"""

    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.order = list(effect_registry.effect_order())

    def test_no_existing_card_changes_its_chosen_template(self):
        def without_layer(text):
            cleaned = effect_lang.strip_granted_abilities(text)
            if not cleaned.strip():
                return None
            by_name = {item['name']: item for item in effect_lang._matches(cleaned)}
            for name in self.order:
                if name in MINE:
                    continue
                if name in by_name:
                    return effect_lang.prefer_first_name(text, name)
            return None

        changed, stole = [], []
        for card_id in self.facts.catalog.cards:
            text = self.facts.get(card_id)['effect'] or ''
            if not text.strip():
                continue
            compiled = effect_lang.compile_effect(text)
            now = compiled['name'] if compiled else None
            before = without_layer(text)
            if now in MINE:
                if before is not None:
                    stole.append({'card_id': card_id, 'before': before, 'now': now})
                continue
            if now != before:
                changed.append({'card_id': card_id, 'before': before, 'now': now})
        self.assertEqual([r for r in changed if (r.get('card_id') if isinstance(r, dict) else r)
                          not in INTENDED_FIRST_SENTENCE_20261017], [], '本层改变了既有牌的选中模板')
        self.assertEqual([r for r in stole if (r.get('card_id') if isinstance(r, dict) else r)
                          not in INTENDED_FIRST_SENTENCE_20261017], [], '本层抢走了既有模板（只允许赢在未命中的牌上）')


class ExecutionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.filler = next(cid for cid, card in cls.facts.catalog.cards.items()
                          if card.get('type') == 'infantry')
        cls.order_id = next(cid for cid, card in cls.facts.catalog.cards.items()
                            if card.get('type') == 'order' and sum(
                                1 for other in cls.facts.catalog.cards.values()
                                if other.get('name') == card.get('name')) == 1)
        cls.order_name = cls.facts.get(cls.order_id)['name']

    def _fixture(self, spec=None, seed=None):
        gs = build_state(self.facts, spec or {'self': {'cp': 20}})
        actions = Actions(gs, {})
        if seed is not None:
            actions.rng = Rng(seed)
        return gs, actions

    def _compiled(self, card_id):
        text = self.facts.get(card_id)['effect']
        compiled = effect_lang.compile_effect(text)
        self.assertEqual(compiled['name'], 'add_named_to_battlefield', text)
        return compiled

    def _board(self, gs, side='self'):
        return [inst for inst in gs.players[side].units_on_board()]

    def test_frontline_is_filled_first(self):
        gs, actions = self._fixture({'self': {'cp': 20}})
        result = self._compiled('air_cover')['run'](actions, 'self')
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['in_frontline'], 2)
        self.assertEqual(result['in_support'], 0)
        self.assertEqual([inst.card_id for inst in gs.players['self'].frontline[:2]],
                         ['brewster_f2a', 'brewster_f2a'])
        self.assertEqual(gs.players['self'].frontline[2:], [None, None, None])
        self.assertEqual(gs.players['self'].support, [None, None, None, None])
        self.assertEqual([p['zone'] for p in result['placed']], [FRONTLINE, FRONTLINE])
        self.assertEqual(gs.players['self'].command_points, 20, '不扣指挥点')
        self.assertNotIn('deploy', [m.kind for m in actions.mutations],
                         '牌文写"加入战场"，不发 deploy 事件')
        self.assertEqual([m.kind for m in actions.mutations],
                         ['add_named_to_battlefield'] * 2)
        for inst in self._board(gs):
            self.assertEqual(inst.deployed_turn, gs.turn, '召唤失调口径')

    def test_partial_frontline_spills_into_support(self):
        gs, actions = self._fixture({'self': {'cp': 20,
                                              'frontline': [self.filler] * 4}})
        result = self._compiled('air_cover')['run'](actions, 'self')
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['in_frontline'], 1)
        self.assertEqual(result['in_support'], 1)
        self.assertEqual(gs.players['self'].frontline[4].card_id, 'brewster_f2a')
        self.assertIsNone(gs.players['self'].support[1])
        self.assertEqual(gs.players['self'].support[0].card_id, 'brewster_f2a')
        self.assertEqual([p['zone'] for p in result['placed']], [FRONTLINE, SUPPORT])

    def test_full_frontline_falls_back_to_support(self):
        gs, actions = self._fixture({'self': {'cp': 20, 'frontline': [self.filler] * 5}})
        before_front = list(gs.players['self'].frontline)
        result = self._compiled('air_cover')['run'](actions, 'self')
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['in_frontline'], 0)
        self.assertEqual(result['in_support'], 2)
        self.assertEqual(gs.players['self'].frontline, before_front, '前线已满，不动它')
        self.assertEqual([inst.card_id for inst in gs.players['self'].support[:2]],
                         ['brewster_f2a', 'brewster_f2a'])

    def test_uss_yorktown_places_four_in_the_frontline(self):
        gs, actions = self._fixture({'self': {'cp': 20}})
        result = self._compiled('uss_yorktown')['run'](actions, 'self')
        self.assertTrue(result['ok'], result)
        self.assertEqual(len(result['placed']), 4)
        self.assertEqual(result['in_frontline'], 4)
        self.assertEqual([inst.card_id for inst in gs.players['self'].frontline[:4]],
                         ['brewster_f2a'] * 4)
        self.assertIsNone(gs.players['self'].frontline[4])

    def test_insufficient_space_refuses_with_zero_state_change(self):
        gs, actions = self._fixture({'self': {'cp': 20,
                                              'frontline': [self.filler] * 5,
                                              'support': [self.filler] * 4}})
        before = (list(gs.players['self'].frontline), list(gs.players['self'].support),
                  list(actions.mutations))
        result = self._compiled('air_cover')['run'](actions, 'self')
        self.assertFalse(result['ok'])
        self.assertIn('没有足够空位', result['reason'])
        self.assertEqual(result['placed'], [])
        self.assertEqual(gs.players['self'].frontline, before[0])
        self.assertEqual(gs.players['self'].support, before[1])
        self.assertEqual(actions.mutations, before[2], '拒绝时不得留下任何迁移记录')
        self.assertNotIn('brewster_f2a', [i.card_id for i in self._board(gs)])

    def test_no_rng_is_consumed(self):
        gs, actions = self._fixture({'self': {'cp': 20}}, seed=7)
        result = self._compiled('air_cover')['run'](actions, 'self')
        self.assertTrue(result['ok'], result)
        self.assertEqual(actions.rng.calls, 0, '本族没有随机字样：不得消耗 rng')

    def test_missing_named_card_is_reported_and_board_untouched(self):
        text = '将 2 个“并不存在的具名卡”加入战场，若可能，加入前线。'
        compiled = effect_lang.compile_effect(text)
        self.assertEqual(compiled['name'], 'add_named_to_battlefield', text)
        gs, actions = self._fixture({'self': {'cp': 20}})
        result = compiled['run'](actions, 'self')
        self.assertFalse(result['ok'])
        self.assertIn('卡池里没有', result['reason'])
        self.assertEqual(self._board(gs), [])
        self.assertEqual(gs.players['self'].support, [None] * 4)

    def test_named_card_that_is_not_a_unit_is_refused(self):
        text = '将 1 个“%s”加入战场，若可能，加入前线。' % self.order_name
        compiled = effect_lang.compile_effect(text)
        self.assertEqual(compiled['name'], 'add_named_to_battlefield', text)
        gs, actions = self._fixture({'self': {'cp': 20}})
        result = compiled['run'](actions, 'self')
        self.assertFalse(result['ok'])
        self.assertIn('不是单位', result['reason'])
        self.assertEqual(self._board(gs), [])

    def test_missing_game_context_is_refused(self):
        compiled = self._compiled('air_cover')
        result = compiled['run'](None, 'self')
        self.assertFalse(result['ok'])
        self.assertIn('缺少对局上下文', result['reason'])

    def test_refusal_card_ids_and_texts_exist(self):
        for card_id, why in REFUSED:
            with self.subTest(card=card_id, why=why):
                self.assertIn(card_id, self.facts.catalog.cards)
                self.assertTrue((self.facts.get(card_id)['effect'] or '').strip())


if __name__ == '__main__':
    unittest.main(verbosity=2)
