"""Presentation tests on synthetic rankings, without live network access."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from laserbench import ranking_store as store
from laserbench.ranking_snapshot import render_snapshot, bar
from test_leaderboard import make_bundle


class SnapshotTests(unittest.TestCase):
    def test_metrics_and_provenance(self):
        with TemporaryDirectory() as d:
            root=Path(d)
            ref=root/"ref.zip"
            digest=make_bundle(ref)
            db=root/"rank.sqlite3"
            store.initialize(db,ref,digest,"Reference")
            board=store.board(db)
            from copy import deepcopy
            row=deepcopy(board["entries"][0])
            row.update(alias="Candidate <script>",core_rank=2,auto_rank=1,
                       core_index=995.0,auto_index=1022.8)
            board["entries"][0]["auto_rank"]=2
            board["entries"].append(row)
            before=deepcopy(board)
            page=render_snapshot(board,"Test timestamp")
            self.assertEqual(board,before)
            self.assertIn("Snapshot retrieved Test timestamp",page)
            self.assertIn("Content-Security-Policy",page)
            self.assertIn("995.0",page)
            self.assertIn("1,022.8",page)
            self.assertIn("Candidate &lt;script&gt;",page)
            self.assertNotIn("<script>",page)
            self.assertNotIn('href="https:',page)
            self.assertIn('<details class="subsection"><summary>Technical details',page)
            self.assertIn('<section class="panel primary"><h2>Core performance',page)
            self.assertIn('<section class="secondary"><h2>Parallel throughput',page)
            self.assertIn('<details class="subsection" id="categories"><summary>Performance by workload',page)
            self.assertNotIn('<details open',page)
            self.assertIn(board["lock_sha256"],page)
            first=page.split("<h2>Core performance</h2>",1)[1].split("<h2>Parallel throughput</h2>",1)[0]
            second=page.split("<h2>Parallel throughput</h2>",1)[1].split('id="categories"',1)[0]
            self.assertLess(first.index('class="machine">Reference'),first.index("Candidate &lt;script&gt;"))
            self.assertLess(second.index("Candidate &lt;script&gt;"),second.index('class="machine">Reference'))
            row.update(auto_index=None,auto_rank=None,auto=None)
            page=render_snapshot(board,"Test timestamp")
            self.assertIn("Unavailable / ineligible",page)

    def test_bar_numeric_only(self):
        for value in (None,float("nan"),float("inf"),-1,"<script>"):
            self.assertNotIn("style=",bar(value,1000))
        self.assertIn("width:50.000000%",bar(500,1000))


if __name__=="__main__":
    unittest.main()
