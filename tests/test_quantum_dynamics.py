import unittest
import numpy as np
from laserbench.quantum_dynamics import chain_exact
from laserbench.registry import get_case
from laserbench.runner import run_case


class QuantumTests(unittest.TestCase):
    def test_two_level_rabi(self):
        theta = 0.37
        actual = chain_exact(np.array([1.,0.],dtype=complex),theta)
        np.testing.assert_allclose(actual,[np.cos(theta),-1j*np.sin(theta)],
                                   atol=1e-13,rtol=1e-13)

    def test_exact_chain_against_dense_exponential(self):
        from scipy.linalg import expm
        from laserbench.quantum_dynamics import chain
        x = np.arange(7)+1j
        theta = 0.61
        np.testing.assert_allclose(chain_exact(x,theta),
            expm(-1j*theta*chain(7).toarray())@x,atol=1e-12,rtol=1e-12)

    def test_smoke_subprocess(self):
        for ident in ("QD01","QD02","QD03"):
            with self.subTest(ident=ident):
                result = run_case(get_case(ident,"smoke"),repeats=1,warmup=False)
                self.assertEqual(result["status"],"passed",result)
                self.assertGreater(result["checks"][0]["nfev"],0)
                self.assertFalse(result["case"]["scored"])

    def test_reject_corrupted_results(self):
        case = get_case("QD01","smoke")
        result = list(case.compute(case.prepare(case.parameters)))
        result[3] = result[3]*0
        self.assertFalse(case.validate(tuple(result))["passed"])
        case = get_case("QD03","smoke")
        result = list(case.compute(case.prepare(case.parameters)))
        result[2] = result[2]*0
        self.assertFalse(case.validate(tuple(result))["passed"])

    def test_radau_matches_explicit(self):
        from laserbench.quantum_dynamics import tdse_prepare,tdse_compute,radau_compute
        p = {"n":8,"duration":2.,"bandwidth":8.,"rtol":1e-9,
             "atol":1e-11,"validation_tol":1e-7}
        a = tdse_compute(tdse_prepare(p))
        b = radau_compute(tdse_prepare(p))
        self.assertTrue(a[4] and b[4])
        np.testing.assert_allclose(a[3],b[3],atol=2e-8,rtol=2e-8)


if __name__ == "__main__":
    unittest.main()
