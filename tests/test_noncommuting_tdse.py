"""Independent dense reference check, convergence budget and worker paths."""
import unittest
from unittest.mock import patch
from laserbench.noncommuting_tdse import reference,rk4_reference,MODEL
from laserbench.tdse_tuning import tdse_case,sample,METHODS
from laserbench.runner import run_case


class NoncommutingTests(unittest.TestCase):
    def test_reference_independent_dense(self):
        import numpy as np
        from scipy.integrate import solve_ivp
        n,b,end,g=8,5.,2.,.7
        d=np.diag(np.linspace(-b/2,b/2,n))
        k=g*(np.diag(np.ones(n-1),1)+np.diag(np.ones(n-1),-1))
        self.assertGreater(np.linalg.norm(d@k-k@d),0.)
        x=np.exp(.13j*np.arange(n))/np.sqrt(n)
        sol=solve_ivp(lambda t,y:-1j*(d+(.6+.4*np.cos(2*np.pi*t/end))*k)@y,
                      (0,end),x,rtol=1e-12,atol=1e-14,t_eval=end*np.arange(1,5)/4)
        self.assertTrue(sol.success)
        ref,info=reference(n,b,end,g)
        self.assertTrue(info["converged"],info)
        self.assertLess(np.max(np.linalg.norm(ref-sol.y,axis=0)),1e-7)
        self.assertGreaterEqual(len(info["history"]),3)

    def test_reference_budget(self):
        reference.cache_clear()
        try:
            with patch("laserbench.noncommuting_tdse.MAX_STATE_STEPS",1):
                ref,info=reference(8,5.,2.,.7)
                self.assertIsNone(ref)
                self.assertFalse(info["converged"])
        finally:
            reference.cache_clear()

    def test_real_workers(self):
        for m in METHODS:
            with self.subTest(method=m):
                c=tdse_case(8,5.,2.,m,MODEL,.7)
                row=run_case(c,repeats=1,threads=1,timeout=60,warmup=True)
                self.assertEqual(row["status"],"passed",row)
                self.assertIsNotNone(sample(c,row,1),row)
                row["checks"][-1]["reference"]["converged"]=False
                self.assertIsNone(sample(c,row,1))

    def test_identity(self):
        self.assertNotEqual(tdse_case(8,5.,2.,METHODS[0]).metadata(),
                            tdse_case(8,5.,2.,METHODS[0],MODEL).metadata())
