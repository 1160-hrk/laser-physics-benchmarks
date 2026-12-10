"""Exact-size recommendations, missing evidence and non-scoring selection."""
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from laserbench.workload_guidance import build_guidance, choose, render_guidance
from adaptive_fixture import make_archive


class WorkloadGuidanceTests(unittest.TestCase):
    def test_near_best(self):
        def r(n,v):
            return {"parallelism":n,"value":v,"samples":[v,v,v]}
        row={"state":"valid","confirmations":[r(2,96.),r(8,100.),r(1,80.)]}
        self.assertEqual(choose(row,8,True)["recommended"]["parallelism"],2)
        self.assertEqual(choose(row,8,True)["fastest"]["parallelism"],8)
        row={"state":"valid","confirmations":[r(1,1.04),r(4,1.)]}
        self.assertEqual(choose(row,8,False)["recommended"]["parallelism"],1)
        self.assertIsNone(choose({"state":"unavailable"},8,False))
        self.assertIsNone(choose({"state":"valid","confirmations":[r(9,1.)]},8,False))

    def test_real_projection_pipeline(self):
        with TemporaryDirectory() as tmp:
            _,_,p=make_archive(Path(tmp)/"fixture",partial=True)
            report=build_guidance(p)
            rows={(r["id"],r["profile"]):r for r in report["cases"]}
            self.assertIsNotNone(rows["NM01","standard"]["single_job"])
            self.assertIsNone(rows["NM01","quick"]["single_job"])
            self.assertIsNone(rows["NM02","extended"]["single_job"])
            self.assertIsNotNone(rows["QD02","quick"]["independent_jobs"])
            self.assertIsNone(rows["QD02","standard"]["independent_jobs"])
            self.assertIsNotNone(report["memory"][0]["choice"])
            self.assertIsNone(report["memory"][1]["choice"])
            html=render_guidance(report)
            self.assertIn("Exact workload",html)
            self.assertIn("Not measured for this size and objective",html)
            self.assertFalse(report["scored"])
