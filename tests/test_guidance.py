"""Tests for conservative operational recommendations."""
import copy
import unittest

from laserbench.guidance import build_guidance, native_choice, sweep_choice, render_guidance
from test_benchmark_suite import serial, environment
from test_comparison import single, parallel
from laserbench.registry import get_case


def thread_pair():
    a=serial(get_case("NM01","standard"),repeats=3,threads=1,timeout=300,warmup=True)
    b=serial(get_case("NM01","standard"),repeats=3,threads=4,timeout=300,warmup=True)
    a["times_s"]=[1.98,2.,2.03]
    b["times_s"]=[.98,1.,1.03]
    b["median_s"]=1.
    return a,b


def sweep_fixture():
    out=parallel(1.,1,"1")
    out.update(id="PS02",case=get_case("QD02","quick").metadata(),
               variant_scheme="qd02-relative-bandwidth-duration-v1",
               timed_scope="warm-job-batch-wall-v1",worker_options=["1","8","auto"],configurations=[])
    for key,count,rate in (("1",1,1.),("8",8,7.9),("auto",16,8.)):
        r=parallel(rate,count,key)["configurations"][0]
        r["segments"][0]["admission"]["warm_pool_startup"]={
            "pool_startup_wall_s":1.,"workers":[{"startup_wall_s":1.,
            "warmup":{"status":"passed","checks":[{"passed":True}]}} for _ in range(count)]}
        out["configurations"].append(r)
    return out


class GuidanceTests(unittest.TestCase):
    def test_native_clear_gain_and_overlap(self):
        a,b=thread_pair()
        choice=native_choice(a,b)
        self.assertEqual(choice["suggested_requested_threads"],4)
        self.assertEqual(choice["speedup"],2.)
        b["times_s"]=[1.7,1.8,2.01]
        b["median_s"]=1.8
        self.assertEqual(native_choice(a,b)["suggested_requested_threads"],1)
        b["status"]="invalid"
        self.assertIsNone(native_choice(a,b))

    def test_native_incompatible_identity(self):
        a,b=thread_pair()
        b["case"]=get_case("NM02","standard").metadata()
        self.assertIsNone(native_choice(a,b))

    def test_sweep_prefers_smaller_near_best(self):
        obj=sweep_fixture()
        choice=sweep_choice(obj)
        self.assertEqual(choice["fastest_tested_workers"],16)
        self.assertEqual(choice["suggested_workers"],8)
        self.assertEqual(choice["threads_per_job"],1)
        obj["configurations"][1]["uninterrupted_uncapped_valid"]=False
        choice=sweep_choice(obj)
        self.assertEqual(choice["suggested_workers"],16)
        self.assertEqual(len(choice["excluded"]),1)
        obj["configurations"][0]["complete"]=False
        self.assertIsNone(sweep_choice(obj))

    def test_no_extrapolation_to_other_workloads(self):
        a,b=thread_pair()
        core={"cases":[a,single("QD03","standard")]}
        result=build_guidance(core,native={"cases":[b]},parallel=sweep_fixture())
        self.assertFalse(result["scored"])
        self.assertIsNone(result["cases"][1]["native_thread_test"])
        self.assertIn("QD02 Quick",result["process_sweep"]["workload"])
        html=render_guidance(result)
        self.assertIn("Not measured",html)
        self.assertIn("QD02 Quick only",html)
        altered=copy.deepcopy(result)
        altered["cases"][0]["title"]="<script>"
        self.assertIn("&lt;script&gt;",render_guidance(altered))
        self.assertNotIn("<script>",render_guidance(altered))
