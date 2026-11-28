"""`cost_aura_round2` 的自测（费用／面板光环族，3 张卡）。

覆盖（每卡 1 正例 ＋ 1 反例，另加"返回 0／未命中且零改动"与纯函数约束）：

· `3rd_canadian_division`「友方被收缴单位具有 -2 花费。」
    – 正例：走**既有写点** `event_hooks.on_seize`（R44）产出被收缴复制（`gs.seized_copies`），
      观察者在本方真实格位 ⇒ 部署费 -2（`deploy_cost_delta`／`cost_delta`）；
    – 反例：无观察者／观察者只在手牌／观察者被抑制／被收缴复制属于**敌方**／普通未收缴单位 ⇒ 0。
· `214th_amur`「使所有友方 T-34 具有 +1 重甲和 -1 行动花费。」
    – 正例：友好 T-34（含 T-34-85 变体，`card_id` 前缀 `t34`）⇒ 行动费 -1、重甲 +1；
    – 反例：非 T-34／敌方 T-34／无观察者／观察者只在手牌 ⇒ 0（且 T-34 原带重甲的合并语义见
      `test_sim_value_channels`，本层只提供 +1 档位）。
· `black_watch`「敌方指令具有 +2 花费。」
    – 正例：对手手牌的**指令** ⇒ +2（两张观察者按张数相加 = +4）；
    – 反例：本方自己的指令／敌方**单位**／敌方反制牌／无观察者 ⇒ 0。

另证明：纯函数（调用前后盘面快照完全一致，零改动）、每帧求值（观察者离场/入场立刻改变读数）、
`None` 输入返回 0，以及 `describe()` 与卡池牌文逐字一致（牌文一变本层不再静默继承）。

只跑本文件：`python -X utf8 tools/sim/test_sim_cost_aura_round2.py`
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import event_hooks  # noqa: E402
from actions import Actions  # noqa: E402
from facts import CardFacts  # noqa: E402
from scenario import build_state  # noqa: E402
from triggers import RuleRegistry  # noqa: E402

import cost_aura_round2 as layer  # noqa: E402

CANADIAN = '3rd_canadian_division'
AMUR = '214th_amur'
BLACK_WATCH = 'black_watch'

PLAIN = '1_infantry_regiment'        # 无牌文、无词条的干净单位
T34 = 't34_1942'                     # T-34 1942：原生**无**重甲
T34_85 = 't3485'                     # T-34-85：同名家族，card_id 同样是 t34 前缀
NOT_T34 = 'bt7'                      # 苏联坦克但不是 T-34
ORDER = 'convoy_hx_175'             # 「抽 2 张牌。」→ type == 'order'
COUNTER = 'sisu'                     # countermeasure：不是「指令」
SEIZE = 'seize'                      # R44：event_hooks.on_seize 认的关键词


def _snapshot(gs):
    """盘面快照（实例字段 ＋ log 长度 ＋ 收缴账本 ＋ 总部/指挥点）：用于断言**零改动**。"""
    instances = {}
    for inst in gs.all_instances():
        instances[inst.inst] = (
            inst.zone,
            inst.cost_delta,
            inst.action_cost_delta,
            inst.attack_delta,
            inst.defense_delta,
            inst.damage,
            tuple(sorted(inst.granted_keywords or ())),
            tuple(getattr(inst, 'temporary_buffs', ()) or ()),
        )
    return {
        'instances': instances,
        'log_len': len(gs.log),
        'seized': list(getattr(gs, 'seized_copies', None) or []),
        'hq': {side: gs.players[side].hq for side in ('self', 'opp')},
        'cp': {side: gs.players[side].command_points for side in ('self', 'opp')},
        'turn': gs.turn,
        'active': gs.active,
    }


class _Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _setup(self, spec):
        gs = build_state(self.facts, spec)
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    # ── 夹具小工具 ────────────────────────────────────────────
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

    def _seize_copy(self, gs, actions, seizer_side, target_side, card_id=PLAIN):
        """走**既有写点**制造一个被收缴复制（R44），返回复制实例。"""
        attacker = self._unit(gs, seizer_side, PLAIN)
        target = self._unit(gs, target_side, card_id)
        attacker.granted_keywords.add(SEIZE)
        gs.active = seizer_side
        entry = event_hooks.on_seize(actions, attacker, target)
        self.assertIsNotNone(entry, '夹具：on_seize 应产出被收缴复制')
        copy = gs.find(entry['copy'])
        self.assertIsNotNone(copy, '夹具：复制必须能按 id 找回')
        self.assertIn(copy.inst, gs.seized_copies, '「被收缴」标记＝gs.seized_copies')
        return copy


class CanadianDivisionTests(_Base):
    """1) 友方被收缴单位具有 -2 花费。"""

    def test_positive_friendly_seized_unit_gets_minus_two(self):
        gs, actions = self._setup({
            'self': {'cp': 30, 'support': [CANADIAN, PLAIN]},
            'opp': {'cp': 30, 'support': [PLAIN]}})
        copy = self._seize_copy(gs, actions, 'self', 'opp')
        self.assertEqual(layer.deploy_cost_delta(gs, copy), -2,
                         '本方观察者在场＋被收缴 ⇒ 部署费 -2')
        self.assertEqual(layer.cost_delta(gs, copy), -2)
        self.assertEqual(layer.CANADIAN_DEPLOY_COST, -2, '牌面写死的量')

    def test_negative_without_observer_returns_zero(self):
        gs, actions = self._setup({
            'self': {'cp': 30, 'support': [PLAIN]},
            'opp': {'cp': 30, 'support': [PLAIN]}})
        copy = self._seize_copy(gs, actions, 'self', 'opp')
        self.assertEqual(layer.deploy_cost_delta(gs, copy), 0)
        self.assertEqual(layer.cost_delta(gs, copy), 0)

    def test_negative_observer_only_in_hand_returns_zero(self):
        gs, actions = self._setup({
            'self': {'cp': 30, 'hand': [CANADIAN], 'support': [PLAIN]},
            'opp': {'cp': 30, 'support': [PLAIN]}})
        copy = self._seize_copy(gs, actions, 'self', 'opp')
        self.assertEqual(layer.deploy_cost_delta(gs, copy), 0,
                         '观察者必须在本方**真实格位**（在手牌不算）')

    def test_negative_seized_copy_belongs_to_enemy_returns_zero(self):
        gs, actions = self._setup({
            'self': {'cp': 30, 'support': [CANADIAN, PLAIN]},
            'opp': {'cp': 30, 'support': [PLAIN]}})
        copy = self._seize_copy(gs, actions, 'opp', 'self')
        self.assertEqual(copy.owner, 'opp')
        self.assertEqual(layer.deploy_cost_delta(gs, copy), 0,
                         '「友方被收缴单位」只作用于观察者同方')

    def test_negative_plain_friendly_unit_returns_zero(self):
        gs, _actions = self._setup({
            'self': {'cp': 30, 'support': [CANADIAN, PLAIN]},
            'opp': {'cp': 30}})
        plain = self._unit(gs, 'self', PLAIN)
        self.assertEqual(layer.deploy_cost_delta(gs, plain), 0, '没被收缴 ⇒ 未命中')
        self.assertEqual(layer.cost_delta(gs, plain), 0)

    def test_negative_inhibited_observer_grants_nothing(self):
        gs, actions = self._setup({
            'self': {'cp': 30, 'support': [CANADIAN, PLAIN]},
            'opp': {'cp': 30, 'support': [PLAIN]}})
        copy = self._seize_copy(gs, actions, 'self', 'opp')
        observer = self._unit(gs, 'self', CANADIAN)
        observer.inhibited = True                      # 被抑制：effective_text 为空
        self.assertEqual(layer.deploy_cost_delta(gs, copy), 0,
                         '被抑制的观察者不提供光环（既有 effective_text 口径）')


class AmurTests(_Base):
    """2) 使所有友方 T-34 具有 +1 重甲和 -1 行动花费。"""

    def test_positive_t34_in_hand(self):
        gs, _actions = self._setup({
            'self': {'cp': 30, 'support': [AMUR], 'hand': [T34]},
            'opp': {'cp': 30}})
        t34 = self._hand(gs, 'self', T34)
        self.assertEqual(layer.action_cost_delta(gs, t34), -1, '行动花费 -1')
        self.assertEqual(layer.armor_bonus(gs, t34), 1, '+1 重甲档位')
        self.assertEqual(layer.cost_delta(gs, t34), -1, '聚合入口＝行动费部分')

    def test_positive_t34_85_variant_uses_the_prefix(self):
        gs, _actions = self._setup({
            'self': {'cp': 30, 'support': [AMUR], 'hand': [T34_85]},
            'opp': {'cp': 30}})
        variant = self._hand(gs, 'self', T34_85)
        self.assertEqual(layer.action_cost_delta(gs, variant), -1,
                         'T-34-85 也是 T-34 家族（card_id 前缀 t34）')
        self.assertEqual(layer.armor_bonus(gs, variant), 1)

    def test_negative_non_t34_returns_zero(self):
        gs, _actions = self._setup({
            'self': {'cp': 30, 'support': [AMUR], 'hand': [NOT_T34]},
            'opp': {'cp': 30}})
        other = self._hand(gs, 'self', NOT_T34)
        self.assertEqual(layer.action_cost_delta(gs, other), 0)
        self.assertEqual(layer.armor_bonus(gs, other), 0)
        self.assertEqual(layer.cost_delta(gs, other), 0)

    def test_negative_enemy_t34_returns_zero(self):
        gs, _actions = self._setup({
            'self': {'cp': 30, 'support': [AMUR]},
            'opp': {'cp': 30, 'hand': [T34]}})
        enemy_t34 = self._hand(gs, 'opp', T34)
        self.assertEqual(layer.action_cost_delta(gs, enemy_t34), 0, '只作用于友方 T-34')
        self.assertEqual(layer.armor_bonus(gs, enemy_t34), 0)

    def test_negative_without_observer_returns_zero(self):
        gs, _actions = self._setup({
            'self': {'cp': 30, 'hand': [T34]}, 'opp': {'cp': 30}})
        t34 = self._hand(gs, 'self', T34)
        self.assertEqual(layer.action_cost_delta(gs, t34), 0)
        self.assertEqual(layer.armor_bonus(gs, t34), 0)

    def test_negative_observer_only_in_hand_returns_zero(self):
        gs, _actions = self._setup({
            'self': {'cp': 30, 'hand': [AMUR, T34]}, 'opp': {'cp': 30}})
        t34 = self._hand(gs, 'self', T34)
        self.assertEqual(layer.action_cost_delta(gs, t34), 0, '观察者必须在本方真实格位')
        self.assertEqual(layer.armor_bonus(gs, t34), 0)


class BlackWatchTests(_Base):
    """3) 敌方指令具有 +2 花费。"""

    def test_positive_enemy_order_gets_plus_two(self):
        gs, _actions = self._setup({
            'self': {'cp': 30, 'support': [BLACK_WATCH]},
            'opp': {'cp': 30, 'hand': [ORDER]}})
        order = self._hand(gs, 'opp', ORDER)
        self.assertEqual(layer.enemy_order_surcharge(gs, order), 2, '敌方指令 +2')

    def test_positive_two_observers_stack(self):
        gs, _actions = self._setup({
            'self': {'cp': 30, 'support': [BLACK_WATCH, BLACK_WATCH]},
            'opp': {'cp': 30, 'hand': [ORDER]}})
        order = self._hand(gs, 'opp', ORDER)
        self.assertEqual(layer.enemy_order_surcharge(gs, order), 4, '按张数相加')

    def test_negative_friendly_order_returns_zero(self):
        gs, _actions = self._setup({
            'self': {'cp': 30, 'support': [BLACK_WATCH], 'hand': [ORDER]},
            'opp': {'cp': 30}})
        own_order = self._hand(gs, 'self', ORDER)
        self.assertEqual(layer.enemy_order_surcharge(gs, own_order), 0, '本方指令不加费')

    def test_negative_enemy_unit_returns_zero(self):
        gs, _actions = self._setup({
            'self': {'cp': 30, 'support': [BLACK_WATCH]},
            'opp': {'cp': 30, 'support': [PLAIN]}})
        enemy_unit = self._unit(gs, 'opp', PLAIN)
        self.assertEqual(layer.enemy_order_surcharge(gs, enemy_unit), 0, '不是指令')

    def test_negative_enemy_countermeasure_returns_zero(self):
        gs, _actions = self._setup({
            'self': {'cp': 30, 'support': [BLACK_WATCH]},
            'opp': {'cp': 30, 'hand': [COUNTER]}})
        counter = self._hand(gs, 'opp', COUNTER)
        self.assertFalse(self.facts.is_order(COUNTER))
        self.assertEqual(layer.enemy_order_surcharge(gs, counter), 0, '反制不是「指令」')

    def test_negative_without_observer_returns_zero(self):
        gs, _actions = self._setup({
            'self': {'cp': 30, 'hand': [BLACK_WATCH]},
            'opp': {'cp': 30, 'hand': [ORDER]}})
        order = self._hand(gs, 'opp', ORDER)
        self.assertEqual(layer.enemy_order_surcharge(gs, order), 0,
                         '观察者必须在本方真实格位（在手牌不算）')


class PurityTests(_Base):
    """纯函数／每帧求值／零改动。"""

    def _rich_board(self):
        gs, actions = self._setup({
            'self': {'cp': 30, 'support': [CANADIAN, AMUR, BLACK_WATCH, PLAIN],
                     'hand': [T34, ORDER]},
            'opp': {'cp': 30, 'support': [PLAIN], 'hand': [ORDER, COUNTER]}})
        copy = self._seize_copy(gs, actions, 'self', 'opp')
        return gs, actions, copy

    def test_calls_leave_the_state_untouched(self):
        gs, _actions, copy = self._rich_board()
        before = _snapshot(gs)
        t34 = self._hand(gs, 'self', T34)
        enemy_order = self._hand(gs, 'opp', ORDER)
        subject_ids = [copy.inst, t34.inst, enemy_order.inst,
                       self._unit(gs, 'self', PLAIN).inst,
                       self._unit(gs, 'opp', PLAIN).inst,
                       self._hand(gs, 'opp', COUNTER).inst]
        subjects = [gs.find(inst_id) for inst_id in subject_ids]
        for _ in range(3):                              # 多次调用也不得产生记忆/累积
            for subject in subjects:
                layer.cost_delta(gs, subject)
                layer.deploy_cost_delta(gs, subject)
                layer.action_cost_delta(gs, subject)
                layer.armor_bonus(gs, subject)
                layer.enemy_order_surcharge(gs, subject)
        after = _snapshot(gs)
        self.assertEqual(before, after, '纯函数：盘面/账本/log 必须零改动')
        self.assertEqual(before['log_len'], after['log_len'])
        self.assertEqual(before['seized'], after['seized'])

    def test_reading_is_recomputed_every_frame(self):
        gs, _actions = self._setup({
            'self': {'cp': 30, 'support': [AMUR], 'hand': [T34]},
            'opp': {'cp': 30}})
        t34 = self._hand(gs, 'self', T34)
        self.assertEqual(layer.action_cost_delta(gs, t34), -1)
        observer = self._unit(gs, 'self', AMUR)
        gs.players['self'].remove_from_board(observer)   # 观察者离场
        self.assertEqual(layer.action_cost_delta(gs, t34), 0, '离场后立刻失效（每帧求值）')
        gs.players['self'].place(observer, 'support', 0)  # 重新入场
        self.assertEqual(layer.action_cost_delta(gs, t34), -1, '入场后立刻生效')

    def test_none_inputs_return_zero(self):
        gs, _actions = self._setup({'self': {'cp': 30, 'support': [PLAIN]},
                                    'opp': {'cp': 30}})
        plain = self._unit(gs, 'self', PLAIN)
        self.assertEqual(layer.cost_delta(None, plain), 0)
        self.assertEqual(layer.cost_delta(gs, None), 0)
        self.assertEqual(layer.deploy_cost_delta(None, plain), 0)
        self.assertEqual(layer.action_cost_delta(gs, None), 0)
        self.assertEqual(layer.armor_bonus(None, plain), 0)
        self.assertEqual(layer.enemy_order_surcharge(gs, None), 0)

    def test_describe_matches_the_card_pool(self):
        """牌文一变（卡池更新）本测试就红——本层不做"静默继承旧牌文"。"""
        described = layer.describe()
        self.assertEqual(described['module'], 'cost_aura_round2')
        self.assertEqual(set(described['cards']), {CANADIAN, AMUR, BLACK_WATCH})
        for card_id, text in layer.CARD_TEXTS.items():
            self.assertEqual(self.facts.get(card_id)['effect'].strip(), text, card_id)
            self.assertEqual(described['cards'][card_id]['text'], text)
        self.assertTrue(described['assumption'])
        self.assertTrue(described['not_implemented'])


if __name__ == '__main__':
    unittest.main(verbosity=2)
