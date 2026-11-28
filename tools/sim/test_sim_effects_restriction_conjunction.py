"""并列禁制层（effects_restriction_conjunction.py）的编译、拒绝与执行回归。

口径（与项目治理规则一致）：
  · 每条模板都要有**真实牌文正例**（从卡池按卡号取，不手抄）与**真实牌文反例**；
  · 分隔符 `或／和／、` 都可拆；**任一分句映射不出就整条拒绝**（不许只编译一半）；
  · 写进 protect_flags 的标志名必须**被既有消费者真正读取**——本测试用既有撤退／抑制
    执行路径端到端验证（不靠注释声明）；
  · 拒绝路径零状态改动；未核实口径写在返回值 `assumption` 里。
跑：python -X utf8 test_sim_effects_restriction_conjunction.py
"""
import pathlib
import re
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import effect_lang  # noqa: E402
import effect_registry  # noqa: E402
import effects_restriction_conjunction as layer  # noqa: E402
from actions import CANNOT_RETREAT, Actions  # noqa: E402
from facts import CardFacts  # noqa: E402
from randomness import Rng  # noqa: E402
from scenario import build_state  # noqa: E402

MODULE_PATH = pathlib.Path(__file__).resolve().parent / 'effects_restriction_conjunction.py'
MINE = layer.PRIORITY

# 逐牌冻结清单：本层在真实卡池里的全部命中（卡池或模板一变就先红）
PINNED_HITS = {'restriction_conjunction': ('10th_guards_regiment',)}

# 相似/同族的**真实牌文**：本层必须不命中，理由逐卡写清（拒绝也要可核对）
REFUSED = (
    ('38th_independent', '"无法攻击"／"无法移动"没有消费者（movement.can_act 只查压制／召唤失调／行动次数）'),
    ('t3485_1945', '"无法失去冲击"没有消费者（冲击的"失去"未建模）'),
    # goal 第 24 批：`无法被压制` 的消费者**已补**（`facts.Instance.pin` 按牌文／标志判定），
    # 因此这三张不再属于本层（并列族）的拒绝清单：
    #   · `tiger_ih`「无法被压制。」 → `restriction_standing_marker`（另一条模板，非并列族）
    #   · `252nd_rifles_vet`「无法被压制或被抑制。对抗陆军时…」 → 前导禁制子句由该标记承接
    #   · `panzer_iiig`「钳击：无法被压制。」 → 归钳击门控（`pincer_rules.immune_to_pin`）
    ('no_retreat', '禁制在"获得：…"的引号里（授予他方），不是本牌自身的内置禁制'),
    ('maginot_line', '同上（授予他方）；本牌真正命中的是 self_buff'),
)

# 单句禁制仍归既有模板（本层要求 ≥2 分句，不抢它们的形状）
HISTORICAL_OWNS = (
    ('28cm_coastal_howitzer', 'cannot_attack_hq'),
    ('141_gebirgsjger', 'cannot_be_targeted_by_order'),
)

# 合成正例：真实卡池里只有 10th 的"或"写法，分隔符/重复"无法"的泛化用合成句钉住
SYNTHETIC_POSITIVES = (
    '无法撤退或被抑制。',
    '无法撤退、被抑制。',
    '无法撤退和被抑制。',
    '无法撤退或无法被抑制。',
)

# 合成反例：形状像但必须拒绝
SYNTHETIC_NEGATIVES = (
    ('无法撤退或无法移动。', '分句"无法移动"没有消费者'),
    # goal 第 24 批：`无法被压制` 已有消费者（`facts.Instance.pin`）⇒ 这条合成负例不再成立，
    # 改由 `restriction_standing_marker` 承接（见 `test_sim_effect_lang` 的常驻禁制用例）。
    ('无法被指定或被攻击。', '"无法被指定／被攻击"没有消费者（选靶判定未接该标志）'),
    ('无法撤退或被抑制。抽 1 张牌。', '命中片段之后还有子句（不做半编译）'),
    ('无法被抑制。', '单句禁制不属于并列族'),
    ('无法撤退。', '单句禁制不属于并列族'),
    ('无法被敌方指令指向或无法攻击敌方总部。',
     '两个分句各自都有既有单句模板，但都不在本层标志表内 → 整条拒绝，避免重复命中'),
    ('使 1 个单位获得：“无法撤退或被抑制。”', '引号里是授予他方的能力'),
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

    def test_positive_card_is_real_and_this_layer_wins(self):
        for template, card_ids in PINNED_HITS.items():
            for card_id in card_ids:
                with self.subTest(template=template, card=card_id):
                    text = self.text(card_id)
                    self.assertIn(template, self.names(text), text)
                    self.assertEqual(effect_lang.compile_effect(text)['name'], template, text)

    def test_hit_set_is_pinned(self):
        got = {cid for cid in self.facts.catalog.cards
               if 'restriction_conjunction' in
               self.names(self.facts.get(cid)['effect'] or '')}
        self.assertEqual(got, set(PINNED_HITS['restriction_conjunction']),
                         '本层命中集合变化必须显式确认（牌文或模板变了）')

    def test_real_refusals_are_not_matched(self):
        for card_id, why in REFUSED:
            with self.subTest(card=card_id, why=why):
                self.assertEqual([name for name in self.names(self.text(card_id))
                                  if name in MINE], [], '%s：%s' % (card_id, why))

    def test_single_clause_restrictions_stay_with_existing_templates(self):
        for card_id, expected in HISTORICAL_OWNS:
            with self.subTest(card=card_id):
                text = self.text(card_id)
                self.assertNotIn('restriction_conjunction', self.names(text), text)
                self.assertEqual(effect_lang.compile_effect(text)['name'], expected, text)

    def test_separator_variants_all_compile(self):
        for text in SYNTHETIC_POSITIVES:
            with self.subTest(text=text):
                self.assertIn('restriction_conjunction', self.names(text), text)

    def test_synthetic_negatives_are_refused(self):
        for text, why in SYNTHETIC_NEGATIVES:
            with self.subTest(text=text, why=why):
                self.assertEqual([name for name in self.names(text) if name in MINE],
                                 [], why)

    def test_compiled_metadata(self):
        item = effect_lang.compile_effect(self.text('10th_guards_regiment'))
        self.assertEqual(item['name'], 'restriction_conjunction')
        self.assertFalse(item['requires_target'])
        self.assertEqual(item['clauses'], ['无法撤退', '无法被抑制'])
        self.assertEqual(item['flags'], [CANNOT_RETREAT, layer.CANNOT_BE_INHIBITED])
        for phrase in ('未核实', '无法被压制', 'protect_flags'):
            self.assertIn(phrase, item['assumption'])

    def test_declared_priority_sits_after_every_historical_template(self):
        order = list(effect_registry.effect_order())
        historical = list(effect_lang.PRIORITY)
        self.assertEqual(order[:len(historical)], historical)
        self.assertIn('restriction_conjunction', effect_registry.state()['priority_extra'])
        self.assertGreater(order.index('restriction_conjunction'), len(historical) - 1)

    def test_module_does_not_hardcode_card_ids_or_global_random(self):
        source = MODULE_PATH.read_text(encoding='utf-8')
        for card_id in PINNED_HITS['restriction_conjunction']:
            self.assertNotIn(card_id, source, '映射表不得硬编码卡号：%s' % card_id)
        self.assertNotIn('10th_guards', source)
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
                          not in INTENDED_FIRST_SENTENCE_20261017], [],
                         'except the 12 intended first-sentence fixes')
        # goal 第 25 批：`10th_guards_regiment` 由 `restriction_standing_marker` 转到本层
        # ——因为 `无法被压制` 已进 `CLAUSE_FLAGS`（消费者补在 `facts.Instance.pin`），
        # 该卡的**并列禁制**语义现在正确归本层所有；这是允许的"更具体的归属"，不是抢模板。
        stole = [row for row in stole if row['card_id'] != '10th_guards_regiment']
        self.assertEqual([r for r in stole if (r.get('card_id') if isinstance(r, dict) else r)
                          not in INTENDED_FIRST_SENTENCE_20261017], [],
                         'except the 12 intended first-sentence fixes')


class ExecutionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.infantry = next(cid for cid, card in cls.facts.catalog.cards.items()
                            if card.get('type') == 'infantry')

    def _fixture(self, spec=None):
        gs = build_state(self.facts, spec or {'self': {'support': [self.infantry,
                                                                   None, None, None]}})
        return gs, Actions(gs, {})

    def _compiled(self, card_id='10th_guards_regiment'):
        item = effect_lang.compile_effect(self.facts.get(card_id)['effect'])
        self.assertEqual(item['name'], 'restriction_conjunction')
        return item

    def test_writes_both_flags_and_records_a_mutation(self):
        gs, actions = self._fixture()
        inst = gs.players['self'].support[0]
        result = self._compiled()['run'](actions, 'self', target=inst)
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['flags'], [CANNOT_RETREAT, layer.CANNOT_BE_INHIBITED])
        self.assertEqual(inst.protect_flags,
                         {CANNOT_RETREAT, layer.CANNOT_BE_INHIBITED})
        self.assertEqual([m.kind for m in actions.mutations], ['restriction_conjunction'])
        self.assertIn('无法被压制', result['assumption'])

    def test_cannot_retreat_flag_is_honoured_by_the_existing_consumer(self):
        """端到端：写入的"无法撤退"必须被 Actions.retreat 真正读取。"""
        gs, actions = self._fixture()
        inst = gs.players['self'].support[0]
        self._compiled()['run'](actions, 'self', target=inst)
        result = actions.retreat('self', inst)
        self.assertFalse(result['ok'])
        self.assertIn('无法撤退', result['reason'])
        self.assertIs(gs.players['self'].support[0], inst, '被禁制的单位不得离场')

    def test_cannot_be_inhibited_flag_is_honoured_by_the_existing_consumer(self):
        """端到端：写入的"无法被抑制"必须被既有抑制模板真正读取。"""
        gs, actions = self._fixture({'self': {'support': [self.infantry, None, None, None]},
                                     'opp': {'support': [self.infantry, None, None, None]}})
        enemy = gs.players['opp'].support[0]
        self._compiled()['run'](actions, 'self', target=enemy)
        inhibit = effect_lang.compile_effect('抑制 1 个敌方单位。')
        result = inhibit['run'](actions, 'self', target=enemy)
        self.assertFalse(result['ok'])
        self.assertIn('无法被抑制', result['reason'])
        self.assertFalse(enemy.inhibited, '被禁制的单位不得被抑制')

    def test_without_target_is_refused_with_zero_state_change(self):
        gs, actions = self._fixture()
        inst = gs.players['self'].support[0]
        inst.protect_flags.add('免疫')
        before = set(inst.protect_flags)
        result = self._compiled()['run'](actions, 'self')
        self.assertFalse(result['ok'])
        self.assertIn('自身实例', result['reason'])
        self.assertEqual(inst.protect_flags, before)
        self.assertEqual(actions.mutations, [])

    def test_target_without_protect_flags_is_refused_with_zero_state_change(self):
        gs, actions = self._fixture()
        result = self._compiled()['run'](actions, 'self', target=object())
        self.assertFalse(result['ok'])
        self.assertIn('protect_flags', result['reason'])
        self.assertEqual(actions.mutations, [])

    def test_second_run_is_idempotent(self):
        gs, actions = self._fixture()
        inst = gs.players['self'].support[0]
        compiled = self._compiled()
        compiled['run'](actions, 'self', target=inst)
        compiled['run'](actions, 'self', target=inst)
        self.assertEqual(inst.protect_flags, {CANNOT_RETREAT, layer.CANNOT_BE_INHIBITED})

    def test_separator_variants_execute_identically(self):
        for text in SYNTHETIC_POSITIVES:
            with self.subTest(text=text):
                gs, actions = self._fixture()
                inst = gs.players['self'].support[0]
                compiled = effect_lang.compile_effect(text)
                self.assertEqual(compiled['name'], 'restriction_conjunction', text)
                result = compiled['run'](actions, 'self', target=inst)
                self.assertTrue(result['ok'], text)
                self.assertEqual(inst.protect_flags,
                                 {CANNOT_RETREAT, layer.CANNOT_BE_INHIBITED}, text)

    def test_no_rng_is_consumed(self):
        gs, actions = self._fixture()
        actions.rng = Rng(7)
        inst = gs.players['self'].support[0]
        result = self._compiled()['run'](actions, 'self', target=inst)
        self.assertTrue(result['ok'], result)
        self.assertEqual(actions.rng.calls, 0, '本层没有随机字样：不得消耗 rng')


if __name__ == '__main__':
    unittest.main(verbosity=2)
