# -*- coding: utf-8 -*-
from __future__ import annotations

import unittest

from tools.card_analysis import derivative_contract


class DerivativeContractTests(unittest.TestCase):
    def test_all_derivative_events_pass_contract(self):
        report = derivative_contract.audit()
        self.assertTrue(report["ok"], report["violations"])
        self.assertEqual(report["violations"], [])
        self.assertGreater(report["events"], 200)

    def test_all_known_kinds_are_covered(self):
        report = derivative_contract.audit()
        self.assertEqual(set(report["kinds"]), derivative_contract.KNOWN_KINDS)
        for kind, count in report["kinds"].items():
            self.assertGreater(count, 0, kind)

    def test_explicit_unresolved_is_warning_not_violation(self):
        report = derivative_contract.audit()
        self.assertTrue(any(item["reason"] == "explicit_unresolved"
                            for item in report["warnings"]))

    def test_unknown_kind_is_rejected(self):
        records = {"x": {"derivatives": {"events": [{"kind": "mystery",
                                                      "output_name": "x",
                                                      "resolution": "unique"}]}}}
        report = derivative_contract.audit(records=records, generated={})
        self.assertFalse(report["ok"])
        self.assertEqual(report["violations"][0]["reason"], "unknown_kind")


if __name__ == "__main__":
    unittest.main()
