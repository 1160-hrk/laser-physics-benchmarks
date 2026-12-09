"""Small independent-reference sanity tests."""
from importlib.util import spec_from_file_location,module_from_spec
from pathlib import Path
import unittest

import numpy as np
from laserbench.registry import get_case

SPEC=spec_from_file_location("review_laser",Path(__file__).resolve().parents[1]/"scripts"/"review_laser.py")
review=module_from_spec(SPEC)
SPEC.loader.exec_module(review)


class LaserReviewTests(unittest.TestCase):
    def test_fourier_seed(self):
        p=dict(get_case("LS03","smoke").parameters)
        t=np.arange(p["n"])*p["window"]/p["n"]-p["window"]/2
        modes=np.arange(-16,17)
        rng=np.random.Generator(np.random.PCG64(p["seed"]))
        c=rng.standard_normal(33)+1j*rng.standard_normal(33)
        expected=p["noise"]*(np.exp(2j*np.pi*t[:,None]*modes/p["window"])@c)/np.sqrt(66)
        np.testing.assert_allclose(review.cavity_initial(p),expected,atol=1e-15)
        np.testing.assert_allclose(review.cavity_initial(p),
            review.cavity_initial({**p,"n":2*p["n"]})[::2],atol=1e-15)

    def test_reservoir_limits(self):
        self.assertAlmostEqual(review.reservoir_update(.3,.8,1.,1.,0.),.3*np.exp(-1))
        self.assertAlmostEqual(review.reservoir_update(.3,.8,1.,1.,100.),.8)
        self.assertAlmostEqual(review.reservoir_update(.8,.8,0.,1.,.15),.8)

    def test_linear_loss_only_cavity(self):
        p=dict(get_case("LS02","smoke").parameters)
        p.update(g0=0.,q0=0.,kerr=0.,roundtrips=3)
        u,h=review.cavity_reference(p)
        dt=p["window"]/p["n"]
        w=2*np.pi*np.fft.fftfreq(p["n"],dt)
        initial=review.cavity_initial(p)
        expected=np.fft.ifft(np.fft.fft(initial)*np.exp(
            -3*(p["loss"]/2+w*w/(2*p["filter_width"]**2)+.5j*p["dispersion"]*w*w)))
        np.testing.assert_allclose(u,expected,atol=1e-13)
        self.assertAlmostEqual(h[-1,0],dt*np.sum(abs(expected)**2))

    def test_cw_equilibrium_and_gain_decay(self):
        p=dict(get_case("LS01","smoke").parameters)
        pump,active,initial=review.rate_initial(p)
        self.assertEqual(initial.shape,(2,p["n"]))
        ref=review.rate_reference(p,1e-10).reshape(2,p["n"],-1)
        self.assertTrue(np.all(ref>0))
        equilibrium=(pump/p["loss"]-1)/p["tau_g"]
        self.assertLess(np.max(abs(ref[0,~active,-1]/equilibrium[~active]-1)),.01)
        self.assertGreater(np.min(ref[0,active].max(axis=1)/equilibrium[active]),2)

    def test_phase_alignment(self):
        u=np.array([1.+2j,3.-1j])
        h=np.array([[1.,.5,.2],[2.,.4,.1]])
        errors=review.cavity_errors(u*np.exp(.7j),h,u,h)
        self.assertLess(max(errors.values()),1e-14)


if __name__=="__main__":
    unittest.main()
