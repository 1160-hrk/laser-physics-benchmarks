"""Joint search, independent confirmation and deadline behavior."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from laserbench.tdse_joint import tune_joint,recommend
from laserbench.tdse_tuning import CHAIN


def valid(c,t,elapsed):
    check={"passed":True,"solver_success":True,"tolerance":2e-6,
           "state_l2_error":1e-8,"norm_error":1e-9,"nfev":50,"njev":0,"nlu":0}
    return {"case":c.metadata(),"status":"passed","requested_native_threads":t,
            "requested_repeats":1,"requested_warmup":True,"median_s":elapsed,
            "times_s":[elapsed],"setup_times_s":[.1],
            "checks":[{**check,"warmup":True},{**check,"warmup":False}]}


class JointTests(unittest.TestCase):
    def test_joint_optimum(self):
        def execute(c,*,threads,**kw):
            m=c.parameters["method"]
            return valid(c,threads,1.+abs(threads-3) if m=="dop853-dense" else 10.)
        with TemporaryDirectory() as tmp:
            r=tune_joint(16,8.,2.,Path(tmp)/"out",model=CHAIN,
                  methods=("dop853-csr","dop853-dense"),execute=execute,
                  environment=lambda:{"physical_cpus":4},scope=lambda:{},available=lambda:4)
            self.assertEqual(r["state"],"completed")
            b=r["recommendation"]["fastest_confirmed"]
            self.assertEqual((b["method"],b["requested_threads"]),("dop853-dense",3))
            self.assertEqual(len(b["samples"]),3)
            self.assertFalse(r["scored"])

    def test_budget_and_incomplete_confirmation(self):
        now=[0.]
        def execute(c,*,threads,timeout,**kw):
            self.assertLessEqual(timeout,20-now[0])
            now[0]+=min(timeout,3)
            return valid(c,threads,1.)
        with TemporaryDirectory() as tmp:
            r=tune_joint(16,8.,2.,Path(tmp)/"out",model=CHAIN,budget=20,
                   methods=("dop853-csr",),execute=execute,clock=lambda:now[0],
                   environment=lambda:{"physical_cpus":4},scope=lambda:{},available=lambda:4)
            self.assertLessEqual(now[0],20)
            self.assertIn(r["state"],("partial","unavailable"))
            self.assertTrue(all(len(x["samples"])==3 for x in r["confirmed"]))

    def test_drift_suppresses_recommendation(self):
        counter=[0]
        def env():
            counter[0]+=1
            return {"physical_cpus":1,"counter":counter[0]}
        with TemporaryDirectory() as tmp:
            r=tune_joint(16,8.,2.,Path(tmp)/"out",model=CHAIN,
                  methods=("dop853-csr",),execute=lambda c,threads,**kw:valid(c,threads,1.),
                  environment=env,scope=lambda:{},available=lambda:1)
            self.assertEqual(r["state"],"unavailable")
            self.assertIsNone(r["recommendation"])
            self.assertEqual(len(r["confirmed"]),1)

    def test_real_single_setting(self):
        with TemporaryDirectory() as tmp:
            r=tune_joint(8,5.,2.,Path(tmp)/"out",methods=("dop853-csr",),
                  budget=90,timeout=20,available=lambda:1,scope=lambda:{},
                  environment=lambda:{"physical_cpus":1})
            self.assertEqual(r["state"],"completed",r)
            self.assertEqual(len(r["confirmed"][0]["samples"]),3)
