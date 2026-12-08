import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch
import sqlite3
from contextlib import closing
import json
from laserbench.registry import get_case
from laserbench.parallel import run_parallel,worker_options,admission,exclusive
from laserbench.runner import run_case


class ParallelTests(unittest.TestCase):
    def test_variants_are_distinct_and_reproducible(self):
        digests=[get_case("QD01","smoke",variant=i).metadata()["input_digest"] for i in range(64)]
        self.assertEqual(len(set(digests)),64)
        self.assertEqual(get_case("QD01","smoke",variant=3).metadata()["input_digest"],digests[3])
        with self.assertRaises(ValueError):
            get_case("QD01","smoke",variant=64)

    def test_worker_variant_subprocess(self):
        case=get_case("QD01","smoke",variant=3)
        result=run_case(case,repeats=1,warmup=False)
        self.assertEqual(result["status"],"passed",result)
        self.assertEqual(result["case"],case.metadata())

    def test_sweep_serial_parallel_and_resume(self):
        case=get_case("QD01","smoke")
        with tempfile.TemporaryDirectory() as directory:
            output=Path(directory)/"sweep.json"
            report=run_parallel("sweep",case,["1","2"],4,60,output)
            for config in report["configurations"]:
                self.assertEqual(config["valid_jobs"],4,config)
                self.assertTrue(config["complete"])
            with closing(sqlite3.connect(str(output)+".sqlite3")) as db:
                a,b=[[json.loads(r[0]) for r in db.execute(
                    "SELECT result FROM jobs WHERE config=? ORDER BY job",(k,))] for k in ("1","2")]
                self.assertEqual([x["case"] for x in a],[x["case"] for x in b])
                for x,y in zip(a,b):
                    self.assertLess(abs(x["checks"][0]["state_l2_error"]-y["checks"][0]["state_l2_error"]),1e-10)
            with self.assertRaises(ValueError):
                run_parallel("sweep",case,["1","2"],4,60,output)
            again=run_parallel("sweep",case,["1","2"],4,60,output,resume=True)
            self.assertEqual(report["configurations"],again["configurations"])
            with self.assertRaises(ValueError):
                run_parallel("sweep",case,["1","2"],3,60,output,resume=True)

    def test_endurance_short_budget(self):
        with tempfile.TemporaryDirectory() as directory:
            output=Path(directory)/"endurance.json"
            report=run_parallel("endurance",get_case("QD01","smoke"),["1"],0.01,60,output)
            row=report["configurations"][0]
            self.assertTrue(row["complete"])
            self.assertGreaterEqual(row["valid_jobs"],1)
            self.assertGreaterEqual(row["elapsed_s"],0.01)
            self.assertEqual(row["attempted_jobs"],row["valid_jobs"])
            self.assertFalse(row["scored"])

    def test_failed_job_not_retried(self):
        with tempfile.TemporaryDirectory() as directory:
            output=Path(directory)/"failure.json"
            case=get_case("QD01","smoke")
            with patch("laserbench.parallel.execute_job",return_value={"status":"error","worker_wall_s":0.01}):
                r=run_parallel("sweep",case,["1"],4,60,output)
            self.assertEqual(r["configurations"][0]["counts"],{"error":1})
            again=run_parallel("sweep",case,["1"],4,60,output,resume=True)
            self.assertEqual(again["configurations"],r["configurations"])

    def test_interrupted_batch_resume(self):
        from laserbench.parallel import open_journal,execute_config,config_summary
        case=get_case("QD01","smoke")
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/"journal.sqlite3"
            manifest={"test":True}
            db=open_journal(path,manifest,False)
            stop=[False]
            def one_job(*args):
                stop[0]=True
                return {"status":"passed","worker_wall_s":0.01}
            with patch("laserbench.parallel.execute_job",side_effect=one_job):
                execute_config(db,"1","sweep",case,4,60,stop)
            self.assertEqual(config_summary(db,"1","sweep",4)["valid_jobs"],1)
            db.close()
            db=open_journal(path,manifest,True)
            try:
                with patch("laserbench.parallel.execute_job",return_value={"status":"passed","worker_wall_s":0.01}):
                    execute_config(db,"1","sweep",case,4,60,[False])
                row=config_summary(db,"1","sweep",4)
                self.assertEqual(row["valid_jobs"],4)
                self.assertTrue(row["complete"])
                self.assertFalse(row["uninterrupted_uncapped_valid"])
                self.assertEqual(len(row["segments"]),2)
                self.assertEqual([r[0] for r in db.execute("SELECT job FROM jobs ORDER BY job")],list(range(4)))
            finally:
                db.close()

    def test_exclusive_and_worker_options(self):
        self.assertEqual(worker_options("1,2,auto,2"),["1","2","auto"])
        with self.assertRaises(ValueError):
            worker_options("0")
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/"journal"
            with exclusive(path):
                with self.assertRaises(ValueError):
                    with exclusive(path):
                        pass


if __name__=="__main__":
    unittest.main()
