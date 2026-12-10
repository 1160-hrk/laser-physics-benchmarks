"""Component model, independent holdout, resource policy and synthetic search."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from laserbench.batch_forecast import (component_model,predict,check_holdout,
                                       tune_forecast,calibration_count)
from laserbench.custom_tuning import custom_case
from laserbench.custom_batch import measure


def fake(p,t,jobs,full=2.,tail=1.):
    sizes=[min(p,jobs-i) for i in range(0,jobs,p)]
    times=[full if s==p else tail for s in sizes]
    return {"state":"completed","processes":p,"threads_per_process":t,
            "target_jobs":jobs,"valid_jobs":jobs,"attempted_jobs":jobs,
            "batch_sizes":sizes,"batch_times_s":times,"startup_s":3.,
            "shutdown_s":1.,"makespan_s":4.+sum(times)}


class BatchForecastTests(unittest.TestCase):
    def test_exact_tail_and_holdout(self):
        pt=(3,2)
        target=10000
        m=component_model(fake(*pt,7),pt,target)
        self.assertEqual(predict(m,3,target),6671.)
        h=check_holdout(m,fake(*pt,13),pt,target)
        self.assertTrue(h["passed"])
        self.assertEqual(h["relative_makespan_error"],0.)
        self.assertFalse(check_holdout(m,fake(*pt,13,full=4.),pt,target)["passed"])
        with self.assertRaises(ValueError):
            predict(m,3,target+1)

    def test_search_independent_holdout_and_budget(self):
        calls=[]
        def execute(case,p,t,jobs,timeout,journal,**kw):
            calls.append((p,t,jobs,Path(journal).name))
            self.assertLessEqual(jobs,kw["job_limit"])
            self.assertLessEqual(p*t,kw["cpu"])
            full=1. if (p,t)==(3,2) else 20.
            # Reject the apparent optimum only on held-out data.
            if (p,t)==(3,2) and Path(journal).name.startswith("holdout"):
                full=5.
            return fake(p,t,jobs,full=full)
        with TemporaryDirectory() as tmp:
            r=tune_forecast(custom_case("NM01",32),10000,Path(tmp)/"out",
                environment=lambda:{"physical_cpus":6},scope=lambda:{},available=lambda:6,
                memory=lambda:2**35,execute=execute)
            self.assertEqual(r["state"],"completed")
            rejected=next(x for x in r["forecasts"] if (x["processes"],x["threads_per_process"])==(3,2))
            self.assertFalse(rejected["eligible"])
            self.assertNotEqual(r["recommendation"]["fastest"]["processes"],3)
            self.assertTrue(all(j<10000 for _,_,j,_ in calls))
            self.assertTrue(all(j==calibration_count(p,10000,4 if name.startswith("holdout") else 2)
                                for p,t,j,name in calls))
            self.assertNotIn("median_s",r["recommendation"]["fastest"])

    def test_real_small_calibration(self):
        with TemporaryDirectory() as tmp:
            c=custom_case("NM01",32)
            row=measure(c,1,1,2,60,Path(tmp)/"fit.jsonl",cpu=1,
                        memory=lambda:2**34,job_limit=5)
            self.assertEqual(row["state"],"completed",row)
            model=component_model(row,(1,1),1000)
            self.assertGreater(predict(model,1,1000),0.)
