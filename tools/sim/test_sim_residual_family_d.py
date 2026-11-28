"""`residual_family_d` 的自测（残余卡机制批次 D，5 张卡）。

每卡 1 正例 ＋ 1 反例，另加多条"未命中返回 None 且零改动"、日志行数与性能约束：

· `123s`「友方单位部署时，将本单位转换为此单位并使其获得此效果。」
    – 正例：本体在场＋友方部署 ⇒ 本体按 R49 转成被部署单位的卡号（旧实例进 removed、同格位新实例），
      且新实例带「获得此效果」标记 ⇒ **再遇友方部署继续转换**（R60a 递归，护栏 200）；
    – 反例：敌方部署／本体只在手牌 ⇒ None 且快照全等。
· `91st_astrakhan`「本单位获得钳击加成时，获得 +1+2。」
    – 正例：模拟"获得钳击加成"（配对写进 `gs.pincer_pairs`，与引擎同形）⇒ 攻击 +1、防御 +2；
      幂等键 `(实例, 回合, 伙伴)` ⇒ 同回合同伙伴重复调用不再加；下一回合可再次加成；
    – 反例：不是本体 ⇒ None 零改动。
· `partisans`「控制 1 个敌方单位。友方回合结束时，将其返回所有者手牌。」
    – 正例：控制敌方单位（归属转为我方、移到我方同战线、登记）⇒ 友方回合结束返回**原所有者手牌**
      （归属恢复、离场进手牌、登记清空）；
    – 反例：目标是友方／我方战线已满（如实拒绝）/ 别的阵营回合结束／重复 `on_turn_end`／
      原所有者手牌已满（拒绝并保留登记）⇒ 零改动或如实拒绝。
· `protect_the_pocket`「抽 4 张牌。若友方钳击单位数不小于 4，立即结束下个敌方回合。」
    – 正例：抽 4；钳击单位 ≥4 ⇒ 写 `gs.end_next_enemy_turn` 标记（敌方 side／施放方 controller）；
    – 反例：只有 3 个钳击单位 ⇒ 标记不写（抽牌仍结算）。
· `pz_befehlswagen_35t`「友方占领前线时，若本单位在手中，将其加入前线。」
    – 正例：本体在手牌＋友方单位进前线 ⇒ 本体加入前线（手牌 -1、`deployed_turn` 记为当回合）；
    – 反例：本体不在手牌／`moved` 不是本方前线单位／前线已满（如实拒绝）⇒ 零改动。

另证明：纯未命中零改动（盘面快照全等）、命中日志行数、`mem`（热路径不构造 CardFacts：把
`facts.CardFacts` 换成会抛异常的桩跑 20 轮）、牌文与卡池逐字一致、`_hand_limit()` 取既有 `Sourced` 值。

只跑本文件：`python -X utf8 tools/sim/test_sim_residual_family_d.py`
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import facts as facts_module  # noqa: E402
from actions import Actions  # noqa: E402
from facts import CardFacts  # noqa: E402
from scenario import build_state  # noqa: E402
from triggers import RuleRegistry  # noqa: E402

import effects_recursive_ref as recursive_ref  # noqa: E402
import residual_family_d as layer  # noqa: E402

INFANTRY = '1_infantry_regiment'   # 干净单位（无牌文）
TANK = 't34_1942'
PINCER = '101_infantry_regiment'   # 带「钳击：…」文本＋卡池 pincer 属性
DECK_CARD = '2nd_infantry_regiment'


class _Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _setup(self, spec):
        gs = build_state(self.facts, spec)
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def _unit(self, gs, side, card_id):
        for inst in gs.players[side].units_on_board():
            if inst.card_id == card_id:
                return inst
        raise AssertionError('夹具里没有 %s 的 %s' % (side, card_id))

    def _hand(self, gs, side, card_id):
        for inst in gs.players[side].hand:
            if inst.card_id == card_id:
                return inst
        raise AssertionError('手牌里没有 %s 的 %s' % (side, card_id))

    def _logs(self, gs):
        return layer.layer_logs(gs)

    def _place_frontline(self, gs, side, inst, index):
        gs.players[side].remove_from_board(inst)
        gs.players[side].place(inst, 'frontline', index)


class OneTwoThreeSTests(_Base):
    """① 123s：友方部署 ⇒ 本体转化为该卡号新实例并携带此效果（R59/R60a）。"""

    def test_positive_converts_body_into_deployed_card(self):
        gs, actions = self._setup({
            'self': {'cp': 30, 'support': [layer.CARD_123S, INFANTRY]},
            'opp': {'cp': 30}})
        body = self._unit(gs, 'self', layer.CARD_123S)
        deployed = self._unit(gs, 'self', INFANTRY)
        outcome = layer.on_unit_deployed(actions, 'self', deployed)
        self.assertTrue(outcome['ok'], outcome)
        self.assertEqual(len(outcome['converted']), 1)
        row = outcome['converted'][0]
        self.assertEqual(row['card_id'], INFANTRY, '转化目标＝被部署单位的卡号')
        self.assertEqual(body.zone, 'removed', 'R49：旧实例进 removed 区')
        new = gs.find(row['new'])
        self.assertIsNotNone(new)
        self.assertEqual(new.card_id, INFANTRY)
        self.assertTrue(recursive_ref.has_granted_effect(gs, new),
                        'R60a：转化后的新实例带「获得此效果」标记')
        self.assertEqual(len(self._logs(gs)), 1, '命中写一行 gs.log')

    def test_positive_recursion_after_conversion(self):
        gs, actions = self._setup({
            'self': {'cp': 30, 'support': [layer.CARD_123S, INFANTRY]},
            'opp': {'cp': 30}})
        deployed = self._unit(gs, 'self', INFANTRY)
        first = layer.on_unit_deployed(actions, 'self', deployed)
        self.assertTrue(first['ok'], first)
        converted_body = gs.find(first['converted'][0]['new'])
        self.assertTrue(recursive_ref.has_granted_effect(gs, converted_body))
        # 再部署一个友方单位：转化后的本体（带效果标记）应**继续转换**（R60a 递归）
        newcomer = gs.new_instance(TANK, 'self', 'support')
        gs.players['self'].place(newcomer, 'support', 3)
        second = layer.on_unit_deployed(actions, 'self', newcomer)
        self.assertTrue(second['ok'], second)
        self.assertEqual(second['converted'][0]['card_id'], TANK, '递归：转成新部署单位的卡号')

    def test_negative_enemy_deployment(self):
        gs, actions = self._setup({
            'self': {'cp': 30, 'support': [layer.CARD_123S]},
            'opp': {'cp': 30, 'support': [INFANTRY]}})
        enemy = self._unit(gs, 'opp', INFANTRY)
        before = layer.snapshot(actions)
        self.assertIsNone(layer.on_unit_deployed(actions, 'opp', enemy),
                          '只响应友方部署（本体不在敌方场上）')
        self.assertEqual(layer.snapshot(actions), before, '未命中零改动')

    def test_negative_body_only_in_hand(self):
        gs, actions = self._setup({
            'self': {'cp': 30, 'hand': [layer.CARD_123S], 'support': [INFANTRY]},
            'opp': {'cp': 30}})
        deployed = self._unit(gs, 'self', INFANTRY)
        before = layer.snapshot(actions)
        self.assertIsNone(layer.on_unit_deployed(actions, 'self', deployed),
                          '本体必须在真实格位')
        self.assertEqual(layer.snapshot(actions), before)


class PincerGainTests(_Base):
    """② 91st_astrakhan：获得钳击加成 ⇒ +1+2（幂等按 (实例, 回合, 伙伴)）。"""

    def _fixture(self):
        gs, actions = self._setup({
            'self': {'cp': 30, 'support': [layer.CARD_PINCER_GAIN, PINCER]},
            'opp': {'cp': 30}})
        astra = self._unit(gs, 'self', layer.CARD_PINCER_GAIN)
        partner = self._unit(gs, 'self', PINCER)
        # 模拟"获得钳击加成"：把配对写进引擎的既有存储（与 pincer_rules.link 同形）
        gs.pincer_pairs = {astra.inst: partner.inst, partner.inst: astra.inst}
        return gs, actions, astra, partner

    def test_positive_gain_attack_one_defense_two(self):
        gs, actions, astra, partner = self._fixture()
        outcome = layer.on_pincer_gained(actions, 'self', astra)
        self.assertTrue(outcome['ok'], outcome)
        self.assertEqual((outcome['attack'], outcome['defense']), (1, 2))
        self.assertEqual((astra.attack_delta, astra.defense_delta), (1, 2))
        self.assertEqual(outcome['partner'], partner.inst)
        self.assertEqual(len(self._logs(gs)), 1, '命中写一行 gs.log')

    def test_negative_same_turn_same_partner_is_idempotent(self):
        gs, actions, astra, _partner = self._fixture()
        self.assertTrue(layer.on_pincer_gained(actions, 'self', astra)['ok'])
        before = layer.snapshot(actions)
        self.assertIsNone(layer.on_pincer_gained(actions, 'self', astra),
                          '同一 (实例, 回合, 伙伴) 只结算一次')
        self.assertEqual(layer.snapshot(actions), before, '未命中零改动')

    def test_positive_next_turn_can_gain_again(self):
        gs, actions, astra, _partner = self._fixture()
        layer.on_pincer_gained(actions, 'self', astra)
        gs.turn += 1                                     # 幂等键含回合号
        outcome = layer.on_pincer_gained(actions, 'self', astra)
        self.assertTrue(outcome['ok'], outcome)
        self.assertEqual((astra.attack_delta, astra.defense_delta), (2, 4))

    def test_negative_not_the_body(self):
        gs, actions, _astra, partner = self._fixture()
        before = layer.snapshot(actions)
        self.assertIsNone(layer.on_pincer_gained(actions, 'self', partner),
                          '不是 91st_astrakhan 本体 ⇒ 未命中')
        self.assertEqual(layer.snapshot(actions), before)


class PartisansTests(_Base):
    """③ partisans：控制敌方单位，友方回合结束返回所有者手牌。"""

    def _fixture(self):
        return self._setup({
            'self': {'cp': 30},
            'opp': {'cp': 30, 'support': [INFANTRY]}})

    def test_positive_control_then_return_to_owner_hand(self):
        gs, actions = self._fixture()
        victim = self._unit(gs, 'opp', INFANTRY)
        control = layer.run_partisans(actions, 'self', victim)
        self.assertTrue(control['ok'], control)
        self.assertEqual(victim.owner, 'self', '归属转到我方')
        self.assertIn(victim, gs.players['self'].units_on_board())
        self.assertEqual(len(getattr(gs, layer.PARTISAN_STORE)), 1)
        self.assertEqual(len(self._logs(gs)), 1, '控制命中一行日志')
        returned = layer.on_turn_end(actions, 'self')
        self.assertTrue(returned['ok'], returned)
        self.assertEqual(victim.owner, 'opp', '归属恢复原主')
        self.assertEqual(victim.zone, 'hand', '返回**所有者手牌**')
        self.assertIn(victim, gs.players['opp'].hand)
        self.assertNotIn(victim, gs.players['self'].units_on_board())
        self.assertEqual(getattr(gs, layer.PARTISAN_STORE), [])
        self.assertIsNone(layer.on_turn_end(actions, 'self'), '幂等：登记已消费')

    def test_negative_friendly_target(self):
        gs, actions = self._setup({
            'self': {'cp': 30, 'support': [INFANTRY]}, 'opp': {'cp': 30}})
        friendly = self._unit(gs, 'self', INFANTRY)
        before = layer.snapshot(actions)
        self.assertIsNone(layer.run_partisans(actions, 'self', friendly), '只控敌方单位')
        self.assertEqual(layer.snapshot(actions), before, '未命中零改动')

    def test_negative_own_lane_full_is_refused_as_is(self):
        gs, actions = self._setup({
            'self': {'cp': 30, 'support': [INFANTRY, INFANTRY, INFANTRY, INFANTRY]},
            'opp': {'cp': 30, 'support': [INFANTRY]}})
        victim = self._unit(gs, 'opp', INFANTRY)
        before = layer.snapshot(actions)
        outcome = layer.run_partisans(actions, 'self', victim)
        self.assertIsNotNone(outcome)
        self.assertFalse(outcome.get('ok'), '我方同战线满员 ⇒ 既有模板拒绝')
        self.assertEqual(layer.snapshot(actions), before, '拒绝＝零改动')
        self.assertEqual(len(getattr(gs, layer.PARTISAN_STORE, []) or []), 0)

    def test_negative_other_side_turn_end(self):
        gs, actions = self._fixture()
        victim = self._unit(gs, 'opp', INFANTRY)
        layer.run_partisans(actions, 'self', victim)
        before = layer.snapshot(actions)
        self.assertIsNone(layer.on_turn_end(actions, 'opp'),
                          '登记属于施放方；别的阵营回合结束不返回')
        self.assertEqual(layer.snapshot(actions), before)

    def test_negative_owner_hand_full_blocks_and_keeps_record(self):
        gs, actions = self._fixture()
        victim = self._unit(gs, 'opp', INFANTRY)
        layer.run_partisans(actions, 'self', victim)
        for _ in range(9):                               # 原所有者手牌塞满（HAND_LIMIT=9）
            gs.players['opp'].hand.append(gs.new_instance(DECK_CARD, 'opp', 'hand'))
        outcome = layer.on_turn_end(actions, 'self')
        self.assertFalse(outcome['ok'], '手牌已满 ⇒ 拒绝该单位')
        self.assertEqual(outcome['blocked'], [victim.inst])
        self.assertIn(victim, gs.players['self'].units_on_board(), '仍由我方控制')
        self.assertEqual(len(getattr(gs, layer.PARTISAN_STORE)), 1, '保留登记（下次重试）')


class ProtectThePocketTests(_Base):
    """④ protect_the_pocket：抽 4；钳击单位 ≥4 ⇒ 下个敌方回合立即结束（记标记）。"""

    def test_positive_draw_four(self):
        gs, actions = self._setup({
            'self': {'cp': 30, 'deck': [DECK_CARD] * 6}, 'opp': {'cp': 30}})
        before = len(gs.players['self'].hand)
        outcome = layer.run_protect_the_pocket(actions, 'self')
        self.assertTrue(outcome['ok'], outcome)
        self.assertEqual(outcome['draw_count'], 4)
        self.assertEqual(len(gs.players['self'].hand), before + 4, '抽 4 张')
        self.assertFalse(outcome['end_next_enemy_turn'])
        self.assertIsNone(getattr(gs, layer.POCKET_MARKER, None))
        self.assertEqual(len(self._logs(gs)), 1)

    def test_positive_four_pincer_units_set_marker(self):
        gs, actions = self._setup({
            'self': {'cp': 30, 'support': [PINCER, PINCER, PINCER, PINCER],
                     'deck': [DECK_CARD] * 6},
            'opp': {'cp': 30}})
        outcome = layer.run_protect_the_pocket(actions, 'self')
        self.assertEqual(outcome['pincer_count'], 4)
        self.assertTrue(outcome['end_next_enemy_turn'])
        marker = getattr(gs, layer.POCKET_MARKER, None)
        self.assertIsNotNone(marker)
        self.assertEqual(marker['side'], 'opp', '标记作用于**下个敌方回合**')
        self.assertEqual(marker['controller'], 'self')

    def test_negative_three_pincer_units_no_marker(self):
        gs, actions = self._setup({
            'self': {'cp': 30, 'support': [PINCER, PINCER, PINCER],
                     'deck': [DECK_CARD] * 6},
            'opp': {'cp': 30}})
        outcome = layer.run_protect_the_pocket(actions, 'self')
        self.assertEqual(outcome['pincer_count'], 3)
        self.assertFalse(outcome['end_next_enemy_turn'], '不足 4 个钳击单位不写标记')
        self.assertIsNone(getattr(gs, layer.POCKET_MARKER, None))


class PzBefehlswagenTests(_Base):
    """⑤ pz_befehlswagen_35t：友方占领前线时，手牌中的本体加入前线。"""

    def test_positive_hand_copy_joins_frontline(self):
        gs, actions = self._setup({
            'self': {'cp': 30, 'hand': [layer.CARD_PZ], 'support': [INFANTRY]},
            'opp': {'cp': 30}})
        moved = self._unit(gs, 'self', INFANTRY)
        self._place_frontline(gs, 'self', moved, 0)
        pz = self._hand(gs, 'self', layer.CARD_PZ)
        outcome = layer.on_frontline_captured(actions, 'self', moved)
        self.assertTrue(outcome['ok'], outcome)
        self.assertEqual(pz.zone, 'frontline', '本体从手牌加入前线')
        self.assertIn(pz, gs.players['self'].lane('frontline'))
        self.assertNotIn(pz, gs.players['self'].hand)
        self.assertEqual(pz.deployed_turn, gs.turn)
        self.assertTrue(gs.players['self'].occupied_frontline)
        self.assertEqual(len(self._logs(gs)), 1)

    def test_negative_body_not_in_hand(self):
        gs, actions = self._setup({
            'self': {'cp': 30, 'deck': [layer.CARD_PZ], 'support': [INFANTRY]},
            'opp': {'cp': 30}})
        moved = self._unit(gs, 'self', INFANTRY)
        self._place_frontline(gs, 'self', moved, 0)
        before = layer.snapshot(actions)
        self.assertIsNone(layer.on_frontline_captured(actions, 'self', moved),
                          '本体不在手牌 ⇒ 未命中')
        self.assertEqual(layer.snapshot(actions), before, '未命中零改动')

    def test_negative_moved_is_not_friendly_frontline_unit(self):
        gs, actions = self._setup({
            'self': {'cp': 30, 'hand': [layer.CARD_PZ]},
            'opp': {'cp': 30, 'support': [INFANTRY]}})
        enemy = self._unit(gs, 'opp', INFANTRY)
        before = layer.snapshot(actions)
        self.assertIsNone(layer.on_frontline_captured(actions, 'self', enemy),
                          '占线单位必须是本方的')
        self.assertEqual(layer.snapshot(actions), before)

    def test_negative_frontline_full_is_refused(self):
        gs, actions = self._setup({
            'self': {'cp': 30, 'hand': [layer.CARD_PZ],
                     'frontline': [INFANTRY, INFANTRY, INFANTRY, INFANTRY, INFANTRY]},
            'opp': {'cp': 30}})
        moved = self._unit(gs, 'self', INFANTRY)
        pz = self._hand(gs, 'self', layer.CARD_PZ)
        before_hand = list(gs.players['self'].hand)
        outcome = layer.on_frontline_captured(actions, 'self', moved)
        self.assertIsNotNone(outcome)
        self.assertFalse(outcome.get('ok'), '前线已满 ⇒ 既有模板如实拒绝')
        self.assertEqual(list(gs.players['self'].hand), before_hand, '拒绝＝零改动（本体仍在手牌）')
        self.assertIn(pz, gs.players['self'].hand)


class PurityAndPerfTests(_Base):
    """零改动／日志行数／性能（热路径不构造 CardFacts）。"""

    def test_misses_leave_state_untouched(self):
        gs, actions = self._setup({
            'self': {'cp': 30, 'support': [INFANTRY], 'hand': [layer.CARD_123S,
                                                               layer.CARD_PZ],
                     'deck': [DECK_CARD] * 6},
            'opp': {'cp': 30, 'support': [INFANTRY]}})
        unit = self._unit(gs, 'self', INFANTRY)
        before = layer.snapshot(actions)
        for _ in range(3):
            layer.on_unit_deployed(actions, 'self', unit)          # 部署的是本单位自己 ⇒ 跳过
            layer.on_pincer_gained(actions, 'self', unit)          # 不是 91st
            layer.run_partisans(actions, 'self', unit)             # 目标是友方
            layer.on_turn_end(actions, 'self')                     # 没有登记
            layer.on_frontline_captured(actions, 'self', None)     # 未占线
        self.assertEqual(layer.snapshot(actions), before, '未命中一律零改动')
        self.assertEqual(self._logs(gs), [], '未命中不写日志')

    def test_hot_path_does_not_construct_cardfacts(self):
        gs, actions = self._setup({
            'self': {'cp': 30, 'support': [layer.CARD_123S, layer.CARD_PINCER_GAIN],
                     'deck': [DECK_CARD] * 6},
            'opp': {'cp': 30, 'support': [PINCER]}})
        deployed = self._unit(gs, 'opp', PINCER)
        astra = self._unit(gs, 'self', layer.CARD_PINCER_GAIN)
        # 预热：计划/模板缓存都已就绪（真实热路径不应再编译/构造 facts）
        layer._plan_self_effect()
        layer._plan_control()
        layer._plan_hand_to_frontline()
        original = facts_module.CardFacts
        facts_module.CardFacts = lambda *a, **k: (_ for _ in ()).throw(
            AssertionError('热路径不得构造 CardFacts！'))
        try:
            for _ in range(20):
                layer.on_unit_deployed(actions, 'opp', deployed)   # 敌方 ⇒ 未命中
                layer.on_pincer_gained(actions, 'self', astra)
                layer.run_protect_the_pocket(actions, 'self')
                layer.on_turn_end(actions, 'self')
        finally:
            facts_module.CardFacts = original
        self.assertIsNone(layer._FACTS, '模块级 CardFacts 缓存未被热路径触发')

    def test_card_texts_match_the_pool(self):
        described = layer.describe()
        for card_id, text in layer.CARD_TEXTS.items():
            self.assertEqual(self.facts.get(card_id)['effect'].strip(), text, card_id)
            self.assertEqual(described['cards'][card_id]['text'], text)
        self.assertEqual(set(described['cards']), set(layer.CARD_IDS))
        self.assertTrue(described['assumption'])
        self.assertTrue(described['not_implemented'])

    def test_hand_limit_reads_the_sourced_value(self):
        self.assertEqual(layer._hand_limit(), 9, 'facts.HAND_LIMIT 是 Sourced(9)')


if __name__ == '__main__':
    unittest.main(verbosity=2)
