"""Finite-job tail handling, resource bounds, recommendation and real smoke."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from laserbench.custom_batch import plan,measure,value,tune_batch,recommend
from laserbench.custom_tuning import custom_case


class CustomBatchTests(unittest.TestCase):
    def test_plan(self):
        for cpu in (1,14,36,128,1024):
            for jobs in (1,3,17,256):
                pts=plan(cpu,cpu//2 or 1,3,jobs)
                self.assertTrue(all(p*t<=cpu and p<=min(3,jobs) for p,t in pts))
                self.assertIn((1,cpu),pts)
        self.assertEqual(plan(8,4,0,3),[])
        with self.assertRaises(ValueError):
            plan(8,4,8,257)

    def test_search(self):
        def execute(case,p,t,jobs,timeout,journal,**kw):
            sizes=[min(p,jobs-i) for i in range(0,jobs,p)]
            times=[1. if (p,t)==(3,2) else 10.]*len(sizes)
            return {"state":"completed","processes":p,"threads_per_process":t,
                    "target_jobs":jobs,"attempted_jobs":jobs,"valid_jobs":jobs,
                    "batch_sizes":sizes,"batch_times_s":times,"startup_s":1.,
                    "shutdown_s":1.,"makespan_s":2.+sum(times)}
        with TemporaryDirectory() as tmp:
            r=tune_batch(custom_case("NM01",32),7,Path(tmp)/"out",
                         environment=lambda:{"physical_cpus":6},scope=lambda:{},
                         available=lambda:6,memory=lambda:2**35,execute=execute)
            self.assertEqual(r["state"],"completed")
            best=r["recommendation"]["fastest"]
            self.assertEqual((best["processes"],best["threads_per_process"]),(3,2))
            self.assertEqual(best["median_s"],5.)
            self.assertFalse(r["scored"])

    def test_real_custom_workers_and_tail(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            for args in (("NM01",32),("NM02",16),("NM04",64,16)):
                c=custom_case(*args)
                r=measure(c,2,1,3,60,root/(c.id+".jsonl"),cpu=2,memory=lambda:2**34)
                self.assertEqual(r["state"],"completed",r)
                self.assertEqual(r["batch_sizes"],[2,1])
                self.assertEqual(r["valid_jobs"],3)
                self.assertGreater(value(r,(2,1),3),0)
                r["batch_sizes"]=[2,2]
                self.assertIsNone(value(r,(2,1),3))
            r=measure(custom_case("NM01",32),1,1,1,60,root/"skip.jsonl",cpu=1,memory=lambda:0)
            self.assertEqual(r["state"],"skipped")
            self.assertFalse((root/"skip.jsonl").exists())

    def test_near_best(self):
        a={"processes":2,"threads_per_process":2,"median_s":1.}
        b={"processes":1,"threads_per_process":2,"median_s":1.04}
        self.assertEqual(recommend([a,b])["recommended"],b)
