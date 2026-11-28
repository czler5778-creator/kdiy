"""The battle report must keep the exact case/version/deck link and reject stale input."""
import json
import pathlib
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/mvp"))
from engine import InputError  # noqa: E402
from feedback import FeedbackStore  # noqa: E402


class Catalog:
    profile = {"game_version": 219}
    release_id = "a" * 64

    def parse(self, code):
        return code.strip()

    def export(self, deck):
        return deck


class Learning:
    def get(self, case_id):
        if case_id != "b" * 32:
            return None
        return {"revisions": [{"revision": 3, "draft": {
            "game_version": 219, "release_id": "a" * 64, "code": "deck-code",
            "decks": {"after": "changed-deck"}, "mode": "standard", "goal": "低费",
            "model": {"id": "m", "name": "model", "model": "x"}}}]}


class FeedbackTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = pathlib.Path(self.temp.name) / "feedback.json"
        self.store = FeedbackStore(self.path)
        self.payload = {"case_id": "b" * 32, "expected_revision": 3,
                        "played_at": "2026-11-25", "outcome": "loss", "notes": "被快攻压制"}

    def test_report_links_case_revision_release_and_after_deck(self):
        row = self.store.record(Catalog(), Learning(), self.payload)
        self.assertEqual(row["source"], "user_report")
        self.assertEqual(row["case_revision"], 3)
        self.assertEqual(row["release_id"], "a" * 64)
        self.assertEqual(row["game_version"], 219)
        self.assertEqual(len(row["deck_sha256"]), 64)
        self.assertEqual(self.store.list()["counts"]["loss"], 1)
        self.assertEqual(json.loads(self.path.read_text(encoding="utf-8"))["reports"][0]["id"], row["id"])

    def test_stale_revision_and_future_date_do_not_write(self):
        for field, value in (("expected_revision", 2), ("played_at", "2999-01-01")):
            with self.subTest(field=field), self.assertRaises(InputError):
                self.store.record(Catalog(), Learning(), {**self.payload, field: value})
        self.assertFalse(self.path.exists())


if __name__ == "__main__":
    unittest.main()
