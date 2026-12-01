# -*- coding: utf-8 -*-
from __future__ import annotations

import unittest

from tools.card_analysis import p3_damage_audit


class P3DamageAuditTests(unittest.TestCase):
    def test_no_pending_dependency(self):
        data = p3_damage_audit.build()
        self.assertEqual(data["cards"], 54)
        self.assertEqual(data["numeric"], 54)
        self.assertEqual(data["unpriced"], 0)
        self.assertFalse(data["writeback"])
        self.assertEqual(data["with_pending_dependencies"], [])


if __name__ == "__main__":
    unittest.main()
