"""Participant backup tests: synthetic evidence and isolated databases."""
from pathlib import Path
from tempfile import TemporaryDirectory
import sys
import unittest

from participant_fixture import make_archive, COMMIT
from laserbench import participant_ranking_store as store

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
try:
    from backup_participant import create, verify
finally:
    sys.path.pop(0)


class BackupTests(unittest.TestCase):
    def test_online_snapshot_and_separate_recovery(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            ref,lock,rp=make_archive(root/"reference")
            candidate,_,cp=make_archive(root/"candidate",factor=2.)
            db=root/"live.sqlite3"
            series=store.initialize(db,ref.read_bytes(),"Reference",commit=COMMIT,lock=lock,
                                    expected_digest=rp["archive_sha256"])["series_sha256"]
            backups=root/"backups"
            backups.mkdir(mode=0o700)
            first=create(db,backups,series=series)
            self.assertEqual(verify(first,series=series)["submission_count"],0)
            store.confirm_checked(db,store.preview(db,candidate.read_bytes(),"Candidate"))
            second=create(db,backups,series=series)
            self.assertEqual(verify(second,series=series)["submission_count"],1)
            self.assertEqual(store.board(db),store.board(second/"participant.sqlite3"))
            self.assertEqual(verify(first,series=series)["submission_count"],0)
            with self.assertRaises(ValueError):
                create(db,backups,series="0"*64)
            self.assertEqual(len(list(backups.iterdir())),2)
            with (second/"participant.sqlite3").open("ab") as stream:
                stream.write(b"tampered")
            with self.assertRaises(ValueError):
                verify(second,series=series)
            self.assertEqual(store.board(db)["submission_count"],1)


if __name__=="__main__":
    unittest.main()
