"""Disposable Linux generation inventory and fail-closed tests."""
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from test_leaderboard import make_bundle
from laserbench import ranking_store as store,participant_store as members,rank_backup

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
try:
    import retain_ranking_backups as retain
finally:
    sys.path.pop(0)


@unittest.skipUnless(sys.platform=="linux" and hasattr(os,"geteuid") and os.geteuid()!=0,
                     "Linux non-root fixture required")
class RetainedBackupTests(unittest.TestCase):
    def setUp(self):
        self.tmp=TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name).resolve()
        self.db=self.root/"rank.sqlite3"
        ref=self.root/"ref.zip"
        store.initialize(self.db,ref,make_bundle(ref),"Reference")
        members.enable(self.db)
        self.db.chmod(0o600)
        self.backups=self.root/"backups"
        self.backups.mkdir(mode=0o700)
        self.uid=os.geteuid()

    def create(self,keep=1):
        return retain.create(self.db,self.backups,self.uid,keep)

    def test_two_generations_and_restore(self):
        first=self.create()
        second=self.create()
        self.assertEqual(second["count"],2)
        self.assertEqual(second["automatically_deleted"],0)
        self.assertEqual(second["older_than_keep_target"],[first["created_generation"]])
        latest=second["generations"][-1]
        recovered=self.root/"recovered.sqlite3"
        rank_backup.restore(self.backups/latest["generation"]/"snapshot.sqlite3",recovered,latest["sha256"])
        self.assertEqual(store.board(self.db),store.board(recovered))
        self.assertNotIn(str(self.root),str(second))

    def test_corruption_blocks_new_generation(self):
        report=self.create()
        db=self.backups/report["created_generation"]/"snapshot.sqlite3"
        with db.open("ab") as f:
            f.write(b"corruption")
        with self.assertRaises(ValueError):
            self.create()
        self.assertTrue(db.exists())

    def test_capacity_and_unexpected_entry(self):
        self.create()
        with patch.object(retain,"MAX_GENERATIONS",1):
            with self.assertRaises(ValueError):
                self.create()
        (self.backups/".pending-aborted").mkdir(mode=0o700)
        with self.assertRaises(ValueError):
            self.create()

    def test_lock_contention_and_permissions(self):
        with retain.locked(self.backups,self.uid):
            with self.assertRaises(BlockingIOError):
                self.create()
        self.backups.chmod(0o755)
        with self.assertRaises(ValueError):
            self.create()

    def test_backup_failure_keeps_previous_generation(self):
        first=self.create()
        with patch.object(rank_backup,"backup",side_effect=ValueError("fixture")):
            with self.assertRaises(ValueError):
                self.create()
        self.assertTrue((self.backups/first["created_generation"]/"snapshot.sqlite3").is_file())
        self.assertFalse(list(self.backups.glob(".pending-*")))


if __name__=="__main__":
    unittest.main()
