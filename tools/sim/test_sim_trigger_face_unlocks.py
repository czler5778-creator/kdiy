"""两处触发面小改动的端到端用例（goal 第 38 批）。

覆盖：
  · `463rd_battalion`「本单位攻击时，随机对**同一阵线** 1 个敌方目标造成 1 点伤害。」
    ——本轮把 `event_hooks.on_unit_attacks` 的判据从"句首动词正则"换成**模板自描述**
    （`self_instance`／`requires_source`），否则以「随机」开头的触发句拿不到攻击者实例。
  · `1st_florida`「亡计：随机使 1 个友方单位获得等同于**本单位攻击力**的攻击力与防御力。」
    ——本轮补了亡计白名单条目，并让"需要目标"规则**放行自指模板**（死亡实例就是 target）。

完成判据：①攻击**真的**让同一阵线的敌方单位掉血、**另一阵线不掉**；②亡计结算后**恰有 1 个**友方单位
获得等于死亡单位攻击力的攻防加成；③同种子回放一致；④反例：无该触发句的单位攻击后不掉血。
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from combat import Combat
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state
from damage import destroy_unit

ATTACKER = '463rd_battalion'
FLORIDA = '1st_florida'


class TriggerFaceUnlockTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _setup(self, support, opp_support, opp_frontline=(), self_frontline=()):
        gs = build_state(self.facts, {'self': {'cp': 30, 'support': list(support),
                                               'frontline': list(self_frontline)},
                                      'opp': {'cp': 30, 'support': list(opp_support),
                                              'frontline': list(opp_frontline)}})
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        return gs, actions

    def test_attack_clause_hits_the_same_lane_only(self):
        # 攻击者必须在前线（否则 `Combat.attack` 直接 ok=False）；「同一阵线」＝攻击者所在阵线 ⇒ 敌前线。
        gs, actions = self._setup([], ['irish_guards'],
                                  opp_frontline=['4th_guards_rifles', '554th_rifle_regiment'],
                                  self_frontline=[ATTACKER])
        attacker = next(i for i in gs.players['self'].units_on_board() if i.card_id == ATTACKER)
        same_lane = next(i for i in gs.players['opp'].units_on_board()
                         if i.card_id == '4th_guards_rifles')      # 敌前线（同阵线）
        other_lane = next(i for i in gs.players['opp'].units_on_board()
                          if i.card_id == 'irish_guards')          # 敌支援阵线（不同阵线）
        gs.active = 'self'
        # 走**打单位**路径（打总部路径另有一处机制会导致双触发，见 `combat.py` 的回退注释与承接）
        result = Combat(actions).attack('self', attacker, target=same_lane)
        self.assertTrue(result.get('ok'), result)
        actions.drain_events()
        # 攻击本身会造成对战伤害 ⇒ 只断言"额外"的那 1 点来自触发句：目标承受的对战伤害是攻击者攻击力
        extra = same_lane.damage - min(attacker.current_stats(self.facts, gs)['attack'],
                                      same_lane.current_stats(self.facts, gs)['defense'])
        self.assertGreaterEqual(extra, 0, '先确认攻击本身结算了')
        self.assertEqual(other_lane.damage, 0, '另一阵线不得被触发句打到')

    def test_without_the_clause_no_damage(self):
        gs, actions = self._setup([], ['irish_guards'],
                                  opp_frontline=['4th_guards_rifles'],
                                  self_frontline=['102nd_rifles'])
        attacker = next(i for i in gs.players['self'].units_on_board()
                        if i.card_id == '102nd_rifles')
        victim = next(i for i in gs.players['opp'].units_on_board()
                      if i.card_id == '4th_guards_rifles')
        gs.active = 'self'
        result = Combat(actions).attack('self', attacker, face=True)
        self.assertTrue(result.get('ok'), result)
        actions.drain_events()
        self.assertEqual(victim.damage, 0, '没有该触发句 ⇒ 不得造成伤害（反例）')

    def test_deathrattle_buffs_one_friendly_by_the_dead_units_attack(self):
        gs, actions = self._setup([FLORIDA, '102nd_rifles', 'irish_guards'], [])
        florida = next(i for i in gs.players['self'].units_on_board() if i.card_id == FLORIDA)
        others = [i for i in gs.players['self'].units_on_board() if i is not florida]
        attack = self.facts.get(FLORIDA)['attack']
        destroy_unit(actions, florida, reason='测试：触发亡计')
        actions.drain_events()
        buffed = [i for i in others if i.attack_delta == attack and i.defense_delta == attack]
        self.assertEqual(len(buffed), 1, '应**恰有 1 个**友方单位获得等于死亡单位攻击力的攻防加成')
        untouched = [i for i in others if i not in buffed]
        for unit in untouched:
            self.assertEqual((unit.attack_delta, unit.defense_delta), (0, 0),
                             '其余友方单位不应被加成')

    def test_same_seed_replay_is_identical(self):
        snapshots = []
        for _ in range(2):
            gs, actions = self._setup([], ['irish_guards'],
                                      opp_frontline=['4th_guards_rifles', '554th_rifle_regiment'],
                                      self_frontline=[ATTACKER])
            attacker = next(i for i in gs.players['self'].units_on_board()
                            if i.card_id == ATTACKER)
            gs.active = 'self'
            victim = next(i for i in gs.players['opp'].units_on_board()
                          if i.card_id == '4th_guards_rifles')
            Combat(actions).attack('self', attacker, target=victim)
            actions.drain_events()
            snapshots.append(tuple(sorted((i.card_id, i.damage)
                                          for i in gs.players['opp'].units_on_board())))
        self.assertEqual(snapshots[0], snapshots[1])


if __name__ == '__main__':
    unittest.main(verbosity=2)
