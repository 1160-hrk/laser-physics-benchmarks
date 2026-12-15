"""Backend evidence and comparison gates; synthetic timings are not scores."""
import json
import os
from pathlib import Path
import tempfile
import unittest

from laserbench.blas_diagnostic import backend_evidence, characterize_blas, compare
from laserbench.custom_tuning import custom_case, trial_value
from laserbench.runner import run_case


def fixture(case, threads, family="mkl", factor=1., version="1"):
    v = factor/threads
    return {"case":case.metadata(),"status":"passed",
            "requested_native_threads":threads,"requested_repeats":1,
            "requested_warmup":True,"times_s":[v],"median_s":v,"min_s":v,"max_s":v,
            "checks":[{"passed":True,"warmup":True},{"passed":True,"warmup":False}],
            "native_observation":{"pool_observation":"reported_match",
                "build_dependencies":{lib:{k:{"family":family,"version":version}
                    for k in ("blas","lapack")} for lib in ("numpy","scipy")}},
            "native_threadpools":[{"user_api":"blas","internal_api":family,
                                   "num_threads":threads,"version":version}],
            "compute_cpu_samples":[{"cpu_equivalent":1.}]}


class BlasDiagnosticTests(unittest.TestCase):
    def test_backend_gate(self):
        c = custom_case("NM01",512)
        row = fixture(c,2)
        self.assertEqual(backend_evidence(row,"mkl")["grade"],"loaded_pool_observed")
        self.assertIsNone(backend_evidence(row,"openblas"))
        row["native_threadpools"].append({"user_api":"blas","internal_api":"openblas"})
        self.assertIsNone(backend_evidence(row,"mkl"))
        row = fixture(c,2,"accelerate")
        row["native_threadpools"]=[]
        self.assertEqual(backend_evidence(row,"accelerate")["grade"],"build_declared_only")
        row["native_observation"]["build_dependencies"]["numpy"]["lapack"]["family"]="unknown"
        self.assertIsNone(backend_evidence(row,"accelerate"))
        row=fixture(c,2)
        for lib in row["native_observation"]["build_dependencies"].values():
            for v in lib.values():
                v["family"]="generic"
        self.assertIsNotNone(backend_evidence(row,"mkl"))
        row["native_threadpools"]=[]
        self.assertIsNone(backend_evidence(row,"mkl"))

    def test_real_optional_backend_worker(self):
        family=os.environ.get("LASERBENCH_EXPECT_BLAS")
        if not family:
            self.skipTest("optional explicit backend environment not selected")
        for ident in ("NM01","NM02"):
            c=custom_case(ident,128)
            for n in (1,2):
                raw=run_case(c,repeats=1,threads=n,timeout=60,warmup=True)
                self.assertIsNotNone(backend_evidence(raw,family),raw)
                self.assertIsNotNone(trial_value(c,raw,n),raw)

    def measure(self, root, family, factor=1., actual=None, drift=False):
        count=[0]
        def execute(c,*,threads,**kwargs):
            count[0]+=1
            return fixture(c,threads,actual or family,factor,
                           str(count[0]) if drift else "1")
        return characterize_blas(root,family=family,provenance={"commit":"a"*40},
            tiers=1,execute=execute,
            environment=lambda:{"system":"fixture","release":"1","architecture":"fixture",
                "cpu_model":"fixture","logical_cpus":2,"physical_cpus":2,"ram_bytes":2**30,
                "wsl":False,"python":"3.12.11","packages":{"numpy":"2.2.6",
                "scipy":"1.15.3","threadpoolctl":"3.6.0","psutil":"7.0.0",
                "laserbench":"0.1.0.dev10"}},
            scope=lambda:{},available=lambda:2)

    def test_compare_matching_and_reject_tamper(self):
        with tempfile.TemporaryDirectory() as tmp:
            a,b=Path(tmp)/"a",Path(tmp)/"b"
            self.assertEqual(self.measure(a,"openblas")["state"],"completed")
            self.assertEqual(self.measure(b,"mkl",.5)["state"],"completed")
            report=compare(a,b)
            self.assertFalse(report["scored"])
            self.assertEqual(len(report["rows"]),2)
            for r in report["rows"]:
                self.assertEqual(r["best_confirmed_speedup"],2.)
                self.assertEqual({v["requested_threads"] for v in r["matched_requested_counts"]},{1,2})
            meta=json.loads((b/"blas-map.json").read_text(encoding="utf-8"))
            meta["environment"]["cpu_model"]="other"
            (b/"blas-map.json").write_text(json.dumps(meta),encoding="utf-8")
            with self.assertRaisesRegex(ValueError,"machine metadata mismatch"):
                compare(a,b)

    def test_gate_and_identity_drift(self):
        for drift in (False,True):
            with tempfile.TemporaryDirectory() as tmp:
                report=self.measure(Path(tmp)/"out","mkl",
                    actual="mkl" if drift else "openblas",drift=drift)
                self.assertEqual(report["state"],"partial")
                self.assertFalse(report["backend_identity_consistent"])
                self.assertTrue(all(p["recommendation"] is None for p in report["points"]))

    def test_raw_confirmation_is_authoritative(self):
        with tempfile.TemporaryDirectory() as tmp:
            a,b=Path(tmp)/"a",Path(tmp)/"b"
            self.measure(a,"openblas")
            r=self.measure(b,"mkl",.5)
            trial=next(t for t in r["points"][0]["trials"] if t["phase"]=="confirm")
            path=b/trial["file"]
            raw=json.loads(path.read_text(encoding="utf-8"))
            raw["native_threadpools"][0]["internal_api"]="openblas"
            path.write_text(json.dumps(raw),encoding="utf-8")
            compared=compare(a,b)
            self.assertIsNone(compared["rows"][0]["best_confirmed_speedup"])
            self.assertEqual(compared["rows"][1]["best_confirmed_speedup"],2.)


if __name__=="__main__":
    unittest.main()
