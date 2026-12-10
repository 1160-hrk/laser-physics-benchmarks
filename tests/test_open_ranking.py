"""Synthetic open-lab API tests; no real machine data or network listener."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from laserbench import ranking_store as store, participant_store as members, rank_backup
from laserbench.open_ranking import OpenPending, OPEN_OWNER
from laserbench.managed_client import Client
from laserbench.rank_wsgi import create_app
from test_leaderboard import make_bundle


class OpenRankingTests(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        ref, candidate, self.db = [root / n for n in ("ref.zip", "candidate.zip", "rank.db")]
        h = make_bundle(ref)
        self.digest = make_bundle(candidate, 2.)
        self.raw = candidate.read_bytes()
        store.initialize(self.db, ref, h, "Reference")
        members.enable(self.db)
        self.account = members.issue(self.db)
        members.assign(self.db, self.account["participant_id"], "Existing")
        self.pending = OpenPending(self.db)

    def test_new_alias_is_atomic_and_disabled(self):
        preview = self.pending.preview(self.raw, "NewMachine")
        self.assertEqual(store.board(self.db)["submission_count"], 0)
        self.assertEqual(len(members.accounts(self.db)), 1)
        self.assertTrue(self.pending.confirm(preview["ticket"])["added"])
        accounts = members.accounts(self.db)
        owner = next(a for a in accounts if a["participant_id"] == OPEN_OWNER)
        self.assertFalse(owner["active"])
        self.assertEqual(owner["aliases"], ["NewMachine"])
        self.assertEqual(rank_backup.verify(self.db)["submissions"], 1)
        with self.assertRaises(ValueError):
            self.pending.confirm(preview["ticket"])
        duplicate = self.pending.preview(self.raw, "NewMachine")
        self.assertTrue(duplicate["duplicate"])
        self.assertFalse(self.pending.confirm(duplicate["ticket"])["added"])
        with self.assertRaises(ValueError):
            self.pending.preview(self.raw, "AnotherAlias")
        with self.assertRaises(ValueError):
            members.rotate(self.db, OPEN_OWNER)
        self.assertEqual(members.aliases(self.db, self.account["credential"]), ["Existing"])

    def test_reject_invalid_and_expired_without_writes(self):
        for raw, alias in ((b"not a zip", "New"), (self.raw, "Reference"), (self.raw, "existing")):
            with self.assertRaises((ValueError, __import__("zipfile").BadZipFile)):
                self.pending.preview(raw, alias)
        p = self.pending.preview(self.raw, "New")
        with patch("laserbench.open_ranking.monotonic", return_value=self.pending.items[p["ticket"]]["deadline"] + 1):
            with self.assertRaises(ValueError):
                self.pending.confirm(p["ticket"])
        self.assertEqual(len(members.accounts(self.db)), 1)
        self.assertEqual(store.board(self.db)["submission_count"], 0)

    def test_existing_alias_and_failed_insert(self):
        p = self.pending.preview(self.raw, "Existing")
        self.assertTrue(self.pending.confirm(p["ticket"])["added"])
        self.assertEqual(len(members.accounts(self.db)), 1)
        self.assertEqual(members.history(self.db, self.account["credential"], "Existing")[0]["bundle_sha256"], self.digest)
        members.admin_remove(self.db, self.digest)
        p = self.pending.preview(self.raw, "New")
        with patch("laserbench.ranking_store.insert_checked", side_effect=ValueError("test rollback")):
            with self.assertRaises(ValueError):
                self.pending.confirm(p["ticket"])
        self.assertEqual(len(members.accounts(self.db)), 1)
        self.assertEqual(store.board(self.db)["submission_count"], 0)

    def test_explicit_mode_and_tls(self):
        self.assertEqual(create_app(self.db, "bench.example.invalid").mode, "managed")
        self.assertEqual(create_app(self.db, "bench.example.invalid", mode="open-lab").mode, "open-lab")
        with self.assertRaises(ValueError):
            create_app(self.db, "bench.example.invalid", mode="unknown")
        with self.assertRaises(ValueError):
            Client("http://127.0.0.1:8766")
        self.assertIsNone(Client("https://bench.example.invalid").credential)
