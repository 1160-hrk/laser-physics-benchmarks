"""EN02 protocol and monitoring tests; short deterministic runs only."""
import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from laserbench.registry import get_case
from laserbench.parallel import run_parallel,open_journal
from laserbench.warm_pool import WarmPool
from laserbench.endurance_monitor import record_sample,summarize_samples,MAX_EXPORT_SAMPLES
from laserbench.comparison import compare


class WarmEnduranceTests(unittest.TestCase):
    def test_fixed_worker_requests_beyond_sweep_variant_range(self):
        case=get_case("QD02","smoke")
        with WarmPool(case,1,60,fixed=True) as pool:
            pid=pool.workers[0].process.pid
            for index in (0,64,100000):
                result=pool.batch([index])[0]
                self.assertEqual(result["status"],"passed",result)
                self.assertEqual(result["case"],case.metadata())
                self.assertEqual(pool.workers[0].process.pid,pid)

    def test_short_endurance_and_resume(self):
        case=get_case("QD02","smoke")
        with tempfile.TemporaryDirectory() as d:
            output=Path(d)/"en02.json"
            report=run_parallel("endurance",case,["1"],0.001,60,output,engine="warm")
            self.assertEqual(report["id"],"EN02")
            self.assertIsNone(report["variant_scheme"])
            self.assertEqual(report["timed_scope"],"warm-job-batch-wall-v1")
            row=report["configurations"][0]
            self.assertTrue(row["complete"],row)
            self.assertEqual(row["valid_jobs"],row["attempted_jobs"])
            self.assertGreater(row["valid_jobs"],0)
            monitor=row["resource_monitor"]
            self.assertGreaterEqual(monitor["sample_count"],2)
            self.assertEqual(monitor["samples"][0]["phase"],"start")
            self.assertEqual(monitor["samples"][-1]["phase"],"end")
            self.assertEqual(monitor["samples"][-1]["valid_jobs"],row["valid_jobs"])
            self.assertEqual(monitor["samples"][-1]["active_s"],row["elapsed_s"])
            self.assertIsNone(monitor["wall_power_w"])
            self.assertIsNone(monitor["temperature_c"])
            with closing(sqlite3.connect(str(output)+".sqlite3")) as db:
                for (raw,) in db.execute("SELECT result FROM jobs"):
                    self.assertEqual(json.loads(raw)["case"],case.metadata())
                self.assertEqual(db.execute("SELECT count(*) FROM endurance_samples").fetchone()[0],
                                 monitor["sample_count"])
            again=run_parallel("endurance",case,["1"],0.001,60,output,resume=True,engine="warm")
            self.assertEqual(again["configurations"],report["configurations"])
            with self.assertRaises(ValueError):
                run_parallel("endurance",case,["1"],0.001,60,output,resume=True,engine="cold")
            cold=run_parallel("endurance",case,["1"],0.001,60,Path(d)/"en01.json")
            self.assertEqual(cold["id"],"EN01")
            self.assertNotIn("resource_monitor",cold["configurations"][0])
            self.assertEqual(compare(cold,report)["rows"][0]["reason"],"incompatible_parallel_workload")

    def test_bounded_export_preserves_extrema(self):
        with tempfile.TemporaryDirectory() as d:
            with closing(open_journal(Path(d)/"journal.sqlite3",{"test":True},False)) as db:
                with db:
                    sid=db.execute("INSERT INTO segments(config,admission,state) VALUES('1','{}','completed')").lastrowid
                for i in range(301):
                    record_sample(db,sid,i,{"expected_workers":1,"observed_workers":1,
                        "worker_rss_sum_bytes":9999 if i==1 else 100+i,
                        "system_available_bytes":1 if i==1 else 10000-i,"active_s":i})
                result=summarize_samples(db,"1")
                self.assertEqual(result["sample_count"],301)
                self.assertLessEqual(len(result["samples"]),MAX_EXPORT_SAMPLES)
                self.assertEqual(result["max_observed_worker_rss_sum_bytes"],9999)
                self.assertEqual(result["min_observed_system_available_bytes"],1)
                self.assertEqual(result["samples"][0]["active_s"],0)
                self.assertEqual(result["samples"][-1]["active_s"],300)

    def test_cli_short_run(self):
        from laserbench.cli import main
        with tempfile.TemporaryDirectory() as d:
            output=Path(d)/"cli.json"
            rc=main(["endurance","--benchmark","QD01","--profile","smoke","--engine","warm",
                     "--workers","1","--hours","0.000001","--timeout","60","--output",str(output)])
            self.assertEqual(rc,0)
            self.assertEqual(json.loads(output.read_text(encoding="utf-8"))["id"],"EN02")
