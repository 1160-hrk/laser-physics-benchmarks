"""Native build identification and actual smoke-kernel CPU observations."""
import json
import unittest

from laserbench.native_observation import dependency_info, observe, cpu_sample
from laserbench.registry import get_case
from laserbench.runner import run_case


class NativeObservationTests(unittest.TestCase):
    def test_build_metadata_is_sanitized(self):
        config={"Build Dependencies":{"blas":{"name":"scipy-openblas",
                    "version":"0.3.29","include directory":"/private/user/location"},
                    "lapack":{"name":"accelerate","version":"/private/path"}}}
        self.assertEqual(dependency_info(config,"blas"),{"family":"openblas","version":"0.3.29"})
        self.assertEqual(dependency_info(config,"lapack"),{"family":"accelerate","version":None})
        self.assertEqual(dependency_info(None,"blas")["family"],"unknown")
        self.assertNotIn("private",json.dumps(dependency_info(config,"blas")))

    def test_reported_limits_not_effective_threads(self):
        builds={"numpy":{"blas":{"family":"accelerate","version":None}}}
        self.assertEqual(observe(builds,[],1)["pool_observation"],"unobserved_accelerate_build")
        self.assertEqual(observe(builds,[{"num_threads":1}],1)["pool_observation"],"partial_report_accelerate_build")
        self.assertEqual(observe(builds,[{"num_threads":8}],1)["pool_observation"],"reported_mismatch")
        self.assertFalse(observe(builds,[],1)["control_verified"])
        self.assertEqual(cpu_sample(2000000000,1000000000)["cpu_equivalent"],2.)
        self.assertIsNone(cpu_sample(1,0)["cpu_equivalent"])

    def test_real_smoke_compute(self):
        r=run_case(get_case("NM01","smoke"),repeats=2,threads=1,timeout=60)
        self.assertEqual(r["status"],"passed")
        self.assertEqual(len(r["compute_cpu_samples"]),2)
        self.assertTrue(all(s["process_cpu_s"]>=0 for s in r["compute_cpu_samples"]))
        self.assertEqual(r["native_observation"]["requested_threads"],1)
        self.assertEqual(set(r["native_observation"]["build_dependencies"]),{"numpy","scipy"})
        self.assertIsNone(r["effective_native_threads"])


if __name__=="__main__":
    unittest.main()
