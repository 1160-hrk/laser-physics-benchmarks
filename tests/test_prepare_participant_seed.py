"""Reference preparation uses actual archive replay with synthetic fixtures."""
from hashlib import sha256
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile, ZIP_DEFLATED

from participant_fixture import make_archive, COMMIT

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
try:
    import prepare_participant_seed as seed
finally:
    sys.path.pop(0)


class PrivateSeedTests(unittest.TestCase):
    def fixture(self,root,partial=False):
        ref,lock,rp=make_archive(root/"ref")
        candidate,_,cp=make_archive(root/"candidate",factor=2.,partial=partial)
        rows=[{"file":name,"sha256":p["archive_sha256"],
               "platform":p["machine"]["system"],"metric_count":12}
              for name,p in zip(seed.FILES[:2],(rp,cp))]
        m={"kind":"private-participant-v3-seed","revision":1,
           "reference_initialized":False,"measurement_commit":COMMIT,
           "lock_sha256":lock,"archives":rows}
        path=root/"seed.zip"
        with ZipFile(path,"w",ZIP_DEFLATED) as z:
            z.writestr("reference.zip",ref.read_bytes())
            z.writestr("windows-candidate.zip",candidate.read_bytes())
            z.writestr("seed.json",json.dumps(m))
        return path,sha256(path.read_bytes()).hexdigest(),lock

    def test_prepare_only_reference_and_never_overwrite(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            path,digest,lock=self.fixture(root)
            out=root/"new"
            result=seed.prepare(path,digest,out,commit=COMMIT,lock=lock)
            self.assertTrue(result["reference_initialized"])
            self.assertFalse(result["candidate_registered"])
            board=seed.store.board(out/"participant.sqlite3")
            self.assertEqual(board["submission_count"],0)
            self.assertEqual(len(board["entries"]),1)
            self.assertAlmostEqual(result["candidate_comparison"]["groups"]["overall"]["index"],500.)
            with self.assertRaises(FileExistsError):
                seed.prepare(path,digest,out,commit=COMMIT,lock=lock)
            self.assertEqual(seed.store.board(out/"participant.sqlite3"),board)

    def test_wrong_digest_and_partial_rejected_before_creation(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            path,digest,lock=self.fixture(root,partial=True)
            out=root/"new"
            with self.assertRaisesRegex(ValueError,"seed digest"):
                seed.prepare(path,"0"*64,out,commit=COMMIT,lock=lock)
            self.assertFalse(out.exists())
            with self.assertRaisesRegex(ValueError,"full independent replay"):
                seed.prepare(path,digest,out,commit=COMMIT,lock=lock)
            self.assertFalse(out.exists())
