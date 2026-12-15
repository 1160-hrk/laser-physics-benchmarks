"""Cross-diagnostic integration and eligibility tests using synthetic timing fixtures."""
import json
from pathlib import Path
import tempfile
import unittest

from laserbench import native_map, memory_map, quantum_map, hybrid_map, fft_diagnostic
from laserbench.blas_diagnostic import characterize_blas
from laserbench.workload_advisor import assemble, write, ingest
import test_native_map as native_test
import test_memory_map as memory_test
import test_quantum_map as quantum_test
import test_hybrid_map as hybrid_test
import test_optional_fftw as fft_test
import test_blas_diagnostic as blas_test

PINS={"numpy":"2.2.6","scipy":"1.15.3","threadpoolctl":"3.6.0","psutil":"7.0.0"}
COMMIT="a"*40
PROVENANCE={"commit":COMMIT,"lock_sha256":"b"*64,"packages":PINS}


def env():
    return {"system":"fixture","release":"1","architecture":"fixture","cpu_model":"fixture",
            "logical_cpus":2,"physical_cpus":2,"ram_bytes":64*2**30,
            "ram_measurement":"fixture","wsl":False,"python":"3.12.11","packages":dict(PINS),
            "git":{"commit":COMMIT,"dirty":False}}


def opts():
    return {"environment":env,"scope":lambda:{"search_cpu_limit":2},
            "available":lambda:2,"provenance":PROVENANCE}


def native(root):
    return native_map.characterize(root,tiers=1,cases=("NM01",),
        execute=lambda c,*,threads,**kwargs:native_test.fixture(c,threads),**opts())


class AdvisorTests(unittest.TestCase):
    def test_hybrid_cap_replayed_not_trusted(self):
        def machine():
            return {**env(),"logical_cpus":36,"physical_cpus":18}
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)/"hybrid"
            report=hybrid_map.characterize(root,tiers=1,kinds=("gemm","tdse"),
                execute=hybrid_test.clamped_fixture,memory=lambda:64*2**30,
                environment=machine,available=lambda:36,
                scope=lambda:{"search_cpu_limit":36},provenance=PROVENANCE)
            self.assertEqual(report["state"],"completed")
            src,rows=ingest("fixture",root,1)
            self.assertEqual(len(rows),2)
            self.assertTrue(all(p["state"]=="eligible" for p in src["coverage"]))
            # A claimed cap or fabricated numerical evidence cannot excuse
            # a missing high-thread screen.
            path=root/"hybrid-map.json"
            report["points"][0]["thread_cap"]=16
            path.write_text(json.dumps(report),encoding="utf-8")
            src,rows=ingest("fixture",root,1)
            self.assertEqual(len(rows),1)
            self.assertEqual(src["coverage"][0]["state"],"excluded")
            report["points"][0]["thread_cap"]=24
            path.write_text(json.dumps(report),encoding="utf-8")
            trial=report["points"][1]["trials"][0]
            raw_path=root/trial["file"]
            raw=json.loads(raw_path.read_text(encoding="utf-8"))
            raw["startup_failure"]["checks"][0]["state_l2_error"]=1.
            raw_path.write_text(json.dumps(raw),encoding="utf-8")
            src,rows=ingest("fixture",root,1)
            self.assertEqual(len(rows),1)
            self.assertEqual(src["coverage"][1]["state"],"excluded")

    def test_all_diagnostics(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            native(root/"native")
            memory_map.characterize(root/"memory",exponents=(8,18),
                                    execute=memory_test.fixture,**opts())
            quantum_map.characterize(root/"quantum",tiers=1,execute=quantum_test.fixture,**opts())
            hybrid_map.characterize(root/"hybrid",tiers=1,kinds=("gemm",),
                execute=hybrid_test.fixture,memory=lambda:64*2**30,**opts())
            fft_diagnostic.diagnose(root/"fft",tiers=1,include_fftw=True,
                run=lambda name,b,n,timeout:fft_test.fixture(name,b,n),**opts())
            for family in ("mkl","openblas"):
                characterize_blas(root/family,family=family,tiers=1,
                    execute=lambda c,*,threads,**kwargs:blas_test.fixture(c,threads,family),
                    **opts())
            names=("native","memory","quantum","hybrid","fft","mkl","openblas")
            report=write([("machine-a",root/n) for n in names],root/"advisor")
            self.assertFalse(report["scored"])
            self.assertEqual(len(report["sources"]),7)
            for source in report["sources"]:
                self.assertTrue(source["coverage"])
                self.assertTrue(all(p["state"]=="eligible" for p in source["coverage"]),source)
            self.assertEqual(len(report["local_backend_comparisons"]),5)
            self.assertEqual(report["repeatability_policy"],"observed-repeat-envelope-v1")
            for group in report["comparisons"]:
                for member in group["members"]:
                    evidence=member["repeatability"]
                    count=2 if member["kind"]=="fft-shape-diagnostic" else 3
                    self.assertEqual(evidence["independent_repeats"],count)
                    self.assertEqual(len(evidence["settings"]),len(member["settings"]))
                    for s in evidence["settings"]:
                        self.assertEqual(len(s["samples"]),count)
            self.assertTrue(all(g["repeatability_separation"]=="not_assigned"
                                for g in report["comparisons"]))
            self.assertIn("workload-advisor",(root/"advisor"/"workload-advisor.json").name)
            html=(root/"advisor"/"workload-advisor.html").read_text(encoding="utf-8")
            self.assertIn("unranked",html)
            self.assertIn('id="workload-explorer"',html)
            self.assertIn("script-src 'sha256-",html)
            self.assertEqual(html.count('<article data-explorer-group='),len(report["comparisons"]))
            for i in range(1,len(report["comparisons"])+1):
                self.assertIn(f'href="#evidence-{i}"',html)
                self.assertIn(f'id="evidence-{i}"',html)
            self.assertIn("Exact comparison contract and provenance",html)
            self.assertNotIn(str(root),html)

    def test_same_contract_and_duplicate_alias(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            native(root/"one")
            native(root/"two")
            r=assemble([("a",root/"one"),("b",root/"two")])
            self.assertEqual(len(r["comparisons"]),1)
            self.assertEqual(len(r["comparisons"][0]["members"]),2)
            self.assertIn(r["comparisons"][0]["best_observed_alias"],("a","b"))
            r=assemble([("a",root/"one"),("a",root/"two")])
            self.assertIsNone(r["comparisons"][0]["best_observed_alias"])
            file=root/"two"/"native-map.json"
            obj=json.loads(file.read_text(encoding="utf-8"))
            obj["provenance"]["commit"]="c"*40
            for k in ("environment","environment_after"):
                obj[k]["git"]["commit"]="c"*40
            file.write_text(json.dumps(obj),encoding="utf-8")
            r=assemble([("a",root/"one"),("b",root/"two")])
            self.assertEqual(len(r["comparisons"]),2)
            self.assertTrue(all(g["best_observed_alias"] is None for g in r["comparisons"]))

    def test_raw_tamper_and_path_rejection(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)/"native"
            r=native(root)
            p=r["points"][0]
            t=next(t for t in p["trials"] if t["phase"]=="confirm")
            path=root/t["file"]
            raw=json.loads(path.read_text(encoding="utf-8"))
            raw["checks"][-1]["passed"]=False
            path.write_text(json.dumps(raw),encoding="utf-8")
            s,rows=ingest("a",root,1)
            self.assertFalse(rows)
            self.assertEqual(s["coverage"][0]["state"],"excluded")
            path=root/"native-map.json"
            r["points"][0]["trials"][0]["file"]="../private.json"
            path.write_text(json.dumps(r),encoding="utf-8")
            s,rows=ingest("a",root,1)
            self.assertFalse(rows)
            self.assertNotIn("private.json",json.dumps(s))

    def test_environment_drift_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)/"native"
            r=native(root)
            r["environment_after"]["cpu_model"]="changed"
            (root/"native-map.json").write_text(json.dumps(r),encoding="utf-8")
            with self.assertRaisesRegex(ValueError,"provenance"):
                ingest("a",root,1)


if __name__=="__main__":
    unittest.main()
