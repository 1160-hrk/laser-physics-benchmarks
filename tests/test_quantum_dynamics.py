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

    def test_sparse_jacobian_directional_derivative(self):
        from laserbench.quantum_dynamics import tdse_prepare, real_rhs, real_jacobian
        p = {"n":8,"duration":2.,"bandwidth":8.,"initial":"distributed"}
        data = tdse_prepare(p)
        rng = np.random.default_rng(22)
        y, v = rng.normal(size=16), rng.normal(size=16)
        t, h = 0.43, 1e-5
        fd = (real_rhs(t,y+h*v,data)-real_rhs(t,y-h*v,data))/(2*h)
        np.testing.assert_allclose(real_jacobian(t,data)@v,fd,atol=1e-8,rtol=1e-8)

    def test_lindblad_against_dense_jump_operators(self):
        from scipy.integrate import solve_ivp
        from laserbench.quantum_dynamics import envelope, lindblad_prepare, lindblad_compute
        case = get_case("QD03","smoke")
        p,k,x,rho0 = lindblad_prepare(case.parameters)
        n = len(x)
        jumps = []
        for j in range(1,n):
            l = np.zeros((n,n),dtype=complex)
            l[0,j] = np.sqrt(p["gamma"])
            jumps.append(l)
        def rhs(t,y):
            rho = y.reshape(n,n)
            h = envelope(t,p["duration"])*k.toarray()
            f = -1j*(h@rho-rho@h)
            for l in jumps:
                q = l.conj().T@l
                f += l@rho@l.conj().T-(q@rho+rho@q)/2
            return f.ravel()
        sol = solve_ivp(rhs,(0,p["duration"]),rho0.ravel(),
                        method="DOP853",rtol=1e-11,atol=1e-13)
        self.assertTrue(sol.success)
        result = lindblad_compute(lindblad_prepare(p))
        self.assertTrue(result[3])
        np.testing.assert_allclose(result[2],sol.y[:,-1].reshape(n,n),
                                   atol=2e-8,rtol=2e-8)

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
