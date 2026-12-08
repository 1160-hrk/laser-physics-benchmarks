import copy
import json
import tempfile
import unittest
from pathlib import Path
from laserbench.registry import get_case,cases
from laserbench.comparison import compare,read_result
from laserbench.reporting import render
from laserbench.cli import main


def single(ident="QD01",profile="quick",time=2.):
    return {"case":get_case(ident,profile).metadata(),"status":"passed",
            "requested_repeats":3,"requested_warmup":True,"requested_native_threads":1,
            "times_s":[time]*3,"median_s":time,
            "checks":[{"passed":True,"warmup":i==0} for i in range(4)]}


def result(rows):
    return {"schema_version":1,"environment":{"cpu_model":"test"},"cases":rows}


def parallel(rate=2.,workers=4,key="auto"):
    n=32
    elapsed=n/rate
    return {"schema_version":1,"kind":"parallel","id":"PS01","revision":1,"mode":"sweep",
            "case":get_case("QD01","quick").metadata(),"environment":{},
            "variant_scheme":"qd01-bandwidth-duration-v1","target_jobs":n,"target_active_s":None,
            "threads_per_job":1,"timeout_s":300,"timed_scope":"cold-job-batch-wall-v1",
            "configurations":[{"requested_workers":key,"complete":True,
                "uninterrupted_uncapped_valid":True,"valid_jobs":n,"attempted_jobs":n,
                "counts":{"passed":n},"elapsed_s":elapsed,"valid_jobs_per_s":rate,
                "segments":[{"state":"completed","elapsed_s":elapsed,
                    "admission":{"requested_workers":key,"resolved_requested_workers":workers,
                                 "workers":workers,"capped":False}}]}]}


class ComparisonTests(unittest.TestCase):
    def test_direction_and_coverage(self):
        r=compare(result([single(time=2.)]),result([single(time=4.)]))
        self.assertEqual(r["rows"][0]["relative_index"],500.)
        self.assertFalse(r["scored"])
        group=next(x for x in r["aggregates"] if x["group"]=="quantum-dynamics")
        self.assertEqual((group["matched"],group["expected"]),(1,3))
        self.assertIsNone(group["relative_index"])

    def test_full_category_and_mixed_policy(self):
        a=[single(i) for i in ("QD01","QD02","QD03")]
        b=[single(i,time=1.) for i in ("QD01","QD02","QD03")]
        def group(r):
            return next(x for x in r["aggregates"] if x["group"]=="quantum-dynamics")
        self.assertAlmostEqual(group(compare(result(a),result(b)))["relative_index"],2000.)
        a[-1]["requested_native_threads"]=b[-1]["requested_native_threads"]=2
        self.assertIsNone(group(compare(result(a),result(b)))["relative_index"])

    def test_reject_incompatible_and_invalid(self):
        a=single()
        for change in ("revision","threads","invalid","median","smoke","checks"):
            x,y=copy.deepcopy(a),copy.deepcopy(a)
            if change=="revision": y["case"]["revision"]+=1
            if change=="threads": y["requested_native_threads"]=2
            if change=="invalid": y["status"]="invalid"
            if change=="median": y["median_s"]=1.
            if change=="smoke": x=y=single(profile="smoke")
            if change=="checks": y["checks"][0]["passed"]=False
            self.assertIsNone(compare(result([x]),result([y]))["rows"][0]["relative_index"])
        self.assertEqual(compare(result([a]),result([]))["rows"][0]["reason"],"missing_case")
        b=copy.deepcopy(a)
        b["case"]["parameters"]["n"]+=1
        with self.assertRaises(ValueError):
            compare(result([a]),result([b]))

    def test_parallel_direction_and_eligibility(self):
        a,b=parallel(2.,4),parallel(1.,8)
        r=compare(a,b)["rows"][0]
        self.assertEqual(r["relative_index"],500.)
        self.assertEqual((r["reference_workers"],r["candidate_workers"]),(4,8))
        self.assertIn("auto_machine_capacity_not_equal_worker_comparison",r["notes"])
        b["configurations"][0]["segments"][0]["admission"]["capped"]=True
        self.assertIsNone(compare(a,b)["rows"][0]["relative_index"])

    def test_parallel_scaling_within_machine(self):
        a,b=parallel(4.,4,"4"),parallel(6.,4,"4")
        a["configurations"]+=parallel(1.,1,"1")["configurations"]
        b["configurations"]+=parallel(2.,1,"1")["configurations"]
        row=next(x for x in compare(a,b)["rows"] if x["workers"]=="4")
        self.assertEqual(row["reference_speedup"],4.)
        self.assertEqual(row["candidate_speedup"],3.)
        self.assertEqual(row["candidate_parallel_efficiency"],0.75)

    def test_nonfinite_and_duplicate_json_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"bad.json"
            for raw in ('{"schema_version":1,"schema_version":1}',
                        '{"schema_version":1,"x":1e999}',
                        '{"schema_version":1,"x":NaN}'):
                p.write_text(raw)
                with self.assertRaises(ValueError):
                    read_result(p)

    def test_html_escape_and_cli(self):
        with tempfile.TemporaryDirectory() as d:
            a,b,c,h=map(lambda n:Path(d)/n,("a.json","b.json","c.json","report.html"))
            x=result([single()])
            x["environment"]["cpu_model"]="<script>alert(1)</script>"
            a.write_text(json.dumps(x))
            b.write_text(json.dumps(result([single(time=4.)])))
            self.assertEqual(main(["compare",str(a),str(b),"--output",str(c)]),0)
            self.assertEqual(main(["report",str(c),"--format","html","--output",str(h)]),0)
            html=h.read_text(encoding="utf-8")
            self.assertIn("&lt;script&gt;",html)
            self.assertNotIn("<script>",html)
            obj,_=read_result(c)
            self.assertEqual(obj["rows"][0]["relative_index"],500.)
            self.assertIn("relative_index",render(obj,"csv"))
            self.assertIn("relative_index",render(obj,"md"))


if __name__=="__main__":
    unittest.main()
