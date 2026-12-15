"""Deterministic orchestration tests, plus a tiny real numerical worker check."""
import tempfile
from pathlib import Path
import unittest

from laserbench.custom_tuning import custom_case, trial_value
from laserbench.native_map import characterize, grid, observed_cap
from laserbench.runner import run_case


def fixture(case, threads, *, clamp=None, invalid=False):
    value = 1.0/threads
    return {"case":case.metadata(), "status":"invalid" if invalid else "passed",
            "requested_native_threads":threads, "requested_repeats":1,
            "requested_warmup":True, "requested_fft_workers":threads,
            "times_s":[value], "median_s":value, "min_s":value, "max_s":value,
            "checks":[{"passed":True,"warmup":True},{"passed":not invalid,"warmup":False}],
            "native_observation":{"pool_observation":"reported_mismatch" if clamp else "reported_match"},
            "native_threadpools":[{"user_api":"blas","internal_api":"openblas",
                                   "num_threads":clamp or threads}],
            "compute_cpu_samples":[{"cpu_equivalent":1.0}]}


class NativeMapTests(unittest.TestCase):
    def test_grid_and_cap(self):
        self.assertEqual(grid(36,18), [1,36,18,2,4,9])
        c = custom_case("NM01",512)
        self.assertEqual(observed_cap(c,fixture(c,36,clamp=24),36),24)
        self.assertEqual(observed_cap(c,fixture(c,36,clamp=24,invalid=True),36),36)
        fft = custom_case("NM04",65536,256)
        self.assertEqual(observed_cap(fft,fixture(fft,36,clamp=24),36),36)

    def test_retest_clamp_and_keep_raw(self):
        def execute(c, *, threads, **kwargs):
            return fixture(c,threads,clamp=24 if threads>24 else None)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)/"result"
            r = characterize(root,tiers=1,cases=("NM01",),execute=execute,
                environment=lambda:{"physical_cpus":18},scope=lambda:{},
                available=lambda:36)
            p = r["points"][0]
            self.assertEqual(r["state"],"completed")
            self.assertEqual(p["candidate_limit"],24)
            self.assertEqual(p["recommendation"]["recommended"]["parallelism"],24)
            self.assertIsNone(p["trials"][0]["value_s"])
            self.assertTrue((root/p["trials"][0]["file"]).is_file())
            self.assertIn("unranked",(root/"native-map.html").read_text(encoding="utf-8"))
            self.assertFalse(r["scored"])

    def test_no_recommendation_on_incomplete_or_drift(self):
        for drift in (False,True):
            env = iter([{"physical_cpus":2},{"physical_cpus":2,"changed":True} if drift else {"physical_cpus":2}])
            def execute(c, *, threads, **kwargs):
                return fixture(c,threads,invalid=(not drift and threads==2))
            with tempfile.TemporaryDirectory() as tmp:
                r = characterize(Path(tmp)/"result",tiers=1,cases=("NM04",),
                    execute=execute,environment=lambda:next(env),scope=lambda:{},
                    available=lambda:2)
                self.assertEqual(r["state"],"partial")
                self.assertIsNone(r["points"][0]["recommendation"])

    def test_budget_exhaustion(self):
        t = [0.]
        def execute(c, *, threads, timeout, **kwargs):
            t[0] += timeout
            return fixture(c,threads)
        with tempfile.TemporaryDirectory() as tmp:
            r = characterize(Path(tmp)/"result",tiers=1,cases=("NM04","NM01"),
                budget_s=30,execute=execute,environment=lambda:{"physical_cpus":2},
                scope=lambda:{},available=lambda:2,clock=lambda:t[0])
            self.assertEqual(r["state"],"partial")
            self.assertTrue(all(p["recommendation"] is None for p in r["points"]))
            self.assertLessEqual(t[0],30.)

    def test_large_tier_budget_and_targeted_retry(self):
        tick=[0.]
        def execute(c, *, threads, timeout, **kw):
            # Slow serial GEMM at tier 3: two runs plus process overhead.
            cost=49. if c.parameters["n"]==4096 and threads==1 else 7.
            tick[0]+=min(cost,timeout)
            if cost>timeout:
                return {"status":"timeout"}
            return fixture(c,threads)
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)/"result"
            r=characterize(root,tiers=3,cases=("NM01",),budget_s=450,
                execute=execute,environment=lambda:{"physical_cpus":2},
                scope=lambda:{},available=lambda:2,clock=lambda:tick[0])
            self.assertEqual(r["state"],"completed")
            self.assertGreater(r["points"][-1]["allocated_budget_s"],
                               r["points"][0]["allocated_budget_s"])
            self.assertLessEqual(tick[0],450.)
        with tempfile.TemporaryDirectory() as tmp:
            r=characterize(Path(tmp)/"target",tiers=3,cases=("NM01",),
                dimensions=[4096],execute=lambda c,threads,**kw:fixture(c,threads),
                environment=lambda:{"physical_cpus":2},scope=lambda:{},available=lambda:2)
            self.assertEqual([p["case"]["parameters"]["n"] for p in r["points"]],[4096])
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                characterize(Path(tmp)/"bad",tiers=1,cases=("NM01",),dimensions=[4096])

    def test_real_small_fft(self):
        c = custom_case("NM04",64,16)
        row = run_case(c,repeats=1,threads=1,timeout=30,warmup=True)
        self.assertIsNotNone(trial_value(c,row,1),row.get("reason"))
        self.assertEqual(row["requested_fft_workers"],1)


if __name__ == "__main__":
    unittest.main()
