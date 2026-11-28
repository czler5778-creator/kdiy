"""常驻限制的**消费者**正反用例（ITEM-0091，goal 第 26 批）。

背景（族批探针上报的三处"只编译不消费"）：
  · 「无法撤退」／「无法被抑制」：并列禁制层的标志并非每条执行路径都会写入 ⇒ 只查标志会**静默失效**；
  · 「无法攻击敌方总部」：授予通道（`protect_flags`）已接，但**牌文常驻**（`28cm_coastal_howitzer`）没写标志；
  · 「无法被敌方指令指向」：`cannot_be_targeted_by_order` 此前**只编译无人读**。
修法统一为 `effects_restriction_conjunction.has_restriction`（标志 ∪ 牌文，含并列续写形），
消费者＝`Actions.retreat`／`effect_lang` 抑制执行／`facts.Instance.pin`／`Combat.attack`／`Actions.play_order`。

证明：四类限制各一条正例（真的被挡）＋一条反例（普通单位不受影响；且"被授予以外"的卡不被误挡）。
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from combat import Combat
from triggers import RuleRegistry
from effect_lang import compile_effect
from facts import CardFacts
from scenario import build_state

import effects_restriction_conjunction as restrictions


class RestrictionConsumerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _setup(self, spec):
        gs = build_state(self.facts, spec)
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def test_retreat_is_blocked_by_the_standing_text(self):
        gs, actions = self._setup({'self': {'cp': 30, 'support': ['10th_guards_regiment']},
                                   'opp': {'cp': 30}})
        guarded = gs.players['self'].units_on_board()[0]
        self.assertEqual(guarded.protect_flags, set(),
                         '夹具前提：部署后标志为空（这正是此前静默失效的原因）')
        self.assertTrue(restrictions.has_restriction(gs, guarded, '无法撤退'))
        result = actions.retreat('self', guarded)
        self.assertFalse(result['ok'], result)
        self.assertEqual(result['reason'], '无法撤退')

    def test_inhibit_is_blocked_by_the_standing_text(self):
        gs, actions = self._setup({'self': {'cp': 30, 'support': ['10th_guards_regiment']},
                                   'opp': {'cp': 30}})
        guarded = gs.players['self'].units_on_board()[0]
        self.assertTrue(restrictions.has_restriction(gs, guarded, '无法被抑制'))
        plan = compile_effect('抑制 1 个单位。')
        result = plan['run'](actions, 'self', target=guarded)
        self.assertFalse(result['ok'], result)
        self.assertIn('无法被抑制', result['reason'])
        self.assertFalse(guarded.inhibited)

    def test_normal_unit_is_unaffected_by_the_union_check(self):
        gs, actions = self._setup({'self': {'cp': 30, 'support': ['102nd_rifles']},
                                   'opp': {'cp': 30}})
        unit = gs.players['self'].units_on_board()[0]
        self.assertFalse(restrictions.has_restriction(gs, unit, '无法撤退'))
        self.assertTrue(actions.retreat('self', unit)['ok'], '普通单位仍可撤退')
        gs2, actions2 = self._setup({'self': {'cp': 30, 'support': ['102nd_rifles']},
                                     'opp': {'cp': 30}})
        other = gs2.players['self'].units_on_board()[0]
        result = compile_effect('抑制 1 个单位。')['run'](actions2, 'self', target=other)
        self.assertTrue(result['ok'], result)
        self.assertTrue(other.inhibited)

    def test_cannot_attack_hq_is_blocked_by_the_standing_text(self):
        gs, actions = self._setup({'self': {'cp': 30, 'frontline': ['28cm_coastal_howitzer']},
                                   'opp': {'cp': 30}})
        unit = gs.players['self'].units_on_board()[0]
        self.assertEqual(unit.protect_flags, set(), '夹具前提：无授予标志（纯牌文常驻）')
        result = Combat(actions).attack('self', unit, face=True)
        self.assertFalse(result['ok'], result)
        self.assertIn('无法攻击敌方总部', result['reason'])

    def test_cannot_be_targeted_by_order_blocks_the_order(self):
        gs, actions = self._setup({'self': {'cp': 30, 'hand': ['dive_bombing']},
                                   'opp': {'cp': 30, 'support': ['141_gebirgsjger']}})
        target = gs.players['opp'].units_on_board()[0]
        self.assertEqual(self.facts.get('141_gebirgsjger')['effect'].strip(),
                         '无法被敌方指令指向。')
        card = gs.players['self'].hand[0]
        result = actions.play_order('self', card, target=target)
        self.assertFalse(result['ok'], result)
        self.assertEqual(result.get('blocked_by'), 'cannot_be_targeted_by_order')
        self.assertEqual(target.damage, 0, '拒绝路径零改动')

    def test_ordinary_target_accepts_the_order(self):
        gs, actions = self._setup({'self': {'cp': 30, 'hand': ['dive_bombing']},
                                   'opp': {'cp': 30, 'support': ['102nd_rifles']}})
        target = gs.players['opp'].units_on_board()[0]
        card = gs.players['self'].hand[0]
        result = actions.play_order('self', card, target=target)
        self.assertTrue(result['ok'], result)
        self.assertEqual(target.damage, 1, '普通目标照常受伤')


if __name__ == '__main__':
    unittest.main(verbosity=2)
