"""目标／选择层（effects_targeting.py）的编译、拒绝与执行回归。

口径（与项目治理规则一致）：
  · 每条模板都要有**真实牌文正例**（从卡池按卡号取，不手抄）与**真实牌文反例**；
  · 需要目标的模板：`run(target=None)` 必须返回 `{'ok': False}` 而不是抛异常；
  · 说不清的句式必须留在"未命中"（拒绝清单逐卡可核对）；
  · 本层不得改变任何既有牌选中的模板（逐卡漂移守卫）；
  · 本层不得用 Python 全局 random（随机必须走 actions.rng；本层三条模板都不涉及随机）。
跑：python -X utf8 test_sim_effects_targeting.py
"""
import pathlib
import re
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import effect_lang  # noqa: E402
import effects_targeting as layer  # noqa: E402
from actions import Actions  # noqa: E402
from effect_lang import compile_all, compile_effect  # noqa: E402
from effect_registry import PATTERNS, effect_order, state  # noqa: E402
from facts import HAND, SUPPORT, CardFacts  # noqa: E402
from scenario import build_state  # noqa: E402
from triggers import RuleRegistry  # noqa: E402

MINE = layer.PRIORITY

# 逐模板真实牌文正例（卡号 → 文本从卡池取；命中集合在 test_hit_sets_are_pinned 里冻结）
POSITIVES = {
    'damage_target_in_zone': ('101st_airborne',),
    'retreat_target_filtered': ('raaf_lightning_f4', 'm16_halftrack'),
    'retreat_group_filtered': ('churchill_mk_iii_avre', 'delaying_tactics'),
}

# 逐模板真实牌文反例：相似但语义不同，必须**不**被本层模板命中
NEGATIVES = {
    # 群体＋缩放（不是"1 个目标"）；"所有目标"未写战线
    'damage_target_in_zone': ('stars_stripes', 'winter_offensive'),
    # "然后…"后续结算／条件从句／"随机"选靶
    'retreat_target_filtered': ('airdrop', 'hummel', 'list_regiment',
                                '327th_pathfinders_vet', 'seaborne_invasion'),
    # 同一张牌还有未建模结算；l640 是既有 retreat_target 的群体形
    'retreat_group_filtered': ('repel_the_attack', 'black_prince',
                               'seaborne_invasion', 'l640'),
}

# 本层**故意不编译**的真实牌文（卡号 → 理由）；拒绝同样要可核对
REFUSED = (
    ('tsu_regiment', '只写"指定 1 个单位"，后续结算在另一句亡计里，需要持续指认状态'),
    ('tiger_moth', '含外部先行词"其"（指前一句刚获得防御力的单位）'),
    ('327th_pathfinders_vet', '"随机使…撤退"：选靶交给随机，施放者不能指定'),
    ('hummel', '条件从句"若有友方坦克"：按无条件执行会改错状态'),
    ('list_regiment', '条件从句"若友方占领了前线"：同上'),
    ('airdrop', '命中句之后还有"然后…"引出的第二段结算'),
    ('repel_the_attack', '除"使所有敌方单位撤退"外还有"若不是最右侧手牌，结束回合"'),
    ('black_prince', '除"使前线所有单位撤退"外还有"前线至多有 2 个单位"的持续限制'),
    ('seaborne_invasion', '撤退子句后逗号接"随机将…加入前线"，同句还有未建模结算'),
    ('winter_offensive', '"所有目标"是否包含双方总部／双方单位未查证'),
    ('winter_warfare', '"所有目标"同上未查证'),
    ('152mm_howitzer_gun', '"所有目标"同上未查证（亡计版）'),
    ('a_few_good_men', '"随机＋精英"选择未建模（卡池 attributes 没有精英字段）'),
    ('matsue_regiment', '"选择并弃 1 张牌"需要玩家选择输入'),
    ('5e_chasseurs', '"指向 1 个单位，使其移至前线"＝指认＋移动的组合'),
    ('chasing_shadows', '"指向 1 个单位，使其移至前线"同上'),
)

# 与既有模板重叠的裸句式：必须仍归既有模板，不得被本层抢走
CONTROLS = {
    'zamo_uprising': 'retreat_one',       # 使 1 个单位撤退。（无阵营／兵种限定）
    'l640': 'retreat_target',             # 亡计：使所有友方单位撤退。
}


# goal round 63: these 12 cards are the INTENDED consequence of the first-sentence preference
# (winner required a target but the first sentence's template does not => the card was unplayable).
INTENDED_FIRST_SENTENCE_20261017 = ['audacity', 'gordon_highlanders', 'hull_down', 'ijn_akagi', 'imperial_weapon_no_2', 'iron_division', 'jet_prototype', 'kings_african_rifles', 'maus', 'mobile_defense', 'the_silent_seventh', 'the_white_death']


class RegistrationTests(unittest.TestCase):
    """注册与顺序：新层靠后，且不改动拆分守卫的 priority_extra。"""

    def test_layer_module_is_discovered(self):
        self.assertIn('effects_targeting', state()['discovered_modules'])

    def test_templates_are_registered_in_declared_order(self):
        names = [name for name, _ in PATTERNS]
        for name in MINE:
            self.assertIn(name, names)
        order = list(effect_order())
        positions = [order.index(name) for name in MINE]
        self.assertEqual(positions, sorted(positions),
                         '本层模板的择优顺序应与 PRIORITY 一致：%s' % (MINE,))
        self.assertEqual(len(positions), len(set(positions)))

    def test_layer_declares_its_own_priority(self):
        """本层用 declare_priority(PRIORITY) 声明顺序（注册表才会读到它）：
        声明集合必须是已注册模板名的子集、无重复，且不重排历史 PRIORITY。"""
        extra = state()['priority_extra']
        self.assertTrue(set(MINE) <= set(extra), '本层顺序必须交给注册表声明')
        self.assertEqual(len(extra), len(set(extra)))
        self.assertTrue(set(extra) <= set(state()['names']))
        order = list(effect_order())
        head_last = max(order.index(name) for name in effect_lang.PRIORITY)
        for name in MINE:
            self.assertGreater(order.index(name), head_last,
                               '新模板必须排在历史 PRIORITY 之后')

    def test_layer_source_has_no_global_randomness(self):
        source = pathlib.Path(layer.__file__).read_text(encoding='utf-8')
        self.assertIsNone(re.search(r'^\s*(?:import random|from random import)', source, re.M))
        self.assertNotIn('random.', source,
                         '本层不得用 Python 全局 random（随机必须走 actions.rng）')


class CompileTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def text(self, card_id):
        text = self.facts.get(card_id)['effect'] or ''
        self.assertTrue(text.strip(), '%s 牌文为空（卡池版本变了？）' % card_id)
        return text

    def names(self, text):
        return [item['name'] for item in compile_all(text)]

    def test_positives_are_real_cards_and_choose_our_template(self):
        for template, card_ids in POSITIVES.items():
            for card_id in card_ids:
                with self.subTest(template=template, card=card_id):
                    text = self.text(card_id)
                    self.assertIn(template, self.names(text), text)
                    self.assertEqual(compile_effect(text)['name'], template, text)

    def test_positive_cards_are_single_effect_after_this_layer(self):
        for card_id in [cid for ids in POSITIVES.values() for cid in ids]:
            with self.subTest(card=card_id):
                self.assertEqual(len(self.names(self.text(card_id))), 1)

    def test_hit_sets_are_pinned_to_real_cards(self):
        got = {name: set() for name in MINE}
        for card_id in self.facts.catalog.cards:
            for name in self.names(self.facts.get(card_id)['effect'] or ''):
                if name in got:
                    got[name].add(card_id)
        self.assertEqual(got, {name: set(ids) for name, ids in POSITIVES.items()},
                         '本层命中集合变化必须显式确认（牌文或模板变了）')

    def test_requires_target_flags(self):
        for card_id in ('101st_airborne', 'raaf_lightning_f4', 'm16_halftrack'):
            with self.subTest(card=card_id):
                self.assertTrue(compile_effect(self.text(card_id))['requires_target'])
        for card_id in ('churchill_mk_iii_avre', 'delaying_tactics'):
            with self.subTest(card=card_id):
                self.assertFalse(compile_effect(self.text(card_id))['requires_target'])

    def test_negative_real_texts_are_not_matched_by_this_layer(self):
        for template, card_ids in NEGATIVES.items():
            for card_id in card_ids:
                with self.subTest(template=template, card=card_id):
                    text = self.text(card_id)
                    self.assertNotIn(template, self.names(text), text)

    def test_refused_real_texts_stay_unmatched_by_this_layer(self):
        for card_id, reason in REFUSED:
            with self.subTest(card=card_id, reason=reason):
                names = self.names(self.text(card_id))
                self.assertEqual([name for name in names if name in MINE], [],
                                 '%s：%s' % (card_id, reason))

    def test_bare_shapes_still_belong_to_existing_templates(self):
        for card_id, expected in CONTROLS.items():
            with self.subTest(card=card_id):
                compiled = compile_effect(self.text(card_id))
                self.assertIsNotNone(compiled)
                self.assertEqual(compiled['name'], expected, card_id)

    def test_no_existing_card_changes_its_chosen_template(self):
        """漂移守卫：把本层模板从择优顺序里摘掉后，逐卡选择必须与现状一致。"""
        def without_layer(text):
            # 与 compile_effect 同口径：先剥"授予他方"的引号能力，再跑模板
            cleaned = effect_lang.strip_granted_abilities(text)
            if not cleaned.strip():
                return None
            by_name = {item['name']: item for item in effect_lang._matches(cleaned)}
            for name in effect_order():
                if name in MINE:
                    continue
                if name in by_name:
                    return effect_lang.prefer_first_name(text, name)
            return None

        changed = []
        for card_id in self.facts.catalog.cards:
            text = self.facts.get(card_id)['effect'] or ''
            if not text.strip():
                continue
            compiled = compile_effect(text)
            now = compiled['name'] if compiled else None
            if now in MINE:
                continue
            before = without_layer(text)
            if now != before:
                changed.append({'card_id': card_id, 'before': before, 'now': now})
        self.assertEqual([r for r in changed if (r.get('card_id') if isinstance(r, dict) else r)
                          not in INTENDED_FIRST_SENTENCE_20261017], [],
                         'except the 12 intended first-sentence fixes')


class ExecutionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.infantry = next(cid for cid, card in cls.facts.catalog.cards.items()
                            if card.get('type') == 'infantry'
                            and (cls.facts.get(cid)['defense'] or 0) >= 3)
        cls.fighter = next(cid for cid, card in cls.facts.catalog.cards.items()
                           if card.get('type') == 'fighter')
        cls.artillery = next(cid for cid, card in cls.facts.catalog.cards.items()
                             if card.get('type') == 'artillery')

    def _fixture(self, spec):
        gs = build_state(self.facts, spec)
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def _compiled(self, card_id):
        return compile_effect(self.facts.get(card_id)['effect'])

    # ── damage_target_in_zone ────────────────────────────────
    def test_zone_damage_needs_a_target(self):
        gs, actions = self._fixture({'self': {'cp': 30},
                                     'opp': {'support': [self.infantry, None, None, None]}})
        self.assertEqual(self._compiled('101st_airborne')['run'](actions, 'self'),
                         {'ok': False, 'reason': '该效果需要指定目标'})

    def test_zone_damage_applies_inside_the_named_zone(self):
        gs, actions = self._fixture({'self': {'cp': 30},
                                     'opp': {'support': [self.infantry, None, None, None]}})
        target = gs.players['opp'].support[0]
        result = self._compiled('101st_airborne')['run'](actions, 'self', target=target)
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['damage'], 2)
        self.assertEqual(result['zone'], '支援阵线')
        self.assertEqual(target.damage, 2)
        kinds = [mutation.kind for mutation in actions.mutations]
        self.assertIn('damage', kinds)
        self.assertIn('effect_damage', kinds)

    def test_zone_damage_refuses_wrong_zone(self):
        gs, actions = self._fixture({'self': {'cp': 30},
                                     'opp': {'frontline': [self.infantry, None, None, None]}})
        target = gs.players['opp'].frontline[0]
        result = self._compiled('101st_airborne')['run'](actions, 'self', target=target)
        self.assertFalse(result['ok'])
        self.assertIn('支援阵线', result['reason'])
        self.assertEqual(target.damage, 0)

    def test_zone_damage_refuses_friendly_target(self):
        gs, actions = self._fixture({'self': {'cp': 30,
                                              'support': [self.infantry, None, None, None]}})
        result = self._compiled('101st_airborne')['run'](
            actions, 'self', target=gs.players['self'].support[0])
        self.assertFalse(result['ok'])
        self.assertIn('阵营', result['reason'])

    # ── retreat_target_filtered ──────────────────────────────
    def test_filtered_retreat_moves_target_to_hand(self):
        gs, actions = self._fixture({'self': {'cp': 30},
                                     'opp': {'support': [self.infantry, None, None, None]}})
        target = gs.players['opp'].support[0]
        result = self._compiled('raaf_lightning_f4')['run'](actions, 'self', target=target)
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['destination'], HAND)   # 支援阵线撤退 → 一律回手牌（官方口径）
        self.assertEqual(target.zone, HAND)
        self.assertIn(target, gs.players['opp'].hand)
        self.assertIn('retreat', [mutation.kind for mutation in actions.mutations])

    def test_filtered_retreat_needs_a_target(self):
        gs, actions = self._fixture({'self': {'cp': 30},
                                     'opp': {'support': [self.infantry, None, None, None]}})
        result = self._compiled('raaf_lightning_f4')['run'](actions, 'self')
        self.assertFalse(result['ok'])
        self.assertIn('指定目标', result['reason'])

    def test_filtered_retreat_refuses_wrong_unit_type(self):
        gs, actions = self._fixture({'self': {'cp': 30},
                                     'opp': {'support': [self.artillery, None, None, None]}})
        target = gs.players['opp'].support[0]
        result = self._compiled('m16_halftrack')['run'](actions, 'self', target=target)
        self.assertFalse(result['ok'])
        self.assertIn('兵种', result['reason'])
        self.assertIsNotNone(gs.players['opp'].support[0])

    def test_filtered_retreat_refuses_wrong_side(self):
        gs, actions = self._fixture({'self': {'cp': 30,
                                              'support': [self.infantry, None, None, None]}})
        result = self._compiled('raaf_lightning_f4')['run'](
            actions, 'self', target=gs.players['self'].support[0])
        self.assertFalse(result['ok'])
        self.assertIn('阵营', result['reason'])

    def test_filtered_retreat_honours_cannot_retreat(self):
        gs, actions = self._fixture({'self': {'cp': 30},
                                     'opp': {'support': [self.infantry, None, None, None],
                                             'protect': {0: ['无法撤退']}}})
        target = gs.players['opp'].support[0]
        result = self._compiled('raaf_lightning_f4')['run'](actions, 'self', target=target)
        self.assertFalse(result['ok'])
        self.assertIn('无法撤退', result['reason'])
        self.assertIsNotNone(gs.players['opp'].support[0])
        self.assertIn('retreat_blocked', [mutation.kind for mutation in actions.mutations])

    # ── retreat_group_filtered ───────────────────────────────
    def test_group_retreat_filters_side_and_type(self):
        gs, actions = self._fixture({'self': {'cp': 30,
                                              'support': [self.infantry, None, None, None]},
                                     'opp': {'support': [self.infantry, self.fighter,
                                                         None, None]}})
        result = self._compiled('churchill_mk_iii_avre')['run'](actions, 'self')
        self.assertTrue(result['ok'], result)
        self.assertEqual(len(result['retreated']), 1)
        self.assertIsNone(gs.players['opp'].support[0], '敌方陆军应已撤退')
        self.assertIsNotNone(gs.players['opp'].support[1], '空军不是陆军，不应移动')
        self.assertIsNotNone(gs.players['self'].support[0], '友方单位不应被"敌方"范围命中')

    def test_group_retreat_zone_variant_covers_both_sides(self):
        gs, actions = self._fixture({'self': {'cp': 30,
                                              'frontline': [self.infantry, None, None, None]},
                                     'opp': {'frontline': [None, self.infantry, None, None]}})
        result = self._compiled('delaying_tactics')['run'](actions, 'self')
        self.assertTrue(result['ok'], result)
        self.assertEqual(len(result['retreated']), 2)
        self.assertIsNone(gs.players['self'].frontline[0])
        self.assertIsNone(gs.players['opp'].frontline[1])
        self.assertIsNotNone(gs.players['self'].support[0], '专家线撤退应落到支援阵线')
        self.assertIsNotNone(gs.players['opp'].support[0])

    def test_group_retreat_does_not_need_a_target(self):
        gs, actions = self._fixture({'self': {'cp': 30},
                                     'opp': {'support': [self.infantry, None, None, None]}})
        compiled = self._compiled('churchill_mk_iii_avre')
        self.assertFalse(compiled['requires_target'])
        self.assertTrue(compiled['run'](actions, 'self', target=None)['ok'])


class RefusalIntegrityTests(unittest.TestCase):
    """拒绝清单本身也要可核对：卡号必须真实存在且有牌文。"""

    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def test_refused_card_ids_exist_with_text(self):
        for card_id, reason in REFUSED:
            with self.subTest(card=card_id, reason=reason):
                self.assertIn(card_id, self.facts.catalog.cards)
                self.assertTrue((self.facts.get(card_id)['effect'] or '').strip())

    def test_negative_and_control_card_ids_exist_with_text(self):
        for card_ids in list(NEGATIVES.values()) + [tuple(CONTROLS)]:
            for card_id in card_ids:
                with self.subTest(card=card_id):
                    self.assertIn(card_id, self.facts.catalog.cards)
                    self.assertTrue((self.facts.get(card_id)['effect'] or '').strip())


if __name__ == '__main__':
    unittest.main(verbosity=2)
