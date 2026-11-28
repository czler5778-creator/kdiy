"""授予消费者缺失反例及回执失败传播。"""
import ast
import contextlib
import importlib.util
import io
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
from facts import CardFacts
from grant_consumer_audit import CONTRACTS, SIM, consumer_checks, check_plan, _function
from receipt_execution_coverage import audit

ROOT = SIM.parent.parent
spec = importlib.util.spec_from_file_location('round_kit', ROOT / 'tools/round_kit.py')
kit = importlib.util.module_from_spec(spec)
spec.loader.exec_module(kit)


def without_consumer(sources, filename, function):
    changed = dict(sources)
    lines = changed[filename].splitlines(keepends=True)
    node = _function(changed[filename], function)
    indent = ' ' * (node.col_offset + 4)
    # 字段仅留在注释与docstring内，不能伪装实际读取。
    lines[node.body[0].lineno - 1:node.end_lineno] = [
        indent + '"""granted_deathrattles hq_abilities protect_flags granted_flags"""\n',
        indent + '# hq_abilities protect_flags granted_deathrattles granted_flags\n',
        indent + 'pass\n']
    changed[filename] = ''.join(lines)
    return changed


class ConsumerAuditTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sources = {name: (SIM / name).read_text(encoding='utf-8')
                       for name in {value[0] for value in CONTRACTS.values()}}
        cls.facts = CardFacts()
        cls.baseline_count = audit(cls.facts)['complete_cards']

    def test_real_pool_nine_grants_have_readers(self):
        report = audit(self.facts)
        self.assertTrue(report['grant_consumer_selfcheck']['passed'])
        # 轮 121（W-02 运行时核对）：10→9——island_hopping 的内层需要选靶、阈值触发无目标槽，
        # 属"空头"（运行时零效果），`plan_hq_grant` 已收紧拒绝；见
        # tools/sim/test_sim_grant_channel_19.py::test_hq_grant_refuses_target_requiring_inner
        # 轮 134（W-02 余量）：9→11——defeat_in_detail／seek_and_destroy 的触发型授予接通
        # （消费者 `_dispatch_hq_damage_clause`／`on_unit_attacked` 已逐片化，按触发头校验 AST 契约）。
        # 轮 135（W-02 余量）：11→13——frontal_defense／stealth_mission 的回合时序授予接通
        # （`TurnFlow.begin` ⑤／`TurnFlow.end` ④-b 逐片读 `granted_ability_text`）。
        # 轮 141（W-02 余量）：13→14（island_hopping 阈值内层改由随机执行器选靶，check_plan 通过）
        # 轮 189：long_range_desert_group 的被动授予接通 ⇒ 15→16
        self.assertEqual(len(report['grant_consumer_selfcheck']['cards']), 16)
        self.assertEqual(report['by_state']['卡片规则已接线（授予）'], 16)

    def test_remove_each_reader_and_comments_do_not_pass(self):
        for key, (filename, function, _) in CONTRACTS.items():
            with self.subTest(consumer=key):
                sources = without_consumer(self.sources, filename, function)
                checks = consumer_checks(sources)
                self.assertFalse(checks[key]['ok'])
                report = audit(self.facts, sources)
                self.assertFalse(report['grant_consumer_selfcheck']['passed'])
                self.assertGreater(report['by_state'].get('授予已解析但无消费者（空头）', 0), 0)
                self.assertEqual(report['complete_cards'], self.baseline_count)

    def test_missing_file_and_bad_syntax_fail_closed(self):
        self.assertTrue(all(not c['ok'] for c in consumer_checks({}).values()))
        bad = dict(self.sources, **{'damage.py': 'def invalid('})
        self.assertFalse(consumer_checks(bad)['hq_damage_threshold']['ok'])

    def test_unknown_grant_kind_cannot_claim_wiring(self):
        self.assertFalse(check_plan({'kind': 'future_kind'}, consumer_checks())['ok'])


class RoundKitFailureTests(unittest.TestCase):
    def _check(self, suite_exit=0, gate_exit=0, receipt_exit=0):
        def fake_py(*args):
            if args[0] == '-m':
                return subprocess.CompletedProcess(args, 0, '', '')
            if args[0] == 'artifacts/sim/verify_batch18.py':
                return subprocess.CompletedProcess(args, suite_exit, "{'passed': True}\n", '')
            if args[0] == 'tools/mechanics/owner_question_gate.py':
                return subprocess.CompletedProcess(args, 0, '{"result": "PASS", "cases": []}\n', '')
            if args[0] == 'tools/sim/full_pool_1646.py':
                return subprocess.CompletedProcess(args, 0, '{"ok": true}\n', '')
            if args[0] == 'tools/kb/e2e_capability_cycle.py':
                return subprocess.CompletedProcess(args, 0, '{"ok": true}\n', '')
            if args[0] == 'tools/mechanics/gates.py':
                return subprocess.CompletedProcess(args, gate_exit, 'gates: 8 | passed: 8 | result: PASS\n', '')
            return subprocess.CompletedProcess(args, receipt_exit, '', '')
        options = SimpleNamespace(json='', suite_report='artifacts/sim/round-kit-tests.json', batch='test')
        with patch.object(kit, '_py', side_effect=fake_py), contextlib.redirect_stdout(io.StringIO()):
            return kit.cmd_check(options)

    def test_receipt_failure_rejects_green_suite(self):
        self.assertEqual(self._check(receipt_exit=1), 1)

    def test_suite_exit_overrides_pass_text(self):
        self.assertEqual(self._check(suite_exit=1), 1)

    def test_gate_exit_overrides_pass_text(self):
        self.assertEqual(self._check(gate_exit=1), 1)

    def test_all_success(self):
        self.assertEqual(self._check(), 0)


if __name__ == '__main__':
    unittest.main(verbosity=2)
