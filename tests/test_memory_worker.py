import subprocess
import unittest
from unittest.mock import patch

from laserbench.memory_capacity import isolated_bandwidth, bandwidth_metric


class MemoryWorkerTests(unittest.TestCase):
    def test_small_real_subprocess(self):
        row = isolated_bandwidth(1031, 2, 2, timeout=60)
        self.assertEqual(row["status"], "passed", row)
        self.assertGreater(bandwidth_metric(row, 1031, 2, 2), 0)

    def test_timeout_and_bad_protocol(self):
        with patch("laserbench.memory_capacity.subprocess.run",
                   side_effect=subprocess.TimeoutExpired("test", 1)):
            row = isolated_bandwidth(1031, 2, 2, timeout=1)
        self.assertEqual(row["status"], "timeout")
        self.assertIsNone(bandwidth_metric(row, 1031, 2, 2))
        with patch("laserbench.memory_capacity.subprocess.run",
                   return_value=subprocess.CompletedProcess([], 0, stdout="oops")):
            row = isolated_bandwidth(1031, 2, 2)
        self.assertEqual(row["reason"], "worker_launch_or_protocol_error")
