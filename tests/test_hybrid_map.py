"""Tests for raw batch evidence, search policy, and real small warm pools."""
import json
from pathlib import Path
import tempfile
import unittest

from laserbench.custom_tuning import custom_case
from laserbench.tdse_tuning import tdse_case
from laserbench.hybrid_map import (plan, KINDS, valid_job, measure, rate,
                                  choices, characterize)


def job(case,t):
    tol=case.parameters.get("validation_tol",1e-10)
    check={"passed":True,"warmup":False,"tolerance":tol,
           "solver_success":True,"state_l2_error":0.,"norm_error":0.,
           "nfev":10,"njev":0,"nlu":0}
    return {"status":"passed","case":case.metadata(),
            "requested_native_threads":t,"requested_repeats":1,
            "requested_warmup":False,"requested_fft_workers":t,
            "times_s":[.01],"median_s":.01,"checks":[check],
            "setup_times_s":[.001],
            "native_observation":{"requested_threads":t,"pool_observation":"reported_match"}}


def fixture(case,p,t,seconds,timeout,journal,**kwargs):
    rows=[job(case,t) for _ in range(p)]
    Path(journal).write_text(json.dumps({"first_job":0,"elapsed_s":seconds,"jobs":rows})+"\n",
                             encoding="utf-8")
    return {"state":"completed","processes":p,"threads_per_process":t,
            "target_active_s":seconds,"active_s":seconds,"valid_jobs":p,
            "attempted_jobs":p,"batches":1,"jobs_per_s":p/seconds}


class HybridMapTests(unittest.TestCase):
    def test_plan(self):
        rows=plan(3,KINDS)
        self.assertEqual(len(rows),12)
        self.assertTrue(all(not c.scored for _,c in rows))

    def test_job_and_journal_gates(self):
        for c in (custom_case("NM01",32),custom_case("NM02",32),
                  custom_case("NM04",64,8),tdse_case(16,30.,4.,"radau-csc")):
            self.assertTrue(valid_job(c,job(c,2),2))
            raw=job(c,2)
            raw["checks"][0]["passed"]=False
            self.assertFalse(valid_job(c,raw,2))
        c=custom_case("NM02",32)
        raw=job(c,2)
        raw["native_observation"]["pool_observation"]="reported_mismatch"
        self.assertFalse(valid_job(c,raw,2))
        with tempfile.TemporaryDirectory() as tmp:
            j=Path(tmp)/"test.jsonl"
            row=fixture(c,2,1,1,10,j)
            self.assertEqual(rate(c,row,(2,1),1,j),2.)
            self.assertIsNone(rate(c,{**row,"jobs_per_s":5.},(2,1),1,j))
            b=json.loads(j.read_text())
            b["jobs"][0]["requested_native_threads"]=2
            j.write_text(json.dumps(b)+"\n",encoding="utf-8")
            self.assertIsNone(rate(c,row,(2,1),1,j))

    def test_choices(self):
        rows=[{"processes":p,"threads_per_process":t,"median_jobs_per_s":v}
              for p,t,v in ((4,2,100),(2,2,96),(1,2,90),(4,1,95))]
        best,rec=choices(rows)
        self.assertEqual((best["processes"],best["threads_per_process"]),(4,2))
        self.assertEqual((rec["processes"],rec["threads_per_process"]),(2,2))

    def run_map(self,root,**kwargs):
        opts={"tiers":1,"kinds":("gemm",),"execute":fixture,
              "environment":lambda:{"physical_cpus":2},"scope":lambda:{},
              "available":lambda:4,"memory":lambda:64*2**30}
        opts.update(kwargs)
        return characterize(root,**opts)

    def test_complete_map(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)/"report"
            report=self.run_map(root)
            self.assertEqual(report["state"],"completed")
            self.assertFalse(report["scored"])
            p=report["points"][0]
            self.assertEqual(p["best_confirmed"]["processes"],4)
            self.assertEqual(p["recommendation"]["threads_per_process"],1)
            self.assertTrue(all(a*b<=4 for a,b in p["grid"]))
            self.assertIn([2,2],p["grid"])
            self.assertIn("unranked",(root/"hybrid-map.html").read_text())

    def test_incomplete_and_drift(self):
        def execute(c,p,t,seconds,timeout,journal,**kwargs):
            if t==4:
                return {"state":"timeout"}
            return fixture(c,p,t,seconds,timeout,journal,**kwargs)
        with tempfile.TemporaryDirectory() as tmp:
            r=self.run_map(Path(tmp)/"report",execute=execute)
            self.assertEqual(r["state"],"partial")
            self.assertIsNone(r["points"][0]["recommendation"])
            self.assertIsNotNone(r["points"][0]["best_confirmed"])
        scopes=iter([{},{"changed":True}])
        with tempfile.TemporaryDirectory() as tmp:
            r=self.run_map(Path(tmp)/"report",scope=lambda:next(scopes))
            self.assertEqual(r["state"],"partial")
            self.assertIsNone(r["points"][0]["recommendation"])

    def test_budget_and_memory(self):
        tick=[0.]
        def execute(c,p,t,seconds,timeout,journal,**kwargs):
            tick[0]+=timeout
            return fixture(c,p,t,seconds,timeout,journal,**kwargs)
        with tempfile.TemporaryDirectory() as tmp:
            r=self.run_map(Path(tmp)/"report",execute=execute,budget_s=30,clock=lambda:tick[0])
            self.assertEqual(r["state"],"partial")
            self.assertLessEqual(tick[0],30.)
            self.assertIsNone(r["points"][0]["recommendation"])
        with tempfile.TemporaryDirectory() as tmp:
            j=Path(tmp)/"skip.jsonl"
            row=measure(custom_case("NM01",32),2,1,.1,20,j,cpu=2,memory=lambda:1)
            self.assertEqual(row["state"],"skipped")
            self.assertFalse(j.exists())

    def test_real_warm_workers(self):
        for c,p,t in ((custom_case("NM01",64),2,1),
                      (tdse_case(16,2.,1.,"radau-csc"),1,2)):
            with tempfile.TemporaryDirectory() as tmp:
                j=Path(tmp)/"trial.jsonl"
                row=measure(c,p,t,.02,60,j,cpu=2)
                self.assertIsNotNone(rate(c,row,(p,t),.02,j),row)


if __name__=="__main__":
    unittest.main()
