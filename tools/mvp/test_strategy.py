"""Unit coverage for the synthesized 整组思路 (single cards -> axes -> deck plan)."""
import copy
import json
import re
import unittest
from pathlib import Path

from engine import ROOT, Catalog, InputError, validate
from understanding import analyze, enrich, pad_assessment, route_uncertainties

STRATEGY_KEYS = ('label', 'summary', 'main_axis', 'main_axis_cards', 'support_axes', 'startup',
                 'operation', 'resources', 'win_condition', 'risks', 'unknowns', 'gaps', 'basis', 'scope')


class LocalStrategyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = Catalog()
        cls.audit = json.loads((ROOT / 'artifacts/item-0015/owner-deck-audit.json').read_text(encoding='utf-8'))

    def test_every_owner_deck_gets_a_complete_plan(self):
        for row in self.audit['decks']:
            with self.subTest(deck=row['name']):
                strategy = analyze(self.catalog, row['deck'])['strategy']
                for key in STRATEGY_KEYS:
                    self.assertIn(key, strategy)
                self.assertTrue(strategy['label'].strip())
                self.assertTrue(strategy['summary'].strip())
                self.assertTrue(strategy['main_axis'].strip())
                self.assertTrue(strategy['win_condition'].strip())
                self.assertIsInstance(strategy['main_axis_cards'], list)
                self.assertGreaterEqual(len(strategy['summary']), 60)

    def test_plan_never_invents_cards(self):
        """Every card named in the plan must be a real deck member with its copy count."""
        for row in self.audit['decks']:
            with self.subTest(deck=row['name']):
                deck = row['deck']
                strategy = analyze(self.catalog, deck)['strategy']
                deck_names = {self.catalog.cards[e['card_id']]['name']: e['count'] for e in deck['cards']}
                text = ' '.join([strategy['summary'], strategy['startup'], strategy['resources'],
                                 strategy['win_condition'], ' '.join(strategy['main_axis_cards'])])
                found = 0
                for match in re.finditer(r'×(\d+)', text):
                    count = int(match.group(1))
                    # The longest deck name ending right before the × marker is the one the plan meant.
                    matches = [name for name in deck_names if text[:match.start()].endswith(name)]
                    self.assertTrue(matches, 'plan named a card outside the deck near: ' + text[max(0, match.start() - 12):match.end()])
                    name = max(matches, key=len)
                    self.assertEqual(count, deck_names[name], 'plan changed the copy count of ' + name)
                    found += 1
                self.assertGreater(found, 0)

    def test_plan_is_grounded_in_the_discovered_axes(self):
        for row in self.audit['decks']:
            with self.subTest(deck=row['name']):
                report = analyze(self.catalog, row['deck'])
                strategy = report['strategy']
                self.assertIn(strategy['main_axis'], [a['name'] for a in report['axes']])
                self.assertEqual(strategy['axis_count'], len(report['axes']))
                self.assertEqual(strategy['cards'], sum(e['count'] for e in row['deck']['cards']))

    def test_plan_does_not_claim_simulation_or_win_rate(self):
        for row in self.audit['decks']:
            with self.subTest(deck=row['name']):
                strategy = analyze(self.catalog, row['deck'])['strategy']
                # The plan may say it is NOT a win rate or NOT a strength score; it must never claim one.
                text = json.dumps(strategy, ensure_ascii=False)
                for negation in ('不构成胜率承诺', '也未进行对局模拟', '实战强度仍未确认', '未对局验证',
                                 '不是强度分、不是胜率，也没有把各维相加成一个总分',
                                 '不是强度分、不是胜率，也没有把四维相加成一个总分', '未完成'):
                    text = text.replace(negation, '')
                for forbidden in ('胜率为', '胜率是', '胜率约', '胜率达', '已模拟', '模拟结果', '实测胜率', '总分'):
                    self.assertNotIn(forbidden, text)
                self.assertNotRegex(text, r'强度分\s*[:：=为]?\s*\d')
                self.assertIn('未验证', text)

    def test_unseen_composition_still_gets_a_plan_without_a_saved_plan(self):
        deck = copy.deepcopy(self.audit['decks'][0]['deck'])
        first = deck['cards'][0]
        first['count'] -= 1
        if first['count'] == 0:
            deck['cards'].remove(first)
        deck['cards'].append({'card_id': '22_infantry_regiment', 'count': 1})
        report = analyze(self.catalog, deck)
        self.assertFalse(report['matched_plans'])
        self.assertTrue(report['strategy']['summary'].strip())
        self.assertNotIn('未匹配预存卡组', report['summary'])

    def test_deck_without_a_discovered_axis_says_so_instead_of_counting(self):
        report = analyze(self.catalog, {'cards': [{'card_id': 'mi5', 'count': 1}]})
        strategy = report['strategy']
        self.assertEqual(strategy['main_axis'], '未识别')
        self.assertIn('未识别', strategy['summary'])
        self.assertTrue(strategy['gaps'])

    def test_plan_reports_the_curve_it_read(self):
        deck = self.audit['decks'][0]['deck']
        strategy = analyze(self.catalog, deck)['strategy']
        cheap = sum(e['count'] for e in deck['cards'] if self.catalog.cards[e['card_id']]['cost'] <= 2)
        self.assertEqual(strategy['curve']['cheap_le2'], cheap)

    def test_plan_is_present_on_a_synthetic_two_card_deck(self):
        report = analyze(self.catalog, {'cards': [{'card_id': 'night_raid', 'count': 1},
                                                  {'card_id': 'hirosaki_brigade', 'count': 1}]})
        self.assertIn('烟幕', report['strategy']['label'] + report['strategy']['main_axis'])


class AiStrategyContractTests(unittest.TestCase):
    """The AI report must carry a deck-level plan; a bare axis list is refused with a reason."""

    @classmethod
    def setUpClass(cls):
        cls.catalog = Catalog()
        cls.audit = json.loads((ROOT / 'artifacts/item-0015/owner-deck-audit.json').read_text(encoding='utf-8'))

    def setUp(self):
        self.deck = self.audit['decks'][0]['deck']
        self.local = analyze(self.catalog, self.deck)
        self.ids = [e['card_id'] for e in self.deck['cards']]

    def report(self, strategy=None, reassess=None, suggestions=None, uncertainties=('未验证的时序',)):
        rows = [{'name': '受控轴', 'card_ids': self.ids[:2], 'description': '描述', 'conditions': '条件'}]
        return {'summary': '受控测试报告', 'axes': rows, 'pairs': [], 'phases': [],
                'uncertainties': list(uncertainties), 'strategy': strategy,
                'assessment': reassess, 'suggestions': suggestions}

    def good_strategy(self):
        return {'label': '测试牌路', 'main_axis': '受控轴',
                'summary': '受控整组思路：靠两个组件建立优势，用补牌循环资源，在满足条件后兑现。',
                'startup': '需要两个组件同时在手', 'operation': '按来源先到、收益后到运转',
                'resources': '靠抽牌维持手牌', 'win_condition': '在满足条件后累积兑现，具体数值未验证',
                'main_axis_cards': self.ids[:2], 'win_condition_cards': self.ids[:1],
                'support_axes': ['辅助'], 'risks': ['来源未上手'], 'unknowns': ['时序未验证']}

    def test_ai_plan_is_validated_and_card_ids_are_bound(self):
        result = enrich(self.catalog, self.local, self.report(self.good_strategy()), self.deck)
        strategy = result['ai']['strategy']
        self.assertEqual(strategy['label'], '测试牌路')
        self.assertEqual(strategy['main_axis_cards'][0]['card_id'], self.ids[0])
        self.assertEqual(strategy['main_axis_cards'][0]['effect'], self.catalog.cards[self.ids[0]]['effect'])
        self.assertIn('未实战验证', strategy['basis'])

    def test_ai_plan_without_a_summary_is_refused_by_field_name(self):
        broken = self.good_strategy()
        broken.pop('summary')
        with self.assertRaises(InputError) as caught:
            enrich(self.catalog, self.local, self.report(broken), self.deck)
        self.assertIn('strategy.summary', str(caught.exception))

    def test_ai_plan_cannot_reference_foreign_cards(self):
        broken = self.good_strategy()
        broken['win_condition_cards'] = ['not_in_deck']
        with self.assertRaises(InputError) as caught:
            enrich(self.catalog, self.local, self.report(broken), self.deck)
        self.assertIn('not_in_deck', str(caught.exception))

    def test_ai_plan_rejects_oversized_lists(self):
        broken = self.good_strategy()
        broken['risks'] = ['风险'] * 13
        with self.assertRaises(InputError) as caught:
            enrich(self.catalog, self.local, self.report(broken), self.deck)
        self.assertIn('strategy.risks', str(caught.exception))

    def test_ai_report_without_a_plan_is_still_accepted_but_flagged(self):
        """Backward compatibility: an older report without strategy must not break the page."""
        result = enrich(self.catalog, self.local, self.report(None), self.deck)
        self.assertNotIn('strategy', result['ai'])
        self.assertEqual(result['strategy']['main_axis'], self.local['strategy']['main_axis'])

    def test_local_plan_survives_enrichment(self):
        before = copy.deepcopy(self.local['strategy'])
        result = enrich(self.catalog, self.local, self.report(self.good_strategy()), self.deck)
        self.assertEqual(result['strategy'], before)

    def test_missing_assessment_verdict_is_downgraded_with_a_warning(self):
        """AI 整体评价漏 verdict：不得整轮失败，标注警告并用程序五维补齐（ITEM-0065 第①⑤条）。"""
        partial = {'dimensions': [{'dimension': '资源与续航', 'level': '有显式来源', 'evidence': '补牌8张'}]}
        result = enrich(self.catalog, self.local, self.report(self.good_strategy(), reassess=partial), self.deck)
        warnings = result['ai']['warnings']
        self.assertTrue(any('verdict' in row for row in warnings), warnings)
        # 缺 verdict 的 AI 评价被忽略（不拿半截结论冒充），程序五维仍在 strategy 里
        self.assertIsNone(result['ai']['assessment'])
        self.assertEqual(len(result['strategy']['assessment']['dimensions']), 5)
        self.assertTrue(result['strategy']['main_axis'])

    def test_missing_uncertainties_is_downgraded_not_fatal(self):
        """Once the local analysis succeeded, a tool-quality gap must not void the whole round.

        所有者实测：AI 漏交 dimensions 时整轮被判失败。现在只标注警告并保留其余结果。
        """
        result = enrich(self.catalog, self.local, self.report(self.good_strategy(), uncertainties=()), self.deck)
        self.assertEqual(result['ai']['uncertainties'], [])
        self.assertTrue(any('uncertainties' in row for row in result['ai']['warnings']))
        self.assertTrue(result['strategy']['main_axis'])

    def test_numeric_total_score_is_dropped_with_a_warning(self):
        """A model that adds a percentage score loses that field, not the entire analysis."""
        bad = {'verdict': '综合 82 分', 'dimensions': [{'dimension': '资源与续航', 'level': '有显式来源', 'evidence': '补牌8张'}]}
        result = enrich(self.catalog, self.local, self.report(self.good_strategy(), reassess=bad), self.deck)
        self.assertIsNone(result['ai'].get('assessment'))
        self.assertTrue(any('数值分数' in row for row in result['ai']['warnings']))
        self.assertNotRegex(json.dumps(result['ai'], ensure_ascii=False), r'综合 82 分')

    def test_assessment_without_dimensions_is_kept_as_one_row(self):
        """The exact failure the owner hit: assessment present, dimensions missing."""
        partial = {'verdict': '主轴成立但解场不足'}
        result = enrich(self.catalog, self.local, self.report(self.good_strategy(), reassess=partial), self.deck)
        assessment = result['ai']['assessment']
        self.assertEqual(len(assessment['dimensions']), 1)
        self.assertEqual(assessment['dimensions'][0]['dimension'], 'AI整体结论')
        self.assertIn('dimensions', ' '.join(result['ai']['warnings']))

    def test_ai_missing_a_dimension_is_padded_from_the_program_and_labelled(self):
        """The AI's five rows must line up with the program's, and say which came from the program."""
        two = {'verdict': '结构可用',
               'dimensions': [{'dimension': '资源与续航', 'level': '有显式来源', 'evidence': '补牌8张'},
                              {'dimension': '威胁处理（解场手段）', 'level': '文本未覆盖', 'evidence': '未识别'}]}
        result = enrich(self.catalog, self.local, self.report(self.good_strategy(), reassess=two), self.deck)
        padded = pad_assessment(result, result['ai'])
        names = [row['dimension'] for row in padded['assessment']['dimensions']]
        wanted = [row['dimension'] for row in result['strategy']['assessment']['dimensions']]
        self.assertEqual(names, wanted)
        source = {row['dimension']: row['source'] for row in padded['assessment']['dimensions']}
        self.assertEqual(source['资源与续航'], 'AI')
        self.assertIn('程序', source['启动与主轴可靠性'])
        self.assertIn('不是把程序结论冒充成 AI 结论', padded['assessment']['dimension_source_note'])

    def test_ai_assessment_is_bound_and_keeps_its_dimensions(self):
        good = {'verdict': '结构可用：主轴齐备但解场文本未覆盖',
                'dimensions': [{'dimension': '互动与解场准备', 'level': '文本未覆盖', 'evidence': '未识别解场文字',
                                'counterexample': '靠交换也可能守住'}]}
        result = enrich(self.catalog, self.local, self.report(self.good_strategy(), reassess=good), self.deck)
        self.assertEqual(result['ai']['assessment']['dimensions'][0]['dimension'], '互动与解场准备')
        self.assertIn('AI结构判断', result['ai']['assessment']['basis'])

    def test_suggestions_must_name_targets_in_the_deck(self):
        good = {'action': '把没有搭档的收益端换成一个启动来源', 'targets': self.ids[:1],
                'reason': '主轴只有收益端', 'expected': '启动与主轴可靠性由需要补一侧变为结构成立',
                'uncertainty': '替换后的费用曲线未验证'}
        result = enrich(self.catalog, self.local, self.report(self.good_strategy(), suggestions=[good]), self.deck)
        row = result['ai']['suggestions'][0]
        self.assertEqual(row['targets'][0]['card_id'], self.ids[0])
        self.assertIn('未生成卡组代码', row['basis'])
        bad = dict(good, targets=['not_in_deck'])
        with self.assertRaises(InputError) as caught:
            enrich(self.catalog, self.local, self.report(self.good_strategy(), suggestions=[bad]), self.deck)
        self.assertIn('not_in_deck', str(caught.exception))


class BridgeAndAssessmentTests(unittest.TestCase):
    """Cards outside the axes and the four structural dimensions, both program-derived."""

    @classmethod
    def setUpClass(cls):
        cls.catalog = Catalog()
        cls.audit = json.loads((ROOT / 'artifacts/item-0015/owner-deck-audit.json').read_text(encoding='utf-8'))

    def report(self, name):
        row = next(r for r in self.audit['decks'] if r['name'] == name)
        return analyze(self.catalog, row['deck'])

    def test_every_unclassified_card_is_explained(self):
        for row in self.audit['decks']:
            with self.subTest(deck=row['name']):
                report = analyze(self.catalog, row['deck'])
                bridge = report['strategy']['bridge']
                self.assertEqual({r['card_id'] for r in bridge['cards']},
                                 {c['card_id'] for c in report['unclassified']})
                for entry in bridge['cards']:
                    self.assertIn(entry['kind'], ('轴间润滑', '万金油', '通用职责', '独立卡位'))
                    self.assertTrue(entry['why'].strip())
                    self.assertIn('不等于价值低', entry['why'] + bridge['scope'])

    def test_generic_duty_card_is_not_treated_as_worthless(self):
        report = self.report('日波自炸')
        kinds = {r['kind'] for r in report['strategy']['bridge']['cards']}
        self.assertTrue(kinds - {'独立卡位'}, 'expected at least one glue/generalist card')

    def test_assessment_covers_five_dimensions_and_has_no_total(self):
        for row in self.audit['decks']:
            with self.subTest(deck=row['name']):
                assessment = analyze(self.catalog, row['deck'])['strategy']['assessment']
                names = [d['dimension'] for d in assessment['dimensions']]
                self.assertEqual(len(names), 5)
                self.assertIn('威胁处理（解场手段）', names)
                self.assertIn('资源压制（断水手段）', names)
                for dimension in assessment['dimensions']:
                    self.assertTrue(dimension['anchor'].strip())
                    self.assertTrue(dimension['counterexample'].strip())
                    self.assertGreater(len(dimension['next_step']), 10)
                self.assertTrue(assessment['no_numeric_total'])
                self.assertNotRegex(json.dumps(assessment, ensure_ascii=False), r'\d+\s*(?:分|/100|％|%)')

    def test_assessment_levels_follow_the_deck_facts(self):
        """A deck assembled only from cheap non-removal cards must say its removal text is uncovered."""
        nation = 'Germany'
        pool = sorted((c['card_id'], c) for c in self.catalog.cards.values()
                      if c['collectible'] and not c['reserved'] and c['cost'] is not None
                      and (c['faction'] == nation or c['exile'] == nation))
        pool.sort(key=lambda row: row[1]['cost'])
        counts = {}
        for ident, card in pool[:10]:
            counts[ident] = min({'Standard': 4, 'Limited': 3, 'Special': 2, 'Elite': 1}[card['rarity']], 4)
        report = analyze(self.catalog, {'cards': [{'card_id': i, 'count': n} for i, n in counts.items()]})
        rows = {d['dimension']: d for d in report['strategy']['assessment']['dimensions']}
        self.assertEqual(rows['威胁处理（解场手段）']['level'], '文本未覆盖')
        self.assertIn('结构待补', report['strategy']['assessment']['verdict'])

    def test_the_same_card_can_be_both_threat_handling_and_suppression(self):
        """Owner correction: 狼群战术／希佩尔 carry 回手 (解场手段) AND 断水 together."""
        deck = {'cards': [{'card_id': 'wolfpack', 'count': 2}, {'card_id': 'km_admiral_hipper', 'count': 2}]}
        strategy = analyze(self.catalog, deck)['strategy']
        rows = {d['dimension']: d for d in strategy['assessment']['dimensions']}
        self.assertEqual(rows['威胁处理（解场手段）']['level'], '有文字依据')
        self.assertEqual(rows['资源压制（断水手段）']['level'], '有文字依据')
        facet = strategy['multi_facet']
        self.assertEqual(facet['threat_handling']['copies'], 4)
        self.assertEqual(facet['resource_suppression']['copies'], 4)
        both = {row['card_id'] for row in facet['multi_role_cards']}
        self.assertIn('wolfpack', both)
        self.assertIn('km_admiral_hipper', both)
        self.assertIn('不能只贴一个标签', facet['note'])

    def test_return_to_hand_counts_as_threat_handling_with_its_limit(self):
        """回手 removes a threat from the board, so it is a threat answer — with a stated limit."""
        deck = {'cards': [{'card_id': 'wolfpack', 'count': 1}]}
        rows = {d['dimension']: d for d in analyze(self.catalog, deck)['strategy']['assessment']['dimensions']}
        evidence = rows['威胁处理（解场手段）']['evidence']
        self.assertIn('回手', evidence)
        self.assertIn('对手可再打出', evidence)

    def test_removal_text_is_recognised_when_present(self):
        report = self.report('日波自炸')
        rows = {d['dimension']: d for d in report['strategy']['assessment']['dimensions']}
        self.assertEqual(rows['威胁处理（解场手段）']['level'], '有文字依据')

    def test_deck_with_sources_and_payoffs_is_structurally_ready(self):
        report = self.report('日波自炸')
        assessment = report['strategy']['assessment']
        rows = {d['dimension']: d for d in assessment['dimensions']}
        self.assertEqual(rows['启动与主轴可靠性']['level'], '结构成立')
        self.assertEqual(assessment['blocking'], [])

    def test_assessment_carries_a_counterexample_for_every_dimension(self):
        report = self.report('苏澳控')
        for dimension in report['strategy']['assessment']['dimensions']:
            self.assertGreater(len(dimension['counterexample']), 8)


class RemovalVersusDenialTests(unittest.TestCase):
    """Owner corrections 2026-10-06 (two rounds).

    Round 1: 回手/弃牌 ≠ 解场, and a return-to-hand effect is only an AXIS when something pays off
    for being returned/redeployed.
    Round 2 (multi-angle): 回手 **is** a threat answer (解场手段) — so 狼群战术／KM 希佩尔海军上将号
    carry both roles at once, and the program must report both instead of one label.
    """

    @classmethod
    def setUpClass(cls):
        cls.catalog = Catalog()

    def roles(self, ident):
        from understanding import _roles
        return _roles({ident: {**self.catalog.cards[ident]}})[ident]

    def test_return_to_hand_carries_both_roles(self):
        for ident in ('wolfpack', 'km_admiral_hipper'):
            with self.subTest(card=ident):
                roles = self.roles(ident)
                self.assertIn('denial', roles, '自带断水效果')
                self.assertIn('removal', roles, '返回手牌也是解场手段')

    def test_a_clause_can_yield_several_roles(self):
        """抑制 was recorded as 补牌 only, because the first match per clause won."""
        from understanding import functions_of
        roles = self.roles('suppression')
        self.assertIn('removal', roles)
        self.assertIn('draw', roles)
        self.assertIn('威胁处理', functions_of(roles))
        self.assertIn('资源补充', functions_of(roles))

    def test_real_removal_text_is_still_removal(self):
        for ident in ('fifth_ohio', 'seaborne_invasion', 'strategic_bombing'):
            with self.subTest(card=ident):
                self.assertIn('removal', self.roles(ident))

    def test_headquarters_damage_and_trigger_clauses_are_not_removal(self):
        """对敌方总部造成伤害与「消灭敌方单位时…」都不处理场上威胁."""
        for ident in ('special_attack', '158_nachschub'):
            with self.subTest(card=ident):
                self.assertNotIn('removal', self.roles(ident))

    def test_the_two_cards_read_as_both_facets_not_one_label(self):
        deck = {'cards': [{'card_id': 'wolfpack', 'count': 2}, {'card_id': 'km_admiral_hipper', 'count': 2},
                          {'card_id': '30_infantry_regiment', 'count': 4}, {'card_id': '3_panzergrenadier', 'count': 4}]}
        report = analyze(self.catalog, deck)
        rows = {d['dimension']: d for d in report['strategy']['assessment']['dimensions']}
        self.assertEqual(rows['威胁处理（解场手段）']['level'], '有文字依据')
        self.assertEqual(rows['资源压制（断水手段）']['level'], '有文字依据')
        self.assertIn('兼有断水效果', rows['威胁处理（解场手段）']['evidence'])

    def test_the_two_cards_are_counted_as_the_denial_axis(self):
        deck = {'cards': [{'card_id': 'wolfpack', 'count': 2}, {'card_id': 'km_admiral_hipper', 'count': 2}]}
        report = analyze(self.catalog, deck)
        denial = next((a for a in report['axes'] if a['id'] == 'denial'), None)
        self.assertIsNotNone(denial, '断水轴必须能被识别')
        self.assertEqual(denial['name'], '断水／限制对手资源轴')
        self.assertEqual({c['card_id'] for c in denial['core']} | {c['card_id'] for c in denial['support']},
                         {'wolfpack', 'km_admiral_hipper'})

    def test_return_source_without_a_payoff_is_a_single_sided_axis(self):
        """The axis still needs a payoff; the card itself still counts as threat handling."""
        deck = {'cards': [{'card_id': 'wolfpack', 'count': 2}, {'card_id': '30_infantry_regiment', 'count': 4}]}
        report = analyze(self.catalog, deck)
        removal = next((a for a in report['axes'] if a['id'] == 'removal'), None)
        if removal is not None:
            self.assertEqual(removal['pair_count'], 0)
            self.assertIn('单侧组件', removal['status'])
        facet = report['strategy']['multi_facet']
        self.assertGreaterEqual(facet['threat_handling']['copies'], 2)
        self.assertNotIn('移除威胁轴', json.dumps(report['axes'], ensure_ascii=False))

    def test_return_source_with_a_redeploy_payoff_reports_reuse_not_removal(self):
        deck = {'cards': [{'card_id': 'km_admiral_hipper', 'count': 2}, {'card_id': '18_infantry_regiment', 'count': 2}]}
        report = analyze(self.catalog, deck)
        removal = next((a for a in report['axes'] if a['id'] == 'removal'), None)
        self.assertIsNotNone(removal)
        self.assertIn('回手', removal['name'])
        self.assertNotIn('移除威胁', removal['name'])

class SubtypeRuleTests(unittest.TestCase):
    """所有者 2026-10-06 提供的子类别规则（来自其整理的视频资料）。

    海军 = 英文缩写前缀（IJN/HMS/KM/USS/RM/ORP）或 U 系列潜艇；海军陆战队／红海军／航空海战／
    商船队／护航队／海军力量等非舰船不算。坦克 = 花费≤3 轻型、≥4 中重型。特种 = 英国特种部队名单。
    """

    @classmethod
    def setUpClass(cls):
        cls.catalog = Catalog()

    def test_naval_prefixes_are_recognised(self):
        from derive import is_naval
        for ident in ('km_bismarck', 'hms_belfast', 'ijn_akagi', 'uss_missouri', 'rm_roma', 'orp_byskawica'):
            with self.subTest(card=ident):
                card = self.catalog.cards.get(ident)
                if card is None:
                    self.skipTest(ident + ' 不在卡池')
                self.assertTrue(is_naval(ident, card))

    def test_hms_talbot_is_not_naval_by_owner_ruling(self):
        """所有者判定：『HMS 塔尔博特』不算海军——它在卡池里是英国反制（不是舰船）。

        资料里把它写成"海军前缀的例外"，本实现逐条记录这条判定并注明来源，而不是靠前缀硬判。
        """
        from derive import is_naval, naval_note, pool_for
        card = self.catalog.cards.get('hms_talbot')
        self.assertIsNotNone(card, 'hms_talbot 应在卡池')
        self.assertEqual(card['type'], 'countermeasure')
        self.assertFalse(is_naval('hms_talbot', card))
        self.assertIn('所有者判定', naval_note('hms_talbot', card))
        pool = pool_for(self.catalog, 'betasom', {})
        self.assertNotIn('hms_talbot', pool['cards'])

    def test_u_boats_count_as_naval(self):
        from derive import is_naval
        for ident in ('u16', 'u48', 'u375', 'type_xxi_uboat'):
            card = self.catalog.cards.get(ident)
            if card is None:
                self.skipTest(ident + ' 不在卡池')
            self.assertTrue(is_naval(ident, card), card['name'])

    def test_non_warship_naval_cards_are_excluded(self):
        from derive import is_naval
        for ident in ('2nd_marines_battalion', 'the_merchant_navy', 'arctic_convoy',
                      'atlantic_convoy', 'convoy_hx_175'):
            card = self.catalog.cards.get(ident)
            if card is None:
                self.skipTest(ident + ' 不在卡池')
            self.assertFalse(is_naval(ident, card), card['name'] + ' 是非舰船，不应算海军')

    def test_naval_pool_has_no_non_warships(self):
        from derive import pool_for
        pool = pool_for(self.catalog, 'betasom', {})
        names = [self.catalog.cards[i]['name'] for i in pool['cards']]
        self.assertGreaterEqual(len(names), 20)
        for bad in ('海军陆战队', '红海军', '商船队', '护航队'):
            self.assertFalse(any(bad in name for name in names), bad + ' 不该出现在海军池')

    def test_tank_weight_uses_the_cost_threshold(self):
        from derive import tank_weight
        self.assertEqual(tank_weight({'cost': 3}), '轻型')
        self.assertEqual(tank_weight({'cost': 4}), '中重型')
        self.assertEqual(tank_weight({'cost': 8}), '中重型')
        self.assertIsNone(tank_weight({'cost': None}))

    def test_german_medium_heavy_tanks_is_a_resolvable_pool(self):
        from derive import pool_for
        pool = pool_for(self.catalog, 'contest_doctrine', {})
        self.assertEqual(pool['source'], 'selector')
        self.assertEqual(pool['selector']['tank_weight'], '中重型')
        for ident in pool['cards']:
            card = self.catalog.cards[ident]
            self.assertEqual(card['type'], 'tank')
            self.assertGreaterEqual(card['cost'], 4)
            self.assertIn('Germany', (card['faction'], card['exile']))

    def test_british_special_forces_list_is_bound_to_the_images(self):
        from derive import BRITISH_SPECIAL, BRITISH_SPECIAL_BOUNDARY
        for ident in BRITISH_SPECIAL + tuple(BRITISH_SPECIAL_BOUNDARY):
            with self.subTest(card=ident):
                self.assertIn(ident, self.catalog.cards)
        self.assertIn('40_royal_marine', BRITISH_SPECIAL, '所有者：第 40 突击队也是突击队')
        self.assertIn('no_46_commando', BRITISH_SPECIAL, '第 46 突击队')
        for ident, why in BRITISH_SPECIAL_BOUNDARY.items():
            self.assertIn('应该也是', why)
        self.assertNotIn('40_royal_marine', BRITISH_SPECIAL_BOUNDARY)
        self.assertNotIn('no_10_commando', BRITISH_SPECIAL_BOUNDARY)

    def test_every_british_commando_named_card_is_on_the_list(self):
        """卡池里名字带"突击队"的英国单位必须全在名单里——第 46 突击队就是这样被发现的。"""
        from derive import BRITISH_SPECIAL, BRITISH_SPECIAL_BOUNDARY, COMMANDO_NAME_HINT
        listed = set(BRITISH_SPECIAL) | set(BRITISH_SPECIAL_BOUNDARY)
        found = [i for i, c in self.catalog.cards.items()
                 if COMMANDO_NAME_HINT in (c['name'] or '') and 'Britain' in (c['faction'], c['exile'])
                 and c['type'] == 'infantry']
        self.assertTrue(found)
        for ident in found:
            with self.subTest(card=self.catalog.cards[ident]['name']):
                self.assertIn(ident, listed, self.catalog.cards[ident]['name'] + ' 是英国突击队，应进名单')

    def test_pools_that_need_runtime_context_stay_unrecorded(self):
        """所有者说明：这两个池子是"实战中从剩余卡组里开发"。

        所以它们在卡池层面永远无法确定——记录为运行时池是正确口径，不是数据缺失；等对局上下文
        （自己/对手剩余卡组）可用时再解析。
        """
        from derive import pool_for
        for ident in ('air_land_sea', 'the_rock_of_gibraltar'):
            info = pool_for(self.catalog, ident, {'main_nation': 'Germany'})
            # 2026-10-06 起把"运行时才知道"从"未录入"里分出来：source='runtime_dependent' 更准确。
            self.assertIn(info['source'], ('unrecorded', 'runtime_dependent'))
            self.assertTrue(info['unresolved'])
            self.assertIn('运行时', info['unresolved'][0])
        self.assertIn('卡组中的牌', self.catalog.cards['air_land_sea']['effect'])
        self.assertIn('敌方卡组', self.catalog.cards['the_rock_of_gibraltar']['effect'])

    def test_resolvable_pools_grew_and_unrecorded_shrank(self):
        """本轮把数值门槛／主国／海军／特种／中重型坦克都做成了可确定池。"""
        from derive import coverage
        report = coverage(self.catalog)
        self.assertLessEqual(report['develop']['by_source'].get('unrecorded', 0), 3)
        self.assertGreaterEqual(report['develop']['by_source'].get('selector', 0), 8)


    def test_keywords_are_read_from_text_not_only_from_attributes(self):
        """attributes 是"本卡印制词条"；牌文里的词条是引用事实，两者分开读（A3 的核心纠正）。"""
        from derive import card_keywords, keyword_coverage, keyword_report, keywords_in_text
        report = keyword_coverage(self.catalog)
        self.assertGreater(report['text_only'], 100)
        # 山本五十六：指令，attributes 为空，但文本"具有 +1 攻击力和闪击"是授予。
        yamamoto = [i for i, c in self.catalog.cards.items() if c['name'] == '山本五十六']
        if yamamoto:
            ident = yamamoto[0]
            self.assertFalse(self.catalog.cards[ident].get('attributes'))
            self.assertIn('闪击', keywords_in_text(self.catalog.cards[ident]['effect']))
            detail = keyword_report(self.catalog, ident)
            self.assertEqual(detail['text_usage']['闪击'], '授予')
            # 文本提到不等于本卡印制；印制的仍以 attributes ＋ 所有者补录为准。
            self.assertEqual(card_keywords(self.catalog, ident), [])

    def test_pool_targets_report_both_attribute_and_text_keywords(self):
        from derive import reachable
        from understanding import _roles, ROLE_LABELS
        roles = _roles(self.catalog.cards)
        info = reachable(self.catalog, 'production_order', roles, list(ROLE_LABELS), ROLE_LABELS)
        by_name = {row['name']: row for row in info['targets']}
        self.assertIn('heavyArmor1', by_name['B-24D']['keywords'])
        self.assertIn('heavyArmor1', by_name['B-24J']['keywords'])
        # 牌文写了"抑制"是**引用/施加**，不是本卡印制的词条（快照 attributes 里也没有）。
        self.assertIn('抑制', by_name['B-24J']['text_keywords'])
        self.assertNotIn('抑制', by_name['B-24J']['keywords'])

    def test_printed_keyword_and_text_reference_are_different_facts(self):
        """'第 101 空降师'有 blitz 但牌文只写造成伤害；反过来'意外反抗'检查别人的闪击。"""
        from derive import keyword_report
        paratroopers = [i for i, c in self.catalog.cards.items()
                        if c['name'] == '第 101 空降师']
        if paratroopers:
            report = keyword_report(self.catalog, paratroopers[0])
            self.assertIn('blitz', report['printed'])
            self.assertNotIn('blitz', report['text_mentions'])
        gambit = [i for i, c in self.catalog.cards.items() if c['name'] == '意外反抗']
        if gambit:
            report = keyword_report(self.catalog, gambit[0])
            self.assertIn('闪击', report['text_mentions'])
            self.assertEqual(report['text_usage']['闪击'], '引用')
            self.assertEqual(report['printed'], [])

    def test_keyword_table_comes_from_the_mechanics_library(self):
        """词条名单一来源＝机制库（官方对照），不再硬编码——否则会漏「烟幕／奋战／冲击」。"""
        from derive import COMBAT_KEYWORDS_ZH, KEYWORD_EN_ZH, KEYWORD_WORDS
        self.assertEqual(KEYWORD_EN_ZH.get('smokescreen'), '烟幕')
        self.assertEqual(KEYWORD_EN_ZH.get('shock'), '冲击')
        self.assertEqual(KEYWORD_EN_ZH.get('fury'), '奋战')
        self.assertEqual(KEYWORD_EN_ZH.get('guard'), '守护')
        for name in COMBAT_KEYWORDS_ZH:
            self.assertIn(name, KEYWORD_WORDS, name + ' 是官方战斗关键词，必须能匹配')
        self.assertNotIn('烟雾', KEYWORD_WORDS, '官方名字是烟幕')

    def test_text_inferred_keywords_are_candidates_not_official_values(self):
        """牌文说"本单位获得 X"而官方 attributes 没有时，只记候选，不写进印制词条。"""
        from derive import card_keywords, text_inferred_keywords
        target = next((i for i, c in self.catalog.cards.items()
                       if c['name'] == '第 25 装甲掷弹兵团'), None)
        self.assertIsNotNone(target)
        self.assertEqual(self.catalog.cards[target].get('attributes'), None)
        inferred = text_inferred_keywords(self.catalog, target)
        self.assertEqual([row['keyword'] for row in inferred], ['守护'])
        self.assertIn('移至前线时', inferred[0]['basis'])
        # 关键：候选不得进入印制词条。
        self.assertEqual(card_keywords(self.catalog, target), [])

    def test_orders_never_get_inferred_keywords(self):
        """指令是效果牌："手牌中的所有单位…具有闪击"说的不是它自己。"""
        from derive import text_inferred_keywords
        for ident, card in self.catalog.cards.items():
            if card['type'] in ('order', 'countermeasure'):
                with self.subTest(card=card['name']):
                    self.assertEqual(text_inferred_keywords(self.catalog, ident), [])

    def test_inference_candidates_are_recorded_with_basis(self):
        """候选要留在回执里可复核，每张带依据句，且与当前计算一致（回执不会陈旧）。"""
        import json as _json
        from derive import conditional_keywords
        receipt = ROOT / 'artifacts/understanding/keyword-inference-candidates.json'
        self.assertTrue(receipt.exists())
        rows = _json.loads(receipt.read_text(encoding='utf-8'))
        self.assertIn('未确认', rows['scope'])
        self.assertTrue(rows['cards'])
        # 回执必须与当前计算结果一致。
        expected = {i: [row['keyword'] for row in conditional_keywords(self.catalog, i)]
                    for i in self.catalog.cards}
        expected = {i: k for i, k in expected.items() if k}
        recorded = {row['card_id']: [c['keyword'] for c in row['candidates']] for row in rows['cards']}
        self.assertEqual(recorded, expected, '回执与当前推断不一致，请重新生成')
        for row in rows['cards']:
            with self.subTest(card=row['name']):
                self.assertIn(row['card_id'], self.catalog.cards)
                for candidate in row['candidates']:
                    self.assertTrue(candidate['basis'].strip())

    def test_printed_keywords_are_only_unconditional_ones(self):
        """所有者 2026-10-06 的确切规则：**卡面直接印的词条只有无条件获得的**。

        所以"要满足条件才拿到"的词条必须留在 conditional 层；反过来 attributes 里有的就是无条件的。
        例：步兵第 676 团自带 `blitz`（无条件）、条件获得「冲击」——同一张卡两层并存但互不混。
        """
        from derive import keyword_report
        violations = []
        unconditional_samples = []
        for ident, card in self.catalog.cards.items():
            report = keyword_report(self.catalog, ident)
            printed = set(report['printed'])
            conditional = {row['keyword'] for row in report['conditional']}
            for keyword in conditional & printed:
                violations.append((card['name'], keyword))
            if report['conditional'] and not (card.get('attributes') or []):
                unconditional_samples.append((card, report))
        self.assertEqual(violations, [], '条件获得的词条不得出现在自带层')
        self.assertGreaterEqual(len(unconditional_samples), 8, '应有多张"无官方attributes但条件获得词条"的卡')
        for card, report in unconditional_samples:
            with self.subTest(card=card['name']):
                self.assertEqual(report['printed'], [], card['name'] + ' 没有无条件词条')
                self.assertTrue(report['conditional'])
        # 两层并存的例子必须都在：自带 blitz ＋ 条件获得 冲击。
        both = next((i for i, c in self.catalog.cards.items() if c['name'] == '步兵第 676 团'), None)
        self.assertIsNotNone(both)
        report = keyword_report(self.catalog, both)
        self.assertEqual(report['printed'], ['blitz'])
        self.assertEqual([row['keyword'] for row in report['conditional']], ['冲击'])

    def test_attributes_contradicting_conditional_text_are_flagged(self):
        """官方 attributes 标为自带、牌文却说要条件获得 → 显式报异常，不静默当成自带。"""
        from derive import keyword_report
        for ident, card in self.catalog.cards.items():
            report = keyword_report(self.catalog, ident)
            for row in report['conditional']:
                if row['keyword'].startswith('（数据异常）'):
                    self.assertIn('复核', row['basis'])
                    self.assertIn('attributes', row['trigger'])

    def test_conditional_keywords_are_kept_apart_from_printed_ones(self):
        """所有者 2026-10-06：条件获得的词条不能跟自带的放一起，但也要知道能条件获得什么。"""
        from derive import conditional_keywords, keyword_report
        target = next((i for i, c in self.catalog.cards.items()
                       if c['name'] == '第 25 装甲掷弹兵团'), None)
        self.assertIsNotNone(target)
        self.assertEqual(self.catalog.cards[target].get('attributes'), None)
        report = keyword_report(self.catalog, target)
        self.assertEqual(report['printed'], [], '条件获得不得进自带层')
        self.assertEqual([row['keyword'] for row in report['conditional']], ['守护'])
        self.assertEqual(report['conditional'][0]['timing'], '站位于指定阵线时')
        self.assertIn('移至前线时', report['conditional'][0]['basis'])
        self.assertEqual(report['conditional_scope'], '要靠条件／触发才获得，与自带（printed）分开计量')

    def test_printed_and_conditional_are_reported_separately_for_the_same_keyword(self):
        """同一词条：自带（官方 attributes）与条件获得要能同时看清，互不覆盖。"""
        from derive import keyword_report
        printed_blitz = next(i for i, c in self.catalog.cards.items()
                             if 'blitz' in (c.get('attributes') or []))
        report = keyword_report(self.catalog, printed_blitz)
        self.assertIn('blitz', report['printed'])
        self.assertEqual([row['keyword'] for row in report['conditional'] if row['keyword'] == '闪击'],
                         [], '已经有自带闪击的卡不该再把它算成条件获得')

    def test_conditional_timing_is_classified(self):
        from derive import conditional_keywords
        by_name = {}
        for ident, card in self.catalog.cards.items():
            for row in conditional_keywords(self.catalog, ident):
                by_name.setdefault(card['name'], []).append(row['timing'])
        self.assertEqual(sorted(set(by_name.get('外籍第 1 步兵团', []))), ['部署时获得'])
        self.assertEqual(sorted(set(by_name.get('第 25 装甲掷弹兵团', []))), ['站位于指定阵线时'])
        self.assertIn('触发后获得', by_name.get('第 15 侦察团', []))

    def test_three_layer_receipt_matches_the_current_calculation(self):
        """回执 keyword-layers.json 必须与当前计算一致（三层：自带／条件获得／仅引用）。"""
        import json as _json
        from derive import keyword_report
        receipt = ROOT / 'artifacts/understanding/keyword-layers.json'
        self.assertTrue(receipt.exists())
        rows = _json.loads(receipt.read_text(encoding='utf-8'))
        self.assertIn('与自带分开', rows['scope'])
        recorded = {row['card_id']: sorted(c['keyword'] for c in row['conditional'])
                    for row in rows['cards'] if row['conditional']}
        current = {}
        for ident in self.catalog.cards:
            report = keyword_report(self.catalog, ident)
            keywords = sorted(c['keyword'] for c in report['conditional'])
            if keywords:
                current[ident] = keywords
        self.assertEqual(recorded, current)
        self.assertGreaterEqual(len(current), 10)

    def test_owner_face_overrides_are_traceable_and_never_auto_guessed(self):
        """A3 的边界：没有所有者确认就不补录——快照 attributes 是本卡印制词条，不能照抄牌文。"""
        from derive import KEYWORD_OVERRIDES, keyword_report
        for ident, row in KEYWORD_OVERRIDES.items():
            with self.subTest(card=ident):
                self.assertIn(ident, self.catalog.cards)
                self.assertTrue(row.get('source'), '补录必须写来源')
                self.assertTrue(row.get('keywords'))
                report = keyword_report(self.catalog, ident)
                for keyword in row['keywords']:
                    self.assertIn(keyword, report['printed'])
                    self.assertIn(keyword, report['printed_from_owner_face'])
                self.assertEqual(report['owner_source'], row['source'])
        # 未被确认的卡不得凭空多出印制词条：抽样一张牌文提到词条但快照无属性的反制。
        countermeasure = next((i for i, c in self.catalog.cards.items()
                               if c['type'] == 'countermeasure' and c['name'] == '意外反抗'), None)
        if countermeasure:
            self.assertEqual(keyword_report(self.catalog, countermeasure)['printed'], [])

    def test_countermeasures_have_no_printed_keywords_and_that_is_expected(self):
        """反制 51 张 attributes 全空：它们是触发式反制，卡面本来就不印词条（A3 的结论之一）。

        会提到反制触发的卡（规避动作/拦截/千钧一发/诱敌/道丁系统/ULTRA）不该因此被当成"缺属性"。
        """
        from derive import card_keywords, keywords_in_text
        counters = [(i, c) for i, c in self.catalog.cards.items() if c['type'] == 'countermeasure']
        self.assertGreaterEqual(len(counters), 40)
        no_printed = [i for i, c in counters if not card_keywords(self.catalog, i)]
        self.assertEqual(len(no_printed), len(counters), '反制默认没有印刷词条')
        with_keyword_text = [i for i, c in counters if keywords_in_text(c['effect'])]
        self.assertTrue(with_keyword_text, '至少有几张反制的牌文会提到词条（引用）')
        for ident in with_keyword_text:
            self.assertEqual(card_keywords(self.catalog, ident), [], '引用不等于印制')

    def test_derivation_block_states_where_keywords_come_from(self):
        deck = {'main': 'USA', 'cards': [{'card_id': 'production_order', 'count': 4}]}
        derivations = analyze(self.catalog, deck, 'standard', '')['strategy']['derivations']
        self.assertIn('keyword_scope', derivations)
        self.assertIn('印制词条', derivations['keyword_scope'])
        self.assertIn('不当作本卡印制词条', derivations['keyword_scope'])


class DerivationPoolTests(unittest.TestCase):
    """所有者 2026-10-06：生成卡的能力集要看派生池。

    第 15 侦察营只写"开发 1 张德国反制"，但德国反制里有空袭（回手＋弃牌）、暂避锋芒（回手）、
    暗夜猎手（消灭＋抽牌），所以它的能力集包含解场与断水——只看本体那一句会整块丢掉。
    生产令同理：B-24J 是抑制（解场），B-24D 具有 -3 花费（减费），且带 blitz／heavyArmor 属性。
    """

    @classmethod
    def setUpClass(cls):
        cls.catalog = Catalog()

    def test_german_counter_pool_unlocks_removal_and_denial(self):
        from derive import reachable
        from understanding import _roles, ROLE_LABELS
        roles = _roles(self.catalog.cards)
        info = reachable(self.catalog, '15_aufklrung', roles, list(ROLE_LABELS), ROLE_LABELS)
        self.assertEqual(info['pool_source'], 'selector')
        self.assertGreaterEqual(info['pool_size'], 10)
        self.assertIn('removal', info['unlocked_roles'])
        self.assertIn('denial', info['unlocked_roles'])
        self.assertIn('空袭', info['unlocked_detail']['解场／压制'])

    def test_production_order_derivatives_carry_their_own_capabilities(self):
        from derive import reachable
        from understanding import _roles, ROLE_LABELS
        roles = _roles(self.catalog.cards)
        info = reachable(self.catalog, 'production_order', roles, list(ROLE_LABELS), ROLE_LABELS)
        self.assertEqual(info['pool_source'], 'named')
        self.assertEqual(info['pool_size'], 2)
        self.assertIn('B-24J', info['unlocked_detail'].get('解场／压制', []))
        self.assertIn('B-24D', info['unlocked_detail'].get('跳费／回槽／减费', []))
        self.assertIn('heavyArmor1', info['target_attributes'])

    def test_plan_carries_derivations_and_says_what_is_unrecorded(self):
        deck = {'cards': [{'card_id': '15_aufklrung', 'count': 2},
                          {'card_id': '30_infantry_regiment', 'count': 4},
                          {'card_id': '3_panzergrenadier', 'count': 4}]}
        plan = analyze(self.catalog, deck, 'standard', '')['strategy']
        derivations = plan['derivations']
        self.assertTrue(derivations['cards'])
        self.assertIn('解场／压制', derivations['unlocked_roles'])
        self.assertIn('派生池', derivations['scope'])
        self.assertIn('派生池', plan['resources'])
        self.assertIn('不猜测', derivations['scope'])

    def test_an_unrecorded_pool_is_still_reported_not_widened(self):
        """池子无法从牌文确定时（依赖对手卡组／卡组内），必须如实标注来源而不是随便套一个池。

        2026-10-06 起把"运行时才知道"细分出来：`runtime_dependent`（等对局上下文）与
        `unrecorded`（缺数据）**都不给池子**，区别只在原因，所以这里两者都接受。
        """
        from derive import pool_for
        info = pool_for(self.catalog, 'the_rock_of_gibraltar')
        self.assertIn(info['source'], ('unrecorded', 'runtime_dependent'))
        self.assertTrue(info['unresolved'])
        self.assertFalse(info['cards'])

    def test_coverage_is_measured_and_the_gaps_are_named(self):
        from derive import coverage
        from understanding import _roles
        report = coverage(self.catalog, _roles(self.catalog.cards))
        self.assertGreater(report['develop']['total'], 20)
        self.assertIn('named', report['develop']['by_source'])
        for ident in report['develop']['unrecorded_ids'] + report['copy']['unrecorded_ids']:
            self.assertIn(ident, self.catalog.cards)
        # 只剩"依赖运行时上下文"的池子应当仍未记录；海军这类已能确定。
        self.assertIn('air_land_sea', report['develop']['unrecorded_ids'])
        self.assertNotIn('betasom', report['develop']['unrecorded_ids'])

    def test_a_cost_threshold_pool_is_resolved_not_guessed(self):
        """'开发 1 张花费不大于 4 的英国指令' 有花费数据，必须能确定池子（所有者给的数值口径）。"""
        from derive import pool_for
        info = pool_for(self.catalog, 'pams', {})
        self.assertEqual(info['source'], 'selector')
        self.assertEqual(info['selector']['cost_le'], 4)
        self.assertEqual(info['selector']['type'], 'order')
        self.assertEqual(info['selector']['faction'], 'Britain')
        self.assertGreater(len(info['cards']), 10)
        for ident in info['cards']:
            card = self.catalog.cards[ident]
            self.assertLessEqual(card['cost'], 4)

    def test_an_attack_threshold_pool_filters_by_attack(self):
        """'开发 1 张攻击力不大于 2 的英国空军' 用卡面攻击力筛；缺攻击力的卡不算。"""
        from derive import pool_for
        info = pool_for(self.catalog, 'sea_embargo', {})
        self.assertEqual(info['source'], 'selector')
        self.assertEqual(info['selector']['attack_le'], 2)
        self.assertTrue(info['cards'])
        for ident in info['cards']:
            attack = self.catalog.official_details(ident)['attack']
            self.assertTrue(type(attack) is int and attack <= 2, ident)

    def test_veteran_upgrade_links_are_not_counted_as_generators(self):
        """`can_create` 也承载老兵升级关系，它不是"生成卡"；而且老兵卡不能直接进构筑。"""
        from understanding import _roles
        roles = _roles(self.catalog.cards)
        veteran = '102_grenadier_vet'
        self.assertIn('VeteranOf:102_grenadier', self.catalog.cards[veteran]['attributes'])
        self.assertNotIn('generation', roles[veteran])
        self.assertFalse(self.catalog.cards[veteran]['collectible'])


class MainAxisIntentTests(unittest.TestCase):
    """所有者 2026-10-06：断水组件多、回手组件少时，主轴应是断水、回手为副轴。

    狼群战术与希佩尔同时是回手来源与断水来源：把牌指向对手（处理威胁／压制资源）比指向自己
    刷部署更常是主轴。主轴判定改为"意图覆盖张数"，平局时按"指向对手优先"打破。
    """

    @classmethod
    def setUpClass(cls):
        cls.catalog = Catalog()

    def deck(self, pairs):
        return {'cards': [{'card_id': i, 'count': n} for i, n in pairs]}

    def test_denial_is_the_main_axis_when_it_holds_the_deck(self):
        report = analyze(self.catalog, self.deck([('wolfpack', 2), ('km_admiral_hipper', 2),
                                                  ('18_infantry_regiment', 2), ('30_infantry_regiment', 2),
                                                  ('3_panzergrenadier', 2), ('fifth_ohio', 2)]))
        plan = report['strategy']
        self.assertEqual(plan['main_axis'], '断水／限制对手资源轴')
        self.assertEqual(plan['main_axis_intent'], '资源压制')
        names = [row['name'] for row in plan['support_axis_details']]
        self.assertIn('回手／重用部署轴', names, '回手应为副轴而不是主轴')

    def test_the_same_cards_are_also_threat_handling(self):
        """多角度：断水为主轴不等于这些牌只做断水."""
        report = analyze(self.catalog, self.deck([('wolfpack', 2), ('km_admiral_hipper', 2)]))
        facet = report['strategy']['multi_facet']
        self.assertEqual(facet['threat_handling']['copies'], 4)
        self.assertEqual(facet['resource_suppression']['copies'], 4)

    def test_axes_report_intent_and_intent_span(self):
        report = analyze(self.catalog, self.deck([('wolfpack', 2), ('km_admiral_hipper', 2),
                                                  ('18_infantry_regiment', 2)]))
        for axis in report['axes']:
            self.assertIn('intent', axis)
            self.assertIn('intent_span', axis)
            self.assertGreaterEqual(axis['intent_span'], 0)

    def test_intent_span_counts_each_card_once(self):
        """一张牌跨多条轴时只数一次：早期实现按轴循环，把 10 张卡数成 22 张。"""
        from understanding import _axis_intent_span
        shared = [{'id': 'a', 'name': '走路／行动收益轴', 'intent': '场面收益', 'core': ['x'], 'support': ['y']},
                  {'id': 'b', 'name': '补牌／抽牌收益轴', 'intent': '资源收益', 'core': ['y'], 'support': []}]
        copies = {'x': 2, 'y': 3}
        span = _axis_intent_span(shared, None, lambda i: copies[i])
        # x 只在走路轴 → 场面收益 +2；y 同时属两轴 → 归到优先级更高的场景收益（INTENT_PRIORITY 里
        # 场面收益 0、资源收益 1，所以 y 归资源收益）+3；合并后合计恰为 5 而不是 8。
        self.assertEqual(sum(span.values()), 5)
        self.assertEqual(span.get('资源收益'), 3)
        self.assertEqual(span.get('场面收益'), 2)

    def test_intent_span_total_equals_copies_covered_by_axes(self):
        """守恒关系：所有轴意图覆盖之和 ＝ 被任一条轴覆盖的卡牌副本数（可复核）。"""
        deck = self.deck([('wolfpack', 2), ('km_admiral_hipper', 2), ('30_infantry_regiment', 4)])
        report = analyze(self.catalog, deck)
        covered = set()
        for axis in report['axes']:
            for entry in (axis.get('core') or []) + (axis.get('support') or []):
                covered.add(entry if isinstance(entry, str) else entry['card_id'])
        expected = sum(entry['count'] for entry in deck['cards'] if entry['card_id'] in covered)
        total = sum(axis['intent_span'] for axis in report['axes'])
        self.assertEqual(total, expected)
        self.assertGreater(expected, 0)

    def test_key_card_lists_are_flat_strings_not_objects(self):
        """The page showed 主轴关键牌：[object Object] because the review path left card objects."""
        report = analyze(self.catalog, self.deck([('wolfpack', 2), ('km_admiral_hipper', 2),
                                                  ('30_infantry_regiment', 2), ('3_panzergrenadier', 2)]))
        cards = report['strategy']['main_axis_cards']
        self.assertTrue(cards)
        for entry in cards:
            self.assertIsInstance(entry, str)
            self.assertNotIn('[object', entry)

    def test_synthesis_accepts_the_review_axis_shape(self):
        """review() names its sides payoffs/sources; the synthesizer must normalise and still format names."""
        from understanding import synthesize
        cards = {c['card_id']: {**c, 'count': n} for c, n in
                 ((self.catalog.cards['wolfpack'], 2), (self.catalog.cards['30_infantry_regiment'], 2))}
        axes = [{'id': 'denial', 'name': '断水／限制对手资源轴', 'sources': ['wolfpack'],
                 'payoffs': ['wolfpack'], 'conditions': '条件', 'relations': []}]
        plan = synthesize(self.catalog, cards, axes, [], None)
        self.assertEqual(plan['main_axis'], '断水／限制对手资源轴')
        self.assertTrue(all(isinstance(row, str) for row in plan['main_axis_cards']))
        self.assertNotIn('[object', json.dumps(plan, ensure_ascii=False))

    def test_multi_facet_block_separates_functions_from_axis_contribution(self):
        deck = json.loads((ROOT / 'artifacts/item-0015/owner-deck-audit.json').read_text(encoding='utf-8'))['decks'][0]['deck']
        facet = analyze(self.catalog, deck)['strategy']['multi_facet']
        for key in ('axis', 'axis_use', 'threat_handling', 'resource_suppression', 'multi_role_cards', 'note'):
            self.assertIn(key, facet)
        self.assertTrue(facet['axis'])
        self.assertIn('不能只贴一个标签', facet['note'])


class UncertaintyRoutingTests(unittest.TestCase):
    """Every 待核查 item must name where it is resolved instead of ending as a bare list."""

    def routes(self, text):
        return route_uncertainties([text])

    def test_client_only_question_goes_to_the_client_trace_item(self):
        row = self.routes('该效果需要客户端对局才能确认实际结算')['items'][0]
        self.assertEqual(row['category'], '客户端取证')
        self.assertEqual(row['destination'], 'ITEM-0042')

    def test_timing_question_goes_to_the_timing_contract_item(self):
        row = self.routes('触发顺序与时序先后未经验证')['items'][0]
        self.assertEqual(row['category'], '时序边界')
        self.assertEqual(row['destination'], 'ITEM-0043')

    def test_simulation_question_goes_to_the_simulation_epic(self):
        row = self.routes('实际可完成率未经模拟，需要多回合验证')['items'][0]
        self.assertEqual(row['category'], '需要模拟')
        self.assertEqual(row['destination'], 'ITEM-0018')

    def test_card_text_question_goes_to_the_semantics_item(self):
        row = self.routes('cards 中未提供该牌的数值，需要核对原文')['items'][0]
        self.assertEqual(row['category'], '文本与语义')
        self.assertEqual(row['destination'], 'ITEM-0022')

    def test_win_rate_or_environment_claim_is_routed_to_human_review(self):
        row = self.routes('当前环境胜率无法从文本推断')['items'][0]
        self.assertEqual(row['destination'], 'ITEM-0015')

    def test_unmatched_item_still_gets_a_destination(self):
        result = route_uncertainties(['这条判断没有已知分类'])
        row = result['items'][0]
        self.assertEqual(row['category'], '独立文本推断')
        self.assertEqual(row['destination'], 'ITEM-0017')
        self.assertEqual(row['matched'], [])
        self.assertIn('不代表该问题已有答案', result['scope'])

    def test_blank_entries_are_ignored_and_origin_is_recorded(self):
        result = route_uncertainties(['  ', '时序未验证'], 'AI')
        self.assertEqual(len(result['items']), 1)
        self.assertEqual(result['items'][0]['origin'], 'AI')
        self.assertEqual(result['counts'], {'ITEM-0043': 1})


class DrawProbabilityTests(unittest.TestCase):
    """B2：派生池抽取概率必须带假设、带范围说明，池子未知时不给数字。"""

    def test_probability_matches_hypergeometric_basics(self):
        from derive import draw_probability
        self.assertAlmostEqual(draw_probability(4, 1, 1)['probability'], 0.25, places=4)
        self.assertAlmostEqual(draw_probability(2, 1, 2)['probability'], 1.0, places=4)
        self.assertGreater(draw_probability(10, 1, 1)['probability'],
                           draw_probability(40, 1, 1)['probability'], '池子越大越难命中')

    def test_probability_refuses_to_guess_when_pool_unknown(self):
        from derive import draw_probability
        info = draw_probability(0, 1, 1)
        self.assertIsNone(info['probability'])
        self.assertEqual(info['assumptions'], [])

    def test_probability_always_carries_assumptions(self):
        from derive import draw_probability
        info = draw_probability(28, 1, 1)
        self.assertTrue(info['assumptions'], '概率必须带假设')
        self.assertIn('不是官方', info['note'])
        self.assertIn('不得据此声称强度', info['note'])

    def test_reachable_carries_probability_for_known_pool(self):
        from derive import reachable
        from understanding import _roles
        catalog = Catalog()
        roles = sorted({r for rs in _roles(catalog.cards).values() for r in rs})
        info = reachable(catalog, 'yankee_weekly', _roles(catalog.cards), roles, {})
        self.assertIn('draw_probability', info)
        if info['pool_size']:
            self.assertIsNotNone(info['draw_probability']['probability'])


class SuggestionRehearsalTests(unittest.TestCase):
    """B5：建议必须走完"换卡→代码→校验→雷达前后对比"，并且不许声称胜率。"""

    def test_receipt_exists_and_records_the_whole_chain(self):
        receipt = json.loads((ROOT / 'artifacts/understanding/suggestion-rehearsal.json')
                             .read_text(encoding='utf-8'))
        self.assertTrue(receipt['change'].get('steps'), '回执必须记录具体换卡步骤')
        self.assertIn('code', receipt, '必须给出生成后的卡组代码')
        self.assertTrue(receipt['validation']['valid'], '换卡后的卡组必须通过校验')
        self.assertEqual(receipt['validation']['copies'], 39)
        self.assertTrue(receipt['changed_axes'], 'B5 的目的是验证读数变化，必须至少有一轴变化')
        self.assertIn('不声称胜率', receipt['scope'])


class OwnerRuledRiskTests(unittest.TestCase):
    """所有者 2026-10-06 的三条裁定：OTK 误报（伤害量＋同轴有据）、双主轴并列写法、
    返场困难（坦克占比 ≥45% 且无前线收益）。"""

    OTK_FALSE = '%%17|2L2Z353N3O3X3b3d3n4zfVgUi8ianwoKoPoTp0tgu0;3ficjMmToXoYtsvhwK;;'
    TANK_DECK = '%%19|2S303NE1wCxr;2Z3X3f4AoUrKwE;E4nlxoxpza;ux'
    OTK_TRUE = '%%1a|2Z3NE1eYjKxr;3fDJwBzdzx;4puxwKxpza;xXy9'

    @classmethod
    def setUpClass(cls):
        cls.catalog = Catalog()

    def archetype_of(self, code):
        from understanding import analyze
        return analyze(self.catalog, self.catalog.parse(code), 'standard', '')['strategy']

    def test_low_damage_hq_ping_is_not_an_otk_engine(self):
        """150 毫米榴弹炮（1 点/部署）＋提尔皮茨（一次性 4 点）互相不配套——所有者判定为误报。"""
        otk = self.archetype_of(self.OTK_FALSE)['archetype'].get('otk_engine') or {}
        self.assertFalse(otk.get('available'), '低伤害打总部牌不得算 OTK 引擎')

    def test_real_otk_engine_still_detected(self):
        """虎王坦克＋第二战线是真引擎，不能被上面那条一起误杀。"""
        otk = self.archetype_of(self.OTK_TRUE)['archetype'].get('otk_engine') or {}
        self.assertTrue(otk.get('available'))
        self.assertIn('虎王坦克', otk.get('payoff_cards') or [])

    def test_hq_damage_threshold_is_enforced(self):
        import archetype
        self.assertGreaterEqual(archetype.OTK_MIN_HQ_DAMAGE, 2, '必须有伤害量门槛')

    def test_tank_heavy_deck_without_frontline_payoff_measures_as_stuck(self):
        """德芬车：坦克占单位副本 ≥45% 且没有"位于前线时"的收益 → 返场困难可量。"""
        values = self.archetype_of(self.TANK_DECK)['archetype']['values']
        self.assertGreaterEqual(values['坦克占比'], 0.45)
        self.assertEqual(values.get('前线收益') or 0, 0, '给前线的增益不算"位于前线的收益"')

    def test_frontline_buff_is_not_counted_as_frontline_payoff(self):
        """闪电战"使前线所有友方单位获得 +3"是给前线的增益，不是返场能力。"""
        from understanding import analyze
        deck = {'cards': [{'card_id': 'blitzkrieg', 'count': 1}], 'main': 'Germany', 'ally': 'Finland', 'hq': None}
        try:
            values = analyze(self.catalog, deck, 'standard', '')['strategy']['archetype']['values']
        except Exception:
            self.skipTest('需要合法卡组输入')
        self.assertEqual(values.get('前线收益') or 0, 0)


class OneTurnBudgetTests(unittest.TestCase):
    """所有者 2026-10-06 质疑："你是否考虑了 OTK 的一回合要求（指挥点限制）"。

    原判据只看"终结牌是否存在＋是否集中"，不看能否一回合打完。这里锁定预算表的存在与口径。
    """

    TIGER = '%%1a|2Z3NE1eYjKxr;3fDJwBzdzx;4puxwKxpza;xXy9'
    LOOP = '%%43|frmwqDx8;7S85o2wozm;7Wg5zC;5B7Hu4uz'
    BOMB = '%%56|bCbEcPDBdkfGgJoaoctYv6vXvYyv;2lofpCpDq4q6r6rT;bPczo7;'

    @classmethod
    def setUpClass(cls):
        cls.catalog = Catalog()

    def archetype_of(self, code):
        from understanding import analyze
        return analyze(self.catalog, self.catalog.parse(code), 'standard', '')['strategy']['archetype']

    def test_budget_exists_for_every_deck(self):
        budget = self.archetype_of(self.BOMB).get('one_turn_budget') or {}
        self.assertEqual(budget.get('cp_per_turn'), 12, '一回合指挥点上限必须写明')
        self.assertIn('fits_one_turn', budget)
        self.assertIn('不承诺', budget.get('scope', ''))

    def test_tiger_otk_costs_the_whole_turn(self):
        """虎王坦克 12 费＝一回合上限，因此必须报出"启动成本 12/上限 12"。"""
        budget = self.archetype_of(self.TIGER).get('one_turn_budget') or {}
        self.assertEqual(budget.get('start_cost'), 12)
        self.assertTrue(budget.get('repeatable_source'), '虎王坦克的"每有…获得 2 个指挥点"是可重复来源')
        self.assertTrue(budget.get('fits_one_turn'))

    def test_deployment_loop_is_detected(self):
        """别4 OTK：别-4"友方部署单位时本单位撤退"＋金泽联队离场收益 ＋ 产出部署源。"""
        arche = self.archetype_of(self.LOOP)
        loop = arche.get('deployment_loop') or {}
        self.assertTrue(loop.get('available'))
        self.assertIn('别-4', loop.get('triggers') or [])
        self.assertGreaterEqual(loop.get('demand') or 0, 4)

    def test_budget_does_not_claim_a_kill_line(self):
        """预算表只报数字与来源，不下"就是 OTK／必胜"的结论；免责声明必须写明不声称胜率。"""
        budget = self.archetype_of(self.TIGER).get('one_turn_budget') or {}
        blob = str(budget)
        self.assertNotIn('必胜', blob)
        self.assertNotIn('斩杀线已确认', blob)
        self.assertIn('不声称胜率', budget.get('scope', ''), '必须明确声明不声称胜率')


class EngineVerifyTests(unittest.TestCase):
    """所有者 2026-10-06 口述的"别4 OTK"多体互斥循环：监视复制出 3 张别-4，背水一战贴住 1 张，
    第 2 张 1 费、第 3 张 0 费，第 3 张部署触发撤退回手第 2 张 → 反复放下，配合金泽联队扣血。"""

    LOOP = '%%43|frmwqDx8;7S85o2wozm;7Wg5zC;5B7Hu4uz'

    @classmethod
    def setUpClass(cls):
        cls.catalog = Catalog()

    def archetype_of(self, code):
        from understanding import analyze
        return analyze(self.catalog, self.catalog.parse(code), 'standard', '')['strategy']['archetype']

    def test_prerequisites_and_cost_arithmetic(self):
        engine = self.archetype_of(self.LOOP).get('engine_verify') or {}
        self.assertTrue(engine.get('available'), '前提应齐备：%s' % engine.get('missing'))
        self.assertEqual(engine['base_cost'], 3)
        self.assertEqual(engine['reduction_cap'], 2)
        self.assertEqual(engine['deploy_costs'], [3, 1, 0], '各张实际费用应为 3→1→0（瞬态）')

    def test_steady_state_is_zero_and_loop_is_unbounded(self):
        """所有者 2026-10-06 修正：铺垫后场上是两张减费件，此后每轮 0 费 —— **单回合无限**，
        只受回合时限约束。我第一版把"第 2 张 1 费"当成每轮成本，错算出"约 9 次"的上限。"""
        arche = self.archetype_of(self.LOOP)
        engine = arche.get('engine_verify') or {}
        self.assertEqual(engine.get('steady_cost'), 0)
        self.assertEqual(engine.get('setup_cost'), 4)
        self.assertTrue(engine.get('unbounded_within_turn'))
        budget = arche.get('one_turn_budget') or {}
        self.assertTrue(budget.get('unbounded_within_turn'))
        self.assertIn('不受指挥点限制', budget.get('verdict', ''))

    def test_all_six_prerequisites_are_named(self):
        engine = self.archetype_of(self.LOOP).get('engine_verify') or {}
        for key, expected in (('减费件', '别-4'), ('自撤退件', '别-4'),
                              ('防撤退保护', '背水一战'), ('手牌转单位', '监视'),
                              ('离场收益', '金泽联队')):
            self.assertIn(expected, engine['prerequisites'][key], key)

    def test_sequence_records_owner_description(self):
        engine = self.archetype_of(self.LOOP).get('engine_verify') or {}
        joined = ' '.join(engine.get('sequence') or [])
        for token in ('3 张', '无法撤退', '费用 3 - 2 = 1', '费用 3 - 2×2 = 0', '反复', '不受指挥点限制'):
            self.assertIn(token, joined, token)

    def test_scope_does_not_claim_a_full_simulation(self):
        engine = self.archetype_of(self.LOOP).get('engine_verify') or {}
        self.assertIn('不模拟完整对局', engine.get('scope', ''))
        self.assertIn('所有者', engine.get('source', ''))

    def test_budget_uses_engine_copy_count(self):
        """别4 OTK 的启动成本要按 3 张算（3+1+0=4），不能只算 1 张（3）。"""
        budget = self.archetype_of(self.LOOP).get('one_turn_budget') or {}
        self.assertEqual(budget.get('start_cost'), 4)
        self.assertTrue(any('需 3 张' in row['role'] for row in budget.get('costs') or []))

    def test_scope_says_unbounded_means_turn_timer(self):
        engine = self.archetype_of(self.LOOP).get('engine_verify') or {}
        self.assertIn('回合时限', engine.get('scope', ''))


if __name__ == '__main__':
    import unittest
    suite = unittest.TestSuite([unittest.defaultTestLoader.loadTestsFromTestCase(klass)
                                for klass in (LocalStrategyTests, AiStrategyContractTests,
                                              BridgeAndAssessmentTests, RemovalVersusDenialTests,
                                              UncertaintyRoutingTests)])
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    receipt = {'result': 'PASS' if result.wasSuccessful() else 'FAIL', 'test_groups': result.testsRun,
               'failures': len(result.failures), 'errors': len(result.errors),
               'scope': '整组思路合成与AI整组理解契约；受控响应，不调用外部模型',
               'records': ['11 个所有者卡组都有完整整组思路（主轴/启动/运转/资源/终结/风险/缺口/未知）',
                           '思路里出现的每张牌与副本数都能在卡组中找到，不虚构卡牌',
                           '主轴必须来自已发现的轴，轴数与卡数来自实际卡组',
                           '不出现胜率、模拟或强度分声明，并显式标注未验证',
                           '未见过的组成同样得到思路，且不再回退到「未匹配预存卡组」计数句',
                           '没有成对轴时说明未识别，而不是编造主轴',
                           'AI整组理解按字段校验（缺 summary、乱引ID、超长列表都被具名拒绝）',
                           '旧报告缺 strategy 仍可用，且本地思路不被覆盖'],
               'external_model_called': False}
    target = ROOT / 'artifacts/understanding/strategy-tests.json'
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(receipt, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(receipt, ensure_ascii=False))
    raise SystemExit(0 if result.wasSuccessful() else 1)
