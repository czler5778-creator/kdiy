"""Source-based and adversarial checks for the current knowledge view."""
import copy
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import current_rules as rules
import library

class CurrentRulesTests(unittest.TestCase):
    def test_archived_scope_and_words(self):
        current=rules.build()
        for row in current['rules']:
            self.assertEqual(row['owner_answer_verbatim'], rules.read(rules.RULINGS)['rulings'][int(row['source_pointer'].split('/')[-1])]['owner_answer_verbatim'])
        r16=rules.query('fatigue')['rules'][0]
        self.assertIn('共同计数',r16['owner_answer_verbatim'])
        # 2026-10-13 修正（原断言写于 DISPOSITIONS 补全之前）：
        # U003「与协力共用计数按同一机制处理；'一局内是否重置'未获单独条文」已由 R16/PLAYER-035
        # **答毕并落入 DISPOSITIONS** ⇒ 它不再出现在 `current_unresolved`（这正是"有依据就关缺口"的
        # 预期后果）。原断言却仍要求该条**留在**未决清单里，与现行来源冲突。
        # 轮 423：build() 改用 layout.library_path() 的当前库（v219）。U007 的兵种矩阵已由
        # PLAYER-080/085 答毕并在 DISPOSITIONS 里 answered ⇒ 当前视图真正开放的只剩 U008
        # （逐卡可执行语义，属索引层之外、由 ITEM-0022 跟踪）。
        gaps={g['id']:g for g in current['current_unresolved']}
        self.assertEqual(sorted(gaps), ['U008'])
        self.assertEqual(len(gaps['U008']['open_items']), 1)
        ids={r['id'].split('-')[0] for r in rules.query('special')['rules']}
        self.assertNotIn('R25',ids)
        self.assertIn('R29',ids)
        returns=rules.query('return')['rules']
        self.assertIn('R30',{r['id'].split('-')[0] for r in returns})
        self.assertIn('R30-support-full-means-never',next(r for r in returns if r['id'].startswith('R27-'))['amended_by'])

    def test_nonblocking_scope_does_not_close_unreported_queue(self):
        current=rules.build()
        by={g['id']:g for g in current['current_unresolved']}
        library=rules.read('data/mechanics/library-v218.json')['unresolved']
        historical={g['id']:g for g in library}
        # 非阻塞／已取消的两个主题**任何情况下**都不得出现在未决清单里。
        self.assertNotIn('U013',by)
        self.assertNotIn('U009',by)
        # 未决清单不得凭空多出历史里没有的主题，也不得把历史问题整批清空。
        self.assertTrue(set(by) <= set(historical))
        self.assertNotIn('U007',by)   # 轮 423：U007 已 answered（PLAYER-080/085）
        self.assertIn('U008',by)
        # 2026-10-13：现行口径＝**每个历史主题**要么仍在未决清单里，要么在
        # `rules.DISPOSITIONS` 里有逐子项的显式处置（answered／cancelled／superseded／
        # adopted_nonblocking）。缺一条就是"未报告队列被悄悄关闭"——这正是本测试要防的。
        dispositioned={gap for gap, index in rules.DISPOSITIONS}
        for topic in historical:
            if topic not in by:
                self.assertIn(topic, dispositioned,
                              '%s 既不在未决清单里、也没有任何逐子项处置记录' % topic)
        # 已答子项（U001／U003／U011 的反制链、疲劳共用计数）必须作为 answered 处置出现，
        # 而不是靠"没提它"消失。
        for answered in ('U001','U003','U011'):
            self.assertIn(answered, dispositioned)
            self.assertNotIn(answered,by)
        # 仍然开放的具名子项必须带来源处置记录（`source_missing` 的原文照抄、其余用现行问题文本），
        # 且该主题在历史清单里确实存在。
        for gap in current['current_unresolved']:
            self.assertTrue(gap['open_items'], gap['id'])
            self.assertTrue(all(str(text).strip() for text in gap['open_items']))
        # 现行开放面（轮 423）：只剩 U008 的"全卡可执行语义覆盖仍有缺口"；
        # U007 的兵种矩阵剩余例外已由 PLAYER-080/085 答毕并 answered。
        self.assertTrue(any('全卡可执行语义覆盖' in text for text in by['U008']['open_items']))

    def test_query_distinguishes_navy_cards_from_unit_type(self):
        self.assertEqual(library.query('unit','navy')['status'],'unknown')
        self.assertEqual(library.query('mechanism','special')['status'],'official_report')
        self.assertEqual(rules.query('unreported-interaction')['status'],'unknown')
        self.assertEqual(library.query('interaction','pincer+veteran')['status'],'unknown')
        self.assertNotIn('R25',{r['id'].split('-')[0] for r in library.query('mechanism','special')['current_rules']})

    def test_source_changes_require_review(self):
        read=rules.read
        for mutation in ('new_id','authority'):
            source=copy.deepcopy(read(rules.RULINGS))
            if mutation=='new_id':
                source['rulings'][0]['id']='R999-unreviewed'
            else:
                source['rulings'][0]['treated_as_official']=False
            with patch.object(rules,'read',side_effect=lambda path: source if path==rules.RULINGS else read(path)):
                with self.assertRaises(ValueError):
                    rules.build()
        old=rules.read('data/mechanics/library-v218.json')
        old['unresolved'][0]['open_items'][0]='changed queue question'
        with self.assertRaises(ValueError):
            rules.build(old)

    def test_failed_write_restores_bundle(self):
        with tempfile.TemporaryDirectory() as folder:
            a,b=Path(folder)/'a.json',Path(folder)/'b.json'
            a.write_bytes(b'old-a');b.write_bytes(b'old-b')
            replace=Path.replace
            def failing_replace(src,dst):
                if dst==b:
                    raise OSError('injected replace failure')
                return replace(src,dst)
            with patch.object(Path,'replace',failing_replace):
                with self.assertRaises(OSError):
                    rules.write_bundle({a:'new-a',b:'new-b'})
            self.assertEqual(a.read_bytes(),b'old-a')
            self.assertEqual(b.read_bytes(),b'old-b')
            self.assertEqual(sorted(p.name for p in Path(folder).iterdir()),['a.json','b.json'])

if __name__=='__main__':
    suite=unittest.defaultTestLoader.loadTestsFromTestCase(CurrentRulesTests)
    result=unittest.TextTestRunner(verbosity=2).run(suite)
    report=dict(result='PASS' if result.wasSuccessful() else 'FAIL',tests=result.testsRun,
                failures=len(result.failures),errors=len(result.errors),skipped=len(result.skipped),
                source_hashes=rules.build()['source_hashes'])
    (rules.ROOT/'artifacts/mechanics/current-rules-tests.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    raise SystemExit(0 if result.wasSuccessful() else 1)
