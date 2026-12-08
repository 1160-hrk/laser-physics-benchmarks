import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from dataclasses import replace

from laserbench.registry import get_case
from laserbench.runner import run_case, save_json
from unittest.mock import patch
from types import SimpleNamespace
from laserbench.worker import execute


class RunnerTests(unittest.TestCase):
    def setUp(self):
        self.case = get_case("SM01", "smoke")

    def test_smoke_worker(self):
        result = execute(self.case, 3, True)
        self.assertEqual(result["status"], "passed")
        self.assertEqual(len(result["times_s"]), 3)
        self.assertEqual(len(result["checks"]), 4)
        self.assertTrue(result["checks"][0]["warmup"])

    def test_invalid_validation(self):
        invalid = replace(self.case, validate=lambda _: {"passed": False})
        self.assertEqual(execute(invalid, 1, False)["status"], "invalid")

    def test_subprocess(self):
        result = run_case(self.case, repeats=2, threads=1)
        self.assertEqual(result["status"], "passed")
        self.assertFalse(result["case"]["scored"])
        self.assertEqual(len(result["times_s"]), 2)

    def test_timeout(self):
        result = run_case(self.case, timeout=0.000001)
        self.assertEqual(result["status"], "timeout")

    def test_memory_skip(self):
        with patch("psutil.virtual_memory", return_value=SimpleNamespace(available=100)):
            result = run_case(replace(self.case, estimated_bytes=100))
        self.assertEqual(result["status"], "skipped")
        self.assertEqual(result["memory_budget_bytes"], 50)

    def test_json_and_cli(self):
        with tempfile.TemporaryDirectory() as root:
            output = Path(root) / "out.json"
            proc = subprocess.run([sys.executable, "-m", "laserbench", "run",
                                   "--output", str(output)], capture_output=True)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            report = json.loads(output.read_text())
            self.assertEqual(report["schema_version"], 1)
            self.assertEqual(report["cases"][0]["status"], "passed")
            save_json({"x": 1}, output)
            self.assertEqual(json.loads(output.read_text()), {"x": 1})

    def test_unsupported_profile(self):
        proc = subprocess.run([sys.executable, "-m", "laserbench", "run",
                               "--profile", "extended"], capture_output=True)
        self.assertNotEqual(proc.returncode, 0)


if __name__ == "__main__":
    unittest.main()
