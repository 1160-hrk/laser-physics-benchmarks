"""Participant dashboard presentation tests; no live network or hardware."""
from copy import deepcopy
import unittest

from laserbench.adaptive_snapshot import render_snapshot
from laserbench.participant_ranking_store import GROUPS


def row(alias, factor=1.0, missing=None, reference=False):
    metrics={key:{} for keys in GROUPS.values() for key in keys}
    indices={key:1000*factor if key!=missing else None for key in metrics}
    groups={}
    for name,keys in GROUPS.items():
        valid=sum(indices[key] is not None for key in keys)
        groups[name]={"valid":valid,"expected":len(keys),
                      "index":1000*factor if valid==len(keys) else None}
    groups["overall"]={"valid":sum(g["index"] is not None for g in groups.values()),
                       "expected":4,"index":1000*factor if missing is None else None}
    return {"alias":alias,"reference":reference,
            "machine":{"cpu_model":"Fixture CPU","ram_bytes":48*2**30,"logical_cpus":14},
            "valid":sum(v is not None for v in indices.values()),"expected":12,
            "indices":indices,"metrics":metrics,"groups":groups,
            "received_utc":None,"archive_sha256":"a"*64}


class ParticipantDashboardTests(unittest.TestCase):
    def test_snapshot_overall_and_details(self):
        board={"kind":"participant-ranking","reference_alias":"Reference",
               "entries":[row("Incomplete",2,missing="memory/standard"),
                          row("Reference",reference=True),row("Faster <script>",1.25)],
               "reference_archive_sha256":"a"*64,"commit":"b"*40,
               "lock_sha256":"c"*64,"series_sha256":"d"*64,
               "limitations":["Self-reported evidence."]}
        before=deepcopy(board)
        page=render_snapshot(board,"Fixture timestamp")
        self.assertEqual(board,before)
        self.assertIn('class="eyebrow">LaserBench · Participant series</div>',page)
        self.assertNotIn("Participant v3",page)
        self.assertIn('class="panel primary"><h2>Overall performance',page)
        self.assertIn('class="secondary"><h2>Category rankings',page)
        primary=page.split('Overall performance</h2>',1)[1].split('Category rankings</h2>',1)[0]
        self.assertLess(primary.index("Faster &lt;script&gt;"),primary.index('class="machine">Reference'))
        self.assertLess(primary.index('class="machine">Reference'),primary.index("Incomplete"))
        self.assertIn("1,250.0",primary)
        self.assertIn("11/12 metrics",primary)
        self.assertIn("Unavailable / ineligible",primary)
        self.assertIn('class="rank">—</div>',primary)
        for label in ("Scientific computing","Native parallel","Process throughput","Memory bandwidth"):
            self.assertIn("<h3>"+label+"</h3>",page)
        self.assertIn('id="categories"><summary>Performance by workload',page)
        self.assertIn("Technical details, provenance and limitations",page)
        self.assertNotIn("<details open",page)
        self.assertNotIn("<script>",page)
        self.assertIn("Content-Security-Policy",page)
        self.assertIn("Fixture timestamp",page)
        self.assertIn(board["lock_sha256"],page)
        self.assertIn("Self-reported evidence.",page)


if __name__=="__main__":
    unittest.main()
