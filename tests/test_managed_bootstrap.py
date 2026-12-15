"""Fresh managed database provisioning, using synthetic pinned inputs only."""
import hashlib
import json
import os
from pathlib import Path
import stat
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from test_leaderboard import make_bundle
from laserbench import ranking_store, participant_store, rank_backup

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
try:
    import bootstrap_managed
finally:
    sys.path.pop(0)


@unittest.skipUnless(sys.platform == "linux" and hasattr(os, "geteuid") and os.geteuid() != 0,
                     "requires unprivileged Linux filesystem")
class ManagedBootstrapTests(unittest.TestCase):
    def setUp(self):
        d = TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.root = Path(d.name).resolve()
        self.root.chmod(0o700)
        self.ref = self.root / "reference.zip"
        self.rh = make_bundle(self.ref)
        self.ref.chmod(0o600)
        self.policy = self.root / "series.json"
        self.policy.write_text(json.dumps({
            "schema_version": 1, "kind": "leaderboard-series",
            "series_id": "synthetic-v1", "reference_bundle_sha256": self.rh,
            "lock_sha256": "b" * 64, "approved_commits": ["a" * 40, "c" * 40]
        }), encoding="utf-8")
        self.policy.chmod(0o600)
        self.ph = hashlib.sha256(self.policy.read_bytes()).hexdigest()
        self.db = self.root / "managed.sqlite3"

    def create(self, **kwargs):
        options = dict(db=self.db, reference=self.ref, reference_sha256=self.rh,
                       alias="Reference", series=self.policy, series_sha256=self.ph,
                       uid=os.geteuid())
        options.update(kwargs)
        return bootstrap_managed.bootstrap(**options)

    def test_fresh_verified_empty_managed_store(self):
        before = (self.ref.read_bytes(), self.policy.read_bytes())
        result = self.create()
        self.assertTrue(result["managed"])
        self.assertFalse(result["official"])
        self.assertFalse(result["network_started"])
        self.assertEqual(result["participants"], 0)
        self.assertEqual(result["submissions"], 0)
        self.assertEqual(result["assigned_aliases"], 0)
        self.assertEqual(result["sha256_at_creation"], rank_backup.file_hash(self.db))
        self.assertEqual(self.db.stat().st_nlink, 1)
        self.assertEqual(stat.S_IMODE(self.db.stat().st_mode), 0o600)
        self.assertEqual(ranking_store.board(self.db)["approved_commits"], ["a"*40, "c"*40])
        self.assertEqual(participant_store.accounts(self.db), [])
        self.assertNotIn(str(self.root), str(result))
        self.assertEqual(before, (self.ref.read_bytes(), self.policy.read_bytes()))
        self.assertFalse(list(self.root.glob(".managed-bootstrap-*")))

    def test_wrong_pins_and_draft_rejected(self):
        for options in ({"reference_sha256": "0"*64}, {"series_sha256": "0"*64}):
            with self.assertRaises(ValueError):
                self.create(**options)
            self.assertFalse(self.db.exists())
        self.policy.write_text('{"kind":"provisional-series-review-draft","approved":false}')
        with self.assertRaises(ValueError):
            self.create(series_sha256=hashlib.sha256(self.policy.read_bytes()).hexdigest())
        self.assertFalse(self.db.exists())

    def test_no_overwrite_or_sidecar(self):
        self.db.write_bytes(b"existing private data")
        with self.assertRaises(ValueError):
            self.create()
        self.assertEqual(self.db.read_bytes(), b"existing private data")
        self.db.unlink()
        sidecar = Path(str(self.db) + "-wal")
        sidecar.write_bytes(b"existing WAL")
        with self.assertRaises(ValueError):
            self.create()
        self.assertEqual(sidecar.read_bytes(), b"existing WAL")
        self.assertFalse(self.db.exists())

    def test_unsafe_paths_and_root_rejected(self):
        self.policy.chmod(0o644)
        with self.assertRaises(ValueError):
            self.create()
        self.policy.chmod(0o600)
        link = self.root / "link.json"
        link.symlink_to(self.policy)
        with self.assertRaises(ValueError):
            self.create(series=link)
        with self.assertRaises(ValueError):
            self.create(uid=0)
        self.assertFalse(self.db.exists())

    def test_failed_enable_leaves_no_published_database(self):
        with patch.object(bootstrap_managed.members, "enable", side_effect=RuntimeError("fixture")):
            with self.assertRaises(RuntimeError):
                self.create()
        self.assertFalse(self.db.exists())
        self.assertFalse(list(self.root.glob(".managed-bootstrap-*")))


if __name__ == "__main__":
    unittest.main()
