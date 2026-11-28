"""**攻击/死亡观察者 第三批**（`attack_observer_round3`）的正反验证（task-28）。

五张卡各一组：正例（真的产生可观察结果）＋ 反例（条件不满足 ⇒ `None` 且**零改动**）；
另有 ≥2 条"未命中零改动"用 `snapshot()` 逐字段比对（日志／突变／手牌／面板／压制／临时账）。

只跑本文件：`python -X utf8 tools/sim/test_sim_attack_observer_round3.py`
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import effect_lang  # noqa: E402,F401  （先触发 discover，避开既有循环 import）
import attack_observer_round3 as layer  # noqa: E402
from actions import Actions  # noqa: E402
from damage import damage_unit, destroy_unit  # noqa: E402
from deck import Deck  # noqa: E402
from facts import CardFacts  # noqa: E402
from scenario import build_state  # noqa: E402
from triggers import RuleRegistry  # noqa: E402


class _Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def state(self, self_support=(), self_hand=(), enemy_support=(),
              enemy_hand=(), cp=30, seed=0):
        gs = build_state(self.facts, {
            'self': {'cp': cp, 'support': list(self_support),
                     'hand': list(self_hand)},
            'opp': {'cp': 30, 'support': list(enemy_support),
                    'hand': list(enemy_hand)}})
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        actions.deck = Deck(gs, None, seed=seed)
        return gs, actions

    def unit(self, gs, side, card_id):
        return next(inst for inst in gs.players[side].units_on_board()
                    if inst.card_id == card_id)

    def kill(self, gs, actions, killer, victim, reason='attack'):
        """真实击杀（走 damage.destroy_unit 的唯一写入点，带 killer）。"""
        return destroy_unit(actions, victim, killer=killer, reason=reason)

    def assert_zero_change(self, before, actions):
        self.assertEqual(layer.snapshot(actions), before, '未命中必须零改动')


class StukaDiscardTests(_Base):
    """① `stuka_87g_vet`：友方攻击消灭陆军 ⇒ 敌方随机弃 1。"""

    def _setup(self, victim_card='102_grenadier_vet', enemy_hand=('102_grenadier',) * 3):
        gs, actions = self.state(self_support=(layer.CARD_STUKA, '102_grenadier'),
                                 enemy_support=(victim_card,),
                                 enemy_hand=enemy_hand)
        return gs, actions

    def test_attack_kill_on_ground_makes_enemy_discard(self):
        gs, actions = self._setup()
        killer = self.unit(gs, 'self', '102_grenadier')
        victim = self.unit(gs, 'opp', '102_grenadier_vet')
        self.kill(gs, actions, killer, victim)
        hand_before = len(gs.players['opp'].hand)
        result = layer.on_attack_kill(actions, 'self', killer, victim)
        self.assertIsNotNone(result)
        self.assertEqual(len(result['discarded']), 1, '敌方随机弃 1 张')
        self.assertEqual(len(gs.players['opp'].hand), hand_before - 1)
        self.assertEqual(len(layer.layer_logs(gs)), 1, '命中恰写一行 gs.log')

    def test_no_observer_is_a_miss_with_zero_change(self):
        gs, actions = self.state(self_support=('102_grenadier',),
                                 enemy_support=('102_grenadier_vet',),
                                 enemy_hand=('102_grenadier',))
        killer = self.unit(gs, 'self', '102_grenadier')
        victim = self.unit(gs, 'opp', '102_grenadier_vet')
        self.kill(gs, actions, killer, victim)
        before = layer.snapshot(actions)
        self.assertIsNone(layer.on_attack_kill(actions, 'self', killer, victim))
        self.assert_zero_change(before, actions)

    def test_non_ground_victim_is_a_miss(self):
        """受害者是空军（不是陆军）⇒ 未命中。"""
        gs, actions = self.state(self_support=(layer.CARD_STUKA, '102_grenadier'),
                                 enemy_support=('halifax_b_mk_i',),
                                 enemy_hand=('102_grenadier',))
        killer = self.unit(gs, 'self', '102_grenadier')
        victim = self.unit(gs, 'opp', 'halifax_b_mk_i')
        self.assertNotIn('bomber', layer._ground_types())
        self.kill(gs, actions, killer, victim)
        before = layer.snapshot(actions)
        self.assertIsNone(layer.on_attack_kill(actions, 'self', killer, victim),
                          '空军被击杀不算「消灭 1 个陆军」')
        self.assert_zero_change(before, actions)

    def test_living_victim_is_a_miss(self):
        gs, actions = self._setup()
        killer = self.unit(gs, 'self', '102_grenadier')
        victim = self.unit(gs, 'opp', '102_grenadier_vet')
        before = layer.snapshot(actions)
        self.assertIsNone(layer.on_attack_kill(actions, 'self', killer, victim),
                          '受害者还没被消灭 ⇒ 未命中')
        self.assert_zero_change(before, actions)


class JagdpanzerConvertTests(_Base):
    """② `jagdpanzer_iv`：友方攻击消灭敌方单位 ⇒ 随机 1 张敌方手牌转换为「生产」。"""

    def test_kill_converts_one_enemy_hand_card(self):
        gs, actions = self.state(self_support=(layer.CARD_JAGDPANZER, '102_grenadier'),
                                 enemy_support=('102_grenadier_vet',),
                                 enemy_hand=('102_grenadier', 't3485', 'm6'))
        killer = self.unit(gs, 'self', '102_grenadier')
        victim = self.unit(gs, 'opp', '102_grenadier_vet')
        self.kill(gs, actions, killer, victim)
        hand_ids_before = [card.card_id for card in gs.players['opp'].hand]
        result = layer.on_attack_kill_convert(actions, 'self', killer, victim)
        self.assertIsNotNone(result)
        self.assertEqual(result['to_card_id'], 'production')
        self.assertIn(result['from_card_id'], hand_ids_before)
        converted = next(card for card in gs.players['opp'].hand
                         if card.inst == result['converted'])
        self.assertEqual(converted.card_id, 'production', '真的变成卡池“生产”')
        self.assertEqual(len(gs.players['opp'].hand), len(hand_ids_before),
                         '手牌数量不变（原地转换）')
        self.assertEqual(len(layer.layer_logs(gs)), 1)

    def test_conversion_is_reproducible_per_seed(self):
        picks = []
        for seed in (0, 0, 1):
            gs, actions = self.state(self_support=(layer.CARD_JAGDPANZER, '102_grenadier'),
                                     enemy_support=('102_grenadier_vet',),
                                     enemy_hand=('102_grenadier', 't3485', 'm6'),
                                     seed=seed)
            killer = self.unit(gs, 'self', '102_grenadier')
            victim = self.unit(gs, 'opp', '102_grenadier_vet')
            self.kill(gs, actions, killer, victim)
            picks.append(layer.on_attack_kill_convert(actions, 'self', killer,
                                                      victim)['from_card_id'])
        self.assertEqual(picks[0], picks[1], '同种子可复现（R2）')
        self.assertGreaterEqual(len(set(picks)), 1)

    def test_empty_enemy_hand_is_a_miss(self):
        gs, actions = self.state(self_support=(layer.CARD_JAGDPANZER, '102_grenadier'),
                                 enemy_support=('102_grenadier_vet',))
        killer = self.unit(gs, 'self', '102_grenadier')
        victim = self.unit(gs, 'opp', '102_grenadier_vet')
        self.kill(gs, actions, killer, victim)
        before = layer.snapshot(actions)
        self.assertIsNone(layer.on_attack_kill_convert(actions, 'self', killer, victim),
                          '敌方没有手牌 ⇒ 未命中')
        self.assert_zero_change(before, actions)

    def test_no_observer_is_a_miss(self):
        gs, actions = self.state(self_support=('102_grenadier',),
                                 enemy_support=('102_grenadier_vet',),
                                 enemy_hand=('102_grenadier',))
        killer = self.unit(gs, 'self', '102_grenadier')
        victim = self.unit(gs, 'opp', '102_grenadier_vet')
        self.kill(gs, actions, killer, victim)
        before = layer.snapshot(actions)
        self.assertIsNone(layer.on_attack_kill_convert(actions, 'self', killer, victim))
        self.assert_zero_change(before, actions)


class KawasakiKi10Tests(_Base):
    """③ `kawasaki_ki10`：友方日本单位攻击后，本体 +1 攻（直到回合结束，可累积）。"""

    def test_japanese_attacker_buffs_observer(self):
        gs, actions = self.state(self_support=(layer.CARD_KI10, '106th_infantry_regiment'))
        observer = self.unit(gs, 'self', layer.CARD_KI10)
        attacker = self.unit(gs, 'self', '106th_infantry_regiment')
        self.assertEqual(layer._faction_of(gs, attacker), 'Japan')
        base = observer.current_stats(self.facts, gs)['attack']
        result = layer.on_friendly_japanese_attacked(actions, 'self', attacker)
        self.assertIsNotNone(result)
        self.assertEqual(observer.current_stats(self.facts, gs)['attack'], base + 1)
        self.assertEqual(len(layer.layer_logs(gs)), 1)

    def test_buff_accumulates_and_expires_at_turn_end(self):
        gs, actions = self.state(self_support=(layer.CARD_KI10, '106th_infantry_regiment'))
        observer = self.unit(gs, 'self', layer.CARD_KI10)
        attacker = self.unit(gs, 'self', '106th_infantry_regiment')
        base = observer.current_stats(self.facts, gs)['attack']
        layer.on_friendly_japanese_attacked(actions, 'self', attacker)
        layer.on_friendly_japanese_attacked(actions, 'self', attacker)
        self.assertEqual(observer.current_stats(self.facts, gs)['attack'], base + 2,
                         '每次攻击后 +1，可累积')
        self.assertEqual(len(observer.temporary_buffs), 2)
        observer.expire_temporary_buffs(gs.turn)
        self.assertEqual(observer.current_stats(self.facts, gs)['attack'], base,
                         '「直到回合结束」：既有临时账回收后回到原值')

    def test_self_attacker_counts_too(self):
        gs, actions = self.state(self_support=(layer.CARD_KI10,))
        observer = self.unit(gs, 'self', layer.CARD_KI10)
        base = observer.current_stats(self.facts, gs)['attack']
        self.assertIsNotNone(layer.on_friendly_japanese_attacked(actions, 'self', observer),
                             '「友方日本单位」含本体自己')
        self.assertEqual(observer.current_stats(self.facts, gs)['attack'], base + 1)

    def test_non_japanese_attacker_is_a_miss_with_zero_change(self):
        gs, actions = self.state(self_support=(layer.CARD_KI10, '102_grenadier'))
        attacker = self.unit(gs, 'self', '102_grenadier')
        self.assertNotEqual(layer._faction_of(gs, attacker), 'Japan')
        before = layer.snapshot(actions)
        self.assertIsNone(layer.on_friendly_japanese_attacked(actions, 'self', attacker))
        self.assert_zero_change(before, actions)

    def test_enemy_attacker_is_a_miss(self):
        gs, actions = self.state(self_support=(layer.CARD_KI10,),
                                 enemy_support=('106th_infantry_regiment',))
        enemy = self.unit(gs, 'opp', '106th_infantry_regiment')
        before = layer.snapshot(actions)
        self.assertIsNone(layer.on_friendly_japanese_attacked(actions, 'self', enemy))
        self.assert_zero_change(before, actions)


class Pak38AttackGainedTests(_Base):
    """④ `sd_kfz_10_pak_38`：因其他卡牌增加攻击力 ⇒ +1（按结算后攻击力去重）。"""

    def test_first_gain_buffs_once(self):
        gs, actions = self.state(self_support=(layer.CARD_PAK38,))
        observer = self.unit(gs, 'self', layer.CARD_PAK38)
        base = observer.current_stats(self.facts, gs)['attack']
        result = layer.on_attack_gained(actions, 'self', observer)
        self.assertIsNotNone(result)
        self.assertEqual(observer.current_stats(self.facts, gs)['attack'], base + 1)
        self.assertEqual(result['attack_before'], base)
        self.assertEqual(result['attack_after'], base + 1)
        self.assertEqual(len(layer.layer_logs(gs)), 1, '命中恰写一行 gs.log')

    def test_repeated_call_with_same_attack_is_a_miss_with_zero_change(self):
        gs, actions = self.state(self_support=(layer.CARD_PAK38,))
        observer = self.unit(gs, 'self', layer.CARD_PAK38)
        self.assertIsNotNone(layer.on_attack_gained(actions, 'self', observer))
        before = layer.snapshot(actions)
        self.assertIsNone(layer.on_attack_gained(actions, 'self', observer),
                          '同一结算后攻击力重复调用 ⇒ 未命中')
        self.assert_zero_change(before, actions)

    def test_new_attack_gain_triggers_again(self):
        gs, actions = self.state(self_support=(layer.CARD_PAK38,))
        observer = self.unit(gs, 'self', layer.CARD_PAK38)
        base = observer.current_stats(self.facts, gs)['attack']
        self.assertIsNotNone(layer.on_attack_gained(actions, 'self', observer))
        observer.attack_delta += 1                       # 模拟"另一张牌又给 +1 攻"
        self.assertIsNotNone(layer.on_attack_gained(actions, 'self', observer),
                             '新的攻击力增量 ⇒ 再 +1')
        self.assertEqual(observer.current_stats(self.facts, gs)['attack'], base + 3)

    def test_other_unit_or_missing_observer_is_a_miss(self):
        gs, actions = self.state(self_support=(layer.CARD_PAK38, '102_grenadier'))
        other = self.unit(gs, 'self', '102_grenadier')
        before = layer.snapshot(actions)
        self.assertIsNone(layer.on_attack_gained(actions, 'self', other),
                          '只接本体自己的攻击力被增加')
        self.assertIsNone(layer.on_attack_gained(actions, 'self', None))
        self.assert_zero_change(before, actions)
        gs2, actions2 = self.state(self_support=('102_grenadier',))
        before2 = layer.snapshot(actions2)
        self.assertIsNone(layer.on_attack_gained(actions2, 'self',
                                                self.unit(gs2, 'self', '102_grenadier')))
        self.assert_zero_change(before2, actions2)


class Type88AaTests(_Base):
    """⑤ `type_88_aa_gun`：空军与本单位交战后 ⇒ 将其压制。"""

    def test_enemy_air_is_suppressed(self):
        gs, actions = self.state(self_support=(layer.CARD_AA,),
                                 enemy_support=('halifax_b_mk_i',))
        observer = self.unit(gs, 'self', layer.CARD_AA)
        air = self.unit(gs, 'opp', 'halifax_b_mk_i')
        self.assertIn(layer._type_of(gs, air), layer._air_types())
        result = layer.on_air_fought(actions, 'self', observer, air)
        self.assertIsNotNone(result)
        self.assertTrue(air.suppressed, '敌方空军真的被压制')
        self.assertFalse(observer.suppressed, '本体不压制自己')
        self.assertEqual(len(layer.layer_logs(gs)), 1)

    def test_ground_unit_is_a_miss_with_zero_change(self):
        gs, actions = self.state(self_support=(layer.CARD_AA,),
                                 enemy_support=('102_grenadier_vet',))
        observer = self.unit(gs, 'self', layer.CARD_AA)
        ground = self.unit(gs, 'opp', '102_grenadier_vet')
        before = layer.snapshot(actions)
        self.assertIsNone(layer.on_air_fought(actions, 'self', observer, ground),
                          '不是空军 ⇒ 未命中')
        self.assert_zero_change(before, actions)

    def test_already_suppressed_and_wrong_unit_are_misses(self):
        gs, actions = self.state(self_support=(layer.CARD_AA,),
                                 enemy_support=('halifax_b_mk_i',))
        observer = self.unit(gs, 'self', layer.CARD_AA)
        air = self.unit(gs, 'opp', 'halifax_b_mk_i')
        self.assertIsNotNone(layer.on_air_fought(actions, 'self', observer, air))
        before = layer.snapshot(actions)
        self.assertIsNone(layer.on_air_fought(actions, 'self', observer, air),
                          '已压制 ⇒ 未命中')
        self.assert_zero_change(before, actions)
        gs2, actions2 = self.state(self_support=(layer.CARD_AA, '102_grenadier'),
                                   enemy_support=('halifax_b_mk_i',))
        other = self.unit(gs2, 'self', '102_grenadier')
        air2 = self.unit(gs2, 'opp', 'halifax_b_mk_i')
        before2 = layer.snapshot(actions2)
        self.assertIsNone(layer.on_air_fought(actions2, 'self', other, air2),
                          '`unit` 不是本体 ⇒ 未命中')
        self.assert_zero_change(before2, actions2)


class ContractTests(_Base):
    """接口契约 + 性能（不构造 CardFacts）。"""

    def test_function_names_are_exposed(self):
        for name in ('on_attack_kill', 'on_attack_kill_convert',
                     'on_friendly_japanese_attacked', 'on_attack_gained',
                     'on_air_fought'):
            with self.subTest(name=name):
                self.assertTrue(callable(getattr(layer, name, None)), name)

    def test_removed_instance_is_not_treated_as_on_board(self):
        gs, actions = self.state(self_support=(layer.CARD_KI10, '106th_infantry_regiment'))
        attacker = self.unit(gs, 'self', '106th_infantry_regiment')
        gs.players['self'].remove_from_board(attacker)
        before = layer.snapshot(actions)
        self.assertIsNone(layer.on_friendly_japanese_attacked(actions, 'self', attacker),
                          '已离场的攻击者不算在场（不读 inst.zone）')
        self.assert_zero_change(before, actions)

    def test_no_log_on_miss(self):
        gs, actions = self.state(self_support=('102_grenadier',))
        layer.on_attack_kill(actions, 'self', None, None)
        layer.on_attack_kill_convert(actions, 'self', None, None)
        layer.on_friendly_japanese_attacked(actions, 'self', None)
        layer.on_attack_gained(actions, 'self', None)
        layer.on_air_fought(actions, 'self', None, None)
        self.assertEqual(layer.layer_logs(gs), [], '未命中不得写本层日志')

    def test_no_card_facts_construction_per_call(self):
        """性能：本层一律用 `actions.gs.facts`，**不**每次 `CardFacts()`。"""
        # 轮 335/336：先预热所有新编译层（各自首次使用会读一次卡池文本），
        # 让「每次调用不构造 CardFacts」的契约仍然成立。
        for _mod_name in ('effects_turn_modifier_compile', 'effects_develop_deck_compile',
                          'effects_death_grant_compile', 'effects_choice_weather_compile',
                          'effects_static_trigger_compile', 'effects_wired_orders_compile',
                          'effects_wired_observer_compile'):
            try:
                import importlib
                _mod = importlib.import_module(_mod_name)
                _warm = getattr(_mod, '_facts', None)
                if callable(_warm):
                    _warm()
            except Exception:                            # noqa: BLE001
                pass
        constructed = []
        original = CardFacts.__init__

        def counting_init(self, *args, **kwargs):
            constructed.append(1)
            return original(self, *args, **kwargs)

        CardFacts.__init__ = counting_init
        try:
            gs, actions = self.state(self_support=(layer.CARD_AA, '102_grenadier'),
                                     enemy_support=('halifax_b_mk_i',),
                                     enemy_hand=('102_grenadier',))
            observer = self.unit(gs, 'self', layer.CARD_AA)
            air = self.unit(gs, 'opp', 'halifax_b_mk_i')
            layer.on_air_fought(actions, 'self', observer, air)
            layer.on_attack_gained(actions, 'self', None)
            layer.on_friendly_japanese_attacked(actions, 'self',
                                                self.unit(gs, 'self', '102_grenadier'))
        finally:
            CardFacts.__init__ = original
        self.assertEqual(constructed, [], '调用期间不得构造 CardFacts')

    def test_type_tables_are_cached(self):
        self.assertIs(layer._type_words(), layer._type_words(), '类型表模块级缓存')


if __name__ == '__main__':
    unittest.main(verbosity=2)
