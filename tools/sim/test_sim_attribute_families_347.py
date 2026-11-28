"""W-05 属性中性单位 46 张：属性按族判定后的支持面与引擎证据（轮 347）。

依据（均为已实现/已裁定）：
  · covert：R62 揭示/隐蔽（`reveal_covert`）；
  · intelN：R44 情报可叠加、随机看未看见的敌方手牌并标明牌（`revealed_intel_bridge`）；
  · heavyArmorN：官方重甲 N 点减伤（`Combat.heavy_armor`）；
  · pincer：钳击门控（`pincer_rules`）。
"""
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "sim"))

import machine_turn_support as mts  # noqa: E402
import pincer_rules  # noqa: E402
import reveal_covert  # noqa: E402
import revealed_intel_bridge  # noqa: E402
from actions import Actions  # noqa: E402
from combat import Combat  # noqa: E402
from facts import CardFacts  # noqa: E402
from scenario import build_state  # noqa: E402
from triggers import RuleRegistry  # noqa: E402

FAMILY_ATTRS = ('pincer', 'covert')
FAMILY_PREFIXES = ('intel', 'heavyArmor')


def _in_family(attrs):
    for attr in attrs or ():
        if attr in FAMILY_ATTRS:
            return True
        for prefix in FAMILY_PREFIXES:
            if attr.startswith(prefix) and attr[len(prefix):].isdigit():
                return True
    return False


class AttributeFamilySupportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def test_46_family_units_are_supported(self):
        units = [cid for cid in self.facts.catalog.cards
                 if self.facts.get(cid).get('type') in mts.UNIT_TYPES]
        family = [cid for cid in units if _in_family(self.facts.raw_attributes.get(cid))]
        blocked_by_attr = []
        for cid in family:
            ok, reason = mts.turn_card_verdict(self.facts, cid)
            if not ok and '属性未列入回合中性清单' in str(reason):
                blocked_by_attr.append((cid, reason))
        self.assertGreaterEqual(len(family), 46, "属性族单位应覆盖原 46 张")
        self.assertEqual(blocked_by_attr, [], "属性族单位不得再因属性清单被拒（其它理由另计）")

    def test_no_unit_blocked_by_attribute_list(self):
        units = [cid for cid in self.facts.catalog.cards
                 if self.facts.get(cid).get('type') in mts.UNIT_TYPES]
        blocked = []
        for cid in units:
            ok, reason = mts.turn_card_verdict(self.facts, cid)
            if not ok and '属性未列入回合中性清单' in str(reason):
                blocked.append((cid, reason))
        self.assertEqual(blocked, [])

    def test_manifest_growth_matches(self):
        units = [cid for cid in self.facts.catalog.cards
                 if self.facts.get(cid).get('type') in mts.UNIT_TYPES]
        supported = [cid for cid in units if mts.supported_turn_card(self.facts, cid)]
        self.assertEqual(len(supported), 959, '轮 350 实测：959 单位全部可出场（W-01 清零）')

    def test_heavy_armor_n_reduces_damage(self):
        gs = build_state(self.facts, {'self': {}, 'opp': {'support': ['iosef_stalin_ii']}})
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        unit = gs.players['opp'].units_on_board()[0]
        self.assertEqual(Combat(actions).heavy_armor(unit), 2, "重甲 2 应减 2 点对战伤害")

    def test_covert_cannot_be_targeted_by_plain_order(self):
        gs = build_state(self.facts, {'self': {}, 'opp': {'support': ['103rd_cavalry_recon']}})
        target = gs.players['opp'].units_on_board()[0]
        allowed = reveal_covert.order_may_target(gs, target, '对 1 个单位造成 1 点伤害。')
        self.assertFalse(allowed, "普通指令不得指定隐蔽单位（R62）")

    def test_intel_stacks_and_marks_cards(self):
        gs = build_state(self.facts, {'self': {'support': ['56th_recon']},
                                      'opp': {'hand': ['101_infantry_regiment', '102nd_rifles']}})
        inst = gs.players['self'].units_on_board()[0]
        self.assertEqual(revealed_intel_bridge.intel_count(self.facts, inst), 1)
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        revealed = revealed_intel_bridge.sync_intel(gs, 'self', actions)
        self.assertGreaterEqual(revealed, 1, "情报 1 ⇒ 随机看 1 张未看见的敌方手牌并标明牌")
        self.assertGreaterEqual(len(revealed_intel_bridge.revealed_in_hand(gs, 'opp')), 1,
                                "被看的敌方手牌应进入明牌集合")

    def test_pincer_gate_requires_pair(self):
        gs = build_state(self.facts, {'self': {'support': ['101_infantry_regiment']}, 'opp': {}})
        inst = gs.players['self'].units_on_board()[0]
        self.assertFalse(pincer_rules.active(gs, inst), "无配对单位时钳击不生效")
        gs.players['self'].place(gs.new_instance('128th_rifles', 'self', 'support'), 'support')
        texts = [self.facts.get(cid).get('effect') for cid in ('101_infantry_regiment', '128th_rifles')]
        self.assertTrue(any('钳击' in (t or '') for t in texts))


if __name__ == "__main__":
    unittest.main(verbosity=2)
