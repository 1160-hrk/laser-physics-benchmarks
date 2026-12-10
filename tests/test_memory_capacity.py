"""Small real kernel checks plus synthetic adaptive search tests."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from laserbench.memory_capacity import (
    bandwidth_metric, logical_bytes, measure_bandwidth, partitions,
    run_memory_capacity,
)


class MemoryCapacityTests(unittest.TestCase):
    def test_partition(self):
        self.assertEqual(partitions(11, 3), [4, 4, 3])
        self.assertEqual(sum(partitions(2**24, 128)), 2**24)
        with self.assertRaises(ValueError):
            partitions(4, 5)

    def test_real_small_kernel(self):
        for k in (1, 2, 3):
            with self.subTest(workers=k):
                row = measure_bandwidth(1031, 2, k, memory_available=lambda: 2**30)
                self.assertEqual(row["status"], "passed")
                self.assertEqual(row["logical_bytes"], 1031 * 2 * 40)
                self.assertGreater(bandwidth_metric(row, 1031, 2, k), 0)
                row["bandwidth_bytes_s"] *= 2
                self.assertIsNone(bandwidth_metric(row, 1031, 2, k))

    def test_memory_admission(self):
        row = measure_bandwidth(2**26, 16, 1, memory_available=lambda: 2**30)
        self.assertEqual(row["status"], "skipped")
        self.assertFalse(row["validation_passed"])

    def test_adaptive_search(self):
        calls = []
        def execute(n, it, workers):
            calls.append(workers)
            rate = 1e9 / (1 + abs(workers - 16))
            return {"status": "passed", "validation_passed": True,
                    "elements": n, "iterations": it, "workers": workers,
                    "logical_bytes": logical_bytes(n, it),
                    "elapsed_s": logical_bytes(n, it) / rate,
                    "bandwidth_bytes_s": rate}
        with TemporaryDirectory() as tmp:
            report = run_memory_capacity(Path(tmp) / "memory",
                environment=lambda: {"physical_cpus": 64},
                available_cpus=lambda: 128, execute=execute)
            self.assertEqual(report["state"], "completed")
            self.assertIn(128, calls)
            self.assertEqual(report["best_confirmed"]["workers"], 16)
            self.assertEqual(len(report["best_confirmed"]["samples_bandwidth_bytes_s"]), 3)

    def test_unavailable(self):
        with TemporaryDirectory() as tmp:
            report = run_memory_capacity(Path(tmp) / "memory",
                environment=lambda: {}, available_cpus=lambda: 1,
                execute=lambda *args: {"status": "skipped", "reason": "memory"})
            self.assertEqual(report["state"], "unavailable")
            self.assertIsNone(report["best_confirmed"])


if __name__ == "__main__":
    unittest.main()
