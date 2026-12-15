"""Fixed case identities, raw numerical validation and bounded orchestration."""
from pathlib import Path
import tempfile
import unittest

from laserbench.quantum_map import (density_case,sparse_case,isolated,sample,
    characterize,plan,methods_for,KINDS)
from laserbench.tdse_tuning import tdse_case


def fixture(case,*,repeats,threads,timeout,warmup):
    tol=case.parameters["validation_tol"]
    check={"passed":True,"tolerance":tol,"solver_success":True,
           "nfev":40,"njev":0,"nlu":0}
    if case.profile=="custom-tdse":
        check.update(state_l2_error=0.,norm_error=0.)
    elif case.profile=="quantum-map-density":
        check.update(density_frobenius_error=0.,trace_error=0.,
                     hermiticity_error=0.,min_eigenvalue=0.)
    else:
        check.update(relative_error=0.,nnz=case.parameters["nnz"])
    return {"status":"passed","case":case.metadata(),
            "requested_native_threads":threads,"requested_repeats":repeats,
            "requested_warmup":warmup,"times_s":[.25],"median_s":.25,
            "min_s":.25,"max_s":.25,"setup_times_s":[.01],
            "checks":[{**check,"warmup":True},{**check,"warmup":False}],
            "native_observation":{"pool_observation":"reported_match"},
            "peak_rss":{"bytes":1024,"method":"fixture"}}


class QuantumMapTests(unittest.TestCase):
    def test_plan(self):
        tasks=plan(3,KINDS)
        self.assertEqual(len(tasks),18)
        self.assertEqual(len(methods_for(128)),5)
        self.assertNotIn("radau-dense",methods_for(2048))
        self.assertNotIn("dop853-dense",methods_for(8192))
        for kind,cases in tasks:
            for c in cases:
                self.assertFalse(c.scored)
                if kind=="tdse":
                    self.assertEqual(c.parameters["duration"],4.)
                elif kind=="lindblad":
                    self.assertEqual(c.parameters["duration"],4.)
                else:
                    n,w=c.parameters["n"],c.parameters["half_width"]
                    self.assertEqual(c.parameters["nnz"],(2*w+1)*n-w*(w+1))

    def test_real_workers(self):
        for c in (density_case(8),sparse_case(128,4),
                  tdse_case(16,2.,4.,"dop853-csr"),
                  tdse_case(16,2.,4.,"radau-csc")):
            raw=isolated(c,timeout=60)
            self.assertIsNotNone(sample(c,raw,1),raw)

    def test_validation_gate(self):
        for c,key in ((density_case(8),"density_frobenius_error"),
                      (sparse_case(128,4),"relative_error"),
                      (tdse_case(16,2.,4.,"dop853-csr"),"state_l2_error")):
            r=fixture(c,repeats=1,threads=1,timeout=30,warmup=True)
            self.assertIsNotNone(sample(c,r,1))
            r["checks"][-1][key]=.01
            self.assertIsNone(sample(c,r,1))
        c=density_case(8)
        r=fixture(c,repeats=1,threads=1,timeout=30,warmup=True)
        r["checks"][-1]["min_eigenvalue"]=-.01
        self.assertIsNone(sample(c,r,1))
        c=sparse_case(128,4)
        r=fixture(c,repeats=1,threads=1,timeout=30,warmup=True)
        r["checks"][-1]["nnz"]+=1
        self.assertIsNone(sample(c,r,1))

    def run_map(self,root,**kwargs):
        opts={"tiers":1,"execute":fixture,"environment":lambda:{},
              "scope":lambda:{}, "available":lambda:2}
        opts.update(kwargs)
        return characterize(root,**opts)

    def test_complete_map(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)/"report"
            r=self.run_map(root)
            self.assertEqual(r["state"],"completed")
            self.assertFalse(r["scored"])
            self.assertEqual(len(r["points"]),6)
            self.assertEqual(len(list(root.glob("point-*.json"))),42)
            for p in r["points"]:
                self.assertEqual(p["state"],"completed")
                if p["kind"]=="tdse":
                    self.assertIsNotNone(p["fastest_compute"])
                else:
                    self.assertIsNone(p["fastest_compute"])
            self.assertIn("unranked",(root/"quantum-map.html").read_text(encoding="utf-8"))

    def test_partial_no_winner(self):
        def execute(c,**kwargs):
            if c.parameters.get("method")=="radau-dense":
                return {"status":"timeout","reason":"worker_wall_timeout"}
            return fixture(c,**kwargs)
        with tempfile.TemporaryDirectory() as tmp:
            r=self.run_map(Path(tmp)/"report",kinds=("tdse",),execute=execute)
            self.assertEqual(r["state"],"partial")
            self.assertTrue(all(p["fastest_compute"] is None for p in r["points"]))
            self.assertTrue(all(any(c["summary"] for c in p["cases"]) for p in r["points"]))

    def test_budget_and_scope(self):
        t=[0.]
        def execute(c,**kwargs):
            t[0]+=kwargs["timeout"]
            return fixture(c,**kwargs)
        with tempfile.TemporaryDirectory() as tmp:
            r=self.run_map(Path(tmp)/"report",execute=execute,
                           budget_s=30,clock=lambda:t[0])
            self.assertEqual(r["state"],"partial")
            self.assertLessEqual(t[0],30.)
        scopes=iter([{},{"changed":True}])
        with tempfile.TemporaryDirectory() as tmp:
            r=self.run_map(Path(tmp)/"report",scope=lambda:next(scopes))
            self.assertEqual(r["state"],"partial")
            self.assertFalse(r["environment_unchanged"])
            self.assertTrue(all(p["fastest_compute"] is None for p in r["points"]))


if __name__=="__main__":
    unittest.main()
