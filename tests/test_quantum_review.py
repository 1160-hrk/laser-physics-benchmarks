"""Small analytic sanity checks of the independent review implementation."""
from importlib.util import spec_from_file_location,module_from_spec
from pathlib import Path
import unittest
from unittest.mock import patch

import numpy as np
from scipy.linalg import expm

SPEC=spec_from_file_location("review_quantum",Path(__file__).resolve().parents[1]/"scripts"/"review_quantum.py")
review=module_from_spec(SPEC)
SPEC.loader.exec_module(review)


class QuantumReviewTests(unittest.TestCase):
    def test_two_state_reference(self):
        x=np.array([1.,0.],dtype=complex)
        theta=0.37
        np.testing.assert_allclose(review.open_chain_reference(x,theta),
                                   [np.cos(theta),-1j*np.sin(theta)],atol=1e-13)

    def test_explicit_modes_against_dense_exponential(self):
        n=7
        k=np.diag(np.ones(n-1),1)+np.diag(np.ones(n-1),-1)
        x=np.arange(n)+1j
        np.testing.assert_allclose(review.open_chain_reference(x,0.61),
                                   expm(-0.61j*k)@x,atol=1e-12)

    def test_sink_amplitude_damping_limit(self):
        p={"n":2,"duration":3.,"gamma":0.4}
        decay=np.exp(-p["gamma"]*p["duration"])
        expected=np.array([[1-0.5*decay,-0.5j*np.sqrt(decay)],
                           [0.5j*np.sqrt(decay),0.5*decay]])
        np.testing.assert_allclose(review.reference("QD03",p),expected,atol=1e-13)

    def test_quick_review_rejects_false_positive_validator(self):
        from laserbench.registry import get_case
        case=get_case("QD01","smoke")
        with patch.object(review,"reference",return_value=np.zeros(case.parameters["n"],dtype=complex)):
            result=review.evaluate("QD01","smoke")
        self.assertTrue(result["production_validator_passed"])
        self.assertFalse(result["passed"])
