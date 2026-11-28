"""轮 223 守卫：内置限制族（无法攻击敌方总部／无法被敌方指令指向）。"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts, FRONTLINE
from scenario import build_state
from combat import Combat

HQ_LOCKED = '28cm_coastal_howitzer'
ORDER_IMMUNE = 'tiger_ie'
FILLER = '101_infantry_regiment'


class Batch223Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.damage_order = None
        for cid in sorted(cls.facts.catalog.cards):
            row = cls.facts.get(cid)
            if row.get('type') == 'order' and (row.get('effect') or '').strip() == '对 1 个单位造成 2 点伤害。':
                cls.damage_order = cid
                break

    def _setup(self, hand=(), support_self=(), support_opp=()):
        gs = build_state(self.facts, {'self': {'cp': 40, 'slots': 8, 'deck': ['102nd_rifles'] * 12,
                                               'hand': list(hand), 'support': list(support_self)},
                                      'opp': {'cp': 40, 'slots': 8, 'deck': ['102nd_rifles'] * 12,
                                              'support': list(support_opp)}})
        gs.active = 'self'
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def test_cannot_attack_hq_blocks_face_attack(self):
        gs, actions = self._setup(support_self=[HQ_LOCKED])
        unit = next(u for u in gs.players['self'].units_on_board() if u.card_id == HQ_LOCKED)
        unit.zone = FRONTLINE
        gs.players['self'].frontline[0] = gs.players['self'].support.pop(0)
        unit.deployed_turn = -1
        blocked = Combat(actions).attack('self', unit, face=True)
        self.assertFalse(blocked.get('ok'), blocked)
        self.assertIn('无法攻击敌方总部', str(blocked.get('reason')))
        # 反例：打单位不被这条限制拦截
        enemy = gs.new_instance(FILLER, 'opp', 'support')
        gs.players['opp'].support.append(enemy)
        allowed = Combat(actions).attack('self', unit, target=enemy)
        self.assertTrue(allowed.get('ok'), allowed)

    def test_order_cannot_target_hidden_restriction_unit(self):
        self.assertTrue(self.damage_order, '需要一个"对 1 个单位造成 2 点伤害"的指令卡')
        gs, actions = self._setup(hand=[self.damage_order], support_opp=[ORDER_IMMUNE])
        target = next(u for u in gs.players['opp'].units_on_board() if u.card_id == ORDER_IMMUNE)
        card = gs.players['self'].hand[0]
        result = actions.play_order('self', card, target=target)
        self.assertFalse(result.get('ok'), result)
        self.assertIn('无法被', str(result.get('reason')) + str(result.get('blocked_by')))


if __name__ == '__main__':
    unittest.main(verbosity=2)
