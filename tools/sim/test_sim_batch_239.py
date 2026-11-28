"""轮 239 守卫：R44 收缴（关键词顺带授予 + 击杀 1/1 复制）与 R42「奋战」＝fury。

路线：既有模板（`attack_delta`／`self_buff`／`grant_keyword`）在 run 里**顺带授予**文本词条；
收缴触发＝`event_hooks.on_seize`（combat 击杀点调用），与击杀/攻击从句文本无关。
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import effect_lang
from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts, FRONTLINE
from scenario import build_state
from combat import Combat

ENTRENCHED = 'entrenched'      # 使 1 个友方守护单位获得 +3 攻击力、奋战和收缴
RETRIBUTION = 'retribution_d'  # 使 1 个友方单位获得 +2+2 和闪击
FROZEN = 'frozen_assets'       # 将 1 个「游击队员」加入…使其具有闪击和收缴
WEAK = '102nd_rifles'


class Batch239Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.guard = None
        for cid in sorted(cls.facts.catalog.cards):
            row = cls.facts.get(cid)
            attrs = row.get('attributes') or []
            # 轮 300（R62）：隐蔽单位不能被指令指定 ⇒ 本测试改用**非隐蔽**守护单位。
            if row.get('type') in ('infantry', 'tank', 'artillery') and 'guard' in attrs \
                    and 'covert' not in attrs:
                cls.guard = cid
                break

    def _setup(self, hand, support, opp_units=(WEAK,)):
        gs = build_state(self.facts, {'self': {'cp': 40, 'slots': 8, 'deck': ['102nd_rifles'] * 12,
                                               'hand': list(hand), 'support': list(support)},
                                      'opp': {'cp': 40, 'slots': 8, 'deck': ['102nd_rifles'] * 12,
                                              'support': list(opp_units)}})
        gs.active = 'self'
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def test_entrenched_grants_fury_and_seize_then_reap(self):
        self.assertTrue(self.guard, '卡池需有守护单位')
        gs, actions = self._setup([ENTRENCHED], [self.guard])
        unit = gs.players['self'].units_on_board()[0]
        before = unit.current_stats(gs.facts, gs)['attack']
        card = gs.players['self'].hand[0]
        played = actions.play_order('self', card, target=unit)
        self.assertTrue(played.get('ok'), played)
        self.assertEqual(unit.current_stats(gs.facts, gs)['attack'], before + 3, '+3 攻击力')
        flags = getattr(unit, 'granted_keywords', set()) or set()
        self.assertIn('fury', flags, '「奋战」按 R42 ＝ fury')
        self.assertIn('seize', flags, '「收缴」按 R44 ＝ seize')

        gs.players['self'].support.remove(unit)
        gs.players['self'].frontline[0] = unit
        unit.zone = FRONTLINE
        unit.deployed_turn = -1
        victim = gs.players['opp'].units_on_board()[0]
        hand_before = len(gs.players['self'].hand)
        result = Combat(actions).attack('self', unit, target=victim)
        self.assertTrue(result.get('ok'), result)
        self.assertEqual(victim.zone, 'discard', '目标应被消灭')
        self.assertEqual(len(gs.players['self'].hand), hand_before + 1, 'R44：手牌 +1 张 1/1 复制')
        copy = gs.players['self'].hand[-1]
        printed = gs.facts.get(copy.card_id)
        self.assertEqual(copy.card_id, victim.card_id)
        self.assertEqual(int(printed['attack']) + copy.attack_delta, 1, '复制为 1 攻击')
        self.assertEqual(int(printed['defense']) + copy.defense_delta, 1, '复制为 1 防御')
        self.assertLessEqual(int(printed['cost']) + copy.cost_delta, 3, '至多花费 3 点')
        self.assertIn(copy.inst, getattr(gs, 'seized_copies', []))

    def test_retribution_grants_buff_and_blitz_only(self):
        gs, actions = self._setup([RETRIBUTION], [WEAK])
        unit = gs.players['self'].units_on_board()[0]
        before = unit.current_stats(gs.facts, gs)
        card = gs.players['self'].hand[0]
        played = actions.play_order('self', card, target=unit)
        self.assertTrue(played.get('ok'), played)
        after = unit.current_stats(gs.facts, gs)
        self.assertEqual((after['attack'], after['defense']),
                         (before['attack'] + 2, before['defense'] + 2), '+2+2')
        flags = getattr(unit, 'granted_keywords', set()) or set()
        self.assertIn('blitz', flags)
        self.assertNotIn('seize', flags, '反例：文本无「收缴」⇒ 不授予 seize')

    def test_grant_keyword_multi(self):
        compiled = effect_lang.compile_effect((self.facts.get(FROZEN).get('effect') or '').strip(),
                                              self.facts.get(FROZEN).get('type'))
        self.assertIsNotNone(compiled, FROZEN)
        self.assertEqual(compiled['name'], 'grant_keyword')
        self.assertEqual(sorted(compiled.get('keywords') or []), ['blitz', 'seize'],
                         '「使其具有闪击和收缴」⇒ 两枚词条都授予')


if __name__ == '__main__':
    unittest.main(verbosity=2)
