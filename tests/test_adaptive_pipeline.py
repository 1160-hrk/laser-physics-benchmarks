"""Exercise the complete archive schema using real orchestration and synthetic kernels."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from adaptive_fixture import make_archive, COMMIT
from laserbench.adaptive_store import initialize, preview, confirm_checked, board
from laserbench.adaptive_validation import compare_projections


class PipelineTests(unittest.TestCase):
    def test_full_and_partial_pipeline(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            ref, lock, rp = make_archive(root/"reference")
            candidate, other_lock, cp = make_archive(root/"candidate", partial=True, factor=2.)
            self.assertEqual(lock, other_lock)
            self.assertEqual(rp["valid"], 25)
            self.assertEqual(cp["valid"], 23)
            self.assertEqual(rp["metrics"]["process/QD02"]["parallelism"], 2)
            self.assertEqual(rp["metrics"]["native-standard/NM01"]["parallelism"], 2)
            self.assertEqual(rp["metrics"]["native-extended/NM02"]["baseline_value"], 1.)
            self.assertEqual(rp["metrics"]["native-extended/NM02"]["speedup_vs_confirmed_one"], 2.)
            self.assertEqual(rp["metrics"]["memory-standard/triad"]["parallelism"], 2)
            c = compare_projections(rp, cp)
            self.assertAlmostEqual(c["groups"]["core"]["index"], 500.)
            self.assertAlmostEqual(c["indices"]["process/QD02"], 500.)
            self.assertIsNone(c["groups"]["native-extended"]["index"])
            self.assertIsNone(c["indices"]["memory-extended/triad"])
            db = root/"new.sqlite3"
            initialize(db, ref.read_bytes(), "Reference", commit=COMMIT, lock=lock,
                       expected_digest=rp["archive_sha256"])
            p = preview(db, candidate.read_bytes(), "Candidate")
            self.assertEqual(p["projection"]["valid"], 23)
            self.assertTrue(confirm_checked(db,p)["added"])
            self.assertEqual(board(db)["entries"][1]["valid"], 23)


if __name__ == "__main__":
    unittest.main()
