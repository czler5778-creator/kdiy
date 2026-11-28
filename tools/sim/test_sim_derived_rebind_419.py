# -*- coding: utf-8 -*-
"""W67 同版本重绑：守卫与按 release 回滚的单元测试（轮 419）。

覆盖：
  1. 同版本 apply 默认仍拒绝（回归 W66）；
  2. --allow-same-version 只对派生快照生效；
  3. 派生快照的 base 必须等于当前绑定；
  4. 目标 release 与当前相同时拒绝；
  5. 按 release 回滚在「版本相同」时可用（不受版本污染判定拦截）；
  6. 按 release 回滚在 backup 记录不符时拒绝；
  7. 版本回滚路径不被削弱（同版本仍判 POLLUTED_BACKUP）；
  8. 派生暂存按 LF 序列化后 sha256 == derived_id，且相对官方只差 6 条 en-EN。

说明：守卫测试里的 release 文件是**合成**的（内容自算 sha 作为 id），
不使用真实派生 id —— 真实派生 id 只在第 8 组断言里校验。
"""
import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'tools/card_data'))
sys.path.insert(0, str(ROOT / 'tools/mechanics'))
sys.path.insert(0, str(ROOT / 'tools/provenance'))
import domain  # noqa: E402  （卡池规模等派生事实只从 domain.PINS 取）
import upgrade_release as U  # noqa: E402

REAL_BASE_ID = '8f2b24729a7060eba3fc2b607c8e28bcd79da387186ac70690cd1b174192aa61'
REAL_DERIVED_ID = '1af6add9e872f0e78a2eda73e66da16df980d69fbceb13801f65c9c51aca1583'
STAGING = ROOT / 'artifacts/sim/full-pool-20261016/derived-219-en-staging.json'


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


class RebindGuardTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.provenance = self.root / 'data' / 'provenance'
        (self.provenance / 'releases').mkdir(parents=True)
        self._orig_default = U.store.DEFAULT
        U.store.DEFAULT = self.provenance
        self.base = self._write_release(derived=False)
        self.derived = self._write_release(derived=True)
        self._consumer(self.base)

    def tearDown(self):
        U.store.DEFAULT = self._orig_default
        self.tmp.cleanup()

    def _write_release(self, derived):
        value = {'game_version': 219, 'cards': {}, 'source': 'test', 'captured_at': '2026-10-15'}
        if derived:
            value['provenance'] = {'kind': 'derived-release-staging', 'base_release_id': self.base}
        raw = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode()
        ident = sha(raw)
        (self.provenance / 'releases' / ('%s.json' % ident)).write_bytes(raw)
        return ident

    def _consumer(self, release_id):
        (self.provenance / 'consumer.json').write_text(
            json.dumps({'release': release_id, 'game_version': 219}, ensure_ascii=False),
            encoding='utf-8')

    def test_same_version_still_refused_by_default(self):
        guard = U.backup_guard(self.root, 219)
        self.assertFalse(guard['ok'])
        self.assertEqual(guard['code'], 'ALREADY_AT_VERSION')

    def test_allow_same_version_rejects_non_derived(self):
        guard = U.backup_guard(self.root, 219, allow_same=True, release=self.base,
                               current_release=self.base)
        self.assertFalse(guard['ok'])
        self.assertEqual(guard['code'], 'SAME_VERSION_NOT_DERIVED')

    def test_allow_same_version_requires_base_binding(self):
        guard = U.backup_guard(self.root, 219, allow_same=True, release=self.derived,
                               current_release='deadbeef' * 8)
        self.assertFalse(guard['ok'])
        self.assertEqual(guard['code'], 'SAME_VERSION_BASE_MISMATCH')

    def test_allow_same_version_ok_when_binding_is_base(self):
        guard = U.backup_guard(self.root, 219, allow_same=True, release=self.derived,
                               current_release=self.base)
        self.assertTrue(guard['ok'], guard)
        self.assertTrue(guard['same_version_rebind'])
        self.assertEqual(guard['base_release'], self.base)

    def test_allow_same_version_rejects_same_release(self):
        self._consumer(self.derived)
        guard = U.backup_guard(self.root, 219, allow_same=True, release=self.derived,
                               current_release=self.derived)
        # 当前绑定已是派生时，base 校验先失败（不是 BASE），这里只断言拒绝
        self.assertFalse(guard['ok'])

    def test_cross_version_path_unchanged(self):
        guard = U.backup_guard(self.root, 220)
        self.assertTrue(guard['ok'])
        self.assertNotIn('same_version_rebind', guard)


class RestoreByReleaseTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / 'data' / 'provenance').mkdir(parents=True)
        self.target_rel = 'data/provenance/consumer.json'
        self.backup = self.root / 'artifacts' / 'sim' / 'upgrade-219-backup'
        self.backup.mkdir(parents=True)
        self.before = json.dumps({'release': REAL_BASE_ID, 'game_version': 219}).encode()
        saved = self.backup / self.target_rel.replace('/', '__')
        saved.write_bytes(self.before)
        self.manifest = {'schema': 3, 'version': 219, 'release': REAL_BASE_ID,
                         'targets': {self.target_rel: {
                             'path': str(saved.relative_to(self.root)),
                             'sha256': sha(self.before)}}}
        (self.backup / 'MANIFEST.json').write_text(json.dumps(self.manifest), encoding='utf-8')
        self.receipt = {'targets': [{'target': self.target_rel, 'exists': True}]}
        # 模拟升级后：consumer 已指向派生
        (self.root / self.target_rel).write_text(
            json.dumps({'release': REAL_DERIVED_ID, 'game_version': 219}), encoding='utf-8')

    def tearDown(self):
        self.tmp.cleanup()

    def test_restore_by_release_allows_same_version(self):
        result = U.restore_targets(self.root, self.backup, self.receipt, 219,
                                   expected_release=REAL_BASE_ID)
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['checks']['restored_version'], 219)
        self.assertEqual(result['checks']['backup_release'], REAL_BASE_ID)
        restored = json.loads((self.root / self.target_rel).read_text(encoding='utf-8'))
        self.assertEqual(restored['release'], REAL_BASE_ID)

    def test_restore_by_release_rejects_release_mismatch(self):
        result = U.restore_targets(self.root, self.backup, self.receipt, 219,
                                   expected_release='a' * 64)
        self.assertFalse(result['ok'])
        self.assertEqual(result['code'], 'BACKUP_RELEASE_MISMATCH')

    def test_version_rollback_still_flags_pollution(self):
        result = U.restore_targets(self.root, self.backup, self.receipt, 219)
        self.assertFalse(result['ok'])
        self.assertEqual(result['code'], 'POLLUTED_BACKUP')


class DerivedPayloadTests(unittest.TestCase):
    def test_lf_payload_hash_equals_derived_id(self):
        obj = json.loads(STAGING.read_text(encoding='utf-8'))
        payload = (json.dumps(obj, ensure_ascii=False, indent=1) + '\n').encode('utf-8')
        self.assertEqual(sha(payload), REAL_DERIVED_ID)
        # 卡池规模取自 domain.PINS（facts.single-source 门禁：代码里不得重复写死派生事实）
        self.assertEqual(len(obj['cards']), domain.PINS['cards'])
        self.assertEqual(obj['game_version'], 219)
        self.assertEqual(obj['provenance']['base_release_id'], REAL_BASE_ID)
        self.assertEqual(len(obj['provenance']['corrections']), 6)


if __name__ == '__main__':
    unittest.main(verbosity=2)
