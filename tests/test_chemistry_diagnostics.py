import importlib.util
import unittest
import tempfile
import json
from pathlib import Path
from unittest.mock import patch
from laserbench.chemistry_diagnostics import Timings,diagnostic_case
from laserbench.registry import get_case
from laserbench.runner import run_case


class TimerTests(unittest.TestCase):
    def test_nested_exclusive(self):
        t=Timings()
        with patch("laserbench.chemistry_diagnostics.perf_counter_ns",side_effect=[0,2,5,9]), patch(
                "laserbench.chemistry_diagnostics.process_time_ns",side_effect=[0,3,7,12]):
            with t.phase("outer"):
                with t.phase("inner"):
                    pass
        self.assertAlmostEqual(t.phases["outer"]["wall_s"],9e-9)
        self.assertAlmostEqual(t.phases["outer"]["exclusive_wall_s"],6e-9)
        self.assertAlmostEqual(t.phases["outer"]["exclusive_process_cpu_s"],8e-9)

    def test_diagnostic_identity(self):
        c=get_case("CH02","smoke")
        d=diagnostic_case(c)
        self.assertEqual(c.metadata()["input_digest"],d.metadata()["input_digest"])
        self.assertNotEqual(c.timed_scope,d.timed_scope)
        self.assertFalse(d.scored)
        with self.assertRaises(ValueError):
            diagnostic_case(get_case("QD01","smoke"))


@unittest.skipUnless(importlib.util.find_spec("pyscf"),"optional PySCF not installed")
class ChemistryDiagnosticTests(unittest.TestCase):
    def test_instrumented_smoke_matches_original(self):
        for ident in ("CH01","CH02"):
            case=get_case(ident,"smoke")
            base=run_case(case,repeats=1,warmup=False)
            prof=run_case(case,repeats=1,warmup=False,diagnostic=True)
            self.assertEqual(base["status"],"passed",base)
            self.assertEqual(prof["status"],"passed",prof)
            self.assertEqual(prof["case"]["timed_scope"],"chemistry-instrumented-v1")
            self.assertEqual(prof["diagnostic_build"]["pyscf_threads"],1)
            check=prof["checks"][0]
            phases=check["diagnostic"]["phases"]
            self.assertIn("rhf.kernel",phases)
            self.assertGreater(phases["rhf.get_veff"]["calls"],0)
            total=phases["compute.total"]["wall_s"]
            self.assertAlmostEqual(sum(v["exclusive_wall_s"] for v in phases.values()),total,places=6)
            self.assertAlmostEqual(base["checks"][0]["rhf"]["energy_hartree"],check["rhf"]["energy_hartree"],places=8)
            if ident=="CH01":
                self.assertIn("rks.nr_rks",phases)
                self.assertAlmostEqual(base["checks"][0]["rks"]["energy_hartree"],check["rks"]["energy_hartree"],places=8)
            else:
                self.assertIn("mp2.ao2mo",phases)
                self.assertTrue(check["diagnostic"]["details"]["mp2_ao2mo_observed"])
                self.assertAlmostEqual(base["checks"][0]["total_energy_hartree"],check["total_energy_hartree"],places=8)

    def test_cli_separate_output(self):
        from laserbench.cli import main
        from laserbench.comparison import compare
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/"diagnostic.json"
            code=main(["diagnose-chemistry","--profile","smoke","--repeats","1",
                       "--output",str(path)])
            self.assertEqual(code,0)
            obj=json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(obj["kind"],"chemistry-diagnostic")
            self.assertFalse(obj["scored"])
            with self.assertRaises(ValueError):
                compare(obj,obj)
