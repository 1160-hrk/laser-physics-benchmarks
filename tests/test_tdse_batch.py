"""TDSE batch validation, budget and real warm-worker coverage."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter
import unittest

from laserbench.tdse_batch import tune_tdse_batch
from laserbench.custom_batch import measure,valid_job,value
from laserbench.tdse_tuning import tdse_case,NONCOMMUTING,CHAIN


def fake(case,p,t,jobs,timeout,journal,**kw):
    sizes=[min(p,jobs-i) for i in range(0,jobs,p)]
    times=[1. if (case.parameters["method"],p,t)==("dop853-stencil",2,2) else 10.]*len(sizes)
    return {"state":"completed","processes":p,"threads_per_process":t,
            "target_jobs":jobs,"valid_jobs":jobs,"attempted_jobs":jobs,
            "batch_sizes":sizes,"batch_times_s":times,"startup_s":1.,
            "shutdown_s":1.,"makespan_s":2.+sum(times)}


class TDSEBatchTests(unittest.TestCase):
    def test_search(self):
        with TemporaryDirectory() as tmp:
            r=tune_tdse_batch(8,5.,2.,3,Path(tmp)/"out",model=CHAIN,
                methods=("dop853-csr","dop853-stencil"),execute=fake,
                environment=lambda:{"physical_cpus":4},scope=lambda:{},
                available=lambda:4,memory=lambda:2**34)
            self.assertEqual(r["state"],"completed")
            b=r["recommendation"]["fastest"]
            self.assertEqual((b["method"],b["processes"],b["threads_per_process"]),("dop853-stencil",2,2))
            self.assertEqual(b["median_s"],4.)
            self.assertTrue(all(p*t<=4 and p<=3 for _,p,t in r["planned_grid"]))

    def test_deadline_partial(self):
        now=[0.]
        def execute(*args,**kw):
            self.assertGreaterEqual(kw["deadline"]-now[0],1)
            now[0]=kw["deadline"]
            return {**fake(*args,**kw),"state":"budget_exhausted","makespan_s":None}
        with TemporaryDirectory() as tmp:
            r=tune_tdse_batch(8,5.,2.,3,Path(tmp)/"out",model=CHAIN,budget=20,
                methods=("dop853-csr",),execute=execute,clock=lambda:now[0],
                environment=lambda:{"physical_cpus":4},scope=lambda:{},
                available=lambda:4,memory=lambda:2**34)
            self.assertEqual(r["state"],"unavailable")
            self.assertIsNone(r["recommendation"])
            self.assertLessEqual(now[0],20)

    def test_real_warm_workers_and_validation(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            for m in ("dop853-csr","radau-csc"):
                c=tdse_case(8,5.,2.,m,NONCOMMUTING,.7)
                log=root/(m+".jsonl")
                r=measure(c,2,1,3,60,log,cpu=2,memory=lambda:2**34,deadline=perf_counter()+90)
                self.assertEqual(r["state"],"completed",r)
                self.assertEqual(r["batch_sizes"],[2,1])
                self.assertGreater(value(r,(2,1),3),0.)
                row=json.loads(log.read_text().splitlines()[0])["jobs"][0]
                self.assertTrue(valid_job(c,row,1))
                row["checks"][0]["reference"]["converged"]=False
                self.assertFalse(valid_job(c,row,1))
            c=tdse_case(8,5.,2.,"dop853-csr",CHAIN)
            r=measure(c,1,1,1,60,root/"expired.jsonl",cpu=1,
                      memory=lambda:2**34,deadline=perf_counter()-1)
            self.assertEqual(r["state"],"budget_exhausted")
            self.assertFalse((root/"expired.jsonl").exists())
