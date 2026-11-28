"""所有者裁定 R41/R42 后的第一批（goal 轮 159）。

**R41**：被动触发不会有"需要玩家选靶"的效果；选靶只在**使用时**（指令打出/单位部署）。
**R42**：「奋战」＝`fury`（已写入 `keywords.KEYWORD_NAMES`）。

三张卡的真实状态：
  · `breakout`「使 1 个老兵单位获得奋战和冲击。」——**编译绑定**到 `grant_veteran_fury_shock`
    （授予词条不是"获得：「…」"引号能力形 ⇒ 不被 `strip_granted_abilities` 剥离）；
  · `firewall`「使 1 个单位获得：“无法攻击敌方总部”。」／`no_retreat`「…：“无法撤退或被抑制。”」
    ——属**授予通道**：`compile_effect` 会先剥离「获得：“…”」⇒ 编译尺**结构性不可匹配**；
    但运行时由 `play_order` 的 `grant_restriction` 通道**已经生效**（本测试固定该行为）。
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state
from effect_lang import compile_effect
from keywords import has_word
import card_word_filters
import effects_restriction_conjunction as restrictions

VETERAN = '102_grenadier_vet'
PLAIN = '101_infantry_regiment'


class GrantBatchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _setup(self, hand):
        gs = build_state(self.facts, {'self': {'cp': 30, 'slots': 12,
                                               'deck': ['102nd_rifles'] * 6,
                                               'hand': list(hand),
                                               'support': [VETERAN, PLAIN]},
                                      'opp': {'cp': 30, 'slots': 12,
                                              'deck': ['102nd_rifles'] * 6}})
        gs.active = 'self'
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def _unit(self, gs, card_id):
        return next(i for i in gs.players['self'].units_on_board() if i.card_id == card_id)

    # ① breakout：编译绑定 + 老兵判定 + 授予两词条
    def test_breakout_binds_and_grants_fury_and_shock(self):
        text = (self.facts.get('breakout').get('effect') or '').strip()
        compiled = compile_effect(text, 'order')
        self.assertIsNotNone(compiled)
        self.assertEqual(compiled['name'], 'grant_veteran_fury_shock')

        gs, actions = self._setup(['breakout'])
        veteran = self._unit(gs, VETERAN)
        self.assertTrue(card_word_filters.matches_word(gs.facts, veteran, '老兵'))
        order = next(i for i in gs.players['self'].hand if i.card_id == 'breakout')
        result = actions.play_order('self', order, target=veteran)
        actions.drain_events()
        self.assertTrue(result['ok'], result)
        self.assertIn('fury', result['granted'])
        self.assertIn('shock', result['granted'])
        self.assertTrue(has_word(gs.facts, veteran, '奋战'), '奋战＝fury（R42）')
        self.assertTrue(has_word(gs.facts, veteran, '冲击'))

    def test_breakout_refuses_non_veteran_target(self):
        gs, actions = self._setup(['breakout'])
        plain = self._unit(gs, PLAIN)
        order = next(i for i in gs.players['self'].hand if i.card_id == 'breakout')
        result = actions.play_order('self', order, target=plain)
        actions.drain_events()
        self.assertFalse(result.get('ok'), result)
        self.assertIn('老兵', result.get('reason', ''))
        self.assertFalse(has_word(gs.facts, plain, '奋战'), '拒绝路径零状态改动')

    # ② firewall / no_retreat：编译尺不匹配（结构性），但运行时授予生效
    def test_grant_channel_cards_are_unmatched_but_wired(self):
        for card_id, flags in (('firewall', ('无法攻击敌方总部',)),
                               ('no_retreat', ('无法撤退', '无法被抑制'))):
            with self.subTest(card=card_id):
                text = (self.facts.get(card_id).get('effect') or '').strip()
                self.assertIsNone(compile_effect(text, 'order'),
                                  '授予通道牌文被 strip_granted_abilities 剥离 ⇒ 编译尺结构性不匹配')
                gs, actions = self._setup([card_id])
                target = self._unit(gs, PLAIN)
                order = next(i for i in gs.players['self'].hand if i.card_id == card_id)
                result = actions.play_order('self', order, target=target)
                actions.drain_events()
                self.assertTrue(result['ok'], result)
                for flag in flags:
                    self.assertTrue(restrictions.has_restriction(gs, target, flag),
                                    '运行时授予应生效：%s' % flag)

    def test_same_seed_replay_is_identical(self):
        snaps = []
        for _ in range(2):
            gs, actions = self._setup(['breakout'])
            veteran = self._unit(gs, VETERAN)
            order = next(i for i in gs.players['self'].hand if i.card_id == 'breakout')
            result = actions.play_order('self', order, target=veteran)
            actions.drain_events()
            snaps.append((result.get('ok'), tuple(sorted(result.get('granted') or ()))))
        self.assertEqual(snaps[0], snaps[1])


if __name__ == '__main__':
    unittest.main(verbosity=2)
