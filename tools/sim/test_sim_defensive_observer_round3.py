"""`defensive_observer_round3` 的自测（防守／观察者 第四批，4 张卡）。

每卡 1 正例 ＋ 1 反例，另加多条"未命中返回 None 且零改动"、日志行数与性能约束：

· `whirlwind`「敌方指向或攻击本单位时，对其总部造成 3 点伤害。」
    – 正例：本体在真实格位、敌方指向/攻击（mode='order'/'attack'）⇒ **引发方总部** -3；
    – 反例：同方指向／目标不是本体／mode 不认识／本体只在手牌 ⇒ None 且快照全等。
· `wirbelwind`「本单位在前线时，敌方空军进入战场时会被压制。」
    – 正例：本体在**前线真实格位**、敌方空军进场 ⇒ 该空军 `suppressed is True`（既有模板的 pin）；
    – 反例：本体在支援阵线／进场的是陆军／进场的是友方空军／目标已被压制 ⇒ None 且零改动。
· `type_96_aa_gun`「敌方空军进入战场时，使其防御力为 1。亡计：抽 1 张牌。」
    – 正例：敌方空军（防御 3／5）进场 ⇒ 当前防御补到 **1**（delta 口径）；亡计 ⇒ 本方抽 1；
    – 反例：无观察者／进场的是陆军／亡计已被既有 death_clause 结算过／`lost_deathrattle`／
      重复调用 ⇒ None 且零改动（不双抽）。
· `typhoon_mk_ib`「陆军撤退时，抽 1 张牌。」
    – 正例：陆军撤退 ⇒ 观察者方各抽 1（双方各一个台风 ⇒ 两边各 +1）；
    – 反例：空军撤退／场上没有台风（只在手牌）⇒ None 且零改动。

另证明：`mem`（模块级惰性缓存）——热路径**不构造 CardFacts**（把 `facts.CardFacts` 换成会抛异常的桩，
跑热路径 20 轮不触发）；族口径（陆军／空军）来自 `effect_lang.TYPE_WORDS`；牌文与卡池逐字一致。

只跑本文件：`python -X utf8 tools/sim/test_sim_defensive_observer_round3.py`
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

import defensive_observer_round3 as layer  # noqa: E402

WHIRLWIND = 'whirlwind'
WIRBELWIND = 'wirbelwind'
AA_GUN = 'type_96_aa_gun'
TYPHOON = 'typhoon_mk_ib'

FIGHTER = 'spitfire_mk_ia'          # 空军（防御 5）
BOMBER = 'b17_flying_fortress'      # 空军（防御 5、heavyArmor1）
FIGHTER_LOW = 'gladiator_mk_i'      # 空军（防御 3）
INFANTRY = '1_infantry_regiment'    # 陆军（步兵）
TANK = 't34_1942'                   # 陆军（坦克）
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

    def _defense(self, gs, inst):
        return inst.current_stats(gs.facts, gs)['defense']


class WhirlwindTests(_Base):
    """① 敌方指向或攻击本体 ⇒ 引发方总部 3 伤。"""

    def _fixture(self):
        gs, actions = self._setup({
            'self': {'cp': 30, 'support': [WHIRLWIND]},
            'opp': {'cp': 30, 'support': [INFANTRY]}})
        return gs, actions, self._unit(gs, 'self', WHIRLWIND)

    def test_positive_attack_mode_damages_the_source_hq(self):
        gs, actions, whirlwind = self._fixture()
        before_self, before_opp = gs.players['self'].hq, gs.players['opp'].hq
        outcome = layer.on_targeted(actions, 'opp', whirlwind, 'attack')
        self.assertTrue(outcome['ok'], outcome)
        self.assertEqual(outcome['damage'], 3)
        self.assertEqual(outcome['hq_side'], 'opp')
        self.assertEqual(gs.players['opp'].hq, before_opp - 3, '「其总部」＝引发方总部')
        self.assertEqual(gs.players['self'].hq, before_self, '本体总部不受伤')
        self.assertEqual(len(self._logs(gs)), 1, '命中写一行 gs.log')

    def test_positive_order_mode_also_triggers(self):
        gs, actions, whirlwind = self._fixture()
        before = gs.players['opp'].hq
        outcome = layer.on_targeted(actions, 'opp', whirlwind, 'order')
        self.assertTrue(outcome['ok'], outcome)
        self.assertEqual(gs.players['opp'].hq, before - 3)

    def test_negative_same_side_targeting(self):
        gs, actions, whirlwind = self._fixture()
        before = layer.snapshot(actions)
        self.assertIsNone(layer.on_targeted(actions, 'self', whirlwind, 'attack'),
                          '只有敌方指向/攻击才触发')
        self.assertEqual(layer.snapshot(actions), before, '未命中零改动')
        self.assertEqual(self._logs(gs), [])

    def test_negative_target_not_whirlwind(self):
        gs, actions, _whirlwind = self._fixture()
        other = self._unit(gs, 'opp', INFANTRY)
        before = layer.snapshot(actions)
        self.assertIsNone(layer.on_targeted(actions, 'self', other, 'attack'))
        self.assertEqual(layer.snapshot(actions), before)

    def test_negative_unknown_mode(self):
        gs, actions, whirlwind = self._fixture()
        before = layer.snapshot(actions)
        self.assertIsNone(layer.on_targeted(actions, 'opp', whirlwind, 'deploy'),
                          'mode 只认 order/attack')
        self.assertEqual(layer.snapshot(actions), before)

    def test_negative_whirlwind_only_in_hand(self):
        gs, actions = self._setup({
            'self': {'cp': 30, 'hand': [WHIRLWIND]},
            'opp': {'cp': 30}})
        in_hand = self._hand(gs, 'self', WHIRLWIND)
        before = layer.snapshot(actions)
        self.assertIsNone(layer.on_targeted(actions, 'opp', in_hand, 'order'),
                          '本体必须在真实格位')
        self.assertEqual(layer.snapshot(actions), before)


class WirbelwindTests(_Base):
    """② 本体在前线时，敌方空军进场被压制。"""

    def _fixture(self, wirbelwind_zone='frontline'):
        spec = {'self': {'cp': 30}, 'opp': {'cp': 30, 'support': [FIGHTER_LOW]}}
        if wirbelwind_zone == 'frontline':
            spec['self']['frontline'] = [WIRBELWIND]
        else:
            spec['self']['support'] = [WIRBELWIND]
        gs, actions = self._setup(spec)
        return gs, actions, self._unit(gs, 'opp', FIGHTER_LOW)

    def test_positive_enemy_air_is_pinned(self):
        gs, actions, air = self._fixture()
        self.assertIsNotNone(layer._wirbelwind_run(), '既有压缩放模板必须仍可编译')
        outcome = layer.on_enemy_air_deployed(actions, 'opp', air)
        self.assertTrue(outcome['ok'], outcome)
        self.assertTrue(air.suppressed, '进场敌方空军被压制（Instance.pin）')
        self.assertEqual([row['card_id'] for row in outcome['fired']], [WIRBELWIND])
        self.assertEqual(len(self._logs(gs)), 1, '命中写一行 gs.log')

    def test_negative_wirbelwind_not_in_frontline(self):
        gs, actions, air = self._fixture(wirbelwind_zone='support')
        before = layer.snapshot(actions)
        self.assertIsNone(layer.on_enemy_air_deployed(actions, 'opp', air),
                          '「在本单位前线时」才触发')
        self.assertFalse(air.suppressed)
        self.assertEqual(layer.snapshot(actions), before, '未命中零改动')

    def test_negative_ground_unit_deploys(self):
        gs, actions = self._setup({
            'self': {'cp': 30, 'frontline': [WIRBELWIND]},
            'opp': {'cp': 30, 'support': [INFANTRY]}})
        ground = self._unit(gs, 'opp', INFANTRY)
        before = layer.snapshot(actions)
        self.assertIsNone(layer.on_enemy_air_deployed(actions, 'opp', ground),
                          '只对空军触发')
        self.assertEqual(layer.snapshot(actions), before)

    def test_negative_friendly_air_does_not_trigger_own_wirbelwind(self):
        gs, actions = self._setup({
            'self': {'cp': 30, 'frontline': [WIRBELWIND], 'support': [FIGHTER]},
            'opp': {'cp': 30}})
        friendly_air = self._unit(gs, 'self', FIGHTER)
        before = layer.snapshot(actions)
        self.assertIsNone(layer.on_enemy_air_deployed(actions, 'self', friendly_air),
                          '观察者是"敌方"空军的观察者')
        self.assertFalse(friendly_air.suppressed)
        self.assertEqual(layer.snapshot(actions), before)

    def test_negative_already_suppressed_air(self):
        gs, actions, air = self._fixture()
        air.suppressed = True
        before = layer.snapshot(actions)
        self.assertIsNone(layer.on_enemy_air_deployed(actions, 'opp', air),
                          '已被压制 ⇒ 零改动')
        self.assertEqual(layer.snapshot(actions), before)


class Type96AAGunTests(_Base):
    """③ 敌方空军进场 ⇒ 防御置 1；亡计 ⇒ 抽 1。"""

    def _fixture(self, air_card=FIGHTER_LOW):
        gs, actions = self._setup({
            'self': {'cp': 30, 'support': [AA_GUN]},
            'opp': {'cp': 30, 'support': [air_card]}})
        return gs, actions, self._unit(gs, 'opp', air_card)

    def test_positive_air_defense_becomes_one(self):
        gs, actions, air = self._fixture()
        before = self._defense(gs, air)
        self.assertGreater(before, 1)
        outcome = layer.on_enemy_air_deployed(actions, 'opp', air)
        self.assertTrue(outcome['ok'], outcome)
        self.assertEqual(self._defense(gs, air), 1, '当前防御被补到 1（delta 口径）')
        row = [item for item in outcome['fired'] if item['card_id'] == AA_GUN][0]
        self.assertEqual(row['defense_before'], before)
        self.assertEqual(row['delta'], 1 - before)
        self.assertEqual(len(self._logs(gs)), 1)

    def test_positive_bomber_also_set_to_one(self):
        gs, actions, bomber = self._fixture(air_card=BOMBER)
        before = self._defense(gs, bomber)
        outcome = layer.on_enemy_air_deployed(actions, 'opp', bomber)
        self.assertTrue(outcome['ok'], outcome)
        self.assertEqual(self._defense(gs, bomber), 1, 'defense %d ⇒ 1' % before)

    def test_negative_no_observer(self):
        gs, actions = self._setup({
            'self': {'cp': 30}, 'opp': {'cp': 30, 'support': [FIGHTER_LOW]}})
        air = self._unit(gs, 'opp', FIGHTER_LOW)
        before = layer.snapshot(actions)
        self.assertIsNone(layer.on_enemy_air_deployed(actions, 'opp', air))
        self.assertEqual(layer.snapshot(actions), before, '未命中零改动')

    def test_negative_ground_unit_deploys(self):
        gs, actions = self._setup({
            'self': {'cp': 30, 'support': [AA_GUN]},
            'opp': {'cp': 30, 'support': [TANK]}})
        tank = self._unit(gs, 'opp', TANK)
        before = layer.snapshot(actions)
        self.assertIsNone(layer.on_enemy_air_deployed(actions, 'opp', tank))
        self.assertEqual(layer.snapshot(actions), before)

    def _dead_gun(self):
        gs, actions = self._setup({
            'self': {'cp': 30, 'support': [AA_GUN],
                     'deck': [DECK_CARD, DECK_CARD]},
            'opp': {'cp': 30}})
        gun = self._unit(gs, 'self', AA_GUN)
        gs.players['self'].remove_from_board(gun)     # 模拟已被消灭（离场）
        gun.move_to('discard')
        return gs, actions, gun

    def test_on_destroyed_positive_draws_one(self):
        gs, actions, gun = self._dead_gun()
        before = len(gs.players['self'].hand)
        outcome = layer.on_destroyed(actions, gun)
        self.assertTrue(outcome['ok'], outcome)
        self.assertEqual(len(outcome['drawn']), 1)
        self.assertEqual(len(gs.players['self'].hand), before + 1, '亡计抽 1')
        self.assertEqual(len(self._logs(gs)), 1, '命中写一行 gs.log')

    def test_on_destroyed_negative_existing_engine_already_resolved(self):
        gs, actions, gun = self._dead_gun()
        gs.log.append(('death_effect', gun.inst, '抽 1 张牌。', 'draw',
                       {'drawn': [DECK_CARD]}))       # 既有 death_clause 已结算
        before = layer.snapshot(actions)
        self.assertIsNone(layer.on_destroyed(actions, gun), '既有亡计引擎已抽过 ⇒ 不双抽')
        self.assertEqual(layer.snapshot(actions), before)

    def test_on_destroyed_negative_twice_only_draws_once(self):
        gs, actions, gun = self._dead_gun()
        before = len(gs.players['self'].hand)
        self.assertTrue(layer.on_destroyed(actions, gun)['ok'])
        self.assertIsNone(layer.on_destroyed(actions, gun), '重复调用不再抽')
        self.assertEqual(len(gs.players['self'].hand), before + 1)

    def test_on_destroyed_negative_lost_deathrattle_or_other_card(self):
        gs, actions, gun = self._dead_gun()
        gun.lost_deathrattle = True
        before = layer.snapshot(actions)
        self.assertIsNone(layer.on_destroyed(actions, gun))
        self.assertEqual(layer.snapshot(actions), before)
        other = self._setup({'self': {'cp': 30, 'hand': [TYPHOON]}, 'opp': {'cp': 30}})
        self.assertIsNone(layer.on_destroyed(other[1], other[0].players['self'].hand[0]))


class TyphoonTests(_Base):
    """④ 陆军撤退 ⇒ 观察者方抽 1。"""

    def test_positive_army_retreat_draws_one(self):
        gs, actions = self._setup({
            'self': {'cp': 30, 'support': [TYPHOON], 'deck': [DECK_CARD, DECK_CARD]},
            'opp': {'cp': 30, 'support': [INFANTRY]}})
        army = self._unit(gs, 'opp', INFANTRY)
        before = len(gs.players['self'].hand)
        outcome = layer.on_unit_retreated(actions, army)
        self.assertTrue(outcome['ok'], outcome)
        self.assertEqual(len(gs.players['self'].hand), before + 1, '观察者方抽 1')
        self.assertEqual(outcome['fired'][0]['side'], 'self')
        self.assertEqual(len(self._logs(gs)), 1, '命中写一行 gs.log')

    def test_positive_both_typhoons_draw(self):
        gs, actions = self._setup({
            'self': {'cp': 30, 'support': [TYPHOON, INFANTRY], 'deck': [DECK_CARD]},
            'opp': {'cp': 30, 'support': [TYPHOON], 'deck': [DECK_CARD]}})
        army = self._unit(gs, 'self', INFANTRY)
        before_self = len(gs.players['self'].hand)
        before_opp = len(gs.players['opp'].hand)
        outcome = layer.on_unit_retreated(actions, army)
        self.assertTrue(outcome['ok'], outcome)
        self.assertEqual(len(gs.players['self'].hand), before_self + 1)
        self.assertEqual(len(gs.players['opp'].hand), before_opp + 1, '两个观察者各抽 1')
        self.assertEqual(len(self._logs(gs)), 2)

    def test_negative_air_unit_retreat(self):
        gs, actions = self._setup({
            'self': {'cp': 30, 'support': [TYPHOON], 'deck': [DECK_CARD]},
            'opp': {'cp': 30, 'support': [FIGHTER]}})
        air = self._unit(gs, 'opp', FIGHTER)
        before = layer.snapshot(actions)
        self.assertIsNone(layer.on_unit_retreated(actions, air), '空军撤退不算「陆军」')
        self.assertEqual(layer.snapshot(actions), before, '未命中零改动')

    def test_negative_no_observer_on_board(self):
        gs, actions = self._setup({
            'self': {'cp': 30, 'hand': [TYPHOON], 'deck': [DECK_CARD]},
            'opp': {'cp': 30, 'support': [INFANTRY]}})
        army = self._unit(gs, 'opp', INFANTRY)
        before = layer.snapshot(actions)
        self.assertIsNone(layer.on_unit_retreated(actions, army), '观察者必须在本方真实格位')
        self.assertEqual(layer.snapshot(actions), before)


class PurityAndPerfTests(_Base):
    """零改动／日志行数／性能（热路径不构造 CardFacts）。"""

    def test_misses_leave_state_untouched(self):
        gs, actions = self._setup({
            'self': {'cp': 30, 'support': [WHIRLWIND, AA_GUN], 'hand': [WIRBELWIND, TYPHOON]},
            'opp': {'cp': 30, 'support': [INFANTRY]}})
        before = layer.snapshot(actions)
        unit = self._unit(gs, 'opp', INFANTRY)
        for _ in range(3):
            layer.on_targeted(actions, 'self', unit, 'attack')          # 不是本体
            layer.on_enemy_air_deployed(actions, 'self', unit)          # 不是空军
            layer.on_unit_retreated(actions, unit)                      # 场上没有台风
            layer.on_destroyed(actions, unit)                           # 不是防空炮
        self.assertEqual(layer.snapshot(actions), before, '未命中一律零改动')
        self.assertEqual(self._logs(gs), [], '未命中不写日志')

    def test_hot_path_does_not_construct_cardfacts(self):
        """性能：把 `facts.CardFacts` 换成会抛异常的桩，热路径 20 轮不得触发。"""
        gs, actions = self._setup({
            'self': {'cp': 30, 'frontline': [WIRBELWIND],
                     'support': [WHIRLWIND, AA_GUN], 'deck': [DECK_CARD]},
            'opp': {'cp': 30, 'support': [FIGHTER_LOW]}})
        whirlwind = self._unit(gs, 'self', WHIRLWIND)
        air = self._unit(gs, 'opp', FIGHTER_LOW)
        layer._wirbelwind_run()          # 预热压缩放模板缓存
        layer._type_words()              # 预热类型表缓存
        original = facts_module.CardFacts
        facts_module.CardFacts = lambda *a, **k: (_ for _ in ()).throw(
            AssertionError('热路径不得构造 CardFacts！'))
        try:
            for _ in range(20):
                layer.on_targeted(actions, 'opp', whirlwind, 'order')
                layer.on_enemy_air_deployed(actions, 'opp', air)
                layer.on_unit_retreated(actions, air)
                layer.on_destroyed(actions, air)
                layer._ground_types()
                layer._air_types()
        finally:
            facts_module.CardFacts = original
        self.assertTrue(layer._type_words() is layer._type_words(), '类型表模块级缓存')

    def test_card_texts_match_the_pool(self):
        described = layer.describe()
        for card_id, text in layer.CARD_TEXTS.items():
            self.assertEqual(self.facts.get(card_id)['effect'].strip(), text, card_id)
            self.assertEqual(described['cards'][card_id]['text'], text)
        self.assertEqual(set(described['cards']), {WHIRLWIND, WIRBELWIND, AA_GUN, TYPHOON})
        self.assertTrue(described['assumption'])
        self.assertTrue(described['not_implemented'])

    def test_army_and_air_type_tables(self):
        self.assertEqual(tuple(layer._ground_types()), ('infantry', 'tank', 'artillery'))
        self.assertEqual(tuple(layer._air_types()), ('fighter', 'bomber'))


if __name__ == '__main__':
    unittest.main(verbosity=2)
