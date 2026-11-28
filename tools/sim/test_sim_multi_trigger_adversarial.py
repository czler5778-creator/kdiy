"""对抗性验证：「多触发复核」是否误伤／漏判（task-11 交付，第七批由 Lead **重定向到新实现**）。

重定向原因（必读）
----------------
task-11 用独立判据攻击第六批的 `_scan_multi_trigger`（旧实现：`_trigger_segments`／`_segment_wired`），
结论是 **发现误伤 4 张 ＋ 16 张标注不成立 ＋ 0 张漏判**，并给出修法：不要自造"段单独可执行"的判据
（`部署：…` 段单独编译必然 None，与该卡是否接线无关），应改为 **site 级／复用引擎自己的触发裁决**。

Lead 据此把复核重写为：状态含「已接线」但 `effect_lang.trigger_known(整卡)` 判 **unknown** 的卡才移出，
未接线段＝`info['unknown']` 的**句子原文**。旧函数已删除，所以本文件随之重定向：
**对抗意图不变**，并把当年证过的误伤卡变成**回归守卫**（这是本文件最有价值的部分）。

现在钉住四件事
--------------
  ① 结构面：只有原「已接线」行被改、`by_state` 合计 == 行数、每卡一行；
  ② 可复现：独立重跑 `_unknown_trigger_sentences` 得到的集合**恰等于**移出集合；
  ③ 标签正确：移出卡记的 `unwired_segments` 必须等于引擎 `info['unknown']` 且逐句是牌文原文子串；
  ④ 当年 4 张误伤**必须不再被移出**（`336th_guards_naval`／`106th_infantry_regiment`／
     `36th_cavalry`／`654th_rifles`）。

历史留档：`artifacts/sim/multi-trigger-adversarial-20261008/adversarial.json` 记录的是**第六批旧实现**
的读数（移出 24 张、4 误伤、16 标注不成立），本文件不改写它，只引用它作为回归依据。
"""
import json
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import effect_lang  # noqa: E402
from facts import CardFacts  # noqa: E402
import receipt_execution_coverage as receipt  # noqa: E402

# task-11 当年判为"误伤"的卡（旧实现会移出，新实现不得移出）
FIXED_FALSE_ALARMS = ('336th_guards_naval', '106th_infantry_regiment',
                      '36th_cavalry', '654th_rifles')
# task-11 当年判为"标注指错段"的卡（触发级不应移出）
MISLABELLED_OLD = ('15th_recce', '15th_wolves_regiment', '17_pounder', '40th_cavalry_regiment',
                   '46th_indian_brigade', '62nd_armored_infantry', '738_jger_regiment',
                   'b6n_tenzan', 'cyclone_division', 'devils_brigade', 'entanglement',
                   'infantry_regiment_36', 'jet_prototype', 'kurmark_aufklrung', 'kv85',
                   'm20_scout_car', 'raaf_walrus', 'sexton', 'stubborn_defense', 'yokosuka_e14y')
EVIDENCE = pathlib.Path(__file__).resolve().parents[2] / 'artifacts' / 'sim' \
    / 'multi-trigger-adversarial-20261008' / 'adversarial.json'


class MultiTriggerAdversarialTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.report = receipt.audit(cls.facts)
        cls.rows = {row['card_id']: row for row in cls.report['rows']}
        cls.moved = {card_id for card_id, row in cls.rows.items()
                     if row['state'] == receipt.MULTI_TRIGGER_UNWIRED_STATE}

    def test_only_wired_rows_were_touched(self):
        for card_id, row in self.rows.items():
            if row['state'] == receipt.MULTI_TRIGGER_UNWIRED_STATE:
                self.assertIn('已接线', row.get('was_state') or '', card_id)
                continue
            self.assertNotIn('was_state', row, card_id)
        totals = {}
        for row in self.report['rows']:
            totals[row['state']] = totals.get(row['state'], 0) + 1
        self.assertEqual(sum(totals.values()), len(self.report['rows']))
        self.assertEqual(totals, self.report['by_state'])

    def test_scan_is_reproducible(self):
        rerun = {card_id for card_id, row in self.rows.items()
                 if '已接线' in (row.get('was_state') or row['state'])
                 # 轮 147：静态改写句（savoia_cavalleria「也算作是坦克」）已接线且无触发面，
                 # 引擎的多触发扫描**显式豁免**它，复算判据必须同口径。
                 and row['state'] != '静态类型改写已接线'
                 and receipt._unknown_trigger_sentences(self.facts, card_id)}
        self.assertEqual(rerun, self.moved)

    def test_labels_are_engine_unknown_sentences_and_verbatim(self):
        for card_id in sorted(self.moved):
            text = self.facts.get(card_id)['effect'] or ''
            _, info = effect_lang.trigger_known(text, self.facts.get(card_id)['type'])
            unknown = [str(sentence) for sentence in (info.get('unknown') or [])]
            self.assertEqual(self.rows[card_id].get('unwired_segments'), unknown, card_id)
            self.assertTrue(unknown, card_id)
            for sentence in unknown:
                self.assertIn(sentence, text, '%s 的标注必须是原文子串' % card_id)

    def test_former_false_alarms_are_no_longer_moved(self):
        for card_id in FIXED_FALSE_ALARMS:
            self.assertNotIn(card_id, self.moved,
                             '%s 曾被判误伤（续写句继承 部署 触发），新实现不得再移出' % card_id)
            self.assertIn('已接线', self.rows[card_id]['state'])

    def test_old_mislabelled_cards_are_not_in_trigger_level_set(self):
        for card_id in MISLABELLED_OLD:
            self.assertNotIn(card_id, self.moved,
                             '%s 当年是"标注指错段"，触发级不应移出' % card_id)

    def test_no_missed_unlanded_clause_found(self):
        """独立复算：状态含已接线且 `trigger_known` 判 unknown 的卡，必须全部被移出。"""
        # 轮 147：静态改写句（savoia_cavalleria「也算作是坦克」）无触发面，引擎显式豁免；
        # 独立复算同样排除该名单（名单只允许登记"静态声明句"，不得放触发句）。
        STATIC_REWRITE_EXEMPT = {'savoia_cavalleria'}
        missed = [card_id for card_id, row in self.rows.items()
                  if '已接线' in row['state']
                  and card_id not in STATIC_REWRITE_EXEMPT
                  and receipt._unknown_trigger_sentences(self.facts, card_id)]
        self.assertEqual(missed, [])

    def test_evidence_written_with_readings(self):
        self.assertTrue(EVIDENCE.exists(), 'task-11 的对抗证据必须留存')
        data = json.loads(EVIDENCE.read_text(encoding='utf-8'))
        self.assertEqual(sorted(data['conclusion']['发现误伤']),
                         sorted(FIXED_FALSE_ALARMS))
        self.assertEqual(data['readings']['moved_out_count'], 24,
                         '该证据记录的是第六批旧实现的读数（历史留档，不改写）')


if __name__ == '__main__':
    unittest.main(verbosity=2)
