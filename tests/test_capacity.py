"""Candidate search tests: synthetic rates, no high-core hardware required."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from laserbench.capacity import run_capacity, worker_grid, refine_grid


class CapacityTests(unittest.TestCase):
    def test_worker_grid_has_no_32_or_64_job_ceiling(self):
        for n in (1, 2, 14, 36, 64, 128, 192, 256):
            with self.subTest(n=n):
                grid = worker_grid(n, max(1, n // 2))
                self.assertEqual(grid[0], 1)
                self.assertEqual(grid[-1], n)
                self.assertIn(max(1, n // 2), grid)
                self.assertEqual(grid, sorted(set(grid)))

    def test_refine(self):
        self.assertEqual(refine_grid({1, 2, 4, 8, 16}, {8: 10, 16: 8}, 16),
                         [6, 12])

    def test_search_and_confirmation(self):
        calls = []
        def execute(mode, case, options, target, timeout, output, engine, evidence=False):
            self.assertEqual((mode, case.id, case.profile, engine),
                             ("endurance", "QD02", "quick", "warm"))
            n = int(options[0])
            calls.append((n, target))
            return {"configurations": [{"segments": [{"state": "completed",
                "admission": {"workers": n}}], "valid_jobs": 10, "elapsed_s": target,
                "rate": 100 - abs(n - 36)}]}
        def metric(raw, row):
            return row["rate"], row["segments"][0]["admission"]["workers"], None
        with TemporaryDirectory() as tmp, patch("laserbench.capacity.parallel_metric", metric):
            out = run_capacity(Path(tmp) / "capacity",
                environment=lambda: {"physical_cpus": 36},
                admit=lambda *a: {"workers": 72},
                available_cpus=lambda: 72, execute=execute)
            self.assertEqual(out["state"], "completed")
            self.assertEqual(out["best_confirmed"]["workers"], 36)
            self.assertIn((72, 5), calls)
            self.assertEqual(calls.count((36, 15)), 3)
            self.assertEqual(len(out["best_confirmed"]["samples_jobs_per_s"]), 3)

    def test_memory_limit_and_invalid_trials(self):
        calls = []
        def execute(mode, case, options, target, timeout, output, engine, evidence=False):
            calls.append(int(options[0]))
            return {"configurations": [{"segments": [], "valid_jobs": 0}]}
        with TemporaryDirectory() as tmp, patch("laserbench.capacity.parallel_metric",
                return_value=(None, None, "invalid")):
            out = run_capacity(Path(tmp) / "capacity",
                environment=lambda: {"physical_cpus": 64},
                admit=lambda *a: {"workers": 12},
                available_cpus=lambda: 128, execute=execute)
            self.assertEqual(out["state"], "unavailable")
            self.assertIsNone(out["best_confirmed"])
            self.assertEqual(max(calls), 12)

    def test_no_feasible_worker(self):
        with TemporaryDirectory() as tmp:
            out = run_capacity(Path(tmp) / "capacity",
                environment=lambda: {}, admit=lambda *a: {"workers": 0},
                available_cpus=lambda: 1,
                execute=lambda *a, **kw: self.fail("must not execute"))
            self.assertEqual(out["state"], "unavailable")


if __name__ == "__main__":
    unittest.main()
