"""Hybrid search, budget, failure and real warm-kernel smoke tests."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from laserbench.hybrid_capacity import grid, finalists, run_hybrid_capacity, measure, rate
from laserbench.registry import get_case


class HybridTests(unittest.TestCase):
    def test_grid(self):
        for cpu in (1,2,14,36,128,1024):
            for memory in (0,1,3,cpu):
                pts=grid(cpu,cpu//2 or 1,memory)
                self.assertTrue(all(p*t<=cpu and p<=memory for p,t in pts))
                self.assertEqual(len(pts),len(set(pts)))
                if memory:
                    self.assertIn((1,cpu),pts)
                    self.assertIn((min(cpu,memory),1),pts)
        self.assertIn((7,2),grid(14,14,14))
        self.assertLess(len(grid(1024,512,1024)),60)

    def test_selection_preserves_axes(self):
        rates={(1,1):1.,(8,1):8.,(1,8):7.,(4,2):12.,(2,4):10.}
        chosen=finalists(rates)
        self.assertIn((1,1),chosen)
        self.assertIn((8,1),chosen)
        self.assertIn((1,8),chosen)
        self.assertIn((4,2),chosen)

    def test_search(self):
        def execute(case,p,t,seconds,timeout,journal,**kw):
            # Give a mixed configuration a clear optimum.
            v=12 if (p,t)==(4,2) else p*t
            count=v*int(seconds)*p
            return {"processes":p,"threads_per_process":t,"target_active_s":seconds,
                    "state":"completed","elapsed_s":seconds*p,"valid_jobs":count,
                    "attempted_jobs":count,"jobs_per_s":float(v),"batches":count//p}
        with TemporaryDirectory() as tmp:
            report=run_hybrid_capacity(Path(tmp)/"out",environment=lambda:{"physical_cpus":4},
                scope=lambda:{},available=lambda:8,memory=lambda:2**40,execute=execute)
            self.assertEqual(report["state"],"completed")
            for row in report["cases"]:
                self.assertEqual((row["best_confirmed"]["processes"],row["best_confirmed"]["threads_per_process"]),(4,2))
                self.assertEqual(len(row["best_confirmed"]["samples_jobs_per_s"]),3)
                self.assertIsNotNone(row["best_process_only"])
                self.assertIsNotNone(row["best_thread_only"])

    def test_memory_and_real_smoke(self):
        case=get_case("NM01","smoke")
        with TemporaryDirectory() as tmp:
            path=Path(tmp)/"jobs.jsonl"
            row=measure(case,1,1,.01,60,path,cpu=1,memory=lambda:0)
            self.assertEqual(row["state"],"skipped")
            self.assertFalse(path.exists())
            with self.assertRaises(ValueError):
                measure(case,2,2,.01,60,path,cpu=2)
            row=measure(case,1,1,.01,60,path,cpu=1,memory=lambda:2**34)
            self.assertEqual(row["state"],"completed",row)
            self.assertGreater(rate(row,(1,1),.01),0)
            self.assertTrue(path.is_file())
            row["attempted_jobs"]+=1
            self.assertIsNone(rate(row,(1,1),.01))
