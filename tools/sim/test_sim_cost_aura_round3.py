"""`cost_aura_round3` 的自测（费用／部署光环 第二批，4 张卡）。

每卡 1 正例 ＋ 1 反例，另加多条"未命中返回 0/None/False 且零改动"与纯函数/性能约束：

· `committed_crew`「直到回合结束，所有喷火花费为 0，使其部署时获得 +3+3。」
    – 正例：`run_committed_crew` 登记当回合标记 ⇒ 手牌喷火 `cost_override == 0`（绝对覆盖）、
      `on_spitfire_deployed` 给 +3+3；标记按回合号自失效。
    – 反例：无标记／标记过期／非喷火／敌方喷火／对手侧的标记 ⇒ `None`、零改动。
· `raf_ground_crew`「友方喷火具有 -2 花费，其部署时获得 +1+1。」
    – 正例：观察者在场（真实格位）＋友方喷火 ⇒ `cost_delta == -2`、部署钩子 +1+1；
      与 `committed_crew` 同时成立 ⇒ +4+4 且 sources 两项都在。
    – 反例：观察者不在场／只在手牌／被抑制／非喷火／敌方喷火 ⇒ 0 或 None、零改动。
· `outmaneuver`「使 1 个日本单位的行动花费为 0，直到回合结束。若是烟幕单位，使其获得 +2+2。」
    – 正例：友方在场日本单位 ⇒ `action_cost_delta` 补到行动费 0、记入 `gs.temporary_action_costs`；
      烟幕日本单位另得 +2+2。
    – 反例：非日本单位／敌方日本单位／无目标 ⇒ `None`、零改动；`lost_smokescreen` ⇒ 不给 +2+2。
· `l4_grasshopper`「友方谢尔曼具有 -1 花费和闪击。」
    – 正例：观察者在场 ＋ 友方谢尔曼（含 `m4_sherman_pl`）⇒ `cost_delta == -1`、`grants_blitz is True`。
    – 反例：非谢尔曼／观察者不在场／敌方谢尔曼 ⇒ 0 / False、零改动。

另证明：卡名族口径（喷火＝名字含「喷火」且 fighter，排除「喷火坦克」`flammpanzer`；谢尔曼＝名字含
「谢尔曼」）、纯函数零副作用（重复调用前后盘面快照完全一致）、"命中写一行 gs.log"、模块级
`cached_facts()` 单例（热路径不构造 CardFacts）。

只跑本文件：`python -X utf8 tools/sim/test_sim_cost_aura_round3.py`
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions  # noqa: E402
from facts import CardFacts  # noqa: E402
from scenario import build_state  # noqa: E402
from triggers import RuleRegistry  # noqa: E402

import cost_aura_round3 as layer  # noqa: E402

SPITFIRE = 'spitfire_mk_ia'          # 喷火 Mk Ia（fighter，op 2）
SPITFIRE_MID = 'usaaf_spitfire_ix'   # USAAF 喷火 IX：族名在名字**中缀**
SPITFIRE_TANK = 'flammpanzer'        # 喷火坦克（tank）：必须**不**算「喷火」
NOT_SPITFIRE = 'gladiator_mk_i'      # 角斗士 Mk I（fighter，无「喷火」）
SHERMAN = 'm4_sherman'               # M4 谢尔曼
SHERMAN_PL = 'm4_sherman_pl'         # M4 谢尔曼 PL
NOT_SHERMAN = 'bt7'                  # BT-7（tank，非谢尔曼）
JAPAN = 'himeji_regiment'            # 姬路联队：Japan infantry，op 1，无牌文
JAPAN_SMOKE = '1st_signal_regiment'  # 电信第一联队：Japan infantry，op 4，smokescreen
NON_JAPAN = '2nd_infantry_regiment'  # 波兰步兵（op 1）

SPITFIRE_IDS = frozenset({
    'spitfire_mk_ia', 'spitfire_mk_ii', 'spitfire_mk_iia',
    'spitfire_mk_v', 'spitfire_mk_v_pl', 'usaaf_spitfire_ix'})
SHERMAN_IDS = frozenset({'m4_sherman', 'm4_sherman_pl'})


def _snapshot(gs):
    """盘面快照：断言纯函数**零改动**（含临时行动费账与当回合标记）。"""
    instances = {}
    for inst in gs.all_instances():
        instances[inst.inst] = (
            inst.zone, inst.cost_delta, inst.action_cost_delta,
            inst.attack_delta, inst.defense_delta, inst.damage,
            tuple(sorted(inst.granted_keywords or ())),
            bool(getattr(inst, 'lost_smokescreen', False)),
        )
    return {
        'instances': instances,
        'log_len': len(gs.log),
        'marker': dict(getattr(gs, layer.COMMITTED_CREW_MARKER, {}) or {}),
        'temp_action_costs': {side: list(rows) for side, rows
                              in (getattr(gs, 'temporary_action_costs', {}) or {}).items()},
        'hq': {side: gs.players[side].hq for side in ('self', 'opp')},
        'cp': {side: gs.players[side].command_points for side in ('self', 'opp')},
        'turn': gs.turn,
    }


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


class FamilyTests(_Base):
    """卡名族口径（喷火／谢尔曼）与性能缓存。"""

    def test_spitfire_family_is_the_six_fighters(self):
        found = layer.family_card_ids(layer.SPITFIRE_WORD, self.facts)
        self.assertEqual(set(found), set(SPITFIRE_IDS))
        self.assertNotIn(SPITFIRE_TANK, found, '「喷火坦克」(tank) 不是喷火战斗机')

    def test_sherman_family(self):
        found = layer.family_card_ids(layer.SHERMAN_WORD, self.facts)
        self.assertEqual(set(found), set(SHERMAN_IDS))

    def test_family_word_can_be_in_the_middle_of_the_name(self):
        self.assertTrue(layer.is_spitfire(self.facts, SPITFIRE_MID), '「USAAF 喷火 IX」是中缀匹配')
        self.assertTrue(layer.is_sherman(self.facts, SHERMAN_PL))

    def test_non_family_cards_are_rejected(self):
        self.assertFalse(layer.is_spitfire(self.facts, NOT_SPITFIRE))
        self.assertFalse(layer.is_spitfire(self.facts, SPITFIRE_TANK),
                         '喷火坦克是喷火器坦克，不是喷火战斗机')
        self.assertFalse(layer.is_sherman(self.facts, NOT_SHERMAN))
        self.assertFalse(layer.is_spitfire(self.facts, JAPAN))

    def test_cached_facts_is_a_singleton(self):
        first = layer.cached_facts()
        self.assertIs(first, layer.cached_facts(), '模块级缓存：不得每次调用都构造 CardFacts')
        self.assertIsNotNone(layer._FACTS_CACHE)

    def test_texts_match_the_card_pool(self):
        """牌文一变本测试就红——本层不做"静默继承旧牌文"。"""
        described = layer.describe()
        for card_id, text in layer.CARD_TEXTS.items():
            self.assertEqual(self.facts.get(card_id)['effect'].strip(), text, card_id)
            self.assertEqual(described['cards'][card_id]['text'], text)
        self.assertEqual(set(described['families'][layer.SPITFIRE_WORD]), set(SPITFIRE_IDS))
        self.assertEqual(set(described['families'][layer.SHERMAN_WORD]), set(SHERMAN_IDS))
        self.assertTrue(described['assumption'])
        self.assertTrue(described['not_implemented'])


class CommittedCrewTests(_Base):
    """1) committed_crew：当回合标记 ⇒ 喷火花费 0 ＋ 部署 +3+3。"""

    def test_positive_every_spitfire_costs_zero_this_turn(self):
        gs, actions = self._setup({
            'self': {'cp': 30, 'hand': [SPITFIRE, SPITFIRE_MID, NOT_SPITFIRE]},
            'opp': {'cp': 30}})
        before_log = len(gs.log)
        result = layer.run_committed_crew(actions, 'self')
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['expires_turn'], gs.turn)
        self.assertEqual(len(gs.log), before_log + 1, '命中写一行 gs.log')
        for card_id in (SPITFIRE, SPITFIRE_MID):
            self.assertEqual(layer.cost_override(gs, self._hand(gs, 'self', card_id)), 0,
                             '喷火花费被绝对覆盖为 0（%s）' % card_id)
        self.assertIsNone(layer.cost_override(gs, self._hand(gs, 'self', NOT_SPITFIRE)),
                          '非喷火不加覆盖')
        self.assertTrue(layer.committed_crew_active(gs, 'self'))

    def test_positive_deploy_bonus_three_three(self):
        gs, actions = self._setup({
            'self': {'cp': 30, 'support': [SPITFIRE]}, 'opp': {'cp': 30}})
        layer.run_committed_crew(actions, 'self')
        spitfire = self._unit(gs, 'self', SPITFIRE)
        before_log = len(gs.log)
        outcome = layer.on_spitfire_deployed(actions, 'self', spitfire)
        self.assertTrue(outcome['ok'], outcome)
        self.assertEqual((outcome['attack'], outcome['defense']), (3, 3))
        self.assertEqual((spitfire.attack_delta, spitfire.defense_delta), (3, 3))
        self.assertEqual(len(gs.log), before_log + 1, '命中写一行 gs.log')

    def test_negative_without_marker(self):
        gs, _actions = self._setup({
            'self': {'cp': 30, 'hand': [SPITFIRE]}, 'opp': {'cp': 30}})
        spitfire = self._hand(gs, 'self', SPITFIRE)
        before = _snapshot(gs)
        self.assertIsNone(layer.cost_override(gs, spitfire))
        self.assertEqual(_snapshot(gs), before, '未命中零改动')

    def test_negative_marker_expires_by_turn_number(self):
        gs, actions = self._setup({
            'self': {'cp': 30, 'hand': [SPITFIRE]}, 'opp': {'cp': 30}})
        layer.run_committed_crew(actions, 'self')
        spitfire = self._hand(gs, 'self', SPITFIRE)
        self.assertEqual(layer.cost_override(gs, spitfire), 0)
        gs.turn += 1                                    # 到了下一回合
        self.assertIsNone(layer.cost_override(gs, spitfire), '回合标记按回合号自失效')
        self.assertFalse(layer.committed_crew_active(gs, 'self'))

    def test_negative_enemy_spitfire_and_other_side(self):
        gs, actions = self._setup({
            'self': {'cp': 30, 'hand': [SPITFIRE]},
            'opp': {'cp': 30, 'hand': [SPITFIRE]}})
        layer.run_committed_crew(actions, 'self')
        enemy_spitfire = self._hand(gs, 'opp', SPITFIRE)
        before = _snapshot(gs)
        self.assertIsNone(layer.cost_override(gs, enemy_spitfire), '只作用于施放方的喷火')
        self.assertIsNone(layer.on_spitfire_deployed(actions, 'self', enemy_spitfire))
        self.assertEqual(_snapshot(gs), before, '未命中零改动')


class RafGroundCrewTests(_Base):
    """2) raf_ground_crew：友方喷火 -2 花费 ＋ 部署 +1+1。"""

    def test_positive_deploy_cost_two_less(self):
        gs, _actions = self._setup({
            'self': {'cp': 30, 'support': [layer.RAF_GROUND_CREW], 'hand': [SPITFIRE]},
            'opp': {'cp': 30}})
        spitfire = self._hand(gs, 'self', SPITFIRE)
        self.assertEqual(layer.cost_delta(gs, spitfire), -2, '友方喷火 -2 花费')
        self.assertEqual(layer.cost_override(gs, spitfire), None, '本卡不做绝对覆盖')

    def test_positive_deploy_bonus_one_one(self):
        gs, actions = self._setup({
            'self': {'cp': 30, 'support': [layer.RAF_GROUND_CREW, SPITFIRE]},
            'opp': {'cp': 30}})
        spitfire = self._unit(gs, 'self', SPITFIRE)
        outcome = layer.on_spitfire_deployed(actions, 'self', spitfire)
        self.assertTrue(outcome['ok'], outcome)
        self.assertEqual((outcome['attack'], outcome['defense']), (1, 1))
        self.assertEqual(outcome['sources'], (layer.RAF_GROUND_CREW,))
        self.assertEqual((spitfire.attack_delta, spitfire.defense_delta), (1, 1))

    def test_positive_both_bonuses_stack(self):
        gs, actions = self._setup({
            'self': {'cp': 30, 'support': [layer.RAF_GROUND_CREW, SPITFIRE]},
            'opp': {'cp': 30}})
        layer.run_committed_crew(actions, 'self')
        spitfire = self._unit(gs, 'self', SPITFIRE)
        outcome = layer.on_spitfire_deployed(actions, 'self', spitfire)
        self.assertEqual((outcome['attack'], outcome['defense']), (4, 4),
                         'committed_crew +3+3 与 raf_ground_crew +1+1 叠加')
        self.assertEqual(set(outcome['sources']),
                         {layer.COMMITTED_CREW, layer.RAF_GROUND_CREW})

    def test_negative_without_observer(self):
        gs, actions = self._setup({
            'self': {'cp': 30, 'hand': [SPITFIRE]}, 'opp': {'cp': 30}})
        spitfire = self._hand(gs, 'self', SPITFIRE)
        before = _snapshot(gs)
        self.assertEqual(layer.cost_delta(gs, spitfire), 0)
        self.assertIsNone(layer.on_spitfire_deployed(actions, 'self', spitfire))
        self.assertEqual(_snapshot(gs), before, '未命中零改动')

    def test_negative_observer_only_in_hand_or_inhibited(self):
        gs, _actions = self._setup({
            'self': {'cp': 30, 'hand': [layer.RAF_GROUND_CREW, SPITFIRE]},
            'opp': {'cp': 30}})
        spitfire = self._hand(gs, 'self', SPITFIRE)
        self.assertEqual(layer.cost_delta(gs, spitfire), 0, '观察者必须在本方真实格位')
        gs2, _a2 = self._setup({
            'self': {'cp': 30, 'support': [layer.RAF_GROUND_CREW], 'hand': [SPITFIRE]},
            'opp': {'cp': 30}})
        observer = self._unit(gs2, 'self', layer.RAF_GROUND_CREW)
        observer.inhibited = True                       # 被抑制 ⇒ effective_text 为空
        self.assertEqual(layer.cost_delta(gs2, self._hand(gs2, 'self', SPITFIRE)), 0)

    def test_negative_non_spitfire(self):
        gs, _actions = self._setup({
            'self': {'cp': 30, 'support': [layer.RAF_GROUND_CREW], 'hand': [NOT_SPITFIRE]},
            'opp': {'cp': 30}})
        other = self._hand(gs, 'self', NOT_SPITFIRE)
        self.assertEqual(layer.cost_delta(gs, other), 0)
        self.assertEqual(layer.cost_delta(gs, self._unit(gs, 'self', layer.RAF_GROUND_CREW)), 0)


class OutmaneuverTests(_Base):
    """3) outmaneuver：友方日本单位行动费置 0；烟幕 +2+2。"""

    def test_positive_action_cost_becomes_zero(self):
        gs, actions = self._setup({
            'self': {'cp': 30, 'support': [JAPAN]}, 'opp': {'cp': 30}})
        japan = self._unit(gs, 'self', JAPAN)
        before_log = len(gs.log)
        outcome = layer.run_outmaneuver(actions, 'self', japan)
        self.assertTrue(outcome['ok'], outcome)
        self.assertEqual(outcome['temporary_action_cost'], 0)
        self.assertEqual(outcome['action_cost_after'], 0, '行动费被置 0')
        self.assertEqual(japan.action_cost_delta, -1)
        self.assertIn((japan.inst, -1), gs.temporary_action_costs['self'],
                      '临时修正记入既有账本（回合结束回滚）')
        self.assertEqual(len(gs.log), before_log + 1, '命中写一行 gs.log')
        self.assertFalse(outcome['smokescreen_bonus'])

    def test_positive_smokescreen_unit_gets_two_two(self):
        gs, actions = self._setup({
            'self': {'cp': 30, 'support': [JAPAN_SMOKE]}, 'opp': {'cp': 30}})
        smoke_unit = self._unit(gs, 'self', JAPAN_SMOKE)
        outcome = layer.run_outmaneuver(actions, 'self', smoke_unit)
        self.assertTrue(outcome['smokescreen_bonus'], outcome)
        self.assertEqual(outcome['action_cost_after'], 0, 'op 4 ⇒ 补 -4')
        self.assertEqual((smoke_unit.attack_delta, smoke_unit.defense_delta), (2, 2))

    def test_negative_non_japan_target(self):
        gs, actions = self._setup({
            'self': {'cp': 30, 'support': [NON_JAPAN]}, 'opp': {'cp': 30}})
        target = self._unit(gs, 'self', NON_JAPAN)
        before = _snapshot(gs)
        self.assertIsNone(layer.run_outmaneuver(actions, 'self', target))
        self.assertEqual(_snapshot(gs), before, '未命中零改动')

    def test_negative_enemy_japan_target(self):
        gs, actions = self._setup({
            'self': {'cp': 30}, 'opp': {'cp': 30, 'support': [JAPAN]}})
        target = self._unit(gs, 'opp', JAPAN)
        before = _snapshot(gs)
        self.assertIsNone(layer.run_outmaneuver(actions, 'self', target),
                          '既有窄规则只认友方在场日本单位')
        self.assertEqual(_snapshot(gs), before, '未命中零改动')

    def test_negative_no_target(self):
        gs, actions = self._setup({'self': {'cp': 30}, 'opp': {'cp': 30}})
        before = _snapshot(gs)
        self.assertIsNone(layer.run_outmaneuver(actions, 'self', None))
        self.assertEqual(_snapshot(gs), before)

    def test_lost_smokescreen_gets_no_bonus_but_cost_still_zeroed(self):
        gs, actions = self._setup({
            'self': {'cp': 30, 'support': [JAPAN_SMOKE]}, 'opp': {'cp': 30}})
        smoke_unit = self._unit(gs, 'self', JAPAN_SMOKE)
        smoke_unit.lost_smokescreen = True              # 已失去烟幕（effective_attributes 会自动剔除）
        outcome = layer.run_outmaneuver(actions, 'self', smoke_unit)
        self.assertFalse(outcome['smokescreen_bonus'])
        self.assertEqual((smoke_unit.attack_delta, smoke_unit.defense_delta), (0, 0))
        self.assertEqual(outcome['action_cost_after'], 0, '减费小句与烟幕小句互不影响')


class L4GrasshopperTests(_Base):
    """4) l4_grasshopper：友方谢尔曼 -1 花费 ＋ 闪击。"""

    def test_positive_sherman_gets_cost_and_blitz(self):
        gs, _actions = self._setup({
            'self': {'cp': 30, 'support': [layer.L4_GRASSHOPPER],
                     'hand': [SHERMAN, SHERMAN_PL]},
            'opp': {'cp': 30}})
        for card_id in (SHERMAN, SHERMAN_PL):
            sherman = self._hand(gs, 'self', card_id)
            self.assertEqual(layer.cost_delta(gs, sherman), -1, '友方谢尔曼 -1 花费')
            self.assertIs(layer.grants_blitz(gs, sherman), True, '友方谢尔曼获得闪击')

    def test_negative_non_sherman(self):
        gs, _actions = self._setup({
            'self': {'cp': 30, 'support': [layer.L4_GRASSHOPPER], 'hand': [NOT_SHERMAN]},
            'opp': {'cp': 30}})
        other = self._hand(gs, 'self', NOT_SHERMAN)
        self.assertEqual(layer.cost_delta(gs, other), 0)
        self.assertFalse(layer.grants_blitz(gs, other))

    def test_negative_without_observer(self):
        gs, _actions = self._setup({
            'self': {'cp': 30, 'hand': [layer.L4_GRASSHOPPER, SHERMAN]}, 'opp': {'cp': 30}})
        sherman = self._hand(gs, 'self', SHERMAN)
        before = _snapshot(gs)
        self.assertEqual(layer.cost_delta(gs, sherman), 0, '观察者必须在本方真实格位')
        self.assertFalse(layer.grants_blitz(gs, sherman))
        self.assertEqual(_snapshot(gs), before, '未命中零改动')

    def test_negative_enemy_sherman(self):
        gs, _actions = self._setup({
            'self': {'cp': 30, 'support': [layer.L4_GRASSHOPPER]},
            'opp': {'cp': 30, 'hand': [SHERMAN]}})
        enemy_sherman = self._hand(gs, 'opp', SHERMAN)
        self.assertEqual(layer.cost_delta(gs, enemy_sherman), 0, '只作用于友方谢尔曼')
        self.assertFalse(layer.grants_blitz(gs, enemy_sherman))


class PurityTests(_Base):
    """纯函数零副作用／每帧求值／命中日志恰好一行。"""

    def _rich_board(self):
        return self._setup({
            'self': {'cp': 30,
                     'support': [layer.RAF_GROUND_CREW, layer.L4_GRASSHOPPER, SPITFIRE],
                     'hand': [SPITFIRE_MID, SHERMAN]},
            'opp': {'cp': 30, 'support': [JAPAN, NON_JAPAN], 'hand': [SPITFIRE]}})

    def test_pure_functions_leave_the_state_untouched(self):
        gs, _actions = self._rich_board()
        before = _snapshot(gs)
        subjects = [
            self._hand(gs, 'self', SPITFIRE_MID),
            self._hand(gs, 'self', SHERMAN),
            self._unit(gs, 'self', SPITFIRE),
            self._hand(gs, 'opp', SPITFIRE),
            self._unit(gs, 'opp', JAPAN),
            self._unit(gs, 'opp', NON_JAPAN),
        ]
        for _ in range(3):
            for subject in subjects:
                layer.cost_delta(gs, subject)
                layer.cost_override(gs, subject)
                layer.grants_blitz(gs, subject)
                layer.committed_crew_active(gs, subject.owner)
        self.assertEqual(_snapshot(gs), before, '纯函数：盘面/账本/标记/log 零改动')
        self.assertEqual(len(gs.log), before['log_len'], '纯函数不写日志')

    def test_effect_entries_log_exactly_one_line_per_hit(self):
        gs, actions = self._setup({
            'self': {'cp': 30, 'support': [layer.RAF_GROUND_CREW, SPITFIRE],
                     'hand': [SHERMAN]},
            'opp': {'cp': 30, 'support': [JAPAN]}})
        # ① run_committed_crew
        before = len(gs.log)
        layer.run_committed_crew(actions, 'self')
        self.assertEqual(len(gs.log), before + 1)
        # ② on_spitfire_deployed
        spitfire = self._unit(gs, 'self', SPITFIRE)
        before = len(gs.log)
        layer.on_spitfire_deployed(actions, 'self', spitfire)
        self.assertEqual(len(gs.log), before + 1)
        # ③ run_outmaneuver
        japan = self._unit(gs, 'opp', JAPAN)
        before = len(gs.log)
        self.assertIsNone(layer.run_outmaneuver(actions, 'self', japan), '敌方日本单位未命中')
        self.assertEqual(len(gs.log), before, '未命中不写日志')

    def test_readings_are_recomputed_every_frame(self):
        gs, _actions = self._setup({
            'self': {'cp': 30, 'support': [layer.RAF_GROUND_CREW], 'hand': [SPITFIRE]},
            'opp': {'cp': 30}})
        spitfire = self._hand(gs, 'self', SPITFIRE)
        self.assertEqual(layer.cost_delta(gs, spitfire), -2)
        observer = self._unit(gs, 'self', layer.RAF_GROUND_CREW)
        gs.players['self'].remove_from_board(observer)          # 观察者离场
        self.assertEqual(layer.cost_delta(gs, spitfire), 0, '离场后立刻失效（每帧求值）')
        gs.players['self'].place(observer, 'support', 1)        # 重新入场
        self.assertEqual(layer.cost_delta(gs, spitfire), -2, '入场后立刻生效')


if __name__ == '__main__':
    unittest.main(verbosity=2)
