"""Synthetic native-capacity search and validation tests."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from laserbench.native_capacity import run_native_capacity, trial_metric, trial_settings, expensive
from laserbench.registry import get_case


def valid(case, threads, elapsed, repeats=1, warmup=True):
    return {"case": case.metadata(), "status": "passed",
            "requested_native_threads": threads, "requested_repeats": repeats,
            "requested_warmup": warmup, "times_s": [elapsed]*repeats, "median_s": elapsed,
            "checks": [{"passed": True, "warmup": warmup and i == 0}
                       for i in range(repeats+int(warmup))],
            "native_threadpools": [{"num_threads": threads}],
            "requested_fft_workers":threads if case.id=="NM04" else None}


class NativeCapacityTests(unittest.TestCase):
    def test_per_case_search_and_confirmation(self):
        optimum = {"NM01": 128, "NM02": 32, "NM04": 1}
        calls = []

        def execute(case, *, repeats, threads, timeout, warmup):
            self.assertIn((repeats,warmup), ((1,True),(1,False),(3,True)) if expensive(case) else ((1,True),))
            calls.append((case.id, threads))
            return valid(case, threads, 1 + abs(threads - optimum[case.id]), repeats, warmup)

        with TemporaryDirectory() as tmp:
            root = Path(tmp) / "native"
            report = run_native_capacity(root, "extended",
                environment=lambda: {"physical_cpus": 64},
                available_cpus=lambda: 128, execute=execute)
            self.assertEqual(report["state"], "completed")
            self.assertEqual(report["initial_thread_grid"][-1], 128)
            for row in report["cases"]:
                ident = row["case"]["id"]
                self.assertEqual(row["best_confirmed"]["requested_threads"], optimum[ident])
                self.assertIn((ident, 128), calls)
                self.assertEqual(len(row["best_confirmed"]["samples_s"]), 3)
                self.assertEqual(row["best_confirmed"]["median_s"], 1)
                self.assertEqual(row["baseline_confirmed"]["requested_threads"],1)
                self.assertIn(1,row["finalists"])
                self.assertTrue(all((root / t["report"]).is_file() for t in row["trials"]))
            self.assertEqual(json.loads((root / "native-capacity.json").read_text()), report)

    def test_partial_and_single_core(self):
        def execute(case, *, repeats, threads, timeout, warmup):
            row = valid(case, threads, 2, repeats, warmup)
            if case.id == "NM02":
                row.update(status="skipped", reason="estimated_memory_exceeds_budget")
            return row

        with TemporaryDirectory() as tmp:
            report = run_native_capacity(Path(tmp) / "native",
                environment=lambda: {"physical_cpus": 1},
                available_cpus=lambda: 1, execute=execute)
            self.assertEqual(report["state"], "partial")
            self.assertEqual(report["initial_thread_grid"], [1])
            self.assertIsNone(report["cases"][1]["best_confirmed"])
            self.assertEqual(report["cases"][0]["best_confirmed"]["requested_threads"], 1)

    def test_invalid_results_excluded(self):
        case = get_case("NM01", "standard")
        row = valid(case, 8, 1.2)
        self.assertEqual(trial_metric(case, row, 8), (1.2, None))
        self.assertEqual(trial_metric(case, row, 4), (None, "trial_contract_mismatch"))
        row["checks"][-1]["passed"] = False
        self.assertEqual(trial_metric(case, row, 8), (None, "invalid_timing_or_validation"))
        row = valid(case, 8, 1.2)
        row["median_s"] = 0.1
        self.assertEqual(trial_metric(case, row, 8), (None, "median_mismatch"))

    def test_execution_evidence(self):
        case=get_case("NM01","standard")
        row=valid(case,8,1.2)
        row["native_threadpools"]=[{"num_threads":1}]
        self.assertEqual(trial_metric(case,row,8),(None,"reported_pool_mismatch"))
        row["native_threadpools"]=[]
        self.assertEqual(trial_metric(case,row,8),(1.2,None))
        row["native_threadpools"]=[{"num_threads":None}]
        self.assertEqual(trial_metric(case,row,8),(1.2,None))
        fft=get_case("NM04","standard")
        row=valid(fft,8,1.2)
        row["native_threadpools"]=[{"num_threads":1}]
        self.assertEqual(trial_metric(fft,row,8),(1.2,None))
        row["requested_fft_workers"]=1
        self.assertEqual(trial_metric(fft,row,8),(None,"fft_worker_contract_mismatch"))
        case=get_case("NM02","extended")
        row=valid(case,8,1.2,3,True)
        row["times_s"][0]=1e-15
        self.assertEqual(trial_metric(case,row,8,"confirm"),(None,"timing_out_of_range"))

    def test_expensive_workload_fixed_policy_and_baseline_recovery(self):
        calls = []
        def execute(case, *, repeats, threads, timeout, warmup):
            calls.append((case.id,threads,repeats,warmup,timeout))
            elapsed = (1. if threads == 1 else 2.) if repeats == 3 else (10. if threads == 1 else 1.)
            return valid(case,threads,elapsed,repeats,warmup)
        with TemporaryDirectory() as tmp:
            report = run_native_capacity(Path(tmp)/"native","extended",60,
                environment=lambda: {"physical_cpus":4},available_cpus=lambda:8,execute=execute)
            row = report["cases"][1]
            self.assertEqual(row["case"]["id"],"NM02")
            self.assertEqual(row["best_confirmed"]["requested_threads"],1)
            self.assertEqual(row["speedup_vs_confirmed_one"],1.)
            self.assertIn(("NM02",1,1,False,60),calls)
            self.assertIn(("NM02",1,3,True,120),calls)
            self.assertEqual(sum(c[0]=="NM02" and c[2]==3 for c in calls),len(row["finalists"]))
            self.assertTrue(all(c[3] is False for c in calls if c[0]=="NM02" and c[2]==1))

    def test_interrupt_preserves_report(self):
        def execute(*args, **kwargs):
            raise KeyboardInterrupt

        with TemporaryDirectory() as tmp:
            root = Path(tmp) / "native"
            with self.assertRaises(KeyboardInterrupt):
                run_native_capacity(root, environment=lambda: {},
                                    available_cpus=lambda: 1, execute=execute)
            report = json.loads((root / "native-capacity.json").read_text())
            self.assertEqual(report["state"], "interrupted")
            self.assertEqual(report["cases"][0]["state"], "interrupted")
            self.assertIsNone(report["cases"][0]["best_confirmed"])


if __name__ == "__main__":
    unittest.main()
