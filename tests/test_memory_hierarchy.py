"""Synthetic topology, report and independently checked native smoke test."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from laserbench.memory_hierarchy import build,latency_trial,latency_metric,run_memory_hierarchy
from laserbench.memory_topology import cpu_list,linux_nodes,linux_caches
from laserbench.memory_capacity import logical_bytes


def expected_index(n,steps):
    # Independent Python reconstruction of the specified fixed permutation.
    order=list(range(n))
    state=0x13579bdf
    for i in range(n-1,1,-1):
        state ^= (state<<13)&0xffffffff
        state ^= state>>17
        state ^= (state<<5)&0xffffffff
        j=1+state%i
        order[i],order[j]=order[j],order[i]
    return order[steps%n]


class HierarchyTests(unittest.TestCase):
    def test_topology(self):
        self.assertEqual(cpu_list("0-3,8,10-11"),{0,1,2,3,8,10,11})
        with self.assertRaises(ValueError):
            cpu_list("4-1")
        with TemporaryDirectory() as d:
            root=Path(d)
            node=root/"node0"
            node.mkdir()
            (node/"cpulist").write_text("0-3")
            (node/"meminfo").write_text("Node 0 MemTotal: 1024 kB\n")
            self.assertEqual(linux_nodes(root,{1,2})[0],
              {"node":0,"reported_cpu_count":4,"allowed_cpu_count":2,"reported_memory_bytes":1048576})
            for cpu in (0,1):
                cache=root/f"cpu{cpu}"/"cache"/"index0"
                cache.mkdir(parents=True)
                for k,v in {"level":"2","type":"Unified","size":"512K","shared_cpu_list":"0-1"}.items():
                    (cache/k).write_text(v)
            self.assertEqual(linux_caches(root),[{"level":2,"kind":"Unified","bytes":524288,"shared_cpu_count":2}])

    def test_native_smoke(self):
        with TemporaryDirectory() as d:
            binary,info=build(Path(d))
            if binary is None:
                if info.get("reason")=="compile_failed":
                    self.fail("available compiler failed to compile reviewed source")
                self.skipTest(info.get("reason","no compiler"))
            r=latency_trial(binary,4096,steps=123457,warmup=517,memory=lambda:2**30)
            self.assertEqual(r["status"],"passed",r)
            self.assertEqual(r["expected"],expected_index(1024,123457))
            self.assertEqual(r["warmup_expected"],expected_index(1024,517))
            self.assertGreater(latency_metric(r,4096,123457,517),0)
            r["final"][0]=-1
            self.assertIsNone(latency_metric(r,4096,123457,517))
            self.assertEqual(latency_trial(binary,4096,memory=lambda:0)["status"],"skipped")

    def test_partial_without_compiler(self):
        def bandwidth(n,i,w):
            return {"status":"passed","validation_passed":True,"elements":n,
                "iterations":i,"workers":w,"logical_bytes":logical_bytes(n,i),
                "elapsed_s":1.,"bandwidth_bytes_s":logical_bytes(n,i)}
        with TemporaryDirectory() as d:
            r=run_memory_hierarchy(Path(d)/"out",environment=lambda:{},observe=lambda:{},
                compile_native=lambda *_:(None,{"state":"unavailable","reason":"compiler_not_found"}),
                bandwidth=bandwidth)
            self.assertEqual(r["state"],"partial")
            self.assertTrue(all(x["median_ns_per_load"] is None for x in r["latency"]))
            self.assertTrue(all(x["median_logical_bytes_s"]>0 for x in r["bandwidth"]))
            self.assertTrue((Path(d)/"out"/"memory-hierarchy.json").is_file())
