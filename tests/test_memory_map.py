"""Working-set map numerical evidence and budget tests; no CI hardware scores."""
import json
from pathlib import Path
import tempfile
import unittest

from laserbench.memory_capacity import bandwidth_metric, isolated_bandwidth
from laserbench.memory_map import characterize, spec, EXPONENTS


def fixture(n,it,w,timeout):
    elapsed=1./w
    return {"status":"passed","validation_passed":True,"elements":n,
            "iterations":it,"workers":w,"logical_bytes":40*n*it,
            "elapsed_s":elapsed,"bandwidth_bytes_s":40*n*it/elapsed}


class MemoryMapTests(unittest.TestCase):
    def test_fixed_plan(self):
        self.assertEqual(spec(8)["array_bytes"],6*1024)
        self.assertEqual(spec(22)["array_bytes"],96*2**20)
        self.assertEqual(spec(27)["array_bytes"],3*2**30)
        for x in EXPONENTS:
            s=spec(x)
            self.assertEqual(s["logical_bytes"],40*s["elements"]*s["iterations"])
            self.assertTrue(4<=s["iterations"]<=8192)
        with self.assertRaises(ValueError):
            spec(9)

    def run_map(self,root,execute=fixture,**kwargs):
        options={"environment":lambda:{"physical_cpus":2},
                 "scope":lambda:{"search_cpu_limit":2},"available":lambda:2,
                 "exponents":(8,18),"execute":execute}
        options.update(kwargs)
        return characterize(root,**options)

    def test_grid_confirmation_and_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)/"result"
            r=self.run_map(root)
            self.assertEqual(r["state"],"completed")
            self.assertFalse(r["scored"])
            a,b=r["points"]
            self.assertEqual(a["screen_grid"],[1])
            self.assertEqual(b["screen_grid"],[1,2])
            self.assertEqual(a["recommendation"]["recommended"]["parallelism"],1)
            self.assertEqual(b["recommendation"]["recommended"]["parallelism"],2)
            self.assertEqual(len(b["trials"]),8)
            for p in r["points"]:
                for t in p["trials"]:
                    raw=json.loads((root/t["file"]).read_text(encoding="utf-8"))
                    s=p["spec"]
                    self.assertEqual(t["value"],bandwidth_metric(raw,s["elements"],
                                                                  s["iterations"],t["workers"]))
            self.assertIn("not hardware-bus traffic",(root/"memory-map.html").read_text(encoding="utf-8"))

    def test_invalid_evidence_and_memory_skip(self):
        def execute(n,it,w,timeout):
            if n==2**8:
                return {"status":"skipped","reason":"estimated_memory_exceeds_budget"}
            r=fixture(n,it,w,timeout)
            if w==2:
                r["bandwidth_bytes_s"]*=2
            return r
        with tempfile.TemporaryDirectory() as tmp:
            r=self.run_map(Path(tmp)/"result",execute)
            self.assertEqual(r["state"],"partial")
            self.assertEqual(r["points"][0]["state"],"unavailable")
            self.assertEqual(len(r["points"][0]["trials"]),1)
            self.assertTrue(all(p["recommendation"] is None for p in r["points"]))

    def test_scope_drift_and_budget(self):
        scopes=iter([{"search_cpu_limit":2},{"search_cpu_limit":1}])
        with tempfile.TemporaryDirectory() as tmp:
            r=self.run_map(Path(tmp)/"result",scope=lambda:next(scopes))
            self.assertFalse(r["environment_unchanged"])
            self.assertTrue(all(p["recommendation"] is None for p in r["points"]))
        t=[0.]
        def execute(n,it,w,timeout):
            t[0]+=timeout
            return fixture(n,it,w,timeout)
        with tempfile.TemporaryDirectory() as tmp:
            r=self.run_map(Path(tmp)/"result",execute,budget_s=30,clock=lambda:t[0])
            self.assertEqual(r["state"],"partial")
            self.assertLessEqual(t[0],30.)
            self.assertTrue(all(p["recommendation"] is None for p in r["points"]))

    def test_extended_opt_in(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                self.run_map(Path(tmp)/"result",exponents=(27,))
            r=self.run_map(Path(tmp)/"result",extended=True,exponents=(27,))
            self.assertEqual(r["points"][0]["spec"]["array_bytes"],3*2**30)

    def test_real_small_worker(self):
        n,it=1024,4
        for w in (1,2):
            row=isolated_bandwidth(n,it,w,timeout=30)
            self.assertIsNotNone(bandwidth_metric(row,n,it,w),row)


if __name__=="__main__":
    unittest.main()
