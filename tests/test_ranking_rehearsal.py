"""Exercise the same rehearsal used for private existing measurement files."""
from hashlib import sha256
from importlib.util import spec_from_file_location,module_from_spec
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile
import unittest

from test_leaderboard import make_bundle

SPEC=spec_from_file_location("rehearse_ranking",Path(__file__).resolve().parents[1]/"scripts"/"rehearse_ranking.py")
rehearsal=module_from_spec(SPEC)
SPEC.loader.exec_module(rehearsal)


class RehearsalTests(unittest.TestCase):
    def test_complete_rehearsal_and_wrapper(self):
        with TemporaryDirectory() as d:
            root=Path(d)
            ref,candidate=root/"ref.zip",root/"candidate.zip"
            rh=make_bundle(ref)
            ch=make_bundle(candidate,2.)
            result=rehearsal.rehearse(ref,rh,candidate,ch)
            self.assertAlmostEqual(result["core_index"],500.)
            self.assertAlmostEqual(result["auto_index"],500.)
            self.assertIn("snapshot_restore",result["checks_passed"])
            self.assertEqual(result["candidate"]["input_sha256"],ch)
            self.assertFalse(result["official"])
            with ZipFile(candidate,"a") as z:
                z.writestr("extended-NL02-r2.json","{}")
            wrapped=sha256(candidate.read_bytes()).hexdigest()
            with self.assertRaises(ValueError):
                rehearsal.rehearse(ref,rh,candidate,wrapped)
            result=rehearsal.rehearse(ref,rh,candidate,wrapped,True)
            self.assertAlmostEqual(result["core_index"],500.)
            self.assertEqual(result["candidate"]["source_sha256"],wrapped)
            self.assertEqual(result["candidate"]["omitted_diagnostics"],["extended-NL02-r2.json"])
            self.assertNotEqual(result["candidate"]["input_sha256"],wrapped)
            self.assertEqual(sha256(candidate.read_bytes()).hexdigest(),wrapped)
            self.assertEqual(rehearsal.prepare(candidate,wrapped,True),rehearsal.prepare(candidate,wrapped,True))
            with self.assertRaises(ValueError):
                rehearsal.prepare(candidate,ch,True)
            with ZipFile(candidate,"a") as z:
                z.writestr("../unexpected.json","{}")
            with self.assertRaises(ValueError):
                rehearsal.prepare(candidate,sha256(candidate.read_bytes()).hexdigest(),True)
