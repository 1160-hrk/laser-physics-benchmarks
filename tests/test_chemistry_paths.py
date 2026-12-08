"""Revision-3 observed path contract and conservative comparison gates."""
import copy
from dataclasses import replace
import importlib.util
import unittest

from laserbench.registry import get_case
from laserbench.comparison import compare,chemistry_path_signature
from laserbench.worker import execute
from test_comparison import single,result


def observed(ident="CH02"):
    row=single(ident,"standard")
    for check in row["checks"]:
        path={"rhf":{"jk_cache_bytes":[171898320]*11}}
        if ident=="CH01":
            path["rks"]={"jk_cache_bytes":[171898320]*9}
        else:
            path["mp2_ovov_storage"]=["numpy.ndarray"]
        check["chemistry_path"]=path
    return row


class ChemistryPathTests(unittest.TestCase):
    def test_revision_and_budget(self):
        for ident in ("CH01","CH02"):
            for profile,budget,rev in (("smoke",128,2),("quick",384,2),("standard",2048,3)):
                c=get_case(ident,profile)
                self.assertEqual(c.revision,rev)
                self.assertEqual(c.parameters["max_memory_mb"],budget)
                self.assertEqual("path_observation" in c.parameters,rev==3)
                if rev==3:
                    self.assertEqual(c.estimated_bytes,4*1024**3)

    def test_stable_paths_match(self):
        for ident in ("CH01","CH02"):
            a=observed(ident)
            b=copy.deepcopy(a)
            b["times_s"]=[4.]*3
            b["median_s"]=4.
            row=compare(result([a]),result([b]))["rows"][0]
            self.assertEqual(row["relative_index"],500.)
            self.assertEqual(row["reference_chemistry_path"],row["candidate_chemistry_path"])
            self.assertFalse(row["eligible_for_official_score"])

    def test_mixed_missing_and_mismatched_paths(self):
        a=observed()
        for mode,reason in (("missing","chemistry_path_unobserved"),
                            ("mixed","chemistry_path_mixed"),
                            ("varying","chemistry_path_varies_between_iterations"),
                            ("storage","incompatible_chemistry_path"),
                            ("malformed","chemistry_path_unobserved"),
                            ("uncached","incompatible_chemistry_path")):
            b=copy.deepcopy(a)
            if mode=="missing":
                b["checks"][0].pop("chemistry_path")
            elif mode=="mixed":
                b["checks"][1]["chemistry_path"]["rhf"]["jk_cache_bytes"][0]=None
            elif mode=="varying":
                b["checks"][1]["chemistry_path"]["mp2_ovov_storage"]=["h5py._hl.dataset.Dataset"]
            elif mode=="malformed":
                b["checks"][1]["chemistry_path"]["rhf"]["jk_cache_bytes"]=[True]
            elif mode=="storage":
                for check in b["checks"]:
                    check["chemistry_path"]["mp2_ovov_storage"]=["h5py._hl.dataset.Dataset"]
            else:
                for check in b["checks"]:
                    check["chemistry_path"]["rhf"]["jk_cache_bytes"]=[None]*11
            row=compare(result([a]),result([b]))["rows"][0]
            self.assertEqual(row["reason"],reason,mode)
            self.assertIsNone(row["relative_index"],mode)
            self.assertEqual(row["candidate"],2.)  # Raw timing remains available.

    def test_rks_and_legacy(self):
        a=observed("CH01")
        b=copy.deepcopy(a)
        b["checks"][1]["chemistry_path"]["rks"]["jk_cache_bytes"][0]=None
        self.assertEqual(chemistry_path_signature(b)[1],"chemistry_path_mixed")
        legacy=single("CH01","quick")
        row=compare(result([legacy]),result([legacy]))["rows"][0]
        self.assertEqual(row["relative_index"],1000.)
        self.assertIn("legacy_chemistry_path_unobserved",row["notes"])
        self.assertEqual(compare(result([a]),result([legacy]))["rows"][0]["reason"],"missing_case")
        old=copy.deepcopy(a)
        old["case"]["revision"]=2
        self.assertEqual(compare(result([a]),result([old]))["rows"][0]["reason"],"incompatible_case")


@unittest.skipUnless(importlib.util.find_spec("pyscf"),"optional PySCF not installed")
class ObservedChemistryTests(unittest.TestCase):
    def test_observation_does_not_change_smoke_energy(self):
        for ident in ("CH01","CH02"):
            with self.subTest(ident=ident):
                base=get_case(ident,"smoke")
                # Use tiny H2 inputs with the same observation hooks as Standard r3.
                revised=replace(base,revision=3,
                                parameters={**base.parameters,"path_observation":"jk-cache-and-ovov-v1"})
                a=execute(base,1,False)
                b=execute(revised,1,True)
                self.assertEqual(a["status"],"passed",a)
                self.assertEqual(b["status"],"passed",b)
                for check in b["checks"]:
                    path=check["chemistry_path"]
                    self.assertTrue(path["rhf"]["jk_cache_bytes"])
                    if ident=="CH01":
                        self.assertTrue(path["rks"]["jk_cache_bytes"])
                        self.assertAlmostEqual(a["checks"][0]["rks"]["energy_hartree"],check["rks"]["energy_hartree"],places=8)
                    else:
                        self.assertTrue(path["mp2_ovov_storage"])
                        self.assertAlmostEqual(a["checks"][0]["total_energy_hartree"],check["total_energy_hartree"],places=8)
                    self.assertAlmostEqual(a["checks"][0]["rhf"]["energy_hartree"],check["rhf"]["energy_hartree"],places=8)
