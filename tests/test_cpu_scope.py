import unittest
from unittest.mock import Mock, patch

from laserbench.cpu_scope import describe_cpu_scope


class CpuScopeTests(unittest.TestCase):
    def test_multiple_groups_are_not_claimed_as_covered(self):
        with patch("psutil.Process", return_value=Mock(cpu_affinity=lambda: list(range(64)))), \
             patch("laserbench.parallel.cpu_limit", return_value=64):
            row = describe_cpu_scope(cpu_count=lambda: 128, group_sizes=lambda: [64, 64])
        self.assertEqual(row["windows_active_group_sizes"], [64, 64])
        self.assertEqual(row["search_cpu_limit"], 64)
        self.assertIn("windows_multiple_processor_groups_coverage_unverified", row["warnings"])
        self.assertIn("search_limit_below_reported_machine_cpu_count", row["warnings"])

    def test_no_affinity(self):
        proc = Mock()
        proc.cpu_affinity.side_effect = NotImplementedError
        with patch("psutil.Process", return_value=proc), \
             patch("laserbench.parallel.cpu_limit", return_value=8):
            row = describe_cpu_scope(cpu_count=lambda: 8, group_sizes=lambda: None)
        self.assertIsNone(row["process_affinity_count"])
        self.assertIn("process_affinity_unobserved", row["warnings"])
