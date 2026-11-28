"""拆分守卫：证明把模板从 effect_lang 拆到注册表/层模块**没有改变任何编译结果**。

为什么不用"拆之前存快照、拆之后比对"：本仓库无 Git，拆分与快照在同一轮里发生，
事后无法取到真正的拆前文件。所以这里改用**规则等价证明**，它对全池 1553 张牌
逐张成立，比抽样快照更强：

  旧规则（拆分前 compile_effect）：先在历史 PRIORITY 里找第一个命中；都不在
  PRIORITY 里时，取 `_matches` 顺序（＝定义顺序）的第一个。
  新规则（拆分后）：在 `effect_order()`（＝历史 PRIORITY ＋ 各层声明 ＋ 注册顺序）
  里找第一个命中。

若两套规则在全池逐卡一致，则"拆分没有改变任何一张牌选中的模板"。
另外 `compile_all` 的顺序只在'抉择'这一项上有差别，而抉择牌只会编译出 choice 一项，
所以逐卡模板序列也一致——两条都由本文件的断言覆盖。
"""
import importlib
import pathlib
import subprocess
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import effect_lang  # noqa: E402
import effect_registry  # noqa: E402
from facts import CardFacts  # noqa: E402


def legacy_choice(text):
    """拆分前的选择规则（历史 PRIORITY → 否则定义顺序第一）。"""
    matched = effect_lang._matches(text)
    by_name = {item['name']: item for item in matched}
    if not by_name:
        return None
    for name in effect_lang.PRIORITY:
        if name in by_name:
            return by_name[name]['name']
    return next(iter(by_name.values()))['name']


# 本证明比的是"拆分前规则 vs 注册表规则"，而 legacy 规则里**没有**"层与层之间的优先级"
# 这个概念（它只认历史 PRIORITY 与注册序）。第二十三批引入 `declare_priority_head` 后，
# 显式声明为"上位层"的新模板会合法地压过更早注册的层模板——这类差异不是拆分造成的，
# 而是**新增层**造成的，因此在这里列为**显式例外并冻结名单**（不许悄悄扩大）。
# 判定条件同时要求：胜者确实由 declare_priority_head 声明过，否则仍然视为漂移。
HEAD_DECLARED_EXCEPTIONS = {
    # 后果层是上位形态（选择＋后果一起做），必须压过下位通道模板 select_from_hand
    'ilyushin_il2': ('select_from_hand', 'select_hand_into_play'),
    'special_assignment': ('select_from_hand', 'select_hand_into_play'),
    # 第二十四批：复制后果（选择＋复制加入支援阵线）
    '336th_guards_naval': ('select_from_hand', 'select_hand_copy_into_support'),
}


def _head_declared():
    return set(effect_registry.state().get('priority_head_declared', ()))


def registry_choice(text):
    """拆分后的选择规则。"""
    matched = effect_lang._matches(text)
    by_name = {item['name']: item for item in matched}
    if not by_name:
        return None
    for name in effect_registry.effect_order():
        if name in by_name:
            return by_name[name]['name']
    return next(iter(by_name.values()))['name']


class SplitEquivalenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.texts = {cid: (cls.facts.get(cid)['effect'] or '') for cid in cls.facts.catalog.cards}

    def test_selection_rule_is_identical_for_every_card(self):
        head_declared = _head_declared()
        differences = []
        for card_id, text in self.texts.items():
            if not text.strip():
                continue
            before, after = legacy_choice(text), registry_choice(text)
            if before != after:
                expected = HEAD_DECLARED_EXCEPTIONS.get(card_id)
                if expected == (before, after) and after in head_declared:
                    continue        # 显式例外：上位层压过下位层，且该模板确实被头部声明过
                differences.append({'card_id': card_id, 'legacy': before, 'registry': after,
                                    'text': text})
        self.assertEqual(differences, [], '拆分改变了选中的模板，必须逐卡列出并修回')

    def test_head_declared_exceptions_do_not_grow(self):
        """例外名单必须与实测差异一一对应：多一个就失败（防止例外悄悄扩大）。"""
        head_declared = _head_declared()
        observed = {}
        for card_id, text in self.texts.items():
            if not text.strip():
                continue
            before, after = legacy_choice(text), registry_choice(text)
            if before != after and after in head_declared:
                observed[card_id] = (before, after)
        self.assertEqual(observed, HEAD_DECLARED_EXCEPTIONS,
                         '头部声明的上位层引起的差异必须与冻结名单完全一致')
        for card_id, (_, winner) in observed.items():
            self.assertIn(winner, head_declared, card_id)

    def test_compile_all_sequence_is_identical_for_every_card(self):
        """compile_all 的顺序差异只允许出现在"只有 choice 一项"的抉择牌上。"""
        for card_id, text in self.texts.items():
            if not text.strip():
                continue
            names = [item['name'] for item in effect_lang.compile_all(text)]
            if '抉择' in text:
                self.assertEqual(names, ['choice'], card_id)
            else:
                self.assertNotIn('choice', names, card_id)

    def test_all_templates_are_registered_exactly_once(self):
        names = [name for name, _ in effect_lang.PATTERNS]
        self.assertEqual(len(names), len(set(names)), '模板名重复')
        self.assertEqual(len(names), len(effect_registry.BY_NAME))
        order = effect_registry.effect_order()
        self.assertEqual(set(order), set(names), '择优顺序必须覆盖全部模板且不含幽灵名字')
        self.assertEqual(len(order), len(set(order)))

    def test_priority_head_is_the_historical_list(self):
        self.assertEqual(effect_registry.state()['priority_head'], list(effect_lang.PRIORITY))

    def test_layer_modules_are_discovered_by_filename(self):
        state = effect_registry.state()
        self.assertIn('effects_choice', state['discovered_modules'])
        self.assertIn('choice', state['names'])
        # 层模块**可以**声明自己的择优顺序（这是拆分的目的之一），因此这里只要求
        # 声明集合是已注册模板名的子集、且不重复，不再把内容冻结成某一份快照。
        self.assertIn('choice', state['priority_extra'])
        self.assertEqual(len(state['priority_extra']), len(set(state['priority_extra'])))
        self.assertTrue(set(state['priority_extra']) <= set(state['names']),
                        'declare_priority 只能声明已注册的模板')
        self.assertNotIn('effects_catalog', state['discovered_modules'],
                         'effects_catalog 是卡池触发器分类，不是层模块')
        self.assertNotIn('effects_catalog', state['modules_without_templates'])

    def test_declared_priority_does_not_reorder_historical_templates(self):
        """层模块声明只影响自己；历史 PRIORITY 的先后不得被改写。"""
        head = effect_registry.state()['priority_head']
        self.assertEqual(head, list(effect_lang.PRIORITY))
        self.assertEqual(effect_registry.effect_order()[:len(head)], tuple(head))

    def test_build_can_call_any_template_by_name(self):
        self.assertIsNotNone(effect_registry.build('draw', None, None, '抽 1 张牌。'))
        self.assertIsNotNone(effect_registry.build('choice', None, None, '抉择：抽 1 张牌 或 抽 2 张牌。'))
        self.assertIsNone(effect_registry.build('不存在的模板', None, None, '抽 1 张牌。'))

    def test_registry_is_deterministic_across_processes(self):
        """另一进程重新 import 必须给出同样的模板顺序（发现顺序可复现）。"""
        code = ('import sys, json; sys.path.insert(0, %r); import effect_lang, effect_registry;'
                ' print(json.dumps(effect_registry.state()["order"], ensure_ascii=False))'
                % str(pathlib.Path(__file__).resolve().parent))
        out = subprocess.run([sys.executable, '-X', 'utf8', '-c', code],
                             capture_output=True, text=True, encoding='utf-8')
        self.assertEqual(out.returncode, 0, out.stderr[-500:])
        import json
        self.assertEqual(json.loads(out.stdout), list(effect_registry.effect_order()))

    def test_effect_lang_no_longer_owns_the_choice_template(self):
        source = (pathlib.Path(__file__).resolve().parent / 'effect_lang.py').read_text(
            encoding='utf-8')
        self.assertNotIn("@pattern('choice')", source,
                         '抉择模板应留在 effects_choice.py（新增模板不得再回到 effect_lang）')
        self.assertIn('discover()', source, 'effect_lang 必须自动发现层模块')

    def test_snapshot_classes_agree_with_coverage_definition(self):
        """第二十一批统一口径：快照的逐卡分类必须与 `coverage_multi` 三个总数完全一致。

        统一前两者对"被拒绝的抉择牌"归类不同（快照算 partial、覆盖率算 unmatched），
        会让同一批报告出现两个 partial——这个断言就是防止它再漂移。
        """
        import effect_snapshot
        data = effect_snapshot.snapshot()
        counts = effect_snapshot.class_counts(data)
        coverage = data['coverage']
        self.assertEqual(counts['complete'], coverage['complete'])
        self.assertEqual(counts['partial'], coverage['partial'])
        self.assertEqual(counts['unmatched'], coverage['unmatched'])
        self.assertEqual(sum(counts.values()), coverage['cards_with_text'])


if __name__ == '__main__':
    unittest.main(verbosity=2)
