"""Analytic sanity checks for the independent parametric reference."""
from importlib.util import spec_from_file_location,module_from_spec
from pathlib import Path
import unittest

import numpy as np
from laserbench.registry import get_case

SPEC=spec_from_file_location("review_parametric",Path(__file__).resolve().parents[1]/"scripts"/"review_parametric.py")
review=module_from_spec(SPEC)
SPEC.loader.exec_module(review)


class ParametricReviewTests(unittest.TestCase):
    def test_adaptive_cw_undepleted_limit(self):
        initial=np.array([1.2,1e-6,0],dtype=complex)
        out=review.cw_reference(initial,0.7,1e-12)
        np.testing.assert_allclose(out[1:],
            [1e-6*np.cosh(1.2*0.7),1j*1e-6*np.sinh(1.2*0.7)],
            rtol=1e-7,atol=1e-13)

    def test_linear_pump_phase(self):
        p=dict(get_case("OP02","smoke").parameters)
        p["seed"]=0.
        _,initial,generator=review.pulse_model(p)
        expected=np.fft.ifft(np.exp(generator*p["length"])*np.fft.fft(initial,axis=-1),axis=-1)
        np.testing.assert_allclose(review.pulse_reference(p,5),expected,atol=1e-12)

    def test_pump_depleted_cw_limit(self):
        p=dict(get_case("OP02","smoke").parameters)
        p.update(n=8,walkoff=[0.,0.,0.],beta2=[0.,0.,0.])
        _,_,generator=review.pulse_model(p)
        x=np.array([1.2,0.3+0.2j,0.1j])
        initial=np.repeat(x[:,None],p["n"],axis=1)
        exact=review.cw_reference(x,p["length"],1e-12)
        actual=review.propagator(p,generator,100)(initial)
        np.testing.assert_allclose(actual,np.repeat(exact[:,None],p["n"],axis=1),atol=1e-9)

    def test_cavity_loss_and_phase_without_pump(self):
        p=dict(get_case("OP03","smoke").parameters)
        p.update(pump=0.,roundtrips=3,walkoff=[0.,0.,0.],beta2=[0.,0.,0.])
        w,initial,_=review.pulse_model(p)
        boundary=p["retention"]*np.exp(1j*p["detuning"]-1j*w*p["delay"])
        expected=np.fft.ifft(boundary**3*np.fft.fft(initial[1]))
        actual,history=review.cavity_reference(p,4)
        np.testing.assert_allclose(actual,expected,atol=1e-12)
        np.testing.assert_allclose(history,np.sum(abs(initial[1])**2)*p["retention"]**(2*np.arange(1,4)),atol=1e-12)


if __name__=="__main__":
    unittest.main()
