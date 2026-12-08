import unittest
from laserbench.registry import cases
from laserbench.runner import run_case


class KernelTests(unittest.TestCase):
    def test_registry_unique(self):
        keys = [(c.id,c.profile) for c in cases()]
        self.assertEqual(len(keys), len(set(keys)))

    def test_smoke_kernels(self):
        selected = [c for c in cases() if c.category == "numerical-kernels" and c.profile == "smoke"]
        self.assertEqual(len(selected), 5)
        for case in selected:
            with self.subTest(case=case.id):
                result = run_case(case, repeats=1, warmup=False, threads=1)
                self.assertEqual(result["status"], "passed", result)
                self.assertEqual(len(result["times_s"]), 1)
                self.assertFalse(result["case"]["scored"])
                self.assertIsNotNone(result["native_threadpools"])

    def test_corrupted_output_rejected(self):
        import numpy as np
        from laserbench.registry import get_case
        case = get_case("NM01", "smoke")
        a, b, c = case.compute(case.prepare(case.parameters))
        self.assertFalse(case.validate((a, b, c + 1))["passed"])
        case = get_case("NM03", "smoke")
        x, y = case.compute(case.prepare(case.parameters))
        self.assertFalse(case.validate((x, np.zeros_like(y)))["passed"])
        case = get_case("NM05", "smoke")
        b, c, a, iterations = case.compute(case.prepare(case.parameters))
        self.assertFalse(case.validate((b, c, a + 1, iterations))["passed"])

    def test_profile_sizes_fixed(self):
        for case in cases():
            if case.category == "numerical-kernels":
                self.assertGreater(case.estimated_bytes, 0)
                self.assertFalse(case.scored)  # calibration pending


if __name__ == "__main__":
    unittest.main()
