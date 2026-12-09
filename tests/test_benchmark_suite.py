import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from laserbench.benchmark_suite import run_suite,sweep_options
from laserbench.cli import main
from test_comparison import single,parallel


def environment():
    return {"system":"Windows","logical_cpus":16,"physical_cpus":8,
            "cpu_model":"test","git":{"commit":"a"*40,"dirty":False}}


def serial(case,*,repeats,threads,timeout,warmup):
    row=single(case.id,case.profile)
    row["requested_repeats"]=repeats
    row["requested_native_threads"]=threads
    row["requested_warmup"]=warmup
    row["times_s"]=[2.]*repeats
    row["checks"]=[{"passed":True,"warmup":warmup and i==0}
                   for i in range(repeats+int(warmup))]
    return row


def sweep(mode,case,options,target,timeout,output,engine):
    from laserbench.runner import save_json
    assert mode=="sweep" and case.id=="QD02" and case.profile=="quick"
    assert target==32 and engine=="warm"
    out=parallel(2.,1,"1")
    out.update(id="PS02",case=case.metadata(),variant_scheme="qd02-relative-bandwidth-duration-v1",
               timed_scope="warm-job-batch-wall-v1",timeout_s=timeout,
               worker_options=options,configurations=[])
    for key in options:
        count=16 if key=="auto" else int(key)
        row=parallel(2.*count,count,key)["configurations"][0]
        row["segments"][0]["admission"]["warm_pool_startup"]={
            "pool_startup_wall_s":1.,
            "workers":[{"startup_wall_s":1.,"warmup":{"status":"passed",
                        "checks":[{"passed":True}]}} for _ in range(count)]}
        out["configurations"].append(row)
    save_json(out,output)
    return out


class SuiteTests(unittest.TestCase):
    def test_worker_options(self):
        self.assertEqual(sweep_options(environment(),16),["1","8","auto"])
        self.assertEqual(sweep_options({"physical_cpus":14},14),["1","auto"])
        self.assertEqual(sweep_options({"physical_cpus":None},8),["1","auto"])
        self.assertEqual(sweep_options(environment(),1),["1"])
        self.assertEqual(sweep_options(environment(),4),["1","auto"])

    def test_standard_bundle(self):
        with tempfile.TemporaryDirectory() as d:
            out=Path(d)/"standard"
            self.assertEqual(run_suite("standard",out,environment=environment,
                serial=serial,parallel=sweep,available_cpus=lambda:16),0)
            m=json.loads((out/"manifest.json").read_text())
            self.assertEqual(m["state"],"completed")
            self.assertEqual(len(m["plan"]["core_cases"]),16)
            self.assertEqual(m["plan"]["parallel"]["workers"],["1","8","auto"])
            self.assertEqual(m["plan"]["parallel"]["profile"],"quick")
            self.assertFalse(m["scored"])
            self.assertTrue((out/"core.html").is_file())
            self.assertTrue((out/"parallel.html").is_file())
            self.assertTrue((out/"guidance.html").is_file())
            guidance=json.loads((out/"guidance.json").read_text())
            self.assertEqual(len(guidance["cases"]),16)
            self.assertEqual(guidance["process_sweep"]["suggested_workers"],16)
            self.assertEqual({r["id"] for r in guidance["cases"] if r["native_thread_test"]}, {"NM01","NM02","NM04"})
            self.assertEqual(m["plan"]["native_probe_threads"],4)
            with ZipFile(out/"benchmark.zip") as z:
                self.assertEqual(set(z.namelist()),{"manifest.json","core.json","native.json","parallel.json","guidance.json"})
                for name,digest in m["files"].items():
                    self.assertEqual(hashlib.sha256(z.read(name)).hexdigest(),digest)
            with self.assertRaises(FileExistsError):
                run_suite("standard",out,environment=environment,serial=serial,
                          parallel=sweep,available_cpus=lambda:16)

    def test_quick_extended_and_failure(self):
        with tempfile.TemporaryDirectory() as d:
            def fail(case,**kwargs):
                row=serial(case,**kwargs)
                if case.id=="NM01":
                    row["status"]="invalid"
                return row
            out=Path(d)/"quick"
            self.assertEqual(run_suite("quick",out,environment=environment,serial=fail),1)
            m=json.loads((out/"manifest.json").read_text())
            self.assertEqual(m["state"],"completed_with_issues")
            self.assertIsNone(m["plan"]["parallel"])
            self.assertEqual(len(json.loads((out/"core.json").read_text())["cases"]),16)
            ext=Path(d)/"ext"
            self.assertEqual(run_suite("extended",ext,environment=environment,serial=serial),0)
            self.assertEqual(json.loads((ext/"manifest.json").read_text())["plan"]["serial_repeats"],1)
            with self.assertRaises(ValueError):
                run_suite("extended",Path(d)/"bad",chemistry=True)

    def test_interrupt_preserves_completed_cases(self):
        with tempfile.TemporaryDirectory() as d:
            out=Path(d)/"partial"
            count=0
            def interrupt(case,**kwargs):
                nonlocal count
                count+=1
                if count==2:
                    raise KeyboardInterrupt
                return serial(case,**kwargs)
            self.assertEqual(run_suite("quick",out,environment=environment,serial=interrupt),130)
            m=json.loads((out/"manifest.json").read_text())
            self.assertEqual(m["state"],"interrupted")
            with ZipFile(out/"benchmark.zip") as z:
                self.assertEqual(len(json.loads(z.read("core.json"))["cases"]),1)

    def test_cli_defaults_and_explicit_modes(self):
        with patch("laserbench.benchmark_suite.run_suite",return_value=0) as run:
            self.assertEqual(main(["benchmark","--output-dir","example"]),0)
            self.assertEqual(run.call_args.args[0],"standard")
            self.assertFalse(run.call_args.args[2])
            self.assertEqual(main(["benchmark","--profile","quick","--chemistry"]),0)
            self.assertEqual(run.call_args.args[0],"quick")
            self.assertTrue(run.call_args.args[2])

    def test_optional_chemistry_separate_from_core(self):
        with tempfile.TemporaryDirectory() as d:
            out=Path(d)/"quick"
            def missing_chem(case,**kwargs):
                row=serial(case,**kwargs)
                if case.category=="quantum-chemistry":
                    row.update(status="skipped",reason="optional_pyscf_not_installed")
                return row
            self.assertEqual(run_suite("quick",out,chemistry=True,
                environment=environment,serial=missing_chem),1)
            manifest=json.loads((out/"manifest.json").read_text())
            self.assertEqual(manifest["steps"][0]["status"],"passed")
            self.assertEqual(manifest["steps"][1]["status"],"issues")
            self.assertEqual(len(json.loads((out/"core.json").read_text())["cases"]),16)
            self.assertEqual(len(json.loads((out/"chemistry.json").read_text())["cases"]),2)
