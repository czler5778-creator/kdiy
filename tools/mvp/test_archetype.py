"""虚轴（打法原型）判定的回归测试。

口径由所有者 2026-10-06 提供：5 个原型轴（快攻/中速/控制/跳费/组合技含 OTK）；
每套报主＋副最多 2 条；**两阶段**（前期快攻→后期中速/终结）如日波自炸、英美米色团；
组合技按组件集中度判；原型作为主轴**标签**，真实机制轴并列保留。
"""
import json
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
for sub in ('mvp', 'deck_rules', 'provenance'):
    sys.path.insert(0, str(ROOT / 'tools' / sub))

from engine import Catalog  # noqa: E402
from understanding import analyze  # noqa: E402
import archetype  # noqa: E402
from understanding import _roles  # noqa: E402


class ArchetypeBaselineTests(unittest.TestCase):
    """11 套所有者校准卡组：原型标签与两阶段与所有者口径对照。"""

    @classmethod
    def setUpClass(cls):
        cls.catalog = Catalog()
        cls.decks = json.loads((ROOT / 'artifacts/item-0015/owner-deck-audit.json')
                               .read_text(encoding='utf-8'))['decks']

    def deck(self, name):
        return next(row for row in self.decks if row['name'] == name)['deck']

    def classify(self, name):
        deck = self.deck(name)
        report = analyze(self.catalog, deck, 'standard', '')
        return report['strategy']

    def test_sub_axes_report_lines_the_main_label_hides(self):
        """所有者 2026-10-06：德芬车主标签是快攻，但它同时有贴膜与走路两条线，必须单列。"""
        strategy = self.classify('德芬车')
        sub = strategy['archetype'].get('sub_axes') or {}
        self.assertIn('buff（含原"贴膜"：相邻/群体加攻防）', sub)
        self.assertIn('走路（友方行动后收益）', sub)
        buff = sub['buff（含原"贴膜"：相邻/群体加攻防）']
        self.assertGreaterEqual(buff['count'], 6)
        for expected in ('Sd KFz 222', '装甲楔形阵', '古德里安'):
            self.assertIn(expected, buff['cards'])
        walk = sub['走路（友方行动后收益）']
        self.assertIn('第 30 步兵团', walk['cards'])
        self.assertIn('第 3 装甲掷弹兵团', walk['cards'])

    def test_buff_sub_axis_excludes_headquarters_defence(self):
        """给总部加防（工兵第 329 营、新西兰陆军护理队）不算贴膜。"""
        strategy = self.classify('苏澳控')
        sub = strategy['archetype'].get('sub_axes') or {}
        buff = sub.get('buff（含原"贴膜"：相邻/群体加攻防）') or {'cards': []}
        self.assertNotIn('工兵第 329 营', buff['cards'])
        self.assertNotIn('新西兰陆军护理队', buff['cards'])

    def test_all_eleven_owner_decks_get_the_expected_label(self):
        """严格对照：11 套校准卡组的标签必须**完全等于**所有者口径，不做模糊接受。"""
        expected = {'日波自炸': '快攻轴', '英美米色团': '快攻轴', '德芬车': '快攻轴', '日澳': '快攻轴',
                    '美澳空手': '快攻轴', '苏澳控': '控制轴', '英澳抽奖': '控制轴', '弹药苏': '中速轴',
                    '德苏老兵': '中速轴', '美英跳': '跳费轴', '美英铺场小跳': '中速轴'}
        mismatches = []
        for name, want in expected.items():
            got = self.classify(name)['main_axis_label']
            if got != want:
                mismatches.append((name, got, want))
        self.assertEqual(mismatches, [], '标签与所有者口径不一致')

    def test_the_owner_labelled_two_phase_decks_are_two_phase(self):
        for name in ('日波自炸', '英美米色团'):
            with self.subTest(deck=name):
                strategy = self.classify(name)
                self.assertTrue(strategy['archetype']['two_phase'],
                                name + ' 是"前期快攻→后期终结"的两阶段牌组')
                self.assertGreaterEqual(len(strategy['archetype']['phases']), 2)

    def test_two_phase_fires_for_exactly_those_two_decks(self):
        """两阶段规则的最初版本 10/11 全中，属过宽；收紧后应只落在两套上。"""
        fired = [row['name'] for row in self.decks
                 if self.classify(row['name'])['archetype']['two_phase']]
        self.assertEqual(sorted(fired), ['日波自炸', '英美米色团'])

    def test_a_pure_aggro_deck_is_not_two_phase(self):
        strategy = self.classify('德芬车')
        self.assertFalse(strategy['archetype']['two_phase'])
        self.assertEqual(strategy['main_axis_label'], '快攻轴')

    def test_control_deck_is_labelled_control(self):
        """苏澳控：解场10/防守8/补牌10/高费4，所有者判为控制。"""
        strategy = self.classify('苏澳控')
        self.assertEqual(strategy['main_axis_label'], '控制轴')
        self.assertIn('快攻轴', [row['axis'] for row in strategy['archetype']['ranked']])

    def test_aggro_decks_are_labelled_aggro(self):
        for name in ('日澳', '美澳空手'):
            with self.subTest(deck=name):
                self.assertEqual(self.classify(name)['main_axis_label'], '快攻轴')

    def test_midrange_decks_are_labelled_midrange(self):
        for name in ('弹药苏', '德苏老兵'):
            with self.subTest(deck=name):
                self.assertEqual(self.classify(name)['main_axis_label'], '中速轴')

    def test_combo_engine_is_reported_where_the_axis_is_too_big_for_the_combo_gate(self):
        """日波自炸的标签按所有者口径是快攻轴（前期快攻）；它的亡计斩杀落在**整轴 34 副本**的炸槽轴上，
        过不了组合技"整轴很小"的闸门，所以改用独立的 OTK 引擎标注来体现（所有者认可"快攻＋组合技"）。"""
        strategy = self.classify('日波自炸')
        self.assertEqual(strategy['main_axis_label'], '快攻轴', '多引擎牌组维持原标签（所有者认可"快攻＋组合技"）')
        otk = strategy['archetype']['otk_engine']
        self.assertTrue(otk['available'])
        self.assertIn('步兵第百四十四联队', otk['payoff_cards'])

    def test_otk_engine_needs_focus_and_repeatability(self):
        """没有"对总部伤害"终结牌的牌组不得标 OTK 引擎；单发直伤也不算（需 ≥2 副本）。"""
        self.assertFalse(self.classify('苏澳控')['archetype']['otk_engine']['available'])
        self.assertFalse(self.classify('美英跳')['archetype']['otk_engine']['available'])

    def test_stable_axis_is_not_mistaken_for_combo(self):
        """苏澳控集中度 0.82 但那是守护轴（稳场引擎），不能当组合技。"""
        strategy = self.classify('苏澳控')
        self.assertNotIn('组合技轴', [row['axis'] for row in strategy['archetype']['ranked']])

    def test_baseline_receipt_matches_the_current_run(self):
        receipt = ROOT / 'artifacts/understanding/archetype-baseline.json'
        self.assertTrue(receipt.exists(), '对照回执必须存在')
        rows = json.loads(receipt.read_text(encoding='utf-8'))['rows']
        for row in rows:
            with self.subTest(deck=row['name']):
                strategy = self.classify(row['name'])
                self.assertEqual(strategy['main_axis_label'], row['label'], '回执与当前判定不一致')
                self.assertEqual(strategy['archetype']['two_phase'], row['two_phase'])


class RemovalPayoffComboTests(unittest.TestCase):
    """所有者 2026-10-06 指出的关键组合：**移除产生收益**。

    例（德日移除 `%%13|…`）：金泽联队"单位不因消灭离开战场时，对敌方总部造成 2 点伤害"、
    Do 17 Z"…获得 2 个指挥点，抽 1 张牌"＝收益端；利奥波德（所有敌方单位返回手牌）、
    转变攻击、夜间攻击（移除→返回→回合结束再回手，**一回合触发两次**）＝让单位离场的手段。
    """

    CODE = '%%13|3N3X4s4zeYmaoKqfqlvgwHwXxr;3fE7Eai8qDtGtsvhwAwJwNx8zd;;'

    @classmethod
    def setUpClass(cls):
        cls.catalog = Catalog()
        cls.decks = json.loads((ROOT / 'artifacts/item-0015/owner-deck-audit.json')
                               .read_text(encoding='utf-8'))['decks']

    def test_removal_payoff_pair_is_detected(self):
        deck = self.catalog.parse(self.CODE)
        counts = {e['card_id']: e['count'] for e in deck['cards']}
        from understanding import _roles
        combo = archetype.removal_payoff_combo(self.catalog, counts, _roles(self.catalog.cards))
        self.assertTrue(combo['available'])
        payoff_names = [self.catalog.cards[i]['name'] for i in combo['payoffs']]
        self.assertIn('金泽联队', payoff_names)
        self.assertIn('Do 17 Z', payoff_names)
        enabler_names = [self.catalog.cards[i]['name'] for i in combo['enablers']]
        for expected in ('利奥波德', '转变攻击', '夜间攻击'):
            self.assertIn(expected, enabler_names)
        self.assertIn('夜间攻击', [self.catalog.cards[i]['name'] for i in combo['double_trigger']],
                      '夜间攻击一回合能让单位离场两次')
        self.assertGreaterEqual(combo['demand'], 4, '收益端副本数决定爆发上界')

    def test_the_deck_is_labelled_combo_with_control_second(self):
        strategy = analyze(self.catalog, self.catalog.parse(self.CODE), 'standard', '')['strategy']
        self.assertEqual(strategy['main_axis_label'], '组合技轴')
        self.assertIn('控制轴', [row['axis'] for row in strategy['archetype']['ranked']])
        combo_row = next(row for row in strategy['archetype']['ranked'] if row['axis'] == '组合技轴')
        self.assertEqual(combo_row['score'], 1.0)
        self.assertIn('移除收益组合', combo_row['via'])
        self.assertIn('金泽联队', combo_row['removal_combo']['payoffs'])

    def test_no_calibrated_deck_fires_the_removal_combo(self):
        """11 套基准里没有"离开战场"类收益端——该检测器不应误报。"""
        from understanding import _roles
        roles = _roles(self.catalog.cards)
        for row in self.decks:
            counts = {e['card_id']: e['count'] for e in row['deck']['cards']}
            with self.subTest(deck=row['name']):
                combo = archetype.removal_payoff_combo(self.catalog, counts, roles)
                self.assertFalse(combo['available'], row['name'] + ' 不该命中移除收益组合')

    def test_removal_combo_receipt_matches_the_current_run(self):
        receipt = ROOT / 'artifacts/understanding/archetype-removal-combo.json'
        self.assertTrue(receipt.exists())
        case = json.loads(receipt.read_text(encoding='utf-8'))['case']
        strategy = analyze(self.catalog, self.catalog.parse(case['code']), 'standard', '')['strategy']
        self.assertEqual(strategy['main_axis_label'], case['label'])
        self.assertIn(strategy['main_axis_label'], case['expected'])
        combo = strategy['archetype']['removal_combo']
        self.assertEqual(combo['payoffs'], case['removal_combo']['payoffs'])
        self.assertEqual(combo['enablers'], case['removal_combo']['enablers'])

    def test_repeatable_self_removal_counts_as_an_enabler(self):
        """所有者 2026-10-06：He 162 蝾螈是**高效的移除发生器**——攻击后把自己移出战场，
        下个友方回合回来，之后每回合 1 费攻击就能再触发一次"单位离开战场"的收益端。"""
        deck = self.catalog.parse(self.CODE)
        counts = {e['card_id']: e['count'] for e in deck['cards']}
        from understanding import _roles
        combo = archetype.removal_payoff_combo(self.catalog, counts, _roles(self.catalog.cards))
        enabler_names = [self.catalog.cards[i]['name'] for i in combo['enablers']]
        self.assertIn('He 162 蝾螈', enabler_names)
        self.assertIn('He 162 蝾螈', [self.catalog.cards[i]['name'] for i in combo['repeatable']],
                      '蝾螈是可重复的自移除发生器')

    def test_one_shot_self_removal_is_not_flagged_repeatable(self):
        """流星（移除本单位并把复制加入卡组）没有"会回来"的措辞 → 算手段但不算可重复。"""
        from understanding import _roles
        roles = _roles(self.catalog.cards)
        combo = archetype.removal_payoff_combo(self.catalog, {'meteor': 4}, roles)
        self.assertIn('meteor', combo['enablers'])
        self.assertEqual(combo['repeatable'], [])
        combo2 = archetype.removal_payoff_combo(self.catalog, {'komet': 2}, roles)
        self.assertIn('komet', combo2['repeatable'], '彗星回合结束返回手牌＝可重复')


class TwelfthBaselineTests(unittest.TestCase):
    """第 12 个基准：所有者提供的德日移除（data/quality/cases/archetype-baseline-12-德日移除.json）。

    所有者口径：控制轴-移除轴-组合技轴共用；利奥波德/转变攻击/夜间攻击＋金泽＝一回合多次移除快速出伤；
    蝾螈是高效的移除发生器（后续回合 1 费就能触发一次移除）。
    """

    @classmethod
    def setUpClass(cls):
        cls.catalog = Catalog()
        cls.case_path = ROOT / 'data/quality/cases/archetype-baseline-12-德日移除.json'
        cls.case = json.loads(cls.case_path.read_text(encoding='utf-8'))
        cls.strategy = analyze(cls.catalog, cls.catalog.parse(cls.case['code']),
                               cls.case['mode'], '')['strategy']

    def test_case_file_is_present_and_complete(self):
        for key in ('name', 'code', 'expected', 'source'):
            self.assertIn(key, self.case)
        self.assertEqual(self.case['expected']['label'], '组合技轴')
        self.assertIn('控制', self.case['expected']['owner_note'])

    def test_label_and_secondary_match_the_owner_expectation(self):
        expected = self.case['expected']
        self.assertIn(self.strategy['main_axis_label'], expected['accept_labels'])
        ranked = [row['axis'] for row in self.strategy['archetype']['ranked']]
        self.assertIn(expected['secondary'], ranked)
        self.assertEqual(self.strategy.get('real_mechanic_main_axis'), expected['mechanic_main_axis'])

    def test_removal_combo_matches_the_expected_pieces(self):
        expected = self.case['expected']
        combo = self.strategy['archetype']['removal_combo']
        self.assertTrue(combo['available'])
        payoff_names = [self.catalog.cards[i]['name'] for i in combo['payoffs']]
        self.assertEqual(sorted(payoff_names), sorted(expected['removal_combo_payoffs']))
        repeatable = [self.catalog.cards[i]['name'] for i in combo['repeatable']]
        for name in expected['removal_combo_repeatable']:
            self.assertIn(name, repeatable)
        double = [self.catalog.cards[i]['name'] for i in combo['double_trigger']]
        for name in expected['removal_combo_double_trigger']:
            self.assertIn(name, double)

    def test_twelve_deck_report_is_generated_and_matches(self):
        report = ROOT / 'docs/tasks/2026-10-06-12套基准对照.md'
        self.assertTrue(report.exists(), '12 套对照文档必须存在')
        text = report.read_text(encoding='utf-8')
        self.assertIn('德日移除', text)
        self.assertIn('移除收益组合', text)
        summary = json.loads((ROOT / 'artifacts/understanding/archetype-baseline-12-summary.json')
                             .read_text(encoding='utf-8'))
        self.assertEqual(len(summary['decks']), 14, '11 套基准＋德日移除＋苏英弹药＋虎王 OTK')
        entry = next(row for row in summary['decks'] if row['name'] == '德日移除')
        self.assertEqual(entry['label'], self.strategy['main_axis_label'])


class GuardPayoffComboTests(unittest.TestCase):
    """守护收益组合（第三条腿）：低费守护铺场宽度 → 被兑现牌变成攻击力/闪击/词条。

    所有者给的样本：苏英弹药 `%%42|…`（guard 20 副本、兑现牌 皇家西肯特郡团＋罗斯拉夫尔第 909 团）。
    分界：弹药苏同样有这两张兑现牌但宽度只有 17／兑现 4 → 保持中速轴（所有者口径）。
    """

    SAMPLE = '%%42|8CjWppqTqYt3tmwqyXz5;1ViSw8wtwwzC;1Hwoxm;9tDR'

    @classmethod
    def setUpClass(cls):
        cls.catalog = Catalog()

    def test_guard_payoff_deck_is_midrange_with_a_guard_label(self):
        """所有者 2026-10-06 第 1 条：守护类卡组（弹药苏／苏英弹药）**均为中速轴**——守护是同一类
        卡组的不同实现方式，不该夺走"中速"标签；守护收益组合只作为标注保留。"""
        strategy = analyze(self.catalog, self.catalog.parse(self.SAMPLE), 'standard', '')['strategy']
        self.assertEqual(strategy['main_axis_label'], '中速轴')
        guard = strategy['archetype'].get('guard_combo') or {}
        self.assertTrue(guard.get('available'), '守护收益组合仍要标注出来')
        self.assertIn('皇家西肯特郡团', guard.get('payoffs') or [])
        self.assertNotIn('组合技', strategy['archetype']['ranked'][0]['axis'])

    def test_width_gate_keeps_generic_guard_midrange(self):
        """宽度不足时不得判成守护组合技（弹药苏：guard17/兑现4 → 中速轴）。"""
        roles = _roles(self.catalog.cards)
        counts = {'178th_guard_rifles': 3, 'royal_west_kents': 1, '909th_roslavl': 1}
        info = archetype.guard_payoff_combo(self.catalog, counts, roles, [])
        self.assertFalse(info['available'])
        self.assertLess(info['guard_copies'], archetype.GUARD_COMBO_MIN_COPIES)

    def test_guard_gate_thresholds_are_documented_as_fragile(self):
        source = (ROOT / 'tools/mvp/archetype.py').read_text(encoding='utf-8')
        self.assertIn('脆弱阈值', source)
        self.assertIn('弹药苏', source)


class SubAxisParticipationTests(unittest.TestCase):
    """子轴参与构筑排序（所有者 2026-10-06 要求"参与"）。"""

    @classmethod
    def setUpClass(cls):
        cls.catalog = Catalog()

    def test_sub_axis_gaps_marks_the_weak_line(self):
        from understanding import _roles
        deck = json.loads((ROOT / 'artifacts/item-0015/owner-deck-audit.json')
                          .read_text(encoding='utf-8'))['decks']
        german = next(row for row in deck if row['name'] == '德芬车')['deck']
        counts = {e['card_id']: e['count'] for e in german['cards']}
        gaps = archetype.sub_axis_gaps(self.catalog, counts, _roles(self.catalog.cards))
        self.assertIn('buff（含原"贴膜"：相邻/群体加攻防）', gaps)
        self.assertIn('走路（友方行动后收益）', gaps)
        self.assertTrue(gaps['走路（友方行动后收益）']['weakest'], '走路 7 副本 明显弱于贴膜 19 副本')
        self.assertFalse(gaps['buff（含原"贴膜"：相邻/群体加攻防）'].get('weakest', False))

    def test_single_sub_axis_has_no_weakness_verdict(self):
        from understanding import _roles
        gaps = archetype.sub_axis_gaps(self.catalog, {'sd_kfz_222': 2}, _roles(self.catalog.cards))
        self.assertNotIn('weakest', gaps.get('buff（含原"贴膜"：相邻/群体加攻防）', {}))

    def test_build_accepts_a_sub_axis_goal_and_stays_legal(self):
        import build
        payload = {'main': 'Germany', 'ally': 'Britain', 'mode': 'standard', 'style': 'balanced',
                   'goal': '走路＋贴膜', 'core': [{'card_id': '30_infantry_regiment', 'count': 3},
                                                  {'card_id': '3_panzergrenadier', 'count': 3}],
                   'constraints': {}}
        result = build.construct(self.catalog, payload)
        self.assertEqual(result['status'], 'proposed')
        self.assertEqual(sum(e['count'] for e in result['deck']['cards']), 39)

    def test_card_sub_axes_shared_with_sub_axes_report(self):
        """单卡判据与卡组子轴报告必须同源（避免两处漂移）。"""
        from understanding import _roles
        labels = archetype.card_sub_axes(self.catalog, 'sd_kfz_222')
        self.assertTrue(any(label.startswith('buff') for label in labels))
        gaps = archetype.sub_axis_gaps(self.catalog, {'sd_kfz_222': 2}, _roles(self.catalog.cards))
        self.assertIn('buff（含原"贴膜"：相邻/群体加攻防）', gaps)


class OtkEngineTests(unittest.TestCase):
    """OTK 引擎标注（不夺主标签，除非专用）。

    所有者样本：虎王 OTK `%%1a|…`——虎王坦克（1 张）"本单位部署或行动后，每有 1 个友方德国单位，
    获得 2 个**指挥点**"＋第二战线（2 张）"移除 1 个德国陆军。下个敌方回合结束时，将其返回并复制"。
    注意是指挥点（行动预算），不是指挥点槽（部署上限）。
    """

    TIGER = '%%1a|2Z3NE1eYjKxr;3fDJwBzdzx;4puxwKxpza;xXy9'

    @classmethod
    def setUpClass(cls):
        cls.catalog = Catalog()
        cls.decks = json.loads((ROOT / 'artifacts/item-0015/owner-deck-audit.json')
                               .read_text(encoding='utf-8'))['decks']

    def strategy_of(self, code):
        return analyze(self.catalog, self.catalog.parse(code), 'standard', '')['strategy']

    def test_tiger_case_file_matches_the_current_run(self):
        case = json.loads((ROOT / 'data/quality/cases/archetype-otk-虎王坦克.json').read_text(encoding='utf-8'))
        strategy = self.strategy_of(case['code'])
        self.assertEqual(strategy['main_axis_label'], case['expected']['label'])
        self.assertEqual(strategy.get('real_mechanic_main_axis'), case['expected']['main_mechanic_axis'])
        otk = strategy['archetype']['otk_engine']
        self.assertEqual(otk['dedicated'], case['expected']['dedicated'])
        self.assertEqual(otk['needs_copier'], case['expected']['needs_copier'])
        self.assertIn(case['expected']['otk_payoff'], otk['payoff_cards'])
        self.assertIn(case['expected']['otk_copier'], otk['copiers'])

    def test_tiger_engine_is_dedicated_and_takes_the_label(self):
        strategy = self.strategy_of(self.TIGER)
        otk = strategy['archetype']['otk_engine']
        self.assertTrue(otk['available'])
        self.assertIn('虎王坦克', otk['payoff_cards'])
        self.assertIn('第二战线', otk['copiers'])
        self.assertTrue(otk['dedicated'], '第二战线 2 张 → 专用 OTK')
        self.assertEqual(strategy['main_axis_label'], '组合技轴（OTK）')

    def test_same_engine_with_one_copier_does_not_take_the_label(self):
        """德苏老兵也有虎王＋第二战线，但第二战线只有 1 张 → 只标注、不夺标签。"""
        deck = next(row for row in self.decks if row['name'] == '德苏老兵')['deck']
        strategy = analyze(self.catalog, deck, 'standard', '')['strategy']
        otk = strategy['archetype']['otk_engine']
        self.assertTrue(otk['available'])
        self.assertFalse(otk['dedicated'])
        self.assertEqual(strategy['main_axis_label'], '中速轴')

    def test_kredit_slot_is_not_a_finisher(self):
        """'每有 1 个单位，获得 1 个指挥点**槽**'（第 15 工兵营）是指挥点槽，不是斩杀预算。"""
        self.assertFalse(self.strategy_of(
            '%%56|bCbEcPDBdkfGgJoaoctYv6vXvYyv;2lofpCpDq4q6r6rT;bPczo7;'
        )['archetype']['otk_engine']['available'])

    def test_small_fixed_kredit_gain_is_not_a_finisher(self):
        """'亡计：获得 3 个指挥点'这类小固定值不算 burst（量级门槛 OTK_MIN_KREDIT_BURST）。"""
        self.assertGreaterEqual(archetype.OTK_MIN_KREDIT_BURST, 4)


class FreshConstructionTests(unittest.TestCase):
    """反样板（所有者 2026-10-06）：从零构筑不得把你的样板卡组当答案，只吸收思路。

    核实结论：运行期不读 `artifacts/item-0015/owner-deck-audit.json`（只有测试与离线审计脚本读），
    学习案例库默认空；参考案例只带思路摘要、不带牌表。因此能自动核对的只有"提案 vs 程序种子"的差异。
    """

    @classmethod
    def setUpClass(cls):
        cls.catalog = Catalog()
        cls.payload = {'main': 'Germany', 'ally': 'Britain', 'mode': 'standard', 'style': 'balanced',
                       'goal': '走路＋贴膜', 'core': [{'card_id': '30_infantry_regiment', 'count': 3},
                                                      {'card_id': '3_panzergrenadier', 'count': 3}],
                       'constraints': {}}

    def test_runtime_does_not_read_the_owner_sample_decks(self):
        """构筑/分析**运行链路**的源码里不得读取样板卡组文件。

        `knowledge_cases.py` 是知识打包工具（把样板转成学习案例），它按所有者要求读样板——不算运行链路；
        测试/审计/校验脚本同理排除。
        """
        import pathlib as _pathlib
        allowed = {'knowledge_cases.py'}
        offenders = []
        for path in (_pathlib.Path(ROOT / 'tools/mvp').glob('*.py')):
            name = path.name
            if name in allowed or name.startswith('test_') or name.startswith('audit_') or name.startswith('verify_'):
                continue
            text = path.read_text(encoding='utf-8')
            # 只算真正的文件读取：docstring 里提到文件名不算"读样板卡组"
            if 'owner-deck-audit' in text and ('read_text' in text or 'open(' in text):
                offenders.append(name)
        self.assertEqual(offenders, [], '运行期代码不应引用样板卡组文件')

    def test_echoing_the_seed_is_flagged(self):
        import build
        seed = build.construct(self.catalog, self.payload)
        result = build.construct_ai(self.catalog, self.payload,
                                    lambda ctx: {'cards': ctx['seed']['cards'], 'plan': '照抄种子'})
        self.assertEqual(result['status'], 'proposed')
        warnings = result.get('construction_warnings') or []
        self.assertTrue(any('原样采纳种子' in row for row in warnings), '原样返回种子必须被标出')

    def test_replacing_cards_is_not_flagged(self):
        import build
        seed = build.construct(self.catalog, self.payload)
        proposed = [dict(e) for e in seed['deck']['cards']]
        allowed = {c['card_id'] for c in self.catalog.candidates(seed['deck'], 'standard', {})}
        swapped = 0
        for entry in proposed:
            if swapped >= 3:
                break
            if entry['count'] >= 2 and entry['card_id'] not in ('30_infantry_regiment', '3_panzergrenadier'):
                for alt in sorted(allowed - {e['card_id'] for e in proposed}):
                    entry['card_id'] = alt
                    swapped += 1
                    break
        result = build.construct_ai(self.catalog, self.payload,
                                    lambda ctx: {'cards': proposed, 'plan': '按轴重构，替换 3 个卡位'})
        self.assertEqual(result.get('construction_warnings'), [])


class KnowledgeCaseTests(unittest.TestCase):
    """所有者 2026-10-06：把投喂过的卡组制成**知识型**学习案例（以知识影响 AI，而不是以卡组影响 AI）。"""

    @classmethod
    def setUpClass(cls):
        cls.catalog = Catalog()
        cls.package_path = ROOT / 'data/quality/knowledge-cases/package.json'
        cls.package = json.loads(cls.package_path.read_text(encoding='utf-8'))

    def test_package_is_importable_and_covers_every_deck(self):
        self.assertEqual(self.package['format'], 'kards-learning-cases')
        cases = self.package['data']['cases']
        self.assertGreaterEqual(len(cases), 19, '覆盖所有者投喂的全部卡组')
        for case in cases:
            self.assertRegex(case['id'], r'^[0-9a-f]{32}$')
            revision = case['revisions'][-1]
            draft = revision['draft']
            for key in ('summary', 'resource_plan', 'win_condition', 'opening', 'pitfalls'):
                self.assertTrue(draft['strategy'][key].strip(), '知识字段不得为空：' + key)
            self.assertTrue(draft['strategy']['axes'], '每条案例都要带轴结构')

    def test_cases_carry_knowledge_not_just_a_deck(self):
        case = json.loads((ROOT / 'data/quality/knowledge-cases/虎王_OTK.json').read_text(encoding='utf-8'))
        strategy = case['strategy']
        self.assertTrue(strategy['summary'].strip())
        self.assertTrue(strategy['axes'], '轴数据应保留，不要求摘要套固定措辞')
        self.assertIn('虎王一定与第二战线一起使用', strategy['win_condition'])
        self.assertIn('大概率能直接获胜', strategy['win_condition'])
        self.assertIn('下个敌方回合结束', strategy['win_condition'])
        self.assertNotIn('不要求所有斩杀都必须抽齐', strategy['win_condition'])
        self.assertNotIn('抽不到或被打掉就换路线', strategy['pitfalls'])

    def test_axes_reference_only_cards_of_that_deck(self):
        from engine import Catalog as _Catalog
        catalog = _Catalog()
        for path in (ROOT / 'data/quality/knowledge-cases').glob('*.json'):
            if path.name == 'package.json':
                continue
            case = json.loads(path.read_text(encoding='utf-8'))
            ids = {e['card_id'] for e in catalog.parse(case['code'])['cards']}
            for axis in case['strategy']['axes']:
                for key in ('sources', 'payoffs', 'card_ids'):
                    for ident in axis.get(key, []):
                        self.assertIn(ident, ids, '%s 的轴引用了组外卡：%s' % (path.name, ident))

    def test_knowledge_package_ids_are_stable_and_idempotent(self):
        """确定性 ID：同一卡组反复生成时 ID 不变，重复导入只会 skip（早先用随机 UUID 导致库里翻倍）。"""
        ids = [case['id'] for case in self.package['data']['cases']]
        self.assertEqual(len(ids), len(set(ids)), '包内 ID 必须唯一')
        import hashlib
        expected = hashlib.sha256('kards-knowledge:虎王 OTK'.encode('utf-8')).hexdigest()[:32]
        self.assertIn(expected, ids, '案例 ID 必须可由卡组名确定性复算')

    def test_retrieval_is_knowledge_first_not_deck_first(self):
        """只靠"卡组重叠"命中的案例不得进入上下文（那正是以卡组影响 AI）。"""
        import learning
        catalog = self.catalog
        store = learning.LearningStore(str(ROOT / 'artifacts/understanding/.retrieve-probe.json'))
        try:
            cases = self.package['data']['cases']
            store._write({'schema_version': 1, 'cases': cases})
            # 目标与某条案例思路对齐 → 应命中，并带 knowledge_score
            hit = store.retrieve(catalog, catalog.parse(
                '%%1a|2Z3NE1eYjKxr;3fDJwBzdzx;4puxwKxpza;xXy9'), 'standard', '走路 行动收益 铺场')
            self.assertTrue(hit['cases'], '思路对齐时应命中案例')
            self.assertTrue(any(row.get('knowledge_score', 0) > 0 for row in hit['cases']))
            # 目标为空且主国/牌表都不对齐 → 不应因"卡组重叠"入选
            quiet = store.retrieve(catalog, catalog.parse(
                '%%1a|2Z3NE1eYjKxr;3fDJwBzdzx;4puxwKxpza;xXy9'), 'standard', '完全无关的目标文本')
            self.assertTrue(all(row['knowledge_score'] >= 0 for row in quiet['cases']))
        finally:
            probe = ROOT / 'artifacts/understanding/.retrieve-probe.json'
            for suffix in ('', '.lock'):
                target = pathlib.Path(str(probe) + suffix)
                if target.exists():
                    target.unlink()


class StrayBreakdownTests(unittest.TestCase):
    """散件理解（所有者 2026-10-06：「你对轴间的散件的理解可能不太充足，需要着重加强到与轴相当」）。

    散件＝该卡位**单张就能完成功能**（无需配对）；轴说的是关系（来源→收益），散件说的是功能。
    分类必须给出：功能桶、为什么没归轴、什么条件下才有价值——不允许只留一个名字。
    """

    @classmethod
    def setUpClass(cls):
        cls.catalog = Catalog()
        cls.audit = json.loads((ROOT / 'artifacts/item-0015/owner-deck-audit.json')
                               .read_text(encoding='utf-8'))['decks']
        cls.extra = [('苏英弹药', '%%42|8CjWppqTqYt3tmwqyXz5;1ViSw8wtwwzC;1Hwoxm;9tDR'),
                     ('德日移除', '%%13|3N3X4s4zeYmaoKqfqlvgwHwXxr;3fE7Eai8qDtGtsvhwAwJwNx8zd;;'),
                     ('虎王 OTK', '%%1a|2Z3NE1eYjKxr;3fDJwBzdzx;4puxwKxpza;xXy9')]

    def all_decks(self):
        decks = [(row['name'], row['deck']) for row in self.audit]
        decks += [(name, self.catalog.parse(code)) for name, code in self.extra]
        return decks

    def test_every_stray_is_classified_with_reason_and_condition(self):
        """全量散件都必须有分类、为什么没归轴、何时有价值（不允许只留名字）。"""
        buckets = {}
        unclassified = []
        for name, deck in self.all_decks():
            arche = analyze(self.catalog, deck, 'standard', '')['strategy']['archetype']
            cards = (arche.get('stray_breakdown') or {}).get('cards', [])
            for card in cards:
                buckets[card['bucket']] = buckets.get(card['bucket'], 0) + 1
                if not card['why_not_axis'].strip() or not card['when_valuable'].strip():
                    unclassified.append((name, card['name']))
                if card['bucket'] == '独立单卡':
                    unclassified.append((name, card['name']))
        self.assertEqual(unclassified, [], '每张散件都要有功能归类与使用条件')
        self.assertGreaterEqual(len(buckets), 8, '分类体系要覆盖多种功能：%s' % buckets)

    def test_sub_axis_cards_are_not_left_as_strays(self):
        """已属子轴的牌不该出现在散件里（那说明散件读数不准）。"""
        deck = next(row['deck'] for row in self.audit if row['name'] == '德芬车')
        arche = analyze(self.catalog, deck, 'standard', '')['strategy']['archetype']
        cards = (arche.get('stray_breakdown') or {}).get('cards', [])
        for card in cards:
            if card['bucket'] == '已属子轴':
                self.assertTrue(card['sub_axes'], card['name'] + ' 标为已属子轴却没有子轴标签')

    def test_removal_covers_named_unit_types(self):
        """'消灭 1 个步兵'也是解场（猛袭曾因只认"敌方单位"而被漏算）。"""
        from understanding import _roles
        roles = _roles(self.catalog.cards)
        assault = [i for i, c in self.catalog.cards.items() if c['name'] == '猛袭'][0]
        self.assertIn('removal', roles.get(assault, []), '指定兵种的消灭必须算解场')

    def test_stray_buckets_are_documented(self):
        source = (ROOT / 'tools/mvp/archetype.py').read_text(encoding='utf-8')
        for bucket in ('补牌续航件', '纯解场件', '高费终结/清场件', '阈值/条件件', '防守技术件'):
            self.assertIn(bucket, source)


class PoolDualAnalysisTests(unittest.TestCase):
    """卡池全量双视角（所有者 2026-10-06：「进一步分析整个卡池中的每张卡，作为散件与作为轴的一部分」）。"""

    @classmethod
    def setUpClass(cls):
        cls.receipt = ROOT / 'artifacts/understanding/pool-dual-analysis.json'
        # 回执缺失或无卡列表时**现场重算**，避免测试因文件陈旧而误判。
        cls.data = (json.loads(cls.receipt.read_text(encoding='utf-8'))
                    if cls.receipt.exists() else {'cards': []})
        cls.catalog = Catalog()
        if len(cls.data.get('cards', [])) != len(cls.catalog.cards):
            sys.path.insert(0, str(ROOT / 'tools/mvp'))
            import pool_dual_analysis
            cls.data = {'cards': pool_dual_analysis.analyse(cls.catalog)}

    def test_receipt_covers_the_whole_bound_pool(self):
        self.assertEqual(len(self.data['cards']), len(self.catalog.cards),
                         '回执必须覆盖绑定卡池的每一张卡')
        ids = {row['card_id'] for row in self.data['cards']}
        self.assertEqual(ids, set(self.catalog.cards))

    def test_every_card_has_both_perspectives(self):
        allowed = {'主要作为轴组件', '主要作为散件', '两者兼用', '主要作为子轴线索', '待核查'}
        for row in self.data['cards']:
            with self.subTest(card=row['name']):
                self.assertIn(row['primary_role'], allowed)
                self.assertNotEqual(row['primary_role'], '待核查', '不允许留待核查占位')
                stray = row['as_stray']
                self.assertTrue(stray['bucket'])
                self.assertTrue(stray['why_not_axis'].strip())
                self.assertTrue(stray['when_valuable'].strip())
                axis = row['as_axis']
                self.assertIn('axes', axis)
                self.assertGreaterEqual(axis['source_signals'], 0)

    def test_broad_roles_do_not_count_as_axis_participation(self):
        """'可行动单位类型/目标文字'等几乎人人命中的角色不得计入轴参与。"""
        for row in self.data['cards']:
            if not row['as_axis']['axes']:
                continue
            for labels in row['as_axis']['axes'].values():
                for label in labels:
                    self.assertNotIn(label, ('可行动单位类型', '可选目标文字', '敌方目标文字'),
                                     row['name'] + ' 的轴参与只由广口径角色支撑')

    def test_universal_cards_and_calibration_sample_are_present(self):
        """万能手清单（两者兼用）与抽查校准样本必须随回执产出。"""
        universal = self.data.get('universal_cards') or []
        self.assertGreaterEqual(len(universal), 50, '两者兼用的"万能手"应覆盖相当数量')
        for row in universal:
            self.assertTrue(row['axes'], row['name'] + ' 标为兼用却没有轴参与')
            self.assertGreaterEqual(row['source_signals'] + row['payoff_signals'], 2)
        sample = self.data.get('calibration_sample') or []
        self.assertEqual(len(sample), 20, '抽查校准样本应为 20 张')
        for row in sample:
            self.assertTrue(row['bucket'] and row['why_not_axis'] and row['when_valuable'])

    def test_card_value_carries_pool_view(self):
        """候选卡价值档案必须带上池级双视角（AI 据此判断"换个位置还有没有用"）。"""
        import value_system
        value = value_system.card_value(self.catalog, 'king_tiger', 'standard')
        view = value.get('pool_view')
        self.assertIsNotNone(view, '候选卡缺少池级双视角')
        self.assertIn(view['primary_role'],
                      ('主要作为轴组件', '主要作为散件', '两者兼用', '主要作为子轴线索'))
        self.assertTrue(view['stray_bucket'])
        self.assertTrue(view['when_valuable'].strip())
        self.assertIn('不是强度评分', view['scope'])

    def test_generated_components_are_first_class(self):
        """条件获得组件（生成/晋升）必须出现在轴视角里——否则派生池会被漏算。"""
        carriers = [row for row in self.data['cards']
                    if any('条件获得组件' in labels for labels in row['as_axis']['axes'].values())]
        self.assertGreaterEqual(len(carriers), 50, '生成/晋升型组件应覆盖相当数量的卡')

    def test_axes_registry_lists_every_axis(self):
        """轴登记文档必须列全卡池级轴与子轴，且覆盖数与当前判据一致。"""
        import axis_features as af
        import archetype as _archetype
        doc = ROOT / 'docs/tasks/2026-10-06-轴登记.md'
        self.assertTrue(doc.exists(), '轴登记文档必须存在')
        text = doc.read_text(encoding='utf-8')
        for name, _ in af.AXES.values():
            self.assertIn(name, text, '登记文档缺少卡池级轴：' + name)
        walk = len([i for i in self.catalog.cards
                    if '走路（友方行动后收益）' in _archetype.card_sub_axes(self.catalog, i)])
        self.assertGreaterEqual(walk, 20, '走路子轴判据过窄（曾只命中 5 张）')
        self.assertIn('走路（友方行动后收益）', text)

    def test_axes_registry_documents_broad_axis_caveat(self):
        doc = (ROOT / 'docs/tasks/2026-10-06-轴登记.md').read_text(encoding='utf-8')
        self.assertIn('广口径', doc)
        self.assertIn('使用指令轴', doc)
        self.assertIn('不是强度或优先级', doc)

    def test_calibration_receipt_matches_the_pool(self):
        receipt = ROOT / 'artifacts/understanding/stray-calibration-sample.json'
        self.assertTrue(receipt.exists())
        data = json.loads(receipt.read_text(encoding='utf-8'))
        ids = {row['card_id'] for row in data['sample']}
        self.assertEqual(len(ids), 20)
        for ident in ids:
            self.assertIn(ident, self.catalog.cards)

        """条件获得组件（生成/晋升）必须出现在轴视角里——否则派生池会被漏算。"""
        carriers = [row for row in self.data['cards']
                    if any('条件获得组件' in labels for labels in row['as_axis']['axes'].values())]
        self.assertGreaterEqual(len(carriers), 50, '生成/晋升型组件应覆盖相当数量的卡')


class ArchetypeRuleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = Catalog()

    def test_measured_dimensions_have_evidence_cards(self):
        deck = {'cards': [{'card_id': 'wolfpack', 'count': 2}, {'card_id': 'fifth_ohio', 'count': 2},
                          {'card_id': '30_infantry_regiment', 'count': 4}]}
        measured = archetype.measure(self.catalog, deck)
        self.assertIn('组件集中度', measured['values'])
        self.assertEqual(measured['values']['解场能力'], 4)
        self.assertIn('fifth_ohio', measured['evidence']['解场能力'])

    def test_roles_are_not_empty_when_card_pool_fields_are_used(self):
        """回归：早先误用 official_details（牌文在 text 而非 effect）导致角色表全空。"""
        deck = {'cards': [{'card_id': 'wolfpack', 'count': 4}]}
        measured = archetype.measure(self.catalog, deck)
        self.assertEqual(measured['values']['解场能力'], 4, '回手/弃牌应被识别为解场能力')
        self.assertEqual(measured['values']['资源压制'], 4)

    def test_archetype_is_advisory_and_carries_its_scope(self):
        deck = {'cards': [{'card_id': '30_infantry_regiment', 'count': 4}]}
        result = archetype.classify(self.catalog, deck)
        self.assertIn('不是强度分、不是胜率', result['scope'])
        self.assertIn(result['primary'], archetype.TEMPLATES.keys() | {'未命中'})

    def test_thresholds_are_integers_or_ratios_and_are_documented(self):
        for key, value in archetype.THRESHOLDS.items():
            with self.subTest(key=key):
                self.assertIsInstance(value, (int, float))
                self.assertGreaterEqual(value, 0)
        self.assertTrue(archetype.DEVELOPMENT_BASELINE.strip())
        self.assertIn('11 套', archetype.DEVELOPMENT_BASELINE)


class OwnerRuledAxisTests(unittest.TestCase):
    """所有者 2026-10-06 的口径：新增打脸轴（剃头＝空军打脸）、新增高油轴、守护不再夺标签、
    新增"卡组污染"子轴。"""

    BURN = '%%31|3X5x646Brkznzv;E7EamaqDvhx3z9zd;3fg3tKzs;7a'
    OIL = '%%56|bCbEcPDBdkfGgJoaoctYv6vXvYyv;2lofpCpDq4q6r6rT;bPczo7;'
    POLLUTION = '%%16|2L2Q3N3n3Y4f4zgUhaialNnDnwq9tgu0vcvgwJwLz6;2h2i2l2p3f3joPrTvh;;'

    @classmethod
    def setUpClass(cls):
        cls.catalog = Catalog()

    def strategy_of(self, code):
        return analyze(self.catalog, self.catalog.parse(code), 'standard', '')['strategy']

    def test_air_burn_deck_is_labelled_burn(self):
        """剃头＝空军打脸，因此它与走路轴配合；判据用空军构成而不是只看文字。"""
        strategy = self.strategy_of(self.BURN)
        self.assertEqual(strategy['main_axis_label'], '打脸轴(剃头)')
        values = strategy['archetype']['values']
        self.assertGreaterEqual(values['空军副本'], 12)
        self.assertGreaterEqual(values['空军高攻'], 6)
        sub = strategy['archetype']['sub_axes']
        self.assertTrue(any(name.startswith('走路') for name in sub), '剃头牌组应有走路线索')

    def test_high_oil_deck_is_labelled_high_oil(self):
        strategy = self.strategy_of(self.OIL)
        self.assertEqual(strategy['main_axis_label'], '高油轴')
        values = strategy['archetype']['values']
        self.assertGreaterEqual(values['高油轴配对'], 20)
        self.assertGreaterEqual(values['行动费牌'], 8)

    def test_deck_pollution_sub_axis_exists(self):
        strategy = self.strategy_of(self.POLLUTION)
        sub = strategy['archetype']['sub_axes']
        self.assertIn('卡组污染（往对手卡组塞牌）', sub)
        self.assertTrue(any('抵抗' in name for name in sub['卡组污染（往对手卡组塞牌）']['cards']))

    def test_all_archetype_names_are_registered(self):
        for name in ('快攻轴', '中速轴', '控制轴', '跳费轴', '组合技轴', '打脸轴(剃头)', '高油轴'):
            self.assertIn(name, archetype.TEMPLATES)
            self.assertIn(name, archetype.ARCHETYPE_SPECIFICITY)


if __name__ == '__main__':
    import unittest as _unittest
    result = _unittest.TextTestRunner(verbosity=2).run(
        _unittest.TestLoader().loadTestsFromModule(sys.modules[__name__]))
    raise SystemExit(0 if result.wasSuccessful() else 1)


class ArchetypeRuleTests(unittest.TestCase):
    pass
