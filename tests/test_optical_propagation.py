import unittest
import numpy as np
from laserbench.registry import get_case
from laserbench.runner import run_case
from laserbench.optical_propagation import (
    grid,raman_kernel,nlse_prepare,nlse_compute,nlse_validate,
    gnlse_prepare,gnlse_compute,gnlse_validate,rk4ip,nonlinear_spectrum
)


class OpticalTests(unittest.TestCase):
    def test_smoke_subprocess(self):
        for ident in ("NL01","NL02"):
            with self.subTest(ident=ident):
                r = run_case(get_case(ident,"smoke"),repeats=1,warmup=False)
                self.assertEqual(r["status"],"passed",r)
                self.assertFalse(r["case"]["scored"])

    def test_ssfm_second_order(self):
        p = dict(get_case("NL01","smoke").parameters)
        p["steps"] = 20
        e1 = nlse_validate(nlse_compute(nlse_prepare(p)))["relative_field_error"]
        p["steps"] *= 2
        e2 = nlse_validate(nlse_compute(nlse_prepare(p)))["relative_field_error"]
        self.assertGreater(e1/e2,3.5)

    def test_raman_normalization_and_convolution(self):
        from scipy.fft import fft,ifft
        p = dict(get_case("NL02","smoke").parameters)
        p["n"] = 128
        _,_,dt = grid(p)
        h = raman_kernel(p,dt)
        self.assertAlmostEqual(float(h.sum()*dt),1.,places=13)
        x = np.exp(-((np.arange(p["n"])-p["n"]//2)*dt)**2)
        explicit = sum(h[j]*np.roll(x,j) for j in range(p["n"]))*dt
        np.testing.assert_allclose(ifft(fft(x)*fft(h)).real*dt,explicit,
                                   atol=1e-12,rtol=1e-12)

    def test_rk4ip_nlse_limit(self):
        p = dict(get_case("NL02","smoke").parameters)
        p.update(order=1.,beta3=0.,raman_fraction=0.,shock=0.,steps=80)
        data = gnlse_prepare(p)
        u = rk4ip(data,p["steps"])
        ref = data[4]*np.exp(0.5j*p["distance"])
        self.assertLess(np.linalg.norm(u-ref)/np.linalg.norm(ref),1e-7)

    def test_rk4ip_independent_adaptive_reference(self):
        from scipy.fft import fft,ifft
        from scipy.integrate import solve_ivp
        p = dict(get_case("NL02","smoke").parameters)
        p.update(n=256,distance=0.2)
        data = gnlse_prepare(p)
        a,d = data[4],data[5]
        # Direct spectral ODE with adaptive DOP853, not an integrating factor.
        sol = solve_ivp(lambda z,s:d*s+nonlinear_spectrum(s,data),
                        (0,p["distance"]),fft(a),method="DOP853",
                        rtol=1e-10,atol=1e-12,t_eval=[p["distance"]])
        self.assertTrue(sol.success)
        ref = ifft(sol.y[:,-1])
        errors = [np.linalg.norm(rk4ip(data,n)-ref)/np.linalg.norm(ref)
                  for n in (8,16,32)]
        self.assertLess(errors[-1],2e-6)
        self.assertGreater(errors[0]/errors[1],7.)
        self.assertGreater(errors[1]/errors[2],7.)

    def test_temporal_grid_refinement(self):
        from scipy.signal import resample
        p = dict(get_case("NL02","smoke").parameters)
        p.update(n=512,distance=0.25,steps=160)
        a = rk4ip(gnlse_prepare(p),p["steps"])
        p["n"] = 1024
        b = rk4ip(gnlse_prepare(p),p["steps"])
        ref = resample(b,len(a))
        self.assertLess(np.linalg.norm(a-ref)/np.linalg.norm(ref),0.02)

    def test_corrupted_outputs_rejected(self):
        case = get_case("NL01","smoke")
        p,t,a,u = case.compute(case.prepare(case.parameters))
        self.assertFalse(case.validate((p,t,a,u*0.5))["passed"])
        case = get_case("NL02","smoke")
        data,u = case.compute(case.prepare(case.parameters))
        self.assertFalse(case.validate((data,u*0.5))["passed"])


if __name__ == "__main__":
    unittest.main()
