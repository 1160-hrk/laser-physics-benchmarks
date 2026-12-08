import importlib.util
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from laserbench.chemistry_diagnostics import diagnostic_case
from laserbench.chemistry_memory import run_memory_experiment,validate_budget
from laserbench.registry import get_case
from laserbench.runner import run_case


class MemoryExperimentTests(unittest.TestCase):
    def test_budget_identity_and_guard(self):
        base=get_case("CH02","standard")
        a=diagnostic_case(base,1024)
        b=diagnostic_case(base,4096)
        self.assertEqual(base.parameters["max_memory_mb"],1024)
        self.assertEqual(b.parameters["max_memory_mb"],4096)
        self.assertNotEqual(a.metadata()["input_digest"],b.metadata()["input_digest"])
        self.assertEqual(b.timed_scope,"chemistry-memory-instrumented-v1")
        self.assertFalse(b.scored)
        for k in base.parameters:
            if k!="max_memory_mb":
                self.assertEqual(base.parameters[k],b.parameters[k])
        with self.assertRaises(ValueError):
            validate_budget(999)
        with self.assertRaises(ValueError):
            run_case(base,diagnostic_memory_mb=4096)
        with patch("psutil.virtual_memory") as vm:
            vm.return_value.available=8*1024**3
            result=run_case(base,diagnostic=True,diagnostic_memory_mb=4096)
        self.assertEqual(result["status"],"skipped")
        self.assertEqual(result["reason"],"estimated_memory_exceeds_budget")

    def test_lifecycle_and_partial_result_protocol(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/"result.json"
            with patch("laserbench.runner.run_case",side_effect=[{"status":"passed"},
                    {"status":"timeout"},{"status":"passed"}]) as run:
                report=run_memory_experiment("smoke",1,2,60,[128],["CH02"],path)
            self.assertEqual(run.call_count,3)
            self.assertTrue(run.call_args_list[0].kwargs["warmup"])
            self.assertEqual(run.call_args_list[0].kwargs["repeats"],2)
            for call in run.call_args_list[1:]:
                self.assertFalse(call.kwargs["warmup"])
                self.assertEqual(call.kwargs["repeats"],1)
            self.assertTrue(report["complete"])
            self.assertFalse(report["all_passed"])
            self.assertEqual(report["configurations"][1]["runs"][0]["status"],"timeout")
            self.assertEqual(report,json.loads(path.read_text(encoding="utf-8")))
            with self.assertRaises(ValueError):
                run_memory_experiment("smoke",1,2,60,[128],["CH02"],path)
            partial=Path(d)/"partial.json"
            with patch("laserbench.runner.run_case",side_effect=[{"status":"passed"},KeyboardInterrupt()]):
                with self.assertRaises(KeyboardInterrupt):
                    run_memory_experiment("smoke",1,2,60,[128],["CH02"],partial)
            saved=json.loads(partial.read_text(encoding="utf-8"))
            self.assertFalse(saved["complete"])
            self.assertTrue(saved["configurations"][0]["complete"])
            self.assertFalse(saved["configurations"][1]["complete"])


@unittest.skipUnless(importlib.util.find_spec("pyscf"),"optional PySCF not installed")
class MemoryTraceTests(unittest.TestCase):
    def test_scientific_checks_and_trace(self):
        for ident in ("CH01","CH02"):
            base=get_case(ident,"smoke")
            r=run_case(base,repeats=1,warmup=True,diagnostic=True,diagnostic_memory_mb=256)
            self.assertEqual(r["status"],"passed",r)
            self.assertEqual(r["case"]["parameters"]["max_memory_mb"],256)
            self.assertEqual(len(r["checks"]),2)
            for check in r["checks"]:
                self.assertTrue(check["passed"])
                self.assertEqual(set(check["memory_lifecycle"]),
                    {"before_prepare","after_prepare","after_compute","after_validation","after_release"})
                details=check["diagnostic"]["details"]
                for method in (("rhf","rks") if ident=="CH01" else ("rhf",)):
                    record=details[method+"_memory"]
                    self.assertEqual(record["before_kernel"]["mf_max_memory_mb"],256)
                    self.assertEqual(record["before_kernel"]["mol_max_memory_mb"],256)
                    self.assertGreater(len(record["get_jk_calls"]),0)
                    self.assertTrue(all("after" in e for e in record["get_jk_calls"]))
                if ident=="CH02":
                    record=details["mp2_memory"]
                    self.assertEqual(record["before_kernel"]["mp2_max_memory_mb"],256)
                    self.assertGreater(len(record["ao2mo_calls"]),0)
                    self.assertTrue(all("ovov_storage" in e for e in record["ao2mo_calls"]))
            first,second=r["checks"]
            self.assertAlmostEqual(first["rhf"]["energy_hartree"],second["rhf"]["energy_hartree"],places=8)

    def test_cli_smoke(self):
        from laserbench.cli import main
        from laserbench.comparison import compare
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/"memory.json"
            code=main(["diagnose-memory","--profile","smoke","--case","CH02",
                       "--memory-mb","128","--repeats","1","--output",str(path)])
            self.assertEqual(code,0)
            obj=json.loads(path.read_text(encoding="utf-8"))
            self.assertTrue(obj["all_passed"])
            self.assertFalse(obj["scored"])
            self.assertEqual(obj["kind"],"chemistry-memory-diagnostic")
            self.assertEqual(len(obj["configurations"]),2)
            with self.assertRaises(ValueError):
                compare(obj,obj)
