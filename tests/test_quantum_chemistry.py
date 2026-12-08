import importlib.util
import os
import unittest
from unittest.mock import patch
from laserbench.registry import get_case
from laserbench.runner import run_case
from laserbench.worker import execute


class ChemistryAvailabilityTests(unittest.TestCase):
    def test_missing_dependency_is_skip(self):
        with patch("importlib.util.find_spec",return_value=None):
            result=execute(get_case("CH01","smoke"),1,False)
        self.assertEqual(result["status"],"skipped")
        self.assertEqual(result["reason"],"optional_pyscf_not_installed")

    def test_optional_backend_is_not_required_for_registry(self):
        self.assertEqual(get_case("CH02","standard").backend,"pyscf")

    def test_required_backend_present(self):
        if os.environ.get("LASERBENCH_REQUIRE_CHEMISTRY")=="1":
            self.assertIsNotNone(importlib.util.find_spec("pyscf"))


@unittest.skipUnless(importlib.util.find_spec("pyscf"),"optional PySCF not installed")
class ChemistryTests(unittest.TestCase):
    def test_smoke_subprocess(self):
        for ident in ("CH01","CH02"):
            with self.subTest(ident=ident):
                r=run_case(get_case(ident,"smoke"),repeats=1,warmup=False,threads=1)
                self.assertEqual(r["status"],"passed",r)
                self.assertEqual(r["checks"][0]["basis_functions"],2)
                self.assertEqual(r["checks"][0]["electrons"],2)
                self.assertEqual(r["pyscf_threads"],1)
                self.assertFalse(r["case"]["scored"])

    def test_rhf_h2_independent_integral_formula(self):
        import numpy as np
        from pyscf import lib
        from laserbench.quantum_chemistry import prepare,make_scf
        lib.num_threads(1)
        case=get_case("CH01","smoke")
        p,mol=prepare(case.parameters)
        # H2 bonding orbital in the two-function symmetric STO-3G basis.
        s=mol.intor("int1e_ovlp")
        c=np.ones(2)/np.sqrt(np.ones(2)@s@np.ones(2))
        h=mol.intor("int1e_kin")+mol.intor("int1e_nuc")
        eri=mol.intor("int2e")
        expected=2*(c@h@c)+np.einsum("i,j,k,l,ijkl->",c,c,c,c,eri)+mol.energy_nuc()
        hf=make_scf(mol,p,"rhf")
        hf.kernel()
        self.assertTrue(hf.converged)
        self.assertAlmostEqual(float(hf.e_tot),float(expected),places=8)


if __name__=="__main__":
    unittest.main()
