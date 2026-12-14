"""FFT numerical correctness, evidence gates and bounded orchestration."""
import tempfile
from pathlib import Path
import unittest

from laserbench.fft_diagnostic import (spec, validate, execute, valid, summarize,
                                      diagnose, TOL, REPEATS)


def fixture(name, backend, workers, digest="a"*64):
    return {"status":"passed","spec":spec(name),"backend":backend,
            "workers":workers,"input_sha256":digest,"binary_sha256":"b"*64,
            "numpy":"fixture","scipy":"fixture",
            "wall_block_s":[.08]*REPEATS,"cpu_block_s":[.08]*REPEATS,
            "checks":[{"passed":True,"tolerance":TOL,"roundtrip_error":0.,
                       "parseval_error":0.,"max_direct_bin_error":0.}]*(REPEATS+1)}


class FFTDiagnosticTests(unittest.TestCase):
    def test_independent_validation(self):
        import numpy as np
        rng=np.random.default_rng(20)
        for shape,axes in (((32,),(-1,)),((4,32),(-1,)),((8,8),(-2,-1))):
            x=rng.normal(size=shape)+1j*rng.normal(size=shape)
            f=np.fft.fftn(x,axes=axes)
            y=np.fft.ifftn(f,axes=axes)
            self.assertTrue(validate(x,f,y,axes)["passed"])
            self.assertFalse(validate(x,f*2,y,axes)["passed"])
            self.assertFalse(validate(x,f,y+1,axes)["passed"])
            self.assertFalse(validate(x,f.astype(np.complex64),y,axes)["passed"])
            # A common wrong phase preserves Parseval and can be paired with
            # an apparently perfect inverse. Independent bins must reject it.
            self.assertFalse(validate(x,-f,y,axes)["passed"])

    def test_real_worker_backends_and_shapes(self):
        for name in ("small-1d","small-batch","small-2d"):
            for backend,n in (("scipy",1),("numpy",None)):
                r=execute(name,backend,n,30)
                self.assertTrue(valid(r,name,backend,n),r.get("reason"))
                self.assertEqual(len(r["wall_block_s"]),REPEATS)

    def test_summary_requires_two_valid_matching_launches(self):
        a=fixture("small-1d","scipy",1)
        b=fixture("small-1d","scipy",1)
        s=summarize([a,b],"small-1d","scipy",1)
        self.assertAlmostEqual(s["median_roundtrip_s"],.01)
        self.assertEqual(s["median_cpu_equivalent"],1.)
        self.assertIsNone(summarize([a],"small-1d","scipy",1))
        b["input_sha256"]="c"*64
        self.assertIsNone(summarize([a,b],"small-1d","scipy",1))
        b["input_sha256"]=a["input_sha256"]
        b["checks"]=[{**c,"parseval_error":1.} for c in b["checks"]]
        self.assertIsNone(summarize([a,b],"small-1d","scipy",1))

    def test_complete_grid_and_input_mismatch(self):
        for mismatch in (False,True):
            def run(name,b,n,timeout):
                return fixture(name,b,n,"c"*64 if mismatch and b=="numpy" else "a"*64)
            with tempfile.TemporaryDirectory() as tmp:
                root=Path(tmp)/"report"
                r=diagnose(root,tiers=1,run=run,environment=lambda:{"physical_cpus":2},
                           scope=lambda:{},available=lambda:2)
                self.assertFalse(r["scored"])
                self.assertEqual(r["state"],"partial" if mismatch else "completed")
                self.assertEqual(len(r["points"]),3)
                self.assertEqual(len(r["points"][0]["settings"]),3)
                self.assertTrue(all(p["common_input"] is not mismatch for p in r["points"]))
                self.assertEqual(len(list(root.glob("small-*.json"))),18)
                self.assertIn("unranked",(root/"fft-diagnostic.html").read_text(encoding="utf-8"))

    def test_budget_and_environment(self):
        t=[0.]
        def run(name,b,n,timeout):
            t[0]+=timeout
            return fixture(name,b,n)
        with tempfile.TemporaryDirectory() as tmp:
            r=diagnose(Path(tmp)/"report",tiers=1,budget_s=30,run=run,
                       environment=lambda:{"physical_cpus":2},scope=lambda:{},
                       available=lambda:2,clock=lambda:t[0])
            self.assertEqual(r["state"],"partial")
            self.assertLessEqual(t[0],30.)
        env=iter([{"physical_cpus":1},{"physical_cpus":1,"changed":True}])
        with tempfile.TemporaryDirectory() as tmp:
            r=diagnose(Path(tmp)/"report",tiers=1,
                       run=lambda name,b,n,timeout:fixture(name,b,n),
                       environment=lambda:next(env),scope=lambda:{},available=lambda:1)
            self.assertEqual(r["state"],"partial")
            self.assertFalse(r["environment_unchanged"])


if __name__=="__main__":
    unittest.main()
