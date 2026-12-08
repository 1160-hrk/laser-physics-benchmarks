import unittest
import numpy as np
from laserbench.registry import get_case
from laserbench.runner import run_case
from laserbench.laser_dynamics import (
    rate_prepare,rate_rhs,integrate_rates,cavity_prepare,cavity_step,
    cavity_evolve,cavity_validate,recover
)


class LaserTests(unittest.TestCase):
    def test_smoke_subprocess(self):
        for ident in ("LS01","LS02","LS03"):
            with self.subTest(ident=ident):
                r = run_case(get_case(ident,"smoke"),repeats=1,warmup=False)
                self.assertEqual(r["status"],"passed",r)
                self.assertFalse(r["case"]["scored"])

    def test_cw_equilibrium_and_relaxation_jacobian(self):
        p = dict(get_case("LS01","smoke").parameters)
        data = rate_prepare(p)
        pump = data[1]
        s = (pump/p["loss"]-1)/p["tau_g"]
        g = np.full_like(s,p["loss"])
        y = np.stack((s,g))
        np.testing.assert_allclose(rate_rhs(180,y.ravel(),data),0.,atol=1e-14)
        j = np.array([[0.,s[0]],[-p["loss"],-1/p["tau_g"]-s[0]]])
        vals = np.linalg.eigvals(j)
        self.assertTrue(np.all(vals.real<0))
        self.assertGreater(abs(vals[0].imag),0.)
        v = np.zeros_like(y)
        v[:,0] = [0.4,0.7]
        h = 1e-6
        fd = ((rate_rhs(180,(y+h*v).ravel(),data)-rate_rhs(180,(y-h*v).ravel(),data))/(2*h)).reshape(y.shape)
        np.testing.assert_allclose(fd[:,0],j@v[:,0],atol=1e-9,rtol=1e-9)

    def test_q_switch_small_photon_seed_resolved(self):
        from laserbench.laser_dynamics import reference_rates
        p = dict(get_case("LS01","smoke").parameters)
        data = rate_prepare(p)
        sol = integrate_rates(data,p["rtol"],p["atol"])
        ref = reference_rates(data)
        self.assertTrue(sol.success and ref.success)
        photons = sol.y[:p["n"]]
        expected = ref.y[:p["n"]]
        self.assertLess(expected.min(),1e-9)
        self.assertGreater(photons.min(),0.)
        self.assertLess(np.max(np.abs(photons/expected-1)),1e-5)

    def test_linear_cavity_limit(self):
        p = dict(get_case("LS02","smoke").parameters)
        p.update(g0=0.,q0=0.,kerr=0.,loss=0.2)
        data = list(cavity_prepare(p))
        w = data[2]
        index = 3
        a = np.exp(2j*np.pi*index*np.arange(p["n"])/p["n"])
        u,_,_,_,v = cavity_step(a,0.,0.,tuple(data))
        expected = a*np.exp(-p["loss"]/2-w[index]**2/(2*p["filter_width"]**2)
                            -0.5j*p["dispersion"]*w[index]**2)
        np.testing.assert_allclose(u,expected,atol=1e-12,rtol=1e-12)
        self.assertLess(v,1e-12)

    def test_gain_absorber_recovery_limits(self):
        self.assertAlmostEqual(recover(0.3,0.8,0.,1.,0.),0.3)
        self.assertAlmostEqual(recover(0.3,0.8,1.,1.,100.),0.8)
        self.assertAlmostEqual(recover(0.3,0.8,1.,1.,0.),0.3*np.exp(-1))

    def test_noise_seed_consistent_on_refined_grid(self):
        p = dict(get_case("LS03","smoke").parameters)
        a = cavity_prepare(p)[4]
        b = cavity_prepare({**p,"n":2*p["n"]})[4]
        np.testing.assert_allclose(a,b[::2],atol=1e-15,rtol=1e-13)

    def test_cavity_rejects_corrupted_output(self):
        case = get_case("LS02","smoke")
        data = cavity_prepare(case.parameters)
        u,h,v = cavity_evolve(data)
        self.assertFalse(cavity_validate((data,(0.5*u,h,v)))["passed"])


if __name__ == "__main__":
    unittest.main()
