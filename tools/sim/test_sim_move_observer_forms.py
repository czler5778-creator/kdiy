"""观察者形态（goal 轮 71）：「**其他友方／敌方单位**移至前线时，…」。

族产物（`frontline-move-family.json`）里 12 张观察者形态；本轮接入 5 张"从句可独立执行"的单位观察者：
  · `37mm_bofors_gun`：敌方单位移至前线 ⇒ 对**该移动者**造成 1 点伤害；
  · `74th_silesian_regiment`：敌方单位移至前线 ⇒ **压制该移动者**；
  · `109th_combat_engineers`：**其他**友方单位移至前线 ⇒ 使其 +1 攻击力（自身移动不触发）；
  · `36_kradschtzen`：**友方德国**单位移至前线 ⇒ 使其 +1 攻击力（非德国友方不触发）；
  · `35th_infantry_regiment`：敌方单位移至前线 ⇒ 使**所有友方单位** +1+1（不需要目标）。
其余 7 张（3 张反制牌、1 张授予文本、`duck` 带条件、`pzl_p_7` 从句不编译、观察者形态的条件变体）本轮不接，记承接。
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts, SUPPORT, FRONTLINE
from scenario import build_state
import move_observer


class ObserverFormTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _setup(self, self_support, opp_support):
        gs = build_state(self.facts, {'self': {'cp': 30, 'slots': 6, 'deck': ['102nd_rifles'] * 5,
                                               'support': list(self_support)},
                                      'opp': {'cp': 30, 'slots': 6,
                                              'support': list(opp_support),
                                              'deck': ['102nd_rifles'] * 5}})
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def test_clause_extraction_for_observer_forms(self):
        self.assertEqual(move_observer.observer_clause('敌方单位移至前线时，对其造成 1 点伤害。'),
                         '对其造成 1 点伤害。')
        self.assertEqual(move_observer.observer_clause('其他友方单位移至前线时，使其获得 +1 攻击力。'),
                         '使其获得 +1 攻击力。')
        self.assertIsNone(move_observer.observer_clause('移至前线时，获得守护。'))

    def test_enemy_observer_damages_the_mover(self):
        gs, actions = self._setup(['37mm_bofors_gun'], ['101_infantry_regiment'])
        enemy = next(i for i in gs.players['opp'].lane(SUPPORT) if i is not None)
        out = actions.move_zone('opp', enemy, FRONTLINE)
        observers = (out.get('move_observer') or {}).get('observers') or []
        self.assertTrue(observers, '敌方移动时，我方观察者应触发')
        self.assertEqual(observers[0]['card_id'], '37mm_bofors_gun')
        self.assertEqual(observers[0]['template'], 'damage_any_unit')
        self.assertEqual(observers[0]['mover'], enemy.inst)
        self.assertEqual(enemy.damage, 1, '移动者应真的吃到 1 点伤害')

    def test_friendly_other_observer_buffs_the_mover(self):
        gs, actions = self._setup(['109th_combat_engineers', '101_infantry_regiment'], [])
        mover = next(i for i in gs.players['self'].lane(SUPPORT)
                     if i is not None and i.card_id == '101_infantry_regiment')
        out = actions.move_zone('self', mover, FRONTLINE)
        observers = (out.get('move_observer') or {}).get('observers') or []
        self.assertEqual([o['card_id'] for o in observers], ['109th_combat_engineers'])
        self.assertEqual(mover.attack_delta, 1, '其他友方移动者 +1 攻击力')
        # 自身移动不触发（other_only）
        self_unit = next(i for i in gs.players['self'].lane(SUPPORT)
                         if i is not None and i.card_id == '109th_combat_engineers')
        out2 = actions.move_zone('self', self_unit, FRONTLINE)
        self.assertFalse((out2.get('move_observer') or {}).get('observers'),
                         '自指"其他友方"不得因自己移动而触发（反例）')

    def test_faction_filtered_observer(self):
        """`36_kradschtzen`：**友方德国**单位移至前线才触发（移动者用 `101_infantry_regiment`，德国）。"""
        gs, actions = self._setup(['36_kradschtzen', '101_infantry_regiment'], [])
        mover = next(i for i in gs.players['self'].lane(SUPPORT)
                     if i is not None and i.card_id == '101_infantry_regiment')
        self.assertEqual(self.facts.get(mover.card_id)['faction'], 'Germany')
        out = actions.move_zone('self', mover, FRONTLINE)
        observers = (out.get('move_observer') or {}).get('observers') or []
        self.assertEqual([o['card_id'] for o in observers], ['36_kradschtzen'])
        self.assertEqual(mover.attack_delta, 1)
        # 反例：非德国友方移动 ⇒ 不触发
        gs2, actions2 = self._setup(['36_kradschtzen', 'irish_guards'], [])
        other = next(i for i in gs2.players['self'].lane(SUPPORT)
                     if i is not None and i.card_id == 'irish_guards')
        self.assertNotEqual(self.facts.get(other.card_id)['faction'], 'Germany')
        out2 = actions2.move_zone('self', other, FRONTLINE)
        self.assertFalse((out2.get('move_observer') or {}).get('observers'),
                         '阵营不符不得触发（反例）')

    def test_aoe_observer_buffs_all_friendlies(self):
        gs, actions = self._setup(['35th_infantry_regiment', '101_infantry_regiment'],
                                  ['101_infantry_regiment'])
        friend = next(i for i in gs.players['self'].lane(SUPPORT)
                      if i is not None and i.card_id == '101_infantry_regiment')
        enemy = next(i for i in gs.players['opp'].lane(SUPPORT) if i is not None)
        out = actions.move_zone('opp', enemy, FRONTLINE)
        observers = (out.get('move_observer') or {}).get('observers') or []
        self.assertEqual([o['card_id'] for o in observers], ['35th_infantry_regiment'])
        self.assertEqual((friend.attack_delta, friend.defense_delta), (1, 1),
                         '所有友方单位 +1+1')

    def test_moving_to_support_does_not_fire(self):
        gs, actions = self._setup(['37mm_bofors_gun'], ['101_infantry_regiment'])
        enemy = next(i for i in gs.players['opp'].lane(SUPPORT) if i is not None)
        actions.move_zone('opp', enemy, FRONTLINE)
        out = actions.move_zone('opp', enemy, SUPPORT)
        self.assertFalse((out.get('move_observer') or {}).get('observers'),
                         '只有**进入前线**才触发（反例）')

    def test_unlisted_observer_form_is_untouched(self):
        """反例：观察者形态里本轮**未接**的卡（反制牌 `unexpected_resistance`）不在注册表内。"""
        self.assertNotIn('unexpected_resistance', move_observer.OBSERVERS)
        gs, actions = self._setup(['unexpected_resistance'], [])
        unit = next(i for i in gs.players['self'].lane(SUPPORT) if i is not None)
        out = actions.move_zone('self', unit, FRONTLINE)
        self.assertFalse((out.get('move_observer') or {}).get('observers'))

    def test_same_seed_replay_is_identical(self):
        snaps = []
        for _ in range(2):
            gs, actions = self._setup(['37mm_bofors_gun'], ['101_infantry_regiment'])
            enemy = next(i for i in gs.players['opp'].lane(SUPPORT) if i is not None)
            out = actions.move_zone('opp', enemy, FRONTLINE)
            observers = (out.get('move_observer') or {}).get('observers') or []
            snaps.append(([o['card_id'] for o in observers], enemy.damage))
        self.assertEqual(snaps[0], snaps[1])


if __name__ == '__main__':
    unittest.main(verbosity=2)
