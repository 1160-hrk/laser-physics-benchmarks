"""Analytic and discrete checks of the separate optical review."""
from importlib.util import spec_from_file_location,module_from_spec
from pathlib import Path
import unittest

import numpy as np
from laserbench.registry import get_case

SPEC=spec_from_file_location("review_optical",Path(__file__).resolve().parents[1]/"scripts"/"review_optical.py")
review=module_from_spec(SPEC)
SPEC.loader.exec_module(review)


class OpticalReviewTests(unittest.TestCase):
    def test_raman_circular_convolution(self):
        p=dict(get_case("NL02","smoke").parameters)
        p["n"]=128
        t,_,dt=review.reference_grid(p)
        x=np.exp(-t*t)
        lag=np.arange(p["n"])*dt
        kernel=np.exp(-lag/p["tau2"])*np.sin(lag/p["tau1"])
        kernel/=kernel.sum()
        expected=sum(weight*np.roll(x,j) for j,weight in enumerate(kernel))
        actual=np.fft.ifft(np.fft.fft(x)*review.response_spectrum(p,dt)).real
        np.testing.assert_allclose(actual,expected,atol=1e-13,rtol=1e-13)

    def test_soliton_limit_and_refinement(self):
        p=dict(get_case("NL02","smoke").parameters)
        p.update(order=1.,beta3=0.,raman_fraction=0.,shock=0.)
        t,_,_=review.reference_grid(p)
        exact=np.exp(0.5j*p["distance"])/np.cosh(t)
        coarse=review.relative_error(review.split_reference(p,20),exact)
        fine=review.relative_error(review.split_reference(p,40),exact)
        self.assertLess(fine,3e-4)
        self.assertLess(fine,coarse/3)

    def test_relative_error_rejects_nonfinite(self):
        with self.assertRaises(RuntimeError):
            review.relative_error(np.array([np.nan]),np.ones(1))


if __name__=="__main__":
    unittest.main()
