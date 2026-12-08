import unittest
from laserbench.report_charts import render_charts,bars,time_plot
from laserbench.reporting import render
from laserbench.comparison import compare
from test_comparison import single,result,parallel


class ReportChartTests(unittest.TestCase):
    def test_comparison_charts_and_escape(self):
        a=result([single("QD01"),single("QD02")])
        b=result([single("QD01",time=4.)])
        obj=compare(a,b)
        html=render(obj,"html")
        self.assertIn("Case relative indices",html)
        self.assertIn("Dashed reference = 1000",html)
        self.assertIn("n/a",html)
        self.assertNotIn("Complete-group indices",html)
        self.assertNotIn("<svg",render(obj,"md"))
        obj["rows"][0]["id"]='<script>alert("x")</script>'
        html=render(obj,"html")
        self.assertNotIn("<script>",html)
        self.assertIn("&lt;script&gt;",html)

    def test_parallel_comparison(self):
        a,b=parallel(4.,4,"4"),parallel(6.,4,"4")
        a["configurations"]+=parallel(1.,1,"1")["configurations"]
        b["configurations"]+=parallel(2.,1,"1")["configurations"]
        html=render(compare(a,b),"html")
        for title in ("Matched throughput","Within-machine speedup","Parallel efficiency"):
            self.assertIn(title,html)
        b["timed_scope"]="different"
        html=render(compare(a,b),"html")
        self.assertNotIn("Matched throughput",html)
        self.assertIn("incompatible_parallel_workload",html)

    def test_endurance_observations(self):
        p=parallel()
        row=p["configurations"][0]
        row["rolling_windows"]=[
            {"end_elapsed_s":3.,"elapsed_s":3.,"valid_jobs":6,"valid_jobs_per_s":2.},
            {"end_elapsed_s":8.,"elapsed_s":5.,"valid_jobs":5,"valid_jobs_per_s":1.}]
        row["resource_monitor"]={"samples":[
            {"active_s":0.,"worker_rss_sum_bytes":2**30,"system_available_bytes":2**33,"segment":1},
            {"active_s":3.,"worker_rss_sum_bytes":None,"system_available_bytes":None,"segment":1},
            {"active_s":8.,"worker_rss_sum_bytes":2**31,"system_available_bytes":2**32,"segment":2}]}
        html=render(p,"html")
        self.assertIn("Observed throughput",html)
        self.assertIn("Observed sum of worker RSS",html)
        self.assertIn("Available system RAM",html)
        self.assertIn("Temperature and electrical power are not measured",html)
        graph=time_plot("gap",[(0.,1.,1,None),(3.,None,1,None),(8.,2.,2,None)],"GiB","")
        self.assertNotIn('class="trend"',graph)
        row["rolling_windows"][0]["valid_jobs_per_s"]=100.
        html=render(p,"html")
        self.assertNotIn("3 s: 100 jobs/s",html)

    def test_missing_and_nonfinite_not_zero(self):
        self.assertEqual(bars("empty",[{"label":"a","v":None}], [("v","series")],"s"),"")
        self.assertEqual(bars("invalid",[{"label":"a","v":float("inf")}], [("v","series")],"s"),"")
        self.assertEqual(bars("boolean",[{"label":"a","v":True}], [("v","series")],"s"),"")
        self.assertIn("n/a",bars("mixed",[{"label":"a","v":1.},{"label":"b","v":None}],[("v","series")],"s"))

    def test_svg_xml_and_auto_worker_label(self):
        import re
        from xml.etree import ElementTree
        a,b=parallel(2.,4),parallel(1.,8)
        html=render(compare(a,b),"html")
        self.assertIn("auto (4/8)",html)
        graphs=re.findall(r"<svg\\b.*?</svg>",html,flags=re.DOTALL)
        self.assertTrue(graphs)
        for graph in graphs:
            self.assertEqual(ElementTree.fromstring(graph).tag,
                             "{http://www.w3.org/2000/svg}svg")
