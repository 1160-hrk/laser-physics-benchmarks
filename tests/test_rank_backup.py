"""Trusted database snapshot recovery tests; synthetic data only."""
from contextlib import closing,redirect_stdout
from io import StringIO
from pathlib import Path
import json
import sqlite3
from tempfile import TemporaryDirectory
import unittest

from laserbench import ranking_store as store, participant_store as members
from laserbench import rank_backup
from laserbench.cli import main
from test_leaderboard import make_bundle


class BackupTests(unittest.TestCase):
    def test_managed_snapshot_restore_and_isolation(self):
        with TemporaryDirectory() as d:
            root=Path(d)
            ref,p,db,backup,restored=[root/n for n in ("ref.zip","p.zip","db.sqlite3","backup.sqlite3","restored.sqlite3")]
            h=make_bundle(ref)
            ph=make_bundle(p,2.)
            store.initialize(db,ref,h,"Reference")
            members.enable(db)
            a=members.issue(db)
            token=a["credential"]
            members.assign(db,a["participant_id"],"Desktop")
            raw=p.read_bytes()
            preview=members.preview(db,token,raw,"Desktop")
            members.submit(db,token,raw,"Desktop",
                expected_digest=preview["projection"]["bundle_sha256"],
                expected_reference=preview["reference_bundle_sha256"],
                expected_series=preview["series_sha256"],consent=True)
            # Online backup must include committed WAL state without copying sidecars.
            with closing(sqlite3.connect(db)) as writer:
                writer.execute("PRAGMA journal_mode=WAL")
                writer.execute("PRAGMA wal_autocheckpoint=0")
                b=members.issue(db)
                members.assign(db,b["participant_id"],"Laptop")
                members.revoke(db,b["participant_id"])
                before=store.board(db)
                summary=rank_backup.backup(db,backup)
                self.assertTrue(summary["managed"])
                self.assertEqual(summary["submissions"],1)
                self.assertEqual(summary["participants"],2)
                self.assertEqual(summary["assigned_aliases"],2)
                self.assertEqual(summary["sha256"],rank_backup.file_hash(backup))
                self.assertEqual(rank_backup.restore(backup,restored,summary["sha256"]),summary)
                self.assertEqual(store.board(restored),before)
                self.assertEqual(members.aliases(restored,token),["Desktop"])
                with self.assertRaises(ValueError):
                    members.aliases(restored,b["credential"])
                self.assertNotIn(token.encode(),backup.read_bytes())
                members.remove(db,token,ph)
                self.assertEqual(store.board(db)["submission_count"],0)
                self.assertEqual(store.board(restored)["submission_count"],1)
                with self.assertRaises(ValueError):
                    rank_backup.backup(db,backup)
                with self.assertRaises(ValueError):
                    rank_backup.restore(backup,db,summary["sha256"])
                self.assertEqual(store.board(db)["submission_count"],0)

    def test_reject_corruption_and_wrong_digest(self):
        with TemporaryDirectory() as d:
            root=Path(d)
            ref,p,db,backup,dest=[root/n for n in ("ref.zip","p.zip","db.sqlite3","backup.sqlite3","restore.sqlite3")]
            h=make_bundle(ref)
            make_bundle(p,2.)
            store.initialize(db,ref,h,"Reference")
            store.add(db,p,"Desktop")
            summary=rank_backup.backup(db,backup)
            self.assertFalse(summary["managed"])
            with self.assertRaises(ValueError):
                rank_backup.restore(backup,dest,"0"*64)
            self.assertFalse(dest.exists())
            with closing(sqlite3.connect(backup)) as conn,conn:
                conn.execute("UPDATE submissions SET checksum=?",("0"*64,))
            with self.assertRaises(ValueError):
                rank_backup.restore(backup,dest,rank_backup.file_hash(backup))
            self.assertFalse(dest.exists())
            with self.assertRaises(ValueError):
                rank_backup.backup(backup,dest)
            self.assertFalse(dest.exists())
            self.assertEqual(store.board(db)["submission_count"],1)

    def test_cli_and_existing_destination(self):
        with TemporaryDirectory() as d:
            root=Path(d)
            ref,db,backup,restored=[root/n for n in ("ref.zip","db.sqlite3","backup.sqlite3","restored.sqlite3")]
            h=make_bundle(ref)
            store.initialize(db,ref,h,"Reference")
            out=StringIO()
            with redirect_stdout(out):
                self.assertEqual(main(["rank-backup","create",str(db),str(backup)]),0)
            info=json.loads(out.getvalue())
            with redirect_stdout(StringIO()):
                self.assertEqual(main(["rank-backup","restore",str(backup),str(restored),"--sha256",info["sha256"]]),0)
            self.assertEqual(store.board(db),store.board(restored))
            with self.assertRaises(SystemExit):
                main(["rank-backup","restore",str(backup),str(restored),"--sha256",info["sha256"]])
            with self.assertRaises(ValueError):
                rank_backup.backup(db,root/"missing"/"backup.sqlite3")
            self.assertEqual(rank_backup.file_hash(backup),info["sha256"])
