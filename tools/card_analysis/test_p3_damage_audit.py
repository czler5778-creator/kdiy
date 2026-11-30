# -*- coding: utf-8 -*-
from __future__ import annotations

import unittest

from tools.card_analysis import p3_damage_audit


class P3DamageAuditTests(unittest.TestCase):
    def test_only_yank_has_pending_dependency(self):
        data = p3_damage_audit.build()
        self.assertEqual(data["cards"], 54)
        self.assertEqual(data["numeric"], 53)
        self.assertEqual(data["unpriced"], 1)
        self.assertFalse(data["writeback"])
        pending = data["with_pending_dependencies"]
        self.assertEqual([row["card_id"] for row in pending], ["yank"])


if __name__ == "__main__":
    unittest.main()
