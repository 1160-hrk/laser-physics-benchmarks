"""Common-model accuracy, independent small dense reference and local comparison."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from laserbench.tdse_tuning import METHODS,tdse_case,sample,compare_tdse
from laserbench.runner import run_case
from laserbench.quantum_dynamics import chain_exact,area


class TDSEMethodTests(unittest.TestCase):
    def test_contract(self):
        cases=[tdse_case(16,8.,2.,m) for m in METHODS]
        self.assertEqual(len({c.metadata()["input_digest"] for c in cases}),len(METHODS))
        self.assertTrue(all(not c.scored for c in cases))
        self.assertTrue(all({k:v for k,v in c.parameters.items() if k!="method"}==
                         {k:v for k,v in cases[0].parameters.items() if k!="method"} for c in cases))
        for args in ((3,8.,2.,METHODS[0]),(16,float("nan"),2.,METHODS[0]),(16,8.,2.,"other")):
            with self.assertRaises(ValueError):
                tdse_case(*args)

    def test_independent_reference(self):
        import numpy as np
        from scipy.linalg import expm
        n=12
        x=np.exp(.13j*np.arange(n))/np.sqrt(n)
        k=np.diag(np.ones(n-1),1)+np.diag(np.ones(n-1),-1)
        a=area(2.,2.)
        self.assertLess(np.linalg.norm(chain_exact(x,a)-expm(-1j*a*k)@x),1e-12)

    def test_real_methods(self):
        for method in METHODS:
            with self.subTest(method=method):
                c=tdse_case(12,8.,2.,method)
                row=run_case(c,repeats=1,threads=1,timeout=60,warmup=True)
                self.assertEqual(row["status"],"passed",row)
                self.assertIsNotNone(sample(c,row,1),row)
                row["checks"][-1]["state_l2_error"]=1.
                self.assertIsNone(sample(c,row,1))

    def test_partial_recommendation(self):
        def execute(c,**kw):
            if c.parameters["method"]=="radau-dense":
                return {"status":"timeout","case":c.metadata()}
            t=2. if c.parameters["method"]=="dop853-stencil" else 3.
            check={"passed":True,"solver_success":True,"tolerance":2e-6,
                   "state_l2_error":1e-8,"norm_error":1e-9,"nfev":50,"njev":0,"nlu":0}
            return {"case":c.metadata(),"status":"passed","requested_native_threads":1,
                    "requested_repeats":1,"requested_warmup":True,"median_s":t,"times_s":[t],
                    "setup_times_s":[.1],"checks":[{**check,"warmup":True},{**check,"warmup":False}]}
        with TemporaryDirectory() as d:
            r=compare_tdse(16,8.,2.,Path(d)/"out",execute=execute,
                           environment=lambda:{},available=lambda:1)
            self.assertEqual(r["state"],"partial")
            self.assertEqual(r["recommendation"]["fastest_compute"]["method"],"dop853-stencil")
            self.assertEqual(len(r["trials"]),15)
