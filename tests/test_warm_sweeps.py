import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from laserbench.registry import get_case
from laserbench.parallel import run_parallel
from laserbench.warm_pool import WarmPool,WarmWorker
from laserbench.comparison import compare


class WarmSweepTests(unittest.TestCase):
    def test_radau_variants(self):
        base=get_case("QD02","standard")
        variants=[get_case("QD02","standard",variant=i) for i in range(64)]
        self.assertEqual(len({x.metadata()["input_digest"] for x in variants}),64)
        self.assertTrue(all(x.parameters["n"]==base.parameters["n"] for x in variants))
        self.assertTrue(all(x.parameters["bandwidth"]>=0.9*base.parameters["bandwidth"] for x in variants))
        self.assertEqual(get_case("QD01","quick",variant=7).parameters["bandwidth"],2.75)

    def test_process_reuse_and_timeout(self):
        case=get_case("QD01","smoke")
        with WarmPool(case,1,60) as pool:
            pid=pool.workers[0].process.pid
            a=pool.batch([0])[0]
            b=pool.batch([1])[0]
            self.assertEqual(pool.workers[0].process.pid,pid)
            self.assertEqual(a["status"],"passed",a)
            self.assertEqual(b["status"],"passed",b)
            self.assertNotEqual(a["case"]["input_digest"],b["case"]["input_digest"])
            worker=pool.workers[0]
            with patch.object(worker,"_receive",side_effect=TimeoutError):
                result=worker.run(2)
            self.assertEqual(result["status"],"timeout")
            self.assertIsNotNone(worker.process.poll())

    def test_warm_radau_serial_parallel_and_checkpoint(self):
        case=get_case("QD02","smoke")
        with tempfile.TemporaryDirectory() as d:
            out=Path(d)/"warm.json"
            r=run_parallel("sweep",case,["1","2"],4,60,out,engine="warm")
            self.assertEqual(r["id"],"PS02")
            self.assertEqual(r["variant_scheme"],"qd02-relative-bandwidth-duration-v1")
            self.assertEqual(r["timed_scope"],"warm-job-batch-wall-v1")
            for config in r["configurations"]:
                self.assertEqual(config["valid_jobs"],4,config)
                self.assertTrue(config["complete"])
                startup=config["segments"][0]["admission"]["warm_pool_startup"]
                self.assertEqual(len(startup["workers"]),int(config["requested_workers"]))
                self.assertTrue(all(w["warmup"]["status"]=="passed" for w in startup["workers"]))
            with closing(sqlite3.connect(str(out)+".sqlite3")) as db:
                serial,parallel=[[json.loads(row[0]) for row in db.execute(
                    "SELECT result FROM jobs WHERE config=? ORDER BY job",(k,))] for k in ("1","2")]
            self.assertEqual([x["case"] for x in serial],[x["case"] for x in parallel])
            for a,b in zip(serial,parallel):
                self.assertLess(abs(a["checks"][0]["state_l2_error"]-b["checks"][0]["state_l2_error"]),1e-10)
            again=run_parallel("sweep",case,["1","2"],4,60,out,resume=True,engine="warm")
            self.assertEqual(again["configurations"],r["configurations"])

    def test_cold_and_warm_not_compatible(self):
        case=get_case("QD01","smoke")
        with tempfile.TemporaryDirectory() as d:
            a=run_parallel("sweep",case,["1"],4,60,Path(d)/"cold.json")
            b=run_parallel("sweep",case,["1"],4,60,Path(d)/"warm.json",engine="warm")
            self.assertEqual(compare(a,b)["rows"][0]["reason"],"incompatible_parallel_workload")
            self.assertEqual(a["id"],"PS01")
            self.assertEqual(b["id"],"PS02")

    def test_startup_failure_retained(self):
        from laserbench.warm_pool import ProtocolError
        case=get_case("QD02","smoke")
        with tempfile.TemporaryDirectory() as d:
            with patch.object(WarmWorker,"start",side_effect=ProtocolError("test")):
                r=run_parallel("sweep",case,["1"],4,60,Path(d)/"fail.json",engine="warm")
            row=r["configurations"][0]
            self.assertEqual(row["valid_jobs"],0)
            self.assertFalse(row["complete"])
            self.assertEqual(row["segments"][0]["state"],"startup_failed")


if __name__=="__main__":
    unittest.main()
