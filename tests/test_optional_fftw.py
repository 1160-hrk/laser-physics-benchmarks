"""Optional FFTW numerical and comparison checks; no hardware scoring."""
import importlib.util
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from laserbench.fft_diagnostic import (FFTW_PIN, FFTW_POLICY, REPEATS, TOL,
    spec, valid, execute, summarize, diagnose, worker)


def fixture(name, backend, workers):
    r = {"status":"passed","spec":spec(name),"backend":backend,
         "workers":workers,"input_sha256":"a"*64,"binary_sha256":"b"*64,
         "numpy":"fixture","scipy":"fixture","first_block_s":.1,
         "wall_block_s":[.08]*REPEATS,"cpu_block_s":[.08]*REPEATS,
         "checks":[{"passed":True,"tolerance":TOL,"roundtrip_error":0.,
                    "parseval_error":0.,"max_direct_bin_error":0.}]*(REPEATS+1)}
    if backend=="fftw":
        r.update(pyfftw=FFTW_PIN,fftw_version="fixture",fftw_policy=FFTW_POLICY)
    return r


class OptionalFFTWTests(unittest.TestCase):
    def test_missing_backend_does_not_substitute(self):
        import sys
        with patch.dict(sys.modules,{"pyfftw":None}):
            result=worker("small-1d","fftw",1)
        self.assertEqual(result["status"],"skipped")
        self.assertEqual(result["reason"],"optional_pyfftw_unavailable")

    def test_identity_and_policy(self):
        a=fixture("small-1d","fftw",2)
        b=fixture("small-1d","fftw",2)
        self.assertTrue(valid(a,"small-1d","fftw",2))
        self.assertTrue(valid({**a,"fftw_version":None},"small-1d","fftw",2))
        self.assertFalse(valid({**a,"fftw_version":""},"small-1d","fftw",2))
        self.assertIsNotNone(summarize([a,b],"small-1d","fftw",2))
        b["fftw_version"]="different"
        self.assertIsNone(summarize([a,b],"small-1d","fftw",2))
        for k,v in (("pyfftw","wrong"),("fftw_policy","wrong"),
                    ("binary_sha256",None),("first_block_s",0)):
            self.assertFalse(valid({**a,k:v},"small-1d","fftw",2))

    def test_opt_in_same_grid(self):
        for enabled in (False,True):
            with tempfile.TemporaryDirectory() as tmp:
                root=Path(tmp)/"result"
                report=diagnose(root,tiers=1,include_fftw=enabled,
                    run=lambda name,b,n,timeout:fixture(name,b,n),
                    environment=lambda:{"physical_cpus":2},
                    scope=lambda:{},available=lambda:2)
                self.assertEqual(report["state"],"completed")
                self.assertEqual(report["revision"],2 if enabled else 1)
                settings=report["points"][0]["settings"]
                self.assertEqual({s["workers"] for s in settings if s["backend"]=="fftw"},
                                 {1,2} if enabled else set())
                self.assertEqual({s["workers"] for s in settings if s["backend"]=="scipy"},{1,2})
                self.assertFalse(report["scored"])

    def test_real_optional_worker(self):
        if importlib.util.find_spec("pyfftw") is None:
            if os.environ.get("LASERBENCH_REQUIRE_FFTW")=="1":
                self.fail("optional FFTW CI requires the pinned wheel")
            self.skipTest("optional pyFFTW not installed")
        for name in ("small-1d","small-batch","small-2d"):
            baseline=execute(name,"scipy",1,45)
            self.assertTrue(valid(baseline,name,"scipy",1),baseline.get("reason"))
            for n in (1,2):
                result=execute(name,"fftw",n,45)
                self.assertTrue(valid(result,name,"fftw",n),result)
                self.assertEqual(result["input_sha256"],baseline["input_sha256"])
                self.assertEqual(result["pyfftw"],FFTW_PIN)


if __name__=="__main__":
    unittest.main()
