"""Custom identity, input bounds, synthetic search and actual smoke kernels."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from laserbench.custom_tuning import custom_case,tune,trial_value
from laserbench.registry import get_case
from laserbench.runner import run_case


class CustomTuningTests(unittest.TestCase):
    def test_contract(self):
        c=custom_case("NM01",1536)
        self.assertNotEqual(c.metadata(),get_case("NM01","standard").metadata())
        self.assertEqual(c.parameters,get_case("NM01","standard").parameters)
        self.assertFalse(c.scored)
        for args in (("NM03",100),("NM01",True),("NM02",32769),("NM04",128),("NM01",128,16),("NM04",3,16)):
            with self.assertRaises(ValueError):
                custom_case(*args)

    def test_search(self):
        c=custom_case("NM01",64)
        def execute(case,*,repeats,threads,timeout,warmup):
            v=1+abs(threads-4)
            return {"case":case.metadata(),"status":"passed","requested_native_threads":threads,
                    "requested_repeats":1,"requested_warmup":True,"median_s":v,"times_s":[v],
                    "checks":[{"passed":True,"warmup":True},{"passed":True,"warmup":False}]}
        with TemporaryDirectory() as tmp:
            r=tune(c,Path(tmp)/"out",environment=lambda:{"physical_cpus":4},
                   scope=lambda:{},available=lambda:8,execute=execute)
            self.assertEqual(r["state"],"completed")
            self.assertEqual(r["recommendation"]["fastest"]["parallelism"],4)
            self.assertIn(1,r["finalists"])
            self.assertTrue(r["environment_unchanged"])

    def test_real_smoke(self):
        for args in (("NM01",32),("NM02",16),("NM04",64,16)):
            c=custom_case(*args)
            row=run_case(c,repeats=1,threads=1,timeout=60,warmup=True)
            self.assertEqual(row["status"],"passed",row)
            self.assertIsNotNone(trial_value(c,row,1))
            self.assertEqual(row["case"],c.metadata())
