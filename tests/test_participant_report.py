"""Presentation regression tests using independently replayed synthetic archives."""
from copy import deepcopy
from tempfile import TemporaryDirectory
from pathlib import Path
import unittest

from participant_fixture import make_archive, COMMIT
from laserbench.participant_ranking_store import project
from laserbench.participant_report import render_report, value_text


class ParticipantReportTests(unittest.TestCase):
    def test_partial_report(self):
        with TemporaryDirectory() as d:
            archive,lock,_=make_archive(Path(d)/"candidate",partial=True)
            raw=archive.read_bytes()
            p=project(raw,COMMIT,lock)
            before=deepcopy(p)
            html=render_report(p,"Machine <script>")
            self.assertEqual(p,before)
            self.assertEqual(archive.read_bytes(),raw)
            self.assertIn("10/12",html)
            self.assertIn("Machine &lt;script&gt;",html)
            self.assertNotIn("<script>",html)
            self.assertIn("Content-Security-Policy",html)
            self.assertIn("Recommended parallel settings",html)
            self.assertIn("Explicit TDSE integration",html)
            self.assertIn("Hermitian eigensystem",html)
            self.assertIn("Unavailable",html)
            self.assertIn("Technical details and provenance",html)
            self.assertIn("at least 95%",html)
            self.assertIn("requested threads",html)
            self.assertIn("no relative score",html)
            self.assertNotIn("<details open",html)

    def test_readable_units(self):
        self.assertEqual(value_text(.025,"s"),"25 ms")
        self.assertEqual(value_text(1.25,"s"),"1.25 s")
        self.assertEqual(value_text(25e9,"bytes/s"),"25 GB/s")
        self.assertEqual(value_text(5.75,"jobs/s"),"5.75 jobs/s")
        self.assertEqual(value_text(None,"s"),"Unavailable")


if __name__=="__main__":
    unittest.main()
