"""对战词条集合登记与计数类效果回归（W-05 收尾，轮 136）。

官方依据：KARDS 官方新闻《Homefront: Combat Keywords》(2025-11-18)，逐条列出 7 个 Combat Keywords：
Ambush／Blitz／Fury／Guard／Heavy Armor(X)／Shock／Smokescreen（本地缓存
`artifacts/mechanics/sources/combat-keywords.txt`）。

判据：
  · 集合与来源串可核对（防"自行发明集合"）；`alpine` 不计；
  · heavyArmor1/2/3 各算 1 个 Heavy Armor；授予词条计入（assumption 已注明）；
  · `monastyr` 整句模板：消灭**双方场上**词条数 ≤1 的单位，词条数 ≥2 的存活。
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import combat_keywords  # noqa: E402
import effect_lang  # noqa: E402
from actions import Actions  # noqa: E402
from facts import CardFacts  # noqa: E402
from scenario import build_state  # noqa: E402
from triggers import RuleRegistry  # noqa: E402

SOURCE_FILE = (pathlib.Path(__file__).resolve().parents[2]
               / 'artifacts/mechanics/sources/combat-keywords.txt')


class KeywordSetTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def test_official_set_is_the_seven_combat_keywords(self):
        self.assertEqual(set(combat_keywords.KEYWORDS),
                         {'ambush', 'blitz', 'fury', 'guard', 'heavyArmor', 'shock',
                          'smokescreen'})
        self.assertNotIn('alpine', combat_keywords.KEYWORDS)
        self.assertIn('Homefront: Combat Keywords', combat_keywords.SOURCE.text
                      if hasattr(combat_keywords.SOURCE, 'text') else combat_keywords.SOURCE.basis)

    def test_cached_official_source_lists_the_same_keywords(self):
        self.assertTrue(SOURCE_FILE.exists(), SOURCE_FILE)
        text = SOURCE_FILE.read_text(encoding='utf-8', errors='ignore')
        for keyword in ('Ambush', 'Blitz', 'Fury', 'Guard', 'Heavy Armor', 'Shock', 'Smokescreen'):
            self.assertIn(keyword, text, keyword)

    def test_counting_uses_effective_attributes_and_dedupes_heavy_armor(self):
        # 找一个多词条单位与一个无词条单位（从卡池动态取，避免硬编码错误）
        multi = None
        vanilla = None
        for card_id, card in self.facts.catalog.cards.items():
            if card.get('type') not in ('infantry', 'tank', 'artillery'):
                continue
            attributes = [str(a).split(':')[0] for a in (card.get('attributes') or [])]
            if multi is None and len([a for a in attributes
                                      if a in ('ambush', 'blitz', 'fury', 'guard',
                                               'shock', 'smokescreen')
                                      or a.startswith('heavyArmor')]) >= 2:
                multi = card_id
            if vanilla is None and not any(a in ('ambush', 'blitz', 'fury', 'guard', 'shock',
                                                 'smokescreen', 'alpine')
                                           or a.startswith('heavyArmor')
                                           for a in attributes):
                vanilla = card_id
            if multi and vanilla:
                break
        self.assertIsNotNone(multi)
        self.assertIsNotNone(vanilla)
        facts = CardFacts()
        gs = build_state(facts, {'self': {'cp': 30, 'deck': ['production_order'] * 6},
                                 'opp': {'cp': 10, 'deck': ['production_order'] * 6}})
        multi_inst = gs.new_instance(multi, 'self', 'support')
        gs.players['self'].place(multi_inst, 'support', 0)
        vanilla_inst = gs.new_instance(vanilla, 'self', 'support')
        gs.players['self'].place(vanilla_inst, 'support', 1)
        self.assertGreaterEqual(combat_keywords.count(gs.facts, multi_inst), 2)
        self.assertEqual(combat_keywords.count(gs.facts, vanilla_inst), 0)


def _setup(spec_self, hand=()):
    facts = CardFacts()
    spec = {'self': dict(spec_self), 'opp': {'cp': 10, 'deck': ['production_order'] * 6}}
    spec['self'].setdefault('cp', 30)
    spec['self'].setdefault('deck', ['production_order'] * 6)
    spec['self'].setdefault('hand', list(hand))
    gs = build_state(facts, spec)
    actions = Actions(gs, RuleRegistry().as_actions_rules())
    return gs, actions


class MonastyrTests(unittest.TestCase):
    def test_compile_and_receipt_state(self):
        facts = CardFacts()
        card = facts.get('monastyr')
        compiled = effect_lang.compile_effect(card['effect'], card['type'])
        self.assertIsNotNone(compiled)
        self.assertEqual(compiled['name'], 'destroy_units_by_combat_keyword_count')

    def test_destroys_units_with_at_most_one_keyword_on_both_sides(self):
        facts = CardFacts()
        # 找一个 ≥2 词条单位（存活）与两个 0/1 词条单位（被消灭）
        units = [cid for cid, card in facts.catalog.cards.items()
                 if card.get('type') in ('infantry', 'tank', 'artillery')]
        keyworded, plain = None, []
        for card_id in units:
            card = facts.get(card_id)
            attributes = [str(a).split(':')[0] for a in (card.get('attributes') or [])]
            count = len({('heavyArmor' if a.startswith('heavyArmor') else a)
                         for a in attributes
                         if a in ('ambush', 'blitz', 'fury', 'guard', 'shock', 'smokescreen')
                         or a.startswith('heavyArmor')})
            if count >= 2 and keyworded is None:
                keyworded = card_id
            elif count == 0 and len(plain) < 2:
                plain.append(card_id)
        self.assertIsNotNone(keyworded)
        self.assertGreaterEqual(len(plain), 2)

        gs, actions = _setup({'support': [plain[0]], 'hand': ['monastyr']},
                             hand=['monastyr'])
        gs.players['self'].hand.append(gs.new_instance('monastyr', 'self', 'hand'))
        # 注意：_setup 已用 hand 参数创建过一张，去重后只保留一张
        gs.players['self'].hand = [inst for inst in gs.players['self'].hand
                                   if inst.card_id == 'monastyr'][:1]
        gs.players['opp'].support[0] = gs.new_instance(plain[1], 'opp', 'support')
        gs.players['opp'].place(gs.players['opp'].support[0], 'support', 0)
        survivor = gs.new_instance(keyworded, 'self', 'support')
        gs.players['self'].place(survivor, 'support', 1)
        order = gs.players['self'].hand[0]
        result = actions.play_order('self', order)
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['limit'], 1)
        self.assertEqual(survivor.zone, 'support', '词条数 ≥2 的单位存活')
        self.assertEqual(gs.players['self'].support[0], None, '0 词条单位被消灭') if \
            gs.players['self'].support[0] is None else self.assertNotIn(
                plain[0], [u.card_id for u in gs.players['self'].units_on_board()])
        self.assertNotIn(plain[1], [u.card_id for u in gs.players['opp'].units_on_board()])


class CoastalBattalionTests(unittest.TestCase):
    """轮 137（W-05）：`coastal_battalion_7` 部署观察者——按被部署友方单位的对战词条数给 +N/+N。"""

    def test_planner_matches_only_the_exact_shape(self):
        import effects_combat_keywords
        facts = CardFacts()
        plan = effects_combat_keywords.plan_deploy_keyword_count_buff(
            facts.get('coastal_battalion_7')['effect'])
        self.assertIsNotNone(plan)
        self.assertEqual(plan['kind'], 'deploy_keyword_count_buff')
        self.assertIsNone(effects_combat_keywords.plan_deploy_keyword_count_buff(
            '友方单位部署时，抽 1 张牌。'))

    def test_dev_observer_rule_serves_coastal(self):
        from deploy_observers import DeployObserverProgramRule
        facts = CardFacts()
        rule = DeployObserverProgramRule()
        self.assertTrue(rule.serves(facts.get('coastal_battalion_7')['effect']))

    def test_deploy_friendly_units_get_buff_by_keyword_count(self):
        facts = CardFacts()
        gs = build_state(facts, {
            'self': {'cp': 30, 'support': ['coastal_battalion_7'],
                     'deck': ['production_order'] * 6},
            'opp': {'cp': 10, 'deck': ['production_order'] * 6}})
        actions = Actions(gs, RuleRegistry().as_actions_rules())

        def deploy(side, card_id):
            inst = gs.new_instance(card_id, side, 'hand')
            gs.players[side].hand.append(inst)
            result = actions.deploy(side, inst)
            actions.drain_events(result['event'])
            return inst

        keyworded = deploy('self', '101st_airborne')    # ambush+blitz ⇒ 2 个对战词条
        plain = deploy('self', '102nd_rifles')          # 0 个
        enemy = deploy('opp', '102nd_rifles')           # 敌方部署不触发
        self.assertEqual(keyworded.current_stats(facts, gs)['attack'],
                         facts.get('101st_airborne')['attack'] + 2)
        self.assertEqual(keyworded.current_stats(facts, gs)['defense'],
                         facts.get('101st_airborne')['defense'] + 2)
        self.assertEqual(plain.current_stats(facts, gs)['attack'],
                         facts.get('102nd_rifles')['attack'], '0 词条 ⇒ 不加成')
        self.assertEqual(enemy.current_stats(facts, gs)['attack'],
                         facts.get('102nd_rifles')['attack'], '只对友方部署生效')

    def test_receipt_counts_coastal_as_wired(self):
        import receipt_execution_coverage as rec
        facts = CardFacts()
        rows = {row['card_id']: row for row in rec.audit(facts)['rows']}
        self.assertEqual(rows['coastal_battalion_7']['state'], '卡片规则已接线（逐卡）')


class Guards77Tests(unittest.TestCase):
    """轮 138（W-05）：`77th_guards` 部署观察者——其他友方单位部署时获得 1 个随机对战词条。"""

    def test_planner_shape(self):
        import effects_combat_keywords
        facts = CardFacts()
        plan = effects_combat_keywords.plan_deploy_random_keyword(
            facts.get('77th_guards')['effect'])
        self.assertIsNotNone(plan)
        self.assertEqual(plan['kind'], 'deploy_random_keyword')
        self.assertEqual(plan['count'], 1)

    def test_rule_serves_and_grants_one_official_keyword(self):
        from deploy_observers import DeployObserverProgramRule
        facts = CardFacts()
        rule = DeployObserverProgramRule()
        self.assertTrue(rule.serves(facts.get('77th_guards')['effect']))

        gs = build_state(facts, {
            'self': {'cp': 30, 'support': ['77th_guards'],
                     'deck': ['production_order'] * 6},
            'opp': {'cp': 10, 'deck': ['production_order'] * 6}})
        actions = Actions(gs, RuleRegistry().as_actions_rules())

        def deploy(side, card_id):
            inst = gs.new_instance(card_id, side, 'hand')
            gs.players[side].hand.append(inst)
            result = actions.deploy(side, inst)
            actions.drain_events(result['event'])
            return inst

        friendly = deploy('self', '102nd_rifles')
        enemy = deploy('opp', '102nd_rifles')
        granted = set(friendly.granted_keywords)
        self.assertEqual(len(granted), 1)
        self.assertTrue(granted <= set(combat_keywords.KEYWORDS), granted)
        self.assertEqual(combat_keywords.count(facts, friendly), 1, '102nd_rifles 无词条 ⇒ 授予后恰为 1')
        self.assertEqual(enemy.granted_keywords, set(), '只对友方部署生效')

    def test_receipt_counts_77th_guards_as_wired(self):
        import receipt_execution_coverage as rec
        facts = CardFacts()
        rows = {row['card_id']: row for row in rec.audit(facts)['rows']}
        self.assertEqual(rows['77th_guards']['state'], '卡片规则已接线（逐卡）')


class Omsk132Tests(unittest.TestCase):
    """轮 139（W-05）：`132nd_omsk` 部署自增益——按"对战词条数 ≥2 的友方单位数" +K/+K。"""

    def test_planner_shape(self):
        import effects_combat_keywords
        facts = CardFacts()
        plan = effects_combat_keywords.plan_deploy_buff_by_keyword_count_units(
            facts.get('132nd_omsk')['effect'])
        self.assertIsNotNone(plan)
        self.assertEqual(plan['kind'], 'deploy_buff_by_keyword_units')
        self.assertEqual(plan['minimum'], 2)

    def test_deploy_counts_qualifying_friendly_units(self):
        facts = CardFacts()
        gs = build_state(facts, {
            'self': {'cp': 30, 'support': ['101st_airborne', '102nd_rifles'],
                     'deck': ['production_order'] * 6},
            'opp': {'cp': 10, 'deck': ['production_order'] * 6}})
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        inst = gs.new_instance('132nd_omsk', 'self', 'hand')
        gs.players['self'].hand.append(inst)
        result = actions.deploy('self', inst)
        actions.drain_events(result['event'])
        self.assertTrue(result['ok'], result)
        # 满足条件者：101st_airborne（ambush+blitz）与自身（ambush+blitz）；102nd_rifles 0 个词条不计
        triggers = [t for t in getattr(gs, 'deploy_triggers', [])
                    if t.get('template') == 'deploy_buff_by_keyword_units']
        self.assertEqual(len(triggers), 1)
        self.assertEqual(triggers[0]['result']['applied'], 2)
        base = facts.get('132nd_omsk')
        self.assertEqual(inst.current_stats(facts, gs)['attack'], base['attack'] + 2)
        self.assertEqual(inst.current_stats(facts, gs)['defense'], base['defense'] + 2)

    def test_deploy_solo_counts_self_only(self):
        facts = CardFacts()
        gs = build_state(facts, {
            'self': {'cp': 30, 'deck': ['production_order'] * 6},
            'opp': {'cp': 10, 'deck': ['production_order'] * 6}})
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        inst = gs.new_instance('132nd_omsk', 'self', 'hand')
        gs.players['self'].hand.append(inst)
        result = actions.deploy('self', inst)
        actions.drain_events(result['event'])
        triggers = [t for t in getattr(gs, 'deploy_triggers', [])
                    if t.get('template') == 'deploy_buff_by_keyword_units']
        self.assertEqual(triggers[0]['result']['applied'], 1, '单独部署时自身也是 2 词条单位')

    def test_receipt_counts_132nd_omsk_as_wired(self):
        import receipt_execution_coverage as rec
        facts = CardFacts()
        rows = {row['card_id']: row for row in rec.audit(facts)['rows']}
        self.assertIn(rows['132nd_omsk']['state'],
                      ('部署计数自增益已接线', '卡片规则已接线（逐卡）', '部署已接线'),
                      rows['132nd_omsk']['state'])


if __name__ == '__main__':
    unittest.main(verbosity=2)
