"""Tests for raw batch evidence, search policy, and real small warm pools."""
import json
from pathlib import Path
import tempfile
import unittest

from laserbench.custom_tuning import custom_case
from laserbench.tdse_tuning import tdse_case
from laserbench.hybrid_map import (plan, KINDS, valid_job, measure, rate,
                                  choices, characterize, clamp_candidate, observed_cap)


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


def clamped_fixture(case,p,t,seconds,timeout,journal,**kwargs):
    if t <= 24 or case.id=="NM04":
        return fixture(case,p,t,seconds,timeout,journal,**kwargs)
    row=job(case,t)
    row["native_observation"]["pool_observation"]="reported_mismatch"
    row["native_threadpools"]=[{"user_api":"blas","internal_api":"openblas","num_threads":24}]
    result={"state":"invalid","reason":"job_validation_or_control",
            "processes":p,"threads_per_process":t,"jobs_per_s":None,
            "attempted_jobs":p,"valid_jobs":0,"batches":1,"active_s":seconds}
    if case.profile=="custom-tdse":
        Path(journal).write_text("",encoding="utf-8")
        return {**result,"state":"error","reason":"tdse_warmup_validation",
                "attempted_jobs":0,"batches":0,"active_s":0.,"startup_failure":row}
    Path(journal).write_text(json.dumps({"first_job":0,"elapsed_s":seconds,
        "jobs":[row for _ in range(p)]})+"\n",encoding="utf-8")
    return result


class HybridMapTests(unittest.TestCase):
    def test_clamp_only_reduces_native_threads(self):
        with tempfile.TemporaryDirectory() as tmp:
            r=self.run_map(Path(tmp)/"map",kinds=KINDS,execute=clamped_fixture,
                available=lambda:36,environment=lambda:{"physical_cpus":18})
            self.assertEqual(r["state"],"completed")
            for p in r["points"]:
                cap=36 if p["kind"]=="fft" else 24
                self.assertEqual(p["thread_cap"],cap)
                self.assertIn([36,1],p["grid"])
                self.assertIn([1,cap],p["grid"])
                self.assertTrue(all(a*b<=36 and b<=cap for a,b in p["grid"]))
                if cap==24:
                    probe=p["trials"][0]
                    self.assertEqual((probe["processes"],probe["threads_per_process"]),(1,36))
                    self.assertIsNone(probe["jobs_per_s"])
                    self.assertTrue(any(v["threads_per_process"]==24 and
                        v["state"]=="completed" for v in p["trials"]))

    def test_clamp_rejects_invalid_and_mixed_evidence(self):
        c=custom_case("NM01",512)
        with tempfile.TemporaryDirectory() as tmp:
            j=Path(tmp)/"probe.jsonl"
            raw=clamped_fixture(c,1,36,1,60,j)
            self.assertEqual(observed_cap(c,raw,36,j),24)
            self.assertIsNone(rate(c,raw,(1,36),1,j))
            self.assertEqual(observed_cap(c,{**raw,"state":"timeout"},36,j),36)
            row=json.loads(j.read_text())["jobs"][0]
            self.assertEqual(clamp_candidate(c,row,36),24)
            row["checks"][0]["passed"]=False
            self.assertEqual(clamp_candidate(c,row,36),36)
            row["checks"][0]["passed"]=True
            row["native_threadpools"].append({"user_api":"blas",
                "internal_api":"openblas","num_threads":16})
            self.assertEqual(clamp_candidate(c,row,36),36)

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
