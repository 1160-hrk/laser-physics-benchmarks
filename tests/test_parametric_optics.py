import unittest
import numpy as np
from laserbench.registry import get_case
from laserbench.runner import run_case
from laserbench.parametric_optics import (
    mixing_rhs,cw_propagate,balance_error,pulse_prepare,half_operator,
    pulse_propagate,cavity,opa_compute,opa_validate
)


class ParametricTests(unittest.TestCase):
    def test_smoke_subprocess(self):
        for ident in ("OP01","OP02","OP03"):
            with self.subTest(ident=ident):
                r = run_case(get_case(ident,"smoke"),repeats=1,warmup=False)
                self.assertEqual(r["status"],"passed",r)
                self.assertFalse(r["case"]["scored"])

    def test_cw_undepleted_pump_limit(self):
        pump,seed,length = 1.2,1e-6,0.7
        y = np.array([pump,seed,0.],dtype=complex)
        out = cw_propagate(y,length,100)
        np.testing.assert_allclose(out[1:],
            [seed*np.cosh(pump*length),1j*seed*np.sinh(pump*length)],
            atol=1e-13,rtol=1e-7)

    def test_cw_independent_adaptive_reference(self):
        from scipy.integrate import solve_ivp
        y = np.array([1.2,0.4+0.1j,0.1j])
        sol = solve_ivp(lambda z,y:mixing_rhs(y),(0,1.),y,
                        method="DOP853",rtol=1e-12,atol=1e-14)
        self.assertTrue(sol.success)
        ref = sol.y[:,-1]
        e = [np.linalg.norm(cw_propagate(y,1.,n)-ref) for n in (10,20,40)]
        self.assertGreater(e[0]/e[1],10)
        self.assertGreater(e[1]/e[2],10)
        self.assertLess(balance_error(y,cw_propagate(y,1.,100)),1e-8)

    def test_pulse_strang_refinement(self):
        p = dict(get_case("OP02","smoke").parameters)
        data = pulse_prepare(p)
        y = data[3]
        def at(n):
            return pulse_propagate(y,p["length"],n,half_operator(data,n))
        ref = at(192)
        e = [np.linalg.norm(at(n)-ref) for n in (6,12,24)]
        self.assertGreater(e[0]/e[1],3.)
        self.assertGreater(e[1]/e[2],3.)

    def test_cw_opo_threshold_and_saturation(self):
        # Constant fields and zero dispersion/walk-off reduce to the CW map.
        p = dict(get_case("OP03","smoke").parameters)
        p.update(n=8,roundtrips=1,steps=80,detuning=0.,delay=0.,
                 walkoff=[0.,0.,0.],beta2=[0.,0.,0.])
        data = list(pulse_prepare(p))
        y = np.zeros((3,p["n"]),dtype=complex)
        y[1] = 1e-6
        threshold = np.arccosh(1/p["retention"])/p["length"]
        for factor in (0.8,1.2):
            amplitude = factor*threshold
            y[0] = amplitude
            data[3] = y
            signal,history,_,_ = cavity(tuple(data),p["steps"])
            gain = np.linalg.norm(signal)/np.linalg.norm(y[1])
            expected = p["retention"]*np.cosh(amplitude*p["length"])
            self.assertAlmostEqual(gain,expected,places=7)
            self.assertEqual(gain>1,factor>1)
        p["roundtrips"] = 200
        y[1] = 0.02
        signal,history,balance,boundary = cavity(tuple(data),40)
        self.assertGreater(history[-1],history[0])
        self.assertLess((history[-10:].max()-history[-10:].min())/history[-1],1e-3)
        self.assertLess(balance,1e-6)
        self.assertLess(boundary,1e-10)

    def test_corrupted_opa_rejected(self):
        case = get_case("OP02","smoke")
        data,out = opa_compute(case.prepare(case.parameters))
        self.assertFalse(opa_validate((data,0.5*out))["passed"])


if __name__ == "__main__":
    unittest.main()
