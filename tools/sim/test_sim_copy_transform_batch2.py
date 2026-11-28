# -*- coding: utf-8 -*-
"""`effects_copy_transform_batch2`（复制＋身份改写余量批）的正反用例（ITEM-0091，族批）。

证明四件事，每条都能逐卡核对：
  ① 四张真实缺口牌编译到本层模板，且**掩码形态**同样命中（`effect_lang._matches` 的硬要求）；
  ② 整句锚定：四条都声明 `declare_combined`（命中即整张牌已完整解释，`compile_all` 只剩一条）；
     形状相近但说不清的写法一律不命中；
  ③ 真实运行（走**真实入口**：`Actions.deploy` ＋ `drain_events`／`Actions.play_order`）：
     复制体真的出现在卡组顶／支援阵线且卡号正确，转化真的换掉 `card_id` 且旧实例离开可查区，
     移除真的进移除区；
  ④ 反例：没给目标／目标不在场／支援阵线空位不足／卡组没有该词条单位 ⇒ **零改动**；
     既有复制／转化牌的选中模板一张都不变。

跑：python -X utf8 tools/sim/test_sim_copy_transform_batch2.py
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import effect_registry  # noqa: E402
import removal_rules  # noqa: E402
from actions import Actions  # noqa: E402
from effect_lang import compile_all, compile_effect, mask_trigger_clauses  # noqa: E402
from facts import CardFacts, SUPPORT  # noqa: E402
from scenario import build_state  # noqa: E402
from triggers import RuleRegistry  # noqa: E402

import effects_copy_transform_batch2 as layer  # noqa: E402

TEMPLATES = layer.TEMPLATES
CARDS = {'sherwood_foresters': 'copy_unit_onto_owner_deck_top',
         'fog_of_war': 'remove_unit_copy_two_onto_owner_deck_top',
         'covert_operation': 'take_deck_top_covert_and_copy_to_support',
         'victory_banners': 'convert_owner_units_into_target'}
# 同族真实牌文：本层**不得**命中（理由逐条写清）
REFUSED = (
    ('meteor', '攻击后移除 ＋ 双倍面板的复制入卡组：面板修正与多子句都未建模'),
    ('colossus', '随机敌方卡组 3 张指令的复制洗入 ＋ 引号授予亡计'),
    ('agency_africa', '敌方明牌＝隐藏信息'),
    ('uncle_sam', '只写「复制」没写落点'),
    ('seac', '「构筑之外」在卡池里没有对应字段'),
    ('75th_rifle_regiment', '落点「总部相邻处」未建模（HQ 是标量 player.hq）'),
    ('second_front', '跨回合「下个敌方回合结束时返回并复制」'),
    ('retribution_j', '限制写在引号授予里 ⇒ 模板收不到（需 grant_ability 共享改动）'),
    ('qf_40mm_mk_iii', '条件「本回合对敌方总部造成过伤害」＋ 落点未写'),
    ('38th_independent', '多子句：复制数未建模且另有指挥点槽观察者'),
    ('jagdpanzer_iv', '随机敌方手牌＝隐藏信息'),
    ('out_with_the_old', '要先触发其亡计再转化'),
    ('semper_fi', '「前 8 张中的 4 张」要选牌 ＋ 未建模的「算作是海军」'),
    ('123s', '「此单位」回指触发主体并要继承其效果'),
    ('5th_wilno_brigade', '转化后的卡名没写（「1 个单位」）'),
    ('savoia_cavalleria', '「也算作是坦克」＝兵种归属，卡池无「算作」字段'),
    ('lovat_scouts', '「算作是海军」＝R22 卡名前缀语义，无消费者'),
    ('betasom', '同上的临时「算作是海军，直到下个友方回合结束」'),
    ('40_royal_marine', '亡计：返回卡组顶并算作是海军（归属改写 ＋ 区变更）'),
)
# 既有复制／转化牌：选中模板必须原样不变（本层不重复实现、不抢模板）
EXISTING = {'queens_own': 'put_on_deck_top',
            'grounded': 'put_on_deck_top',
            'rout': 'convert_unit_to_named',
            '3rd_carpathian': 'convert_unit_to_named',
            'capitulation': 'convert_all_units_to_named',
            'orp_general_haller': 'convert_unit_and_adjacent_to_named',
            'mosquito_b_mk_iv': 'convert_self_to_named',
            'mosquito_f_mk_ii': 'convert_self_to_named',
            'honorifics': 'convert_unit_to_last_dead_friendly',
            '336th_guards_naval': 'select_hand_copy_into_support'}
# 合成反例：形状相近但本层必须不命中
NEGATIVE_TEXTS = (
    ('将 1 个单位的复制返回卡组顶。', '缺「其所有者」：谁的卡组说不清'),
    ('将 2 个单位的复制返回其所有者卡组顶。', '只接「1 个单位」的复制'),
    ('移除 1 个单位。将 2 张复制置于卡组顶。', '缺「所有者」：谁的卡组说不清'),
    ('移除 1 个单位。将 2 张复制洗入其所有者卡组。', '落点是「洗入卡组」而不是「置于卡组顶」'),
    ('将卡组顶的 1 张隐蔽单位和 1 个复制加入手牌。', '落点是手牌，不是支援阵线'),
    ('将卡组顶的 1 张海军单位和 1 个复制加入支援阵线。', '「海军」是 R22 卡名前缀，无卡池字段'),
    ('将其所有者的所有单位转换为此单位。', '缺「指向 1 个单位。」的目标声明 ⇒ 目标说不清'),
    ('将所有敌方单位转换为此单位。', '「此单位」没有先行词'),
)
BLANK_UNIT = '1_infantry_regiment'          # 无牌文单位
OTHER_BLANK_UNIT = '104th_infantry_regiment'
COVERT_UNIT = '103rd_cavalry_recon'         # 卡池实测带 covert（隐蔽）词条的单位
TARGET_CARD = '102nd_rifles'


class CompileTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def text(self, card_id):
        text = self.facts.get(card_id)['effect'] or ''
        self.assertTrue(text.strip(), '%s 牌文为空（卡池版本变了？）' % card_id)
        return text

    def test_real_cards_compile_to_this_layer(self):
        for card_id, template in CARDS.items():
            with self.subTest(card_id=card_id):
                entry = self.facts.get(card_id)
                compiled = compile_effect(self.text(card_id), entry['type'])
                self.assertIsNotNone(compiled, self.text(card_id))
                self.assertEqual(compiled['name'], template, self.text(card_id))
                self.assertFalse(compiled.get('partial'), card_id)

    def test_masked_form_is_accepted(self):
        """这四张牌文都没有句首触发从句 ⇒ 掩码是恒等；恒等形态下必须照常命中。"""
        for card_id, template in CARDS.items():
            with self.subTest(card_id=card_id):
                raw = self.text(card_id)
                masked = mask_trigger_clauses(raw)
                self.assertEqual(masked, raw, '%s 没有句首触发从句' % card_id)
                self.assertIn(template,
                              [item['name'] for item in compile_all(masked)], masked)

    def test_combined_is_declared_and_only_one_match_remains(self):
        """四条都锚定整句 ⇒ 声明 declare_combined；组合子句卡片只留本层一条命中。"""
        claimed = effect_registry.combined_claimed()
        for template in TEMPLATES:
            self.assertIn(template, claimed, template)
        for card_id in ('fog_of_war', 'victory_banners', 'covert_operation',
                        'sherwood_foresters'):
            with self.subTest(card_id=card_id):
                names = [item['name'] for item in compile_all(self.text(card_id))]
                self.assertEqual(names, [CARDS[card_id]], names)

    def test_anchored_negatives_stay_unmatched(self):
        for text, why in NEGATIVE_TEXTS:
            with self.subTest(text=text, why=why):
                names = [item['name'] for item in compile_all(text)]
                for template in TEMPLATES:
                    self.assertNotIn(template, names, '%s：%s' % (why, text))

    def test_refused_real_cards_are_not_matched_by_this_layer(self):
        for card_id, why in REFUSED:
            with self.subTest(card_id=card_id, why=why):
                names = [item['name'] for item in compile_all(self.text(card_id))]
                for template in TEMPLATES:
                    self.assertNotIn(template, names, '%s：%s' % (card_id, why))

    def test_existing_cards_keep_their_template(self):
        for card_id, template in EXISTING.items():
            with self.subTest(card_id=card_id):
                entry = self.facts.get(card_id)
                compiled = compile_effect(self.text(card_id), entry['type'])
                self.assertIsNotNone(compiled, card_id)
                self.assertEqual(compiled['name'], template, self.text(card_id))

    def test_plan_metadata(self):
        sherwood = compile_effect(self.text('sherwood_foresters'), 'infantry')
        self.assertTrue(sherwood['requires_target'])
        self.assertTrue(sherwood['player_target'], '部署侧的玩家自选目标走 player_target')
        fog = compile_effect(self.text('fog_of_war'), 'order')
        self.assertTrue(fog['requires_target'])
        self.assertTrue(fog['player_target'])
        self.assertEqual(fog['count'], 2)
        covert = compile_effect(self.text('covert_operation'), 'order')
        self.assertFalse(covert['requires_target'], '落点写死在支援阵线，不需要选靶')
        self.assertEqual(covert['keyword'], 'covert')
        banners = compile_effect(self.text('victory_banners'), 'order')
        self.assertTrue(banners['requires_target'])
        for card_id, template in CARDS.items():
            with self.subTest(card_id=card_id):
                entry = self.facts.get(card_id)
                compiled = compile_effect(self.text(card_id), entry['type'])
                self.assertIn('assumption', compiled)
                for phrase in ('复制体＝同卡号全新白板实例',):
                    if 'copy' in template or 'convert' in template:
                        self.assertIn(phrase if 'copy' in template else '转化写点复用',
                                      compiled['assumption'])


class RegistrationTests(unittest.TestCase):
    def test_layer_module_is_discovered(self):
        state = effect_registry.state()
        self.assertIn('effects_copy_transform_batch2', state['discovered_modules'])
        for name in TEMPLATES:
            self.assertIn(name, state['names'])
            self.assertIn(name, state['priority_extra'])

    def test_layer_does_not_use_declare_priority_head(self):
        self.assertEqual(set(effect_registry.state()['priority_head_declared']),
                         {'select_hand_into_play', 'select_hand_copy_into_support'})


class RunTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _actions(self, spec):
        gs = build_state(self.facts, spec)
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def _plan(self, card_id):
        entry = self.facts.get(card_id)
        return compile_effect(entry['effect'].strip(), entry['type'])

    # ── copy_unit_onto_owner_deck_top（sherwood_foresters）───────────────
    def test_sherwood_foresters_via_the_real_deploy_action(self):
        gs, actions = self._actions({'self': {'cp': 20, 'hand': ['sherwood_foresters']},
                                     'opp': {'cp': 20, 'support': [OTHER_BLANK_UNIT]}})
        victim = gs.players['opp'].units_on_board()[0]
        inst = gs.players['self'].hand[0]
        deck_before = list(gs.players['opp'].deck)
        result = actions.deploy('self', inst, zone='support', target=victim)
        self.assertTrue(result.get('ok'), result)
        actions.drain_events(result['event'])
        records = [row for row in getattr(gs, 'deploy_triggers', []) or []
                   if row['card_id'] == 'sherwood_foresters']
        self.assertTrue(records, '部署效果必须有执行记录')
        self.assertEqual(records[0]['template'], 'copy_unit_onto_owner_deck_top')
        self.assertTrue((records[0]['result'] or {}).get('ok'), records[0]['result'])
        deck = gs.players['opp'].deck
        self.assertEqual(len(deck), len(deck_before) + 1)
        self.assertEqual(deck[0].card_id, OTHER_BLANK_UNIT, '复制落在**其所有者**的卡组顶')
        self.assertNotIn(deck[0].inst, [c.inst for c in deck_before])
        self.assertIn(victim, gs.players['opp'].units_on_board(), '原件留在场上')
        self.assertIsNotNone(gs.find(deck[0].inst), '复制体必须可在状态里定位')

    def test_sherwood_foresters_without_target_changes_nothing(self):
        gs, actions = self._actions({'self': {'cp': 20, 'hand': ['sherwood_foresters']},
                                     'opp': {'cp': 20}})
        before = [c.inst for c in gs.players['opp'].deck]
        result = actions.deploy('self', gs.players['self'].hand[0], zone='support')
        actions.drain_events(result['event'])
        records = [row for row in getattr(gs, 'deploy_triggers', []) or []
                   if row['card_id'] == 'sherwood_foresters']
        self.assertTrue(records)
        self.assertFalse((records[0]['result'] or {}).get('ok'))
        self.assertIn('需要指定 1 个单位', records[0]['result']['reason'])
        self.assertEqual([c.inst for c in gs.players['opp'].deck], before)
        self.assertEqual([m.kind for m in actions.mutations], ['deploy'], '不得留下复制写记录')

    def test_copy_to_deck_top_refuses_a_target_off_board(self):
        gs, actions = self._actions({'self': {'cp': 20, 'support': [BLANK_UNIT]},
                                     'opp': {'cp': 20}})
        in_hand = gs.new_instance(BLANK_UNIT, 'self')
        result = self._plan('sherwood_foresters')['run'](actions, 'self', target=in_hand)
        self.assertFalse(result['ok'], result)
        self.assertIn('不在场上', result['reason'])
        self.assertEqual(actions.mutations, [])

    # ── remove_unit_copy_two_onto_owner_deck_top（fog_of_war）────────────
    def test_fog_of_war_via_the_real_order_action(self):
        gs, actions = self._actions({'self': {'cp': 20, 'hand': ['fog_of_war']},
                                     'opp': {'cp': 20, 'support': [OTHER_BLANK_UNIT]}})
        victim = gs.players['opp'].units_on_board()[0]
        deck_before = list(gs.players['opp'].deck)
        result = actions.play_order('self', gs.players['self'].hand[0], target=victim)
        self.assertTrue(result.get('ok'), result)
        self.assertEqual(result['template'], 'remove_unit_copy_two_onto_owner_deck_top')
        self.assertNotIn(victim, gs.players['opp'].units_on_board(), '目标必须离场')
        self.assertIsNone(gs.find(victim.inst), '旧实例必须离开可查区')
        self.assertEqual(victim.zone, 'removed', '移除进移除区（removal_rules 的唯一写点）')
        self.assertEqual(len(removal_rules.removals(gs)), 1)
        deck = gs.players['opp'].deck
        self.assertEqual(len(deck), len(deck_before) + 2)
        self.assertEqual([c.card_id for c in deck[:2]], [OTHER_BLANK_UNIT] * 2)
        kinds = [m.kind for m in actions.mutations]
        self.assertIn('removed', kinds)
        self.assertEqual(kinds.count('remove_unit_copy_two_onto_owner_deck_top'), 2)

    def test_fog_of_war_refuses_without_an_on_board_target(self):
        gs, actions = self._actions({'self': {'cp': 20, 'support': [BLANK_UNIT]},
                                     'opp': {'cp': 20}})
        in_hand = gs.new_instance(BLANK_UNIT, 'self')
        result = self._plan('fog_of_war')['run'](actions, 'self', target=in_hand)
        self.assertFalse(result['ok'], result)
        self.assertEqual(removal_rules.removals(gs), [])
        self.assertEqual(actions.mutations, [])

    # ── take_deck_top_covert_and_copy_to_support（covert_operation）──────
    def test_covert_operation_takes_the_top_covert_unit_and_a_copy(self):
        gs, actions = self._actions(
            {'self': {'cp': 20, 'hand': ['covert_operation'],
                      'deck': [BLANK_UNIT, COVERT_UNIT]},
             'opp': {'cp': 20}})
        deck_before = list(gs.players['self'].deck)
        moved = next(c for c in deck_before if c.card_id == COVERT_UNIT)
        result = actions.play_order('self', gs.players['self'].hand[0])
        self.assertTrue(result.get('ok'), result)
        self.assertEqual(result['template'], 'take_deck_top_covert_and_copy_to_support')
        lane = gs.players['self'].lane(SUPPORT)
        placed = [c for c in lane if c is not None]
        self.assertEqual([c.card_id for c in placed], [COVERT_UNIT, COVERT_UNIT])
        self.assertIsNotNone(gs.find(moved.inst), '取出的牌是**同一实例**搬家')
        self.assertIs(gs.find(moved.inst), placed[0])
        self.assertEqual(placed[0].zone, SUPPORT)
        self.assertEqual(placed[0].deployed_turn, gs.turn)
        self.assertEqual(placed[1].deployed_turn, gs.turn)
        self.assertNotEqual(placed[0].inst, placed[1].inst, '第二个是新建的复制体')
        self.assertEqual([c.inst for c in gs.players['self'].deck],
                         [c.inst for c in deck_before if c is not moved])
        self.assertEqual([m.kind for m in actions.mutations],
                         ['take_deck_top_covert_and_copy_to_support', 'play_order'])

    def test_covert_operation_without_a_matching_unit_changes_nothing(self):
        gs, actions = self._actions({'self': {'cp': 20, 'hand': ['covert_operation'],
                                              'deck': [BLANK_UNIT]},
                                     'opp': {'cp': 20}})
        deck_before = [c.inst for c in gs.players['self'].deck]
        result = self._plan('covert_operation')['run'](actions, 'self')
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['count'], 0, result)
        self.assertEqual([c.inst for c in gs.players['self'].deck], deck_before)
        self.assertEqual([m.kind for m in actions.mutations], [])

    def test_covert_operation_refuses_when_fewer_than_two_support_slots(self):
        gs, actions = self._actions(
            {'self': {'cp': 20, 'support': [BLANK_UNIT, OTHER_BLANK_UNIT, BLANK_UNIT],
                      'deck': [COVERT_UNIT]},
             'opp': {'cp': 20}})
        deck_before = [c.inst for c in gs.players['self'].deck]
        result = self._plan('covert_operation')['run'](actions, 'self')
        self.assertFalse(result['ok'], result)
        self.assertIn('2 个空位', result['reason'])
        self.assertEqual([c.inst for c in gs.players['self'].deck], deck_before)
        self.assertEqual(len(gs.players['self'].units_on_board()), 3)
        self.assertEqual(actions.mutations, [])

    # ── convert_owner_units_into_target（victory_banners）───────────────
    def test_victory_banners_converts_every_other_unit_of_that_owner(self):
        gs, actions = self._actions(
            {'self': {'cp': 20, 'hand': ['victory_banners']},
             'opp': {'cp': 20, 'support': [TARGET_CARD, OTHER_BLANK_UNIT, None, BLANK_UNIT]}})
        target = gs.players['opp'].support[0]
        others = [u for u in gs.players['opp'].units_on_board() if u is not target]
        result = actions.play_order('self', gs.players['self'].hand[0], target=target)
        self.assertTrue(result.get('ok'), result)
        self.assertEqual(result['template'], 'convert_owner_units_into_target')
        units = gs.players['opp'].units_on_board()
        self.assertEqual([u.card_id for u in units], [TARGET_CARD] * 3)
        self.assertIn(target, units, '被指向的那个单位本身不重置换新')
        for old in others:
            self.assertIsNone(gs.find(old.inst), '旧实例必须离开可查区')
        for unit in units:
            self.assertEqual(unit.zone, SUPPORT)
            if unit is not target:
                self.assertEqual(unit.deployed_turn, gs.turn)
        kinds = [m.kind for m in actions.mutations]
        self.assertEqual(kinds.count('convert'), 2)
        self.assertEqual(len([row for row in gs.log if row[0] == 'convert']), 2)

    def test_victory_banners_with_all_units_already_this_card_changes_nothing(self):
        gs, actions = self._actions(
            {'self': {'cp': 20, 'hand': ['victory_banners']},
             'opp': {'cp': 20, 'support': [TARGET_CARD, TARGET_CARD]}})
        target = gs.players['opp'].support[0]
        before = [u.inst for u in gs.players['opp'].units_on_board()]
        result = self._plan('victory_banners')['run'](actions, 'self', target=target)
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['count'], 0, result)
        self.assertEqual([u.inst for u in gs.players['opp'].units_on_board()], before)
        self.assertEqual(actions.mutations, [])

    def test_victory_banners_requires_an_on_board_target(self):
        gs, actions = self._actions({'self': {'cp': 20, 'support': [BLANK_UNIT]},
                                     'opp': {'cp': 20}})
        missing = self._plan('victory_banners')['run'](actions, 'self')
        self.assertFalse(missing['ok'], missing)
        self.assertIn('需要指定 1 个单位', missing['reason'])
        in_hand = gs.new_instance(BLANK_UNIT, 'self')
        off = self._plan('victory_banners')['run'](actions, 'self', target=in_hand)
        self.assertFalse(off['ok'], off)
        self.assertIn('不在场上', off['reason'])
        self.assertEqual(actions.mutations, [])


if __name__ == '__main__':
    unittest.main(verbosity=2)
