# -*- coding: utf-8 -*-
"""`effects_permission_batch3`（「权限／限制位」族批第 3 片）的正反用例（ITEM-0091）。

证明五件事（对应本轮完成判据）：
  ① **端到端**：9 张真实牌走**真实入口**（`Actions.play_order`／`Actions.deploy`），
     压制**真的**在消费点生效——`Movement.can_act` 因 `inst.suppressed` 返回 False，
     且第二子句（抽牌／加入具名单位／伤害／总部防御力／对手手牌花费）也真的落账；
  ② 反例：无该限制的普通单位**照常可以行动**；筛选词无卡池依据／目标不匹配筛选词 ⇒
     `None` 或拒绝且**零改动**；
  ③ 同种子回放一致（同一初态跑两遍，状态摘要逐字相同）；
  ④ 越界守卫：全池命中本层模板的**恰好**这 9 张，既有牌一张都没改选模板；
  ⑤ 明确拒绝的牌（含 若/如果、被既有测试 pin、缺可靠写点）逐条钉住。
跑：python -X utf8 tools/sim/test_sim_permission_batch3.py
"""
import hashlib
import json
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import effect_lang  # noqa: E402
import effect_registry  # noqa: E402
from actions import Actions  # noqa: E402
from facts import CardFacts, ON_BOARD  # noqa: E402
from movement import Movement  # noqa: E402
from scenario import build_state  # noqa: E402
from triggers import RuleRegistry  # noqa: E402

import effects_permission_batch3 as layer  # noqa: E402

TEMPLATES = layer.TEMPLATES
CARDS = {
    'blackout': 'suppress_filtered_target_then_draw',
    'enemy_contact': 'suppress_filtered_target_then_draw',
    'desert_dust': 'suppress_target_then_named_to_support',
    'strike_from_the_woods': 'suppress_target_then_named_to_support',
    'the_desert_rats': 'damage_then_suppress_target',
    'albacore_mk_i': 'damage_then_suppress_target',
    'naval_operation': 'suppress_all_filtered_then_damage_all',
    'naval_power': 'suppress_target_then_hq_defense',
    'active_sonar': 'suppress_all_enemy_then_hand_cost',
}
# 本层**不**接的真实牌（每张一句为什么；完整理由见层模块 docstring）
REFUSED_CARDS = {
    'shelling': '第 3 句"敌方失去 1 个指挥点槽"没有可靠写点（lose_cp 只认指挥点）',
    'sally': '「若是…」被 play_order 的未建模条件守卫 fail-closed（共享白名单）',
    'pummel': '「若其花费不大于 3」同上（共享白名单）',
    'surprise_attack': '「若其已被压制」同上',
    'b6n_tenzan': '「若其已被压制」同上',
    'fortified_position': '「若在前线」同上',
    'the_dagger_strikes': '「若其具有唯一最高的攻击力」同上',
    'suppression': '「若有友方空军」同上',
    'recuperation': '「若其被压制」同上',
    'desert_push': '「若其被压制」同上',
    'rally': '选中模板被既有测试冻结为历史 draw（不抢历史优先级）',
    'the_white_death': 'inhibit_all_typed 被既有测试 pin（不抢）',
    'exhaust_all_options': 'peer 的 HARD_PIN 钉住 suppress；第 2 句缺部署钩子',
    'scorching_sun': '"将手中所有单位加入战场"未建模',
    'ijn_mikura': '"回合结束时"延迟抽牌无挂账',
    'ijn_shirakumo': '若＋"将其移除"',
    'sexton': '"友方回合开始时，再次将其压制"无挂账',
    'cruiser_scouts': '预报＋若指挥点数',
    'resistance_b': '"抽取：使用"前缀＋4 子句',
    '3rd_maizuru_snlf': '触发型（随机目标＋压制），观察者不在本层',
    'type_88_aa_gun': '触发型（空军与本单位交战后）',
    'wirbelwind': '缺"进入战场"事件消费点',
}
NEGATIVE_TEXTS = (
    ('压制 1 个敌方明牌单位，抽 1 张牌。', '筛选词「明牌」在卡池里没有对应字段'),
    ('压制 1 个敌方隐蔽单位，抽 1 张牌。', '筛选词「隐蔽」是能力词，不是卡池兵种/阵营字段'),
    ('压制 1 个敌方构筑之外的单位，抽 1 张牌。', '筛选词「构筑之外」没有卡池字段'),
    ('对 1 个敌方明牌单位造成 1 点伤害，将其压制。', '筛选词无依据'),
    ('压制所有单位，对其造成 1 点伤害。', '群体句必须写清归属（友方/敌方）'),
    ('压制所有敌方单位，对其造成 1 点伤害。敌方失去 1 个指挥点槽。', '第 3 句没有可靠写点 ⇒ 整条不接'),
    ('使对手手牌获得 +3 花费。', '只有第二子句：整句锚定后不命中'),
    ('压制 1 个敌方单位。抽 1 张牌。使友方总部获得 +3 防御力。', '牌文还有第三子句 ⇒ 整句不命中'),
)
# 合成正例：同一形状的其它写法（卡池暂无此牌，行为由合成用例钉住）
SYNTHETIC_POSITIVES = (
    ('压制 1 个敌方空军，抽 2 张牌。', 'suppress_filtered_target_then_draw'),
    ('压制 1 个敌方单位，抽 1 张牌。', 'suppress_filtered_target_then_draw'),
    ('压制 1 个苏联单位。抽 1 张牌。', 'suppress_filtered_target_then_draw'),
)
BLANK_INF = '1_infantry_regiment'          # 无牌文步兵（防御 2 ⇒ 吃 1 伤不死）
BLANK_AIR = 'gladiator_mk_i'               # 无牌文战斗机
BLANK_ART = '25_pounder'                   # 无牌文炮兵（防御 3 ⇒ 吃 1 伤不死）
BIG_BLANK = '104th_infantry_regiment'


def _effect_mutations(actions):
    """只看**效果层**写记录（`play_order`／`deploy` 这类"打牌动作"本身不算状态改动）。"""
    return [m for m in actions.mutations if m.kind not in ('play_order', 'deploy')]


def _digest(gs):
    """状态摘要（用于同种子回放一致）。"""
    payload = []
    for side in ('self', 'opp'):
        player = gs.players[side]
        payload.append((side, player.hq, player.command_points, player.slots,
                        sorted(card.card_id for card in player.hand),
                        sorted(card.card_id for card in player.deck),
                        sorted(card.card_id for card in player.discard)))
        for zone in ('support', 'frontline'):
            payload.append([(inst.card_id, inst.damage, inst.suppressed,
                             inst.attack_delta, inst.defense_delta, inst.cost_delta,
                             inst.pin_expires_turn) if inst is not None else None
                            for inst in player.lane(zone)])
    payload.append(tuple(tuple(row) for row in gs.log if row[0] != 'turn_start'))
    return hashlib.sha256(json.dumps(payload, sort_keys=True, default=str)
                          .encode('utf-8')).hexdigest()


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
                compiled = effect_lang.compile_effect(self.text(card_id), entry['type'])
                self.assertIsNotNone(compiled, self.text(card_id))
                self.assertEqual(compiled['name'], template, self.text(card_id))

    def test_plans_declare_the_filter_and_the_second_clause(self):
        blackout = effect_lang.compile_effect(self.text('blackout'), 'order')
        self.assertEqual(blackout['side_relative'], '敌方')
        self.assertEqual(blackout['filter']['types'], ('fighter', 'bomber'))
        self.assertEqual(blackout['draw'], 1)
        self.assertTrue(blackout['requires_target'])
        self.assertTrue(blackout['player_target'])
        naval = effect_lang.compile_effect(self.text('naval_operation'), 'order')
        self.assertEqual(naval['filter']['types'], ('infantry', 'tank', 'artillery'))
        self.assertEqual(naval['value'], 1)
        self.assertFalse(naval['requires_target'])
        power = effect_lang.compile_effect(self.text('naval_power'), 'order')
        self.assertEqual(power['value'], 3)
        sonar = effect_lang.compile_effect(self.text('active_sonar'), 'order')
        self.assertEqual(sonar['value'], 3)

    def test_masked_form_still_matches(self):
        """`_matches` 要求掩码后仍命中（这些牌文没有 时/后 从句，掩码＝原文，仍要显式守住）。"""
        for card_id, template in CARDS.items():
            with self.subTest(card_id=card_id):
                text = self.text(card_id)
                masked = effect_lang.mask_trigger_clauses(text)
                names = [item['name'] for item in effect_lang.compile_all(masked)]
                self.assertIn(template, names, masked)

    def test_synthetic_negatives_stay_unmatched(self):
        for text, why in NEGATIVE_TEXTS:
            with self.subTest(text=text, why=why):
                names = [item['name'] for item in effect_lang.compile_all(text)]
                self.assertEqual([name for name in names if name in TEMPLATES], [],
                                 '%s：%s' % (why, text))

    def test_synthetic_positives_of_the_same_shape(self):
        for text, template in SYNTHETIC_POSITIVES:
            with self.subTest(text=text):
                names = [item['name'] for item in effect_lang.compile_all(text)]
                self.assertIn(template, names, text)

    def test_refused_real_cards_are_not_matched_by_this_layer(self):
        for card_id, why in REFUSED_CARDS.items():
            with self.subTest(card_id=card_id, why=why):
                text = self.facts.get(card_id)['effect'] or ''
                names = [item['name'] for item in effect_lang.compile_all(text)]
                mine = [name for name in names if name in TEMPLATES]
                self.assertEqual(mine, [], '%s：%s' % (card_id, text))

    def test_this_layer_matches_exactly_these_nine_cards(self):
        hit = {}
        for card_id in sorted(self.facts.catalog.cards):
            text = self.facts.get(card_id)['effect'] or ''
            if not text.strip():
                continue
            names = [item['name'] for item in effect_lang.compile_all(text)]
            mine = [name for name in names if name in TEMPLATES]
            if mine:
                hit[card_id] = tuple(mine)
        self.assertEqual(sorted(hit), sorted(CARDS),
                         '本层命中的卡集合变了：多一张/少一张都必须显式更新并说明')
        for card_id, mine in hit.items():
            self.assertEqual(mine, (CARDS[card_id],), card_id)


class RegistrationTests(unittest.TestCase):
    def test_layer_module_is_discovered(self):
        state = effect_registry.state()
        self.assertIn('effects_permission_batch3', state['discovered_modules'])
        for name in TEMPLATES:
            self.assertIn(name, state['names'], name)
            self.assertIn(name, state['priority_extra'], name)

    def test_templates_are_declared_whole_sentence(self):
        self.assertTrue(set(TEMPLATES) <= set(effect_registry.combined_claimed()),
                        '整句锚定的多子句模板必须 declare_combined，否则历史头只结算半句')

    def test_layer_does_not_use_declare_priority_head(self):
        declared = set(effect_registry.state()['priority_head_declared'])
        self.assertEqual(declared, {'select_hand_into_play', 'select_hand_copy_into_support'})


class EndToEndTests(unittest.TestCase):
    """走**真实入口**（play_order／deploy）并断言限制在消费点生效。"""

    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _play(self, card_id, spec, pick):
        """把 `card_id` 放进手牌，按 spec 建态，`pick(gs)` 选目标后走 play_order。"""
        block = dict(spec.get('self') or {})
        block.setdefault('cp', 20)
        block['hand'] = [card_id]
        full = dict(spec)
        full['self'] = block
        full.setdefault('opp', {'cp': 20})
        gs = build_state(self.facts, full)
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        inst = gs.players['self'].hand[0]
        target = pick(gs) if pick is not None else None
        result = actions.play_order('self', inst, target=target)
        return gs, actions, target, result

    def _deploy(self, card_id, spec, pick):
        block = dict(spec.get('self') or {})
        block.setdefault('cp', 20)
        block['hand'] = [card_id]
        full = dict(spec)
        full['self'] = block
        full.setdefault('opp', {'cp': 20})
        gs = build_state(self.facts, full)
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        inst = gs.players['self'].hand[0]
        target = pick(gs) if pick is not None else None
        result = actions.deploy('self', inst, target=target)
        if result.get('event'):
            actions.drain_events(result['event'])
        return gs, actions, target, result

    def assert_action_refused(self, actions, inst, label=''):
        """消费点证明：被压制的单位不能再行动（`Movement.can_act`）。"""
        allowed, reason = Movement(actions).can_act(inst)
        self.assertFalse(allowed, '%s：压制必须在消费点生效（%s）' % (label, reason))
        self.assertIn('压制', reason)

    def test_blackout_end_to_end(self):
        """`blackout`：压制敌方空军 ＋ 抽 1 张牌；陆军目标不满足筛选词 ⇒ 拒绝零改动。"""
        gs, actions, target, result = self._play(
            'blackout', {'self': {'deck': [BLANK_INF]},
                         'opp': {'support': [BLANK_INF, BLANK_AIR]}},
            lambda gs: gs.players['opp'].support[1])
        self.assertTrue(result.get('ok'), result)
        air = gs.players['opp'].support[1]
        self.assertTrue(air.suppressed, '牌文写"敌方空军" ⇒ 空军被压制')
        self.assertFalse(gs.players['opp'].support[0].suppressed, '敌方陆军不受影响')
        self.assert_action_refused(actions, air, 'blackout')
        self.assertEqual(len(gs.players['self'].hand), 1, '第二子句：抽 1 张牌')
        self.assertEqual([m.kind for m in _effect_mutations(actions)], ['suppress'])
        # 反例：把陆军当目标 ⇒ 拒绝且零改动
        gs2, actions2, _, result2 = self._play(
            'blackout', {'self': {'deck': [BLANK_INF]},
                         'opp': {'support': [BLANK_INF, BLANK_AIR]}},
            lambda gs: gs.players['opp'].support[0])
        self.assertFalse(result2.get('ok'), result2)
        self.assertFalse(gs2.players['opp'].support[0].suppressed)
        self.assertEqual([card.card_id for card in gs2.players['self'].hand], ['blackout'],
                         '拒绝时这张指令根本没被打出（既不扣费也不进弃牌堆）')
        self.assertEqual(_effect_mutations(actions2), [], '拒绝时效果层零改动')

    def test_enemy_contact_end_to_end(self):
        """`enemy_contact`：压制任意 1 个单位 ＋ 抽 1 张牌（改前只抽牌、压制被丢）。"""
        gs, actions, target, result = self._play(
            'enemy_contact', {'self': {'deck': [BLANK_INF]},
                              'opp': {'support': [BLANK_INF]}},
            lambda gs: gs.players['opp'].support[0])
        self.assertTrue(result.get('ok'), result)
        unit = gs.players['opp'].support[0]
        self.assertTrue(unit.suppressed)
        self.assert_action_refused(actions, unit, 'enemy_contact')
        self.assertEqual(len(gs.players['self'].hand), 1)

    def test_desert_dust_end_to_end(self):
        """`desert_dust`：压制 1 个单位 ＋ 将 2 个“卫戍”加入支援阵线。"""
        gs, actions, target, result = self._play(
            'desert_dust', {'self': {}, 'opp': {'support': [BLANK_INF]}},
            lambda gs: gs.players['opp'].support[0])
        self.assertTrue(result.get('ok'), result)
        unit = gs.players['opp'].support[0]
        self.assertTrue(unit.suppressed)
        self.assert_action_refused(actions, unit, 'desert_dust')
        garrison = [inst.card_id for inst in gs.players['self'].units_on_board()]
        self.assertEqual(len(garrison), 2, '第二子句：加入 2 个具名单位')
        self.assertEqual(len(set(garrison)), 1, '两个同名单位（卡号一致）')

    def test_strike_from_the_woods_end_to_end(self):
        """`strike_from_the_woods`：压制 1 个单位 ＋ 将 1 个“游击队员”加入支援阵线。"""
        gs, actions, target, result = self._play(
            'strike_from_the_woods', {'self': {}, 'opp': {'support': [BLANK_INF]}},
            lambda gs: gs.players['opp'].support[0])
        self.assertTrue(result.get('ok'), result)
        unit = gs.players['opp'].support[0]
        self.assertTrue(unit.suppressed)
        self.assert_action_refused(actions, unit, 'strike_from_the_woods')
        self.assertEqual(len(gs.players['self'].units_on_board()), 1)

    def test_the_desert_rats_end_to_end(self):
        """`the_desert_rats`：先造成 1 点伤害（防御真的掉）＋将其压制（改前只有压制）。"""
        gs, actions, target, result = self._play(
            'the_desert_rats', {'self': {}, 'opp': {'support': [BLANK_INF]}},
            lambda gs: gs.players['opp'].support[0])
        self.assertTrue(result.get('ok'), result)
        unit = gs.players['opp'].support[0]
        self.assertEqual(unit.damage, 1, '第二子句：1 点伤害真的落账')
        self.assertTrue(unit.suppressed)
        self.assert_action_refused(actions, unit, 'the_desert_rats')

    def test_albacore_mk_i_end_to_end(self):
        """`albacore_mk_i`（部署）：对敌方陆军 1 点伤害 ＋ 将其压制。"""
        gs, actions, target, result = self._deploy(
            'albacore_mk_i', {'self': {}, 'opp': {'support': [BLANK_INF]}},
            lambda gs: gs.players['opp'].support[0])
        self.assertTrue(result.get('ok'), result)
        unit = gs.players['opp'].support[0]
        self.assertEqual(unit.damage, 1, '部署路径的伤害子句也要落账')
        self.assertTrue(unit.suppressed)
        self.assert_action_refused(actions, unit, 'albacore_mk_i')

    def test_naval_operation_end_to_end(self):
        """`naval_operation`：所有敌方**陆军**被压制并各吃 1 点伤害；敌方空军与友方不动。"""
        gs, actions, target, result = self._play(
            'naval_operation', {'self': {'support': [BLANK_INF]},
                                'opp': {'support': [BLANK_INF, BLANK_ART, BLANK_AIR]}},
            None)
        self.assertTrue(result.get('ok'), result)
        inf, art, air = (gs.players['opp'].support[index] for index in (0, 1, 2))
        for unit, label in ((inf, '步兵'), (art, '炮兵')):
            self.assertIsNotNone(unit, label + ' 应仍在场（夹具防御 ≥ 2）')
            self.assertTrue(unit.suppressed, label)
            self.assertEqual(unit.damage, 1, label)
            self.assert_action_refused(actions, unit, 'naval_operation/%s' % label)
        self.assertFalse(air.suppressed, '敌方空军不在"陆军"筛选内')
        self.assertEqual(air.damage, 0)
        self.assertFalse(gs.players['self'].support[0].suppressed, '友方单位不动')

    def test_naval_power_end_to_end(self):
        """`naval_power`：压制 1 个敌方单位 ＋ 使友方总部获得 +3 防御力。"""
        gs, actions, target, result = self._play(
            'naval_power', {'self': {}, 'opp': {'support': [BLANK_INF]}},
            lambda gs: gs.players['opp'].support[0])
        self.assertTrue(result.get('ok'), result)
        unit = gs.players['opp'].support[0]
        self.assertTrue(unit.suppressed)
        self.assert_action_refused(actions, unit, 'naval_power')
        self.assertEqual(gs.players['self'].hq, 23, '第二子句：总部 +3 防御力')

    def test_active_sonar_end_to_end(self):
        """`active_sonar`：压制所有敌方单位 ＋ 使对手手牌获得 +3 花费。"""
        gs, actions, target, result = self._play(
            'active_sonar', {'self': {}, 'opp': {'support': [BLANK_INF, BLANK_AIR],
                                                 'hand': [BLANK_INF]}},
            None)
        self.assertTrue(result.get('ok'), result)
        for inst in gs.players['opp'].units_on_board():
            self.assertTrue(inst.suppressed, inst.inst)
            self.assert_action_refused(actions, inst, 'active_sonar')
        self.assertEqual(gs.players['opp'].hand[0].cost_delta, 3,
                         '第二子句：对手手牌 +3 花费')

    def test_active_sonar_on_an_empty_enemy_board_still_applies_the_cost(self):
        gs, actions, target, result = self._play(
            'active_sonar', {'self': {}, 'opp': {'hand': [BLANK_INF]}}, None)
        self.assertTrue(result.get('ok'), result)
        self.assertEqual(result['suppressed_count'], 0)
        self.assertEqual(gs.players['opp'].hand[0].cost_delta, 3)

    def test_naval_operation_on_an_empty_enemy_board_is_a_zero_change_no_op(self):
        gs, actions, target, result = self._play('naval_operation', {'self': {}, 'opp': {}}, None)
        self.assertTrue(result.get('ok'), result)
        self.assertEqual(result['count'], 0)
        self.assertEqual(_effect_mutations(actions), [])

    def test_off_board_target_is_refused_with_zero_change(self):
        for card_id in ('blackout', 'enemy_contact', 'desert_dust', 'the_desert_rats',
                        'naval_power'):
            with self.subTest(card_id=card_id):
                gs, actions, target, result = self._play(
                    card_id, {'self': {'deck': [BLANK_INF], 'hand': []},
                              'opp': {'support': [BLANK_INF]}},
                    lambda gs: gs.players['self'].deck[0])          # 牌库里的实例＝不在场
                self.assertFalse(result.get('ok'), (card_id, result))
                self.assertEqual(_effect_mutations(actions), [], card_id)
                self.assertFalse(gs.players['opp'].support[0].suppressed, card_id)

    def test_a_unit_without_the_restriction_keeps_acting(self):
        """反例（判据②）：没有任何限制的普通单位照常可以行动。"""
        gs = build_state(self.facts, {'self': {'support': [BLANK_INF]}, 'opp': {}})
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        unit = gs.players['self'].support[0]
        allowed, reason = Movement(actions).can_act(unit)
        self.assertTrue(allowed, reason)
        self.assertFalse(unit.suppressed)
        self.assertEqual(unit.protect_flags, set())

    def test_same_seed_replay_is_identical(self):
        """判据③：同一初态跑两遍，状态摘要逐字相同（本层不消费随机）。"""
        digests = []
        for _ in range(2):
            gs, actions, _, result = self._play(
                'naval_operation', {'self': {'support': [BLANK_INF]},
                                    'opp': {'support': [BLANK_INF, BLANK_ART, BLANK_AIR]}},
                None)
            self.assertTrue(result.get('ok'), result)
            digests.append(_digest(gs))
        self.assertEqual(digests[0], digests[1], '同种子回放必须一致')


if __name__ == '__main__':
    unittest.main(verbosity=2)
