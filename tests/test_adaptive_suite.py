"""Synthetic orchestration tests; no real Standard or Extended run in CI."""
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from laserbench.adaptive_suite import run_adaptive_suite, serial_metric
from laserbench.registry import get_case
from laserbench.measurement_policy import FFT_CASES
from laserbench.runner import save_json


def serial(case, **kw):
    return {"case": case.metadata(), "status": "passed",
            "requested_native_threads": kw["threads"], "requested_repeats": 3,
            "requested_fft_workers":kw["threads"] if case.id in FFT_CASES else None,
            "requested_warmup": True, "times_s": [1., 2., 3.], "median_s": 2.,
            "checks": [{"passed": True, "warmup": i == 0} for i in range(4)]}


def process(root, timeout):
    row = {"state": "completed", "best_confirmed": {"workers": 1}}
    save_json(row, root / "capacity.json")
    return row


def native(root, profile, timeout):
    row = {"state": "completed", "cases": [{"best_confirmed": {}} for _ in range(3)]}
    save_json(row, root / "native-capacity.json")
    return row


def memory(root, profile):
    row = {"state": "completed", "best_confirmed": {"workers": 2}}
    save_json(row, root / "memory-capacity.json")
    return row


class AdaptiveSuiteTests(unittest.TestCase):
    def run_candidate(self, root, **kwargs):
        options = dict(environment=lambda: {"system": "test"}, scope=lambda: {},
                       serial=serial, process=process, native=native, memory=memory)
        options.update(kwargs)
        return run_adaptive_suite(root, **options)

    def test_full_plan_and_digests(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp) / "new"
            row = self.run_candidate(root)
            self.assertEqual(row["state"], "completed")
            self.assertEqual(len(row["stages"]), 6)
            self.assertEqual(row["stages"][0]["valid"], 16)
            self.assertEqual(len(row["files"]), 6)
            self.assertTrue(row["environment_unchanged"])
            for path, digest in row["files"].items():
                self.assertEqual(sha256((root / path).read_bytes()).hexdigest(), digest)
            with self.assertRaises(FileExistsError):
                self.run_candidate(root)

    def test_partial_not_lost(self):
        def failed_serial(case, **kw):
            row = serial(case, **kw)
            if case.id == "NM01":
                row["status"] = "invalid"
            return row
        def failed_process(*args):
            raise OSError("private path")
        with TemporaryDirectory() as tmp:
            row = self.run_candidate(Path(tmp) / "new", serial=failed_serial,
                                     process=failed_process)
            self.assertEqual(row["state"], "partial")
            self.assertEqual(row["stages"][0]["valid"], 15)
            self.assertEqual(row["stages"][1]["state"], "error")
            self.assertEqual(row["stages"][-1]["state"], "completed")
            self.assertNotIn("private path", str(row))

    def test_core_execution_evidence(self):
        case=get_case("NM01","standard")
        row=serial(case,threads=1)
        row["native_threadpools"]=[{"num_threads":8}]
        self.assertEqual(serial_metric(case,row),(None,"reported_pool_mismatch"))
        row["native_threadpools"]=[]
        self.assertEqual(serial_metric(case,row),(2.,None))
        row["times_s"][0]=1e-15
        self.assertEqual(serial_metric(case,row),(None,"timing_out_of_range"))
        fft=get_case("NM04","standard")
        row=serial(fft,threads=1)
        row["requested_fft_workers"]=True
        self.assertEqual(serial_metric(fft,row),(None,"fft_worker_contract_mismatch"))

    def test_interrupt_preserves_core(self):
        def interrupted(*args):
            raise KeyboardInterrupt
        with TemporaryDirectory() as tmp:
            row = self.run_candidate(Path(tmp) / "new", process=interrupted)
            self.assertEqual(row["state"], "interrupted")
            self.assertEqual(row["stages"][-1]["state"], "interrupted")
            self.assertIn("core.json", row["files"])


if __name__ == "__main__":
    unittest.main()
