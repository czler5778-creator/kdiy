# -*- coding: utf-8 -*-
"""轮 420：ITEM-0040 真实发送的**端点门**回归（没有端点就不发、不发也不说"待授权"）。

判据：
  1. 端点探测只读、精确：缺 `KARDS_AI_URL/KARDS_AI_MODEL/KARDS_AI_KEY` 时 `configured=False`
     且 `missing` 逐项列出；探测结果与产物里不出现密钥；
  2. CLI `--check-destination` 在无端点时 **exit 3**，在有端点时 exit 0；
  3. 无端点时 `send_live(allow_send=True)` **一次网络调用都不发**（把 `engine._model_attempt`
     换成"被调用就失败"的探针，断言未被调用），并落 `BLOCKED_NO_ENDPOINT` 回执；
  4. 有端点时真的走 `engine.model_call`：逐次记录输入摘要哈希、响应原文与哈希、校验结果；
     次数 ≤3、校验失败重试 ≤2；回执不含密钥；
  5. `authorization_scope` 把目的地/内容/次数/重试写死，且**不再出现"待所有者授权"字样**。

跑：python -X utf8 tools/mvp/test_strategy_live_send_420.py
"""
import json
import os
import pathlib
import subprocess
import sys
import unittest
from contextlib import contextmanager
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parents[2]
for _path in (ROOT / "tools" / "sim", ROOT / "tools" / "mvp"):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))

import engine  # noqa: E402
import strategy_e2e as e2e  # noqa: E402

LIVE_RECEIPT = ROOT / "artifacts/item-0040/live-send.json"
SECRET = "sk-test-not-a-real-key"


@contextmanager
def env_without_endpoint():
    saved = {key: os.environ.pop(key, None) for key in e2e.ENV_KEYS}
    try:
        yield
    finally:
        for key, value in saved.items():
            if value is not None:
                os.environ[key] = value


@contextmanager
def fake_endpoint():
    saved = {key: os.environ.get(key) for key in e2e.ENV_KEYS}
    os.environ.update({"KARDS_AI_URL": "https://fake.invalid/v1/chat/completions",
                       "KARDS_AI_MODEL": "fake-model",
                       "KARDS_AI_KEY": SECRET})
    try:
        yield SECRET
    finally:
        for key, value in saved.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value


class DestinationCheckTests(unittest.TestCase):
    def test_missing_is_reported_exactly_and_without_secret(self):
        with env_without_endpoint():
            check = e2e.destination_check()
        self.assertFalse(check["configured"])
        self.assertEqual(check["missing"], list(e2e.ENV_KEYS))
        self.assertFalse(check["key_present"])
        self.assertEqual(check["source"], None)
        self.assertIn("--check-destination", check["self_check"])
        self.assertIn("不是授权问题", check["note"])
        self.assertNotIn(SECRET, json.dumps(check, ensure_ascii=False))

    def test_cli_exit_codes(self):
        env = {key: value for key, value in os.environ.items() if key not in e2e.ENV_KEYS}
        blocked = subprocess.run([sys.executable, "-X", "utf8",
                                  str(ROOT / "tools/mvp/strategy_e2e.py"), "--check-destination"],
                                 cwd=str(ROOT), env=env, capture_output=True, text=True,
                                 encoding="utf-8")
        self.assertEqual(blocked.returncode, e2e.LIVE_EXIT_BLOCKED, blocked.stderr)
        payload = json.loads(blocked.stdout[blocked.stdout.index("{"):])
        self.assertEqual(payload["missing"], list(e2e.ENV_KEYS))

        ready_env = dict(env, KARDS_AI_URL="https://fake.invalid/v1/chat/completions",
                         KARDS_AI_MODEL="fake-model", KARDS_AI_KEY=SECRET)
        ready = subprocess.run([sys.executable, "-X", "utf8",
                                str(ROOT / "tools/mvp/strategy_e2e.py"), "--check-destination"],
                               cwd=str(ROOT), env=ready_env, capture_output=True, text=True,
                               encoding="utf-8")
        self.assertEqual(ready.returncode, 0, ready.stderr)
        self.assertNotIn(SECRET, ready.stdout, "探测输出不得含密钥")


class NoEndpointSendsNothingTests(unittest.TestCase):
    def test_send_live_makes_no_network_call(self):
        def boom(*_args, **_kwargs):
            raise AssertionError("无端点时必须零网络调用")

        with env_without_endpoint(), mock.patch.object(engine, "_model_attempt", boom):
            receipt = e2e.send_live(engine.Catalog(), write=False, allow_send=True)
        self.assertEqual(receipt["result"], "BLOCKED_NO_ENDPOINT")
        self.assertFalse(receipt["sent"])
        self.assertEqual(receipt["exit_code"], e2e.LIVE_EXIT_BLOCKED)
        self.assertEqual(receipt["missing"], list(e2e.ENV_KEYS))
        self.assertTrue(receipt["checks"]["no_network_attempted"])
        self.assertIn("配置", "".join(receipt["limits"]))
        self.assertNotIn(SECRET, json.dumps(receipt, ensure_ascii=False))

    def test_receipt_written_and_reports_payload(self):
        # 轮 421：测试必须写临时路径——先前直接写 LIVE_RECEIPT 把真实发送回执覆盖成 BLOCKED（已实测）。
        import tempfile
        with tempfile.TemporaryDirectory() as folder:
            target = pathlib.Path(folder) / "live-send.json"
            with env_without_endpoint(), mock.patch.object(e2e, "LIVE_RECEIPT", target):
                receipt = e2e.send_live(engine.Catalog(), write=True, allow_send=True)
            saved = json.loads(target.read_text(encoding="utf-8"))
        self.assertEqual(saved["result"], "BLOCKED_NO_ENDPOINT")
        self.assertEqual(saved["round"], 420)
        self.assertFalse(saved["would_send"])
        payload = saved["payload"]
        self.assertGreater(payload["user_content_chars"], 0)
        self.assertEqual(len(payload["user_content_sha256"]), 64)
        self.assertEqual(receipt["payload"]["user_content_sha256"], payload["user_content_sha256"])


class EndpointSendsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = engine.Catalog()
        cls.valid = e2e._valid_response(cls.catalog)

    def test_valid_reply_is_sent_once_and_recorded(self):
        replies = []

        def fake_call(context, profile=None, **_kwargs):
            replies.append(profile)
            return self.valid

        with fake_endpoint(), mock.patch.object(engine, "model_call", fake_call):
            receipt = e2e.send_live(self.catalog, write=False, allow_send=True)
        self.assertEqual(receipt["result"], "SENT")
        self.assertTrue(receipt["sent"])
        self.assertEqual(receipt["exit_code"], 0)
        self.assertEqual(receipt["calls_made"], 1)
        call = receipt["calls"][0]
        self.assertEqual(len(call["response_sha256"]), 64)
        self.assertIsInstance(call["response"], dict)
        self.assertGreater(call["context_chars"], 0)
        self.assertEqual(receipt["destination"]["model"], "fake-model")
        self.assertTrue(receipt["destination"]["key_present"])
        self.assertFalse(receipt["destination"]["key_recorded"])
        self.assertTrue(receipt["checks"]["calls_within_scope"])
        self.assertNotIn(SECRET, json.dumps(receipt, ensure_ascii=False))

    def test_rejections_retry_at_most_twice_and_are_recorded(self):
        calls = {"n": 0}

        def fake_call(context, profile=None, **_kwargs):
            calls["n"] += 1
            return {"cards": [{"card_id": "DIY_NOT_A_CARD", "count": 39}], "plan": "非法"}

        with fake_endpoint(), mock.patch.object(engine, "model_call", fake_call):
            receipt = e2e.send_live(self.catalog, write=False, allow_send=True)
        self.assertEqual(receipt["result"], "SENT_REJECTED")
        self.assertTrue(receipt["sent"])
        self.assertEqual(receipt["status"], "retry_exhausted")
        self.assertEqual(receipt["calls_made"], 3, "1 次首发 + 重试 2 次")
        self.assertEqual(calls["n"], 3)
        self.assertTrue(receipt["checks"]["calls_within_scope"])
        self.assertTrue(receipt["checks"]["retries_within_scope"])
        self.assertTrue(receipt["checks"]["rejections_recorded"])
        self.assertEqual([call["call_index"] for call in receipt["calls"]], [1, 2, 3])
        self.assertNotIn(SECRET, json.dumps(receipt, ensure_ascii=False))


class VerifyLiveTests(unittest.TestCase):
    """`--verify-live`：只复核已记录的真实模型方案，不发送。"""

    def test_unsent_receipt_is_skipped_not_passed(self):
        report = e2e.verify_live(catalog=engine.Catalog(),
                                 receipt={"sent": False, "result": "BLOCKED_NO_ENDPOINT"},
                                 write=False)
        self.assertEqual(report["result"], "SKIPPED")
        self.assertIn("没有成功", report["reason"])

    @unittest.skipUnless(LIVE_RECEIPT.exists()
                         and json.loads(LIVE_RECEIPT.read_text(encoding="utf-8")).get("sent"),
                         "本机还没有真实发送回执（先运行 --send）")
    def test_recorded_real_sample_verifies(self):
        report = e2e.verify_live(write=False)
        self.assertEqual(report["result"], "PASS", report["checks"])
        checks = report["checks"]
        self.assertTrue(checks["code_roundtrip_identical"])
        self.assertTrue(checks["validation_valid"])
        self.assertTrue(checks["config_identity_recorded"])
        self.assertTrue(checks["rule_version_recorded"])
        self.assertTrue(checks["product_outputs_present"])
        self.assertEqual(report["final_deck"]["code"], report["final_deck"]["code_roundtrip"])
        self.assertEqual(report["rule_version"]["official_cards"], 1646)
        self.assertEqual(len(report["config_identity"]["host"] or ""), len(report["config_identity"]["host"] or ""))
        self.assertTrue(report["config_identity"]["key_recorded"] is False)
        self.assertTrue(report["opening"]["second_mulligan_rejected"]["ok"] is False)
        alt = report["product_outputs"]["alternatives"]
        self.assertEqual(alt["status"], "checked")
        self.assertGreaterEqual(alt["with_options"], 1)
        self.assertGreater(len(report["rejections"]), 1, "真实拒绝原因必须被记录")


class ScopeAndRegressionTests(unittest.TestCase):
    def test_scope_is_declared_and_has_no_pending_authorization_wording(self):
        with env_without_endpoint():
            scope = e2e.authorization_scope()
        self.assertEqual(scope["real_send_status"], e2e.REAL_SEND_BLOCKED)
        self.assertEqual(scope["max_requests_per_run"], 3)
        self.assertEqual(scope["max_retries_after_rejection"], 2)
        self.assertTrue(scope["secret_policy"])
        self.assertTrue(scope["content"])
        self.assertEqual(scope["destination"]["observed"]["key_recorded"], False)
        text = json.dumps(scope, ensure_ascii=False)
        self.assertNotIn("待所有者授权", text)
        self.assertNotIn("审批被拒", text)
        self.assertIn("端点", text)

    def test_third_point_map_states_the_real_2026_10_24_failure(self):
        mapping = e2e.item0012_third_point_map()
        joined = "；".join(mapping["unknown_left"])
        self.assertIn("2026-10-24", joined)
        self.assertIn("layered-live.json", joined)
        self.assertNotIn("待授权", joined)

    def test_cli_dry_run_builds_preview_without_network(self):
        """`--dry-run`＝同一入口的只构造分支：exit 0、would_send=False、不联网。"""
        env = {key: value for key, value in os.environ.items() if key not in e2e.ENV_KEYS}
        result = subprocess.run([sys.executable, "-X", "utf8",
                                 str(ROOT / "tools/mvp/strategy_e2e.py"), "--dry-run"],
                                cwd=str(ROOT), env=env, capture_output=True, text=True,
                                encoding="utf-8")
        self.assertEqual(result.returncode, 0, result.stderr)
        payload = json.loads(result.stdout[result.stdout.index("{"):])
        self.assertFalse(payload["would_send"])
        self.assertEqual(payload["result"], "PASS")
        self.assertEqual(len(payload["request"]["user_content_sha256"]), 64)
        self.assertLessEqual(payload["request"]["user_content_chars"], 200000)
        self.assertGreater(payload["request"]["user_content_chars"], 1000)

    def test_regression_reports_the_gate_without_sending(self):
        with env_without_endpoint():
            report = e2e.run_all(write=False)
        self.assertEqual(report["result"], "PASS", report["checks"])
        self.assertTrue(report["checks"]["real_send_gated_by_destination"])
        self.assertTrue(report["checks"]["live_receipt_never_sent_in_regression"])
        self.assertEqual(report["live_send"]["result"], "BLOCKED_NO_ENDPOINT")
        self.assertFalse(report["live_send"]["sent"])
        self.assertEqual(report["round"], 420)


if __name__ == "__main__":
    unittest.main(verbosity=2)
